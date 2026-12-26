"""
Test d'integrazione reali su PostgreSQL 17 (`test-smart`, utente `vita_test`) per `v15.9.17` Blocco B2 (Parte 2):
- Due utenti CON lista condivisa (`dana.darc` owner, `gaia` editor, `lia` reader): visibilità completa, `0` doppi conteggi,
  permessi di modifica (`editor` consentito, `reader` `403`);
- Prezzo separato dall'articolo in lista: `DELETE /shopping/items/{id}`, `POST /shopping/items/bulk-delete`,
  `DELETE /shopping/lists/{id}`, `DELETE /shopping/groups/{id}` conservano gli acquisti nello storico (`0` sparizioni,
  `0` doppi conteggi); togliere la spunta `is_purchased: false` annulla l'acquisto come correzione;
  `DELETE /shopping/inventory-batches/{id}` rimuove un prezzo sbagliato anche dopo l'eliminazione dell'articolo e della lista.
"""
from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient

import backend.core.database as core_db
from backend.core.models import import_all_models

import_all_models()

from backend.domains.shopping.models.groups import ShoppingGroupMember
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.main import app
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart
from backend.tests.test_pg17_shopping_privacy_v15_9_17 import (
    _TAG,
    cleanup_b2_artifacts,
    headers_for,
    resolve_meta,
)


