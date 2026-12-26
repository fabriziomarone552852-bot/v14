"""
Test dedicati `v15.9.17` Blocco B2-fix (Punti 1, 2 e 3):
1. Compatibilità `v15.9.15` & `v15.9.17`: `GET /shopping/items/{item_id}/inventory-batches` non invia
   mai ID negativi di acquisti altrui (evitando che `useShoppingItemsPurchase` in `v15.9.15` tenti
   `PATCH /shopping/inventory-batches/-...` online o in Outbox offline), mentre gli endpoint del pool
   comune continuano a esporre i prezzi altrui anonimizzati (`YYYY-MM`, `id < 0`).
2. Permutazione Feistel biunivoca (`batch_crypto.opaque_anon_batch_id`):
   - `0` collisioni su `50.000` ID consecutivi + valori di confine Tier 1 (`0..2^32-1`) e Tier 2 (`2^32..2^32+2^48-1`);
   - inversa matematica esatta (`1-a-1`);
   - `id < 0` e `abs(id) <= Number.MAX_SAFE_INTEGER` (`9_007_199_254_740_991`), con Tier 1 disgiunto da `-Date.now()`;
   - stabilità tra chiamate successive e non correlabilità tra utenti diversi.
3. Derivazione crittografica separata `HKDF-SHA256` & fallback cursore non valido:
   - sotto-chiavi `anon_id` e `cursor` distinte tra loro, da `SECRET_KEY` grezza e dalla chiave Time Capsule;
   - override indipendente tramite `SHOPPING_ANON_ENCRYPTION_KEY` senza alterare `SECRET_KEY` né Time Capsules;
   - un cursore non valido, manomesso, scaduto per rotazione chiave, di altro utente o con ordinamento cambiato
     non dà errore `400`, ma riparte dalla prima pagina (`200 OK`, `cursor_reset=True`).
"""
from __future__ import annotations

import base64
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import SecretStr

from backend.core.settings import Settings, get_settings
from backend.domains.shopping import batch_crypto
from backend.domains.time_capsules import crypto as tc_crypto
from backend.main import app
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart
from backend.tests.test_pg17_shopping_privacy_v15_9_17 import (
    _TAG,
    cleanup_b2_artifacts,
    headers_for,
    resolve_meta,
)


def test_feistel_anon_batch_id_bijection_safe_integer_bounds_and_stability() -> None:
    viewer_a = 11
    viewer_b = 27
    sample_ids = list(range(0, 50_000)) + [
        (1 << 32) - 2,
        (1 << 32) - 1,
        1 << 32,
        (1 << 32) + 1,
        (1 << 32) + 123_456_789,
        (1 << 32) + (1 << 48) - 1,
    ]

    seen_a: set[int] = set()
    approx_neg_date_now = -1_700_000_000_000

    for bid in sample_ids:
        aid1 = batch_crypto.opaque_anon_batch_id(viewer_a, bid)
        aid2 = batch_crypto.opaque_anon_batch_id(viewer_a, bid)
        assert aid1 == aid2, "L'ID anonimo deve essere stabile tra chiamate successive"
        assert aid1 < 0
        assert abs(aid1) <= batch_crypto.JS_MAX_SAFE_INTEGER == 9_007_199_254_740_991
        if bid < (1 << 32):
            # Tier 1 [-4_294_967_296, -1]: completamente disgiunto da -Date.now() (~ -1.76e12)
            assert aid1 >= -(1 << 32) and aid1 > approx_neg_date_now
        else:
            assert aid1 < -(1 << 32)
        assert batch_crypto.invert_anon_batch_id_for_test(viewer_a, aid1) == bid
        assert aid1 not in seen_a, f"Collisione imprevista per batch_id={bid}"
        seen_a.add(aid1)

    assert len(seen_a) == len(sample_ids)

    # Non correlabilità tra utenti diversi
    diffs = sum(
        1
        for bid in range(1, 200)
        if batch_crypto.opaque_anon_batch_id(viewer_a, bid)
        != batch_crypto.opaque_anon_batch_id(viewer_b, bid)
    )
    assert diffs == 199


def test_hkdf_key_separation_and_independent_shopping_key_rotation() -> None:
    base_settings = get_settings()
    raw_secret = base_settings.secret_key.get_secret_value().encode("utf-8")
    anon_k1 = batch_crypto.derive_shopping_anon_id_master_key()
    cur_k1 = batch_crypto.derive_shopping_cursor_master_key()
    tc_fernet_raw = base64.urlsafe_b64decode(
        tc_crypto._derive_fernet_key(base_settings.secret_key.get_secret_value())
    )

    assert len(anon_k1) == 32 and len(cur_k1) == 32
    assert anon_k1 != raw_secret and cur_k1 != raw_secret
    assert anon_k1 != cur_k1
    assert anon_k1 != tc_fernet_raw and cur_k1 != tc_fernet_raw

    # Time capsule cifrata con SECRET_KEY attuale
    capsule_cipher = tc_crypto.encrypt_text("messaggio_capsula_invariato")
    id_before = batch_crypto.opaque_anon_batch_id(11, 42)
    cur_before = batch_crypto.encrypt_batch_cursor(
        11, False, {"s": "purchaseDate", "o": "desc", "v": "2026-11-01", "d": "2026-11-01", "a": 0, "i": 42}
    )

    rotated_settings = base_settings.model_copy(
        update={
            "shopping_anon_encryption_key": SecretStr("dedicated-shopping-anon-key-rotation-test-2026")
        }
    )
    with patch.object(batch_crypto, "get_settings", return_value=rotated_settings):
        anon_k2 = batch_crypto.derive_shopping_anon_id_master_key()
        cur_k2 = batch_crypto.derive_shopping_cursor_master_key()
        assert anon_k2 != anon_k1 and cur_k2 != cur_k1
        assert batch_crypto.opaque_anon_batch_id(11, 42) != id_before
        # Il cursore cifrato con la chiave precedente viene rifiutato silenziosamente (`None`), senza eccezioni
        assert batch_crypto.decrypt_batch_cursor(11, False, cur_before) is None

    # La Time Capsule resta perfettamente decifrabile
    assert tc_crypto.decrypt_text(capsule_cipher) == "messaggio_capsula_invariato"
    assert isinstance(Settings.model_fields["shopping_anon_encryption_key"], object)