def test_pg17_shared_list_visibility_and_price_decoupling_from_all_deletions() -> None:
    require_pg17_test_smart()
    cleanup_b2_artifacts()
    client = TestClient(app)

    try:
        dana_id, h_dana = headers_for("dana.darc")
        gaia_id, h_gaia = headers_for("gaia")
        lia_id, h_lia = headers_for("lia")
        priv_vis, grp_vis, editor_role, reader_role, unit_id = resolve_meta()

        # 1) Gruppo condiviso: `dana.darc` owner, `gaia` editor, `lia` reader
        grp_id = client.post("/shopping/groups", json={"name": f"{_TAG}_grp_shared"}, headers=h_dana).json()["id"]
        with core_db.SessionLocal() as db:
            db.add_all(
                [
                    ShoppingGroupMember(group_id=grp_id, user_id=gaia_id, role_id=editor_role, added_by_user_id=dana_id),
                    ShoppingGroupMember(group_id=grp_id, user_id=lia_id, role_id=reader_role, added_by_user_id=dana_id),
                ]
            )
            db.commit()

        shared_list_id = client.post(
            "/shopping/lists",
            json={"name": f"{_TAG}_lista_condivisa", "group_id": grp_id, "visibility_id": grp_vis},
            headers=h_dana,
        ).json()["id"]
        sh_item_1 = client.post(
            "/shopping/items",
            json={
                "shopping_list_id": shared_list_id,
                "product_name": f"{_TAG}_riso_shared",
                "quantity": "1",
                "unit_id": unit_id,
                "notes": "nota condivisa",
            },
            headers=h_dana,
        ).json()
        sh_batch_1 = client.post(
            f"/shopping/items/{sh_item_1['id']}/inventory-batches",
            json={"purchase_date": "2026-10-14", "quantity_purchased": "1", "purchase_price": "3.20"},
            headers=h_dana,
        ).json()

        # Sia `gaia` (editor) sia `lia` (reader) vedono l'acquisto condiviso COMPLETO (e contato 1 sola volta!)
        for h_member, expected_can_manage in ((h_gaia, True), (h_lia, False)):
            res_m = client.get(
                f"/shopping/inventory-batches/paged?product_id={sh_item_1['product_id']}",
                headers=h_member,
            ).json()
            assert res_m["summary"]["total_count"] == 1
            assert Decimal(str(res_m["summary"]["total_amount"])) == Decimal("0.00")
            row_m = res_m["items"][0]
            assert row_m["id"] == sh_batch_1["id"]
            assert row_m["purchase_date"] == "2026-10-14"
            assert row_m["notes"] == "nota condivisa"
            assert row_m["list_name"] == f"{_TAG}_lista_condivisa"
            assert row_m["can_manage"] is expected_can_manage

        assert (
            client.patch(
                f"/shopping/inventory-batches/{sh_batch_1['id']}",
                json={"purchase_price": "3.10"},
                headers=h_lia,
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/shopping/inventory-batches/{sh_batch_1['id']}",
                json={"purchase_price": "3.10"},
                headers=h_gaia,
            ).status_code
            == 200
        )

        # 2) Disaccoppiamento prezzi da eliminazione singola, multipla, di lista e di gruppo + spunta vs prezzo errato
        priv_list = client.post(
            "/shopping/lists",
            json={"name": f"{_TAG}_lista_del", "visibility_id": priv_vis},
            headers=h_dana,
        ).json()["id"]

        def _buy_item(list_id: int, suffix: str, price: str) -> tuple[int, int, int]:
            it = client.post(
                "/shopping/items",
                json={"shopping_list_id": list_id, "product_name": f"{_TAG}_{suffix}", "unit_id": unit_id},
                headers=h_dana,
            ).json()
            bt = client.post(
                f"/shopping/items/{it['id']}/inventory-batches",
                json={"purchase_date": "2026-10-22", "quantity_purchased": "1", "purchase_price": price},
                headers=h_dana,
            ).json()
            return int(it["id"]), int(it["product_id"]), int(bt["id"])

        it_single, pid_single, bid_single = _buy_item(priv_list, "del_single", "2.50")
        it_bulk, pid_bulk, bid_bulk = _buy_item(priv_list, "del_bulk", "4.00")
        _, pid_list, bid_list = _buy_item(priv_list, "del_list", "5.50")
        uncheck_item_id, pid_uncheck_id, bid_uncheck = _buy_item(shared_list_id, "uncheck_me", "1.99")

        # a) Eliminazione singola articolo -> batch attivo, visibile 1 sola volta con unità preservata
        assert client.delete(f"/shopping/items/{it_single}", headers=h_dana).status_code == 204
        # b) Eliminazione multipla (`bulk-delete`) -> batch attivo
        assert (
            client.post(
                "/shopping/items/bulk-delete",
                json={"shopping_list_id": priv_list, "item_ids": [it_bulk]},
                headers=h_dana,
            ).status_code
            == 200
        )
        # c) Eliminazione intera lista -> batch attivo
        assert client.delete(f"/shopping/lists/{priv_list}", headers=h_dana).status_code == 204

        for pid_chk, bid_chk, expected_p in (
            (pid_single, bid_single, Decimal("2.50")),
            (pid_bulk, bid_bulk, Decimal("4.00")),
            (pid_list, bid_list, Decimal("5.50")),
        ):
            pg = client.get(f"/shopping/inventory-batches/paged?product_id={pid_chk}", headers=h_dana).json()
            assert pg["summary"]["total_count"] == 1 and len(pg["items"]) == 1
            assert pg["items"][0]["id"] == bid_chk and pg["items"][0]["unit_name"] is not None
            sums = client.get("/shopping/products/price-summaries", headers=h_gaia).json()
            ps = next(s for s in sums if s["product_id"] == pid_chk)
            assert ps["batch_count"] == 1 and Decimal(str(ps["latest_price"])) == expected_p

        # d) Togliere la spunta `"acquistato"` (`is_purchased: false`) RESTA una correzione -> soft-delete del batch!
        assert (
            client.patch(
                f"/shopping/items/{uncheck_item_id}",
                json={"is_purchased": False},
                headers=h_dana,
            ).status_code
            == 200
        )
        assert (
            client.get(f"/shopping/inventory-batches/paged?product_id={pid_uncheck_id}", headers=h_dana).json()["summary"]["total_count"]
            == 0
        )
        with core_db.SessionLocal() as db:
            b_unc = db.get(InventoryBatch, bid_uncheck)
            assert b_unc is not None and b_unc.deleted_at is not None

        # e) Eliminazione gruppo condiviso -> `sh_batch_1` resta attivo nello storico!
        assert client.delete(f"/shopping/groups/{grp_id}", headers=h_dana).status_code == 204
        assert (
            client.get(
                f"/shopping/inventory-batches/paged?product_id={sh_item_1['product_id']}", headers=h_dana
            ).json()["summary"]["total_count"]
            == 1
        )

        # f) Eliminazione esplicita di un prezzo sbagliato dallo storico (anche dopo eliminazione di item + lista!)
        assert client.delete(f"/shopping/inventory-batches/{bid_single}", headers=h_dana).status_code == 204
        assert (
            client.get(f"/shopping/inventory-batches/paged?product_id={pid_single}", headers=h_dana).json()["summary"]["total_count"]
            == 0
        )
    finally:
        cleanup_b2_artifacts()