def test_pg17_invalid_cursor_restarts_from_first_page_and_v15_9_15_item_batches_safe() -> None:
    require_pg17_test_smart()
    cleanup_b2_artifacts()
    client = TestClient(app)

    try:
        _, h_dana = headers_for("dana.darc")
        _, h_gaia = headers_for("gaia")
        priv_vis, _, _, _, _ = resolve_meta()

        sup_id = client.post(
            "/shopping/suppliers", json={"name": f"{_TAG}_sup_cur", "type_code": 1}, headers=h_dana
        ).json()["id"]

        for idx, price in enumerate(("3.10", "4.20", "5.30"), start=1):
            client.post(
                "/shopping/inventory-batches/quick-add?only_created=true",
                json={
                    "records": [
                        {
                            "product_name": f"{_TAG}_prod_cur",
                            "purchase_date": f"2026-11-1{idx}",
                            "quantity_purchased": "1",
                            "purchase_price": price,
                            "supplier_id": sup_id,
                        }
                    ]
                },
                headers=h_dana,
            )

        p1 = client.get("/shopping/inventory-batches/paged?limit=2", headers=h_dana)
        assert p1.status_code == 200
        p1_body = p1.json()
        assert p1_body["cursor_reset"] is False
        assert len(p1_body["items"]) == 2 and p1_body["next_cursor"]
        expected_first_ids = [row["id"] for row in p1_body["items"]]
        valid_cursor = p1_body["next_cursor"]

        # 1) Cursore corrotto / stringa casuale -> 200 OK, prima pagina, cursor_reset=True
        bad1 = client.get("/shopping/inventory-batches/paged?limit=2&cursor=cursore_non_valido_xyz", headers=h_dana)
        assert bad1.status_code == 200
        assert bad1.json()["cursor_reset"] is True
        assert [r["id"] for r in bad1.json()["items"]] == expected_first_ids

        # 2) Cursore valido ma usato dopo aver cambiato ordinamento -> 200 OK, prima pagina, cursor_reset=True
        bad_sort = client.get(
            f"/shopping/inventory-batches/paged?limit=2&sort_by=purchasePrice&cursor={valid_cursor}",
            headers=h_dana,
        )
        assert bad_sort.status_code == 200 and bad_sort.json()["cursor_reset"] is True
        assert len(bad_sort.json()["items"]) == 2

        # 3) Cursore di `dana.darc` usato da `gaia` -> 200 OK, prima pagina di `gaia`, cursor_reset=True
        bad_user = client.get(
            f"/shopping/inventory-batches/paged?limit=2&cursor={valid_cursor}",
            headers=h_gaia,
        )
        assert bad_user.status_code == 200 and bad_user.json()["cursor_reset"] is True

        # 4) Compatibilità `v15.9.15`: `gaia` crea un articolo per lo stesso prodotto acquistato da `dana.darc`;
        #    `fetchItemBatches` (`/shopping/items/{id}/inventory-batches`) restituisce `[]` finché `gaia` non registra
        #    un proprio acquisto, e quando lo registra restituisce SOLO il suo `id > 0` in prima posizione.
        gaia_list_id = client.post(
            "/shopping/lists", json={"name": f"{_TAG}_l_gaia_v15", "visibility_id": priv_vis}, headers=h_gaia
        ).json()["id"]
        gaia_item = client.post(
            "/shopping/items",
            json={"shopping_list_id": gaia_list_id, "product_name": f"{_TAG}_prod_cur"},
            headers=h_gaia,
        ).json()
        assert client.get(f"/shopping/items/{gaia_item['id']}/inventory-batches", headers=h_gaia).json() == []

        own_b = client.post(
            f"/shopping/items/{gaia_item['id']}/inventory-batches",
            json={
                "purchase_date": "2026-11-22",
                "quantity_purchased": "1",
                "purchase_price": "2.95",
                "supplier_id": sup_id,
            },
            headers=h_gaia,
        ).json()
        own_list = client.get(f"/shopping/items/{gaia_item['id']}/inventory-batches", headers=h_gaia).json()
        assert len(own_list) == 1
        assert own_list[0]["id"] == int(own_b["id"]) > 0
        assert all(row["id"] > 0 for row in own_list)
    finally:
        cleanup_b2_artifacts()
