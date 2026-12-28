"""
Test d'integrazione reali su PostgreSQL 17 (`test-smart`, utente `vita_test`) per `v15.9.17` Blocco B2 (Parte 1):
- Pool prezzi comune anonimizzato sul server per due utenti SENZA liste condivise (`dana.darc` vs `gaia`):
  solo prodotto, marca, negozio, prezzo, quantità, unità, offerta e data `YYYY-MM` (mai il giorno);
  zero campi privati, ID negativo opaco, cursore cifrato con Fernet;
- Anti-deduzione su `search` (`notes` e `list_name`), `start_date`/`end_date` mensili, `today_rome=true` e `total_amount` personale;
- Blocco `403` su modifica/eliminazione acquisti altrui (inclusi `quick-add` con `list_item_id IS NULL`) e `admin_view=true`;
- Vista Admin (`fap_distro` con `admin_view=true` vs `false`) e compatibilità endpoint legacy `v15.9.15`.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
import json
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

import backend.core.database as core_db
from backend.core.deps import create_access_token
from backend.core.models import import_all_models

import_all_models()

from backend.domains.config import ConfigCode
from backend.domains.shopping import paged_batches_service
from backend.domains.shopping.models.catalog import ShoppingProduct, ShoppingProductBrand, ShoppingSupplier
from backend.domains.shopping.models.groups import ShoppingGroup, ShoppingGroupMember
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem
from backend.domains.users.models import User
from backend.main import app
from backend.scripts.stress_env_guard import assert_test_smart_only
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart

_TAG = "v15_9_17_b2_priv_test"


def cleanup_b2_artifacts() -> None:
    with core_db.SessionLocal() as db:
        assert_test_smart_only(db)
        list_ids = list(
            db.scalars(select(ShoppingList.id).where(ShoppingList.name.like(f"{_TAG}%"))).all()
        )
        prod_ids = list(
            db.scalars(
                select(ShoppingProduct.id).where(ShoppingProduct.name_normalized.like(f"{_TAG}%"))
            ).all()
        )
        sup_ids = list(
            db.scalars(
                select(ShoppingSupplier.id).where(ShoppingSupplier.name_normalized.like(f"{_TAG}%"))
            ).all()
        )
        if list_ids:
            item_ids = list(
                db.scalars(
                    select(ShoppingListItem.id).where(ShoppingListItem.shopping_list_id.in_(list_ids))
                ).all()
            )
            if item_ids:
                db.execute(delete(InventoryBatch).where(InventoryBatch.list_item_id.in_(item_ids)))
                db.execute(delete(ShoppingListItem).where(ShoppingListItem.id.in_(item_ids)))
            db.execute(delete(ShoppingList).where(ShoppingList.id.in_(list_ids)))
        if prod_ids:
            db.execute(delete(InventoryBatch).where(InventoryBatch.product_id.in_(prod_ids)))
            db.execute(delete(ShoppingProductBrand).where(ShoppingProductBrand.product_id.in_(prod_ids)))
            db.execute(delete(ShoppingProduct).where(ShoppingProduct.id.in_(prod_ids)))
        if sup_ids:
            db.execute(delete(ShoppingProductBrand).where(ShoppingProductBrand.brand_id.in_(sup_ids)))
            db.execute(delete(ShoppingSupplier).where(ShoppingSupplier.id.in_(sup_ids)))
        group_ids = list(
            db.scalars(select(ShoppingGroup.id).where(ShoppingGroup.name.like(f"{_TAG}%"))).all()
        )
        if group_ids:
            db.execute(delete(ShoppingGroupMember).where(ShoppingGroupMember.group_id.in_(group_ids)))
            db.execute(delete(ShoppingGroup).where(ShoppingGroup.id.in_(group_ids)))
        db.commit()


def headers_for(username: str) -> tuple[int, dict[str, str]]:
    with core_db.SessionLocal() as db:
        u = db.execute(select(User).where(User.username == username)).scalar_one()
        return int(u.id), {"Authorization": f"Bearer {create_access_token({'sub': u.username, 'scope': 'app'})}"}


def resolve_meta() -> tuple[int, int, int, int, int]:
    with core_db.SessionLocal() as db:
        priv_vis = int(
            db.scalar(select(ShoppingList.visibility_id).where(ShoppingList.group_id.is_(None)).limit(1)) or 1
        )
        grp_vis = int(
            db.scalar(select(ShoppingList.visibility_id).where(ShoppingList.group_id.is_not(None)).limit(1)) or 2
        )
        editor_role = int(
            db.scalar(
                select(ConfigCode.id).where(
                    ConfigCode.code_type == "shopping_group_role",
                    ConfigCode.code_value == "editor",
                )
            )
        )
        reader_role = int(
            db.scalar(
                select(ConfigCode.id).where(
                    ConfigCode.code_type == "shopping_group_role",
                    ConfigCode.code_value == "reader",
                )
            )
        )
        kg_unit = int(
            db.scalar(select(ConfigCode.id).where(ConfigCode.code_type == "shopping_unit").limit(1))
        )
    return priv_vis, grp_vis, editor_role, reader_role, kg_unit


def test_pg17_unshared_users_anonymization_anti_inference_and_admin_views() -> None:
    require_pg17_test_smart()
    cleanup_b2_artifacts()
    client = TestClient(app)

    try:
        dana_id, h_dana = headers_for("dana.darc")
        gaia_id, h_gaia = headers_for("gaia")
        _, h_fap = headers_for("fap_distro")
        assert dana_id != gaia_id
        priv_vis, _, _, _, unit_id = resolve_meta()

        sup_id = client.post(
            "/shopping/suppliers", json={"name": f"{_TAG}_negozio", "type_code": 1}, headers=h_dana
        ).json()["id"]
        brand_id = client.post(
            "/shopping/brands", json={"name": f"{_TAG}_marca", "type_code": 2}, headers=h_dana
        ).json()["id"]

        dana_list_name = f"{_TAG}_lista_segreta_dana"
        dana_list_id = client.post(
            "/shopping/lists", json={"name": dana_list_name, "visibility_id": priv_vis}, headers=h_dana
        ).json()["id"]

        secret_note = "regalo_segretissimo_2026"
        dana_item = client.post(
            "/shopping/items",
            json={
                "shopping_list_id": dana_list_id,
                "product_name": f"{_TAG}_caffe",
                "brand_id": brand_id,
                "quantity": "2",
                "unit_id": unit_id,
                "notes": secret_note,
            },
            headers=h_dana,
        ).json()
        prod_id = int(dana_item["product_id"])

        exact_day = "2026-11-19"
        expected_month = "2026-11"
        real_batch = client.post(
            f"/shopping/items/{dana_item['id']}/inventory-batches",
            json={
                "purchase_date": exact_day,
                "quantity_purchased": "2.000",
                "purchase_price": "13.80",
                "supplier_id": sup_id,
                "brand_id": brand_id,
                "is_on_sale": True,
            },
            headers=h_dana,
        ).json()
        real_batch_id = int(real_batch["id"])

        qa_created = client.post(
            "/shopping/inventory-batches/quick-add?only_created=true",
            json={
                "records": [
                    {
                        "product_name": f"{_TAG}_biscotti_qa",
                        "purchase_date": exact_day,
                        "quantity_purchased": "1",
                        "purchase_price": "4.20",
                        "supplier_id": sup_id,
                    }
                ]
            },
            headers=h_dana,
        ).json()
        qa_batch_id = int(qa_created[0]["id"])

        gaia_list_id = client.post(
            "/shopping/lists", json={"name": f"{_TAG}_lista_gaia", "visibility_id": priv_vis}, headers=h_gaia
        ).json()["id"]
        gaia_item = client.post(
            "/shopping/items",
            json={"shopping_list_id": gaia_list_id, "product_name": f"{_TAG}_caffe"},
            headers=h_gaia,
        ).json()

        # 1) `gaia` vede il prezzo di `dana.darc` rigorosamente anonimizzato (`2026-11`, ID < 0)
        p_gaia = client.get(f"/shopping/inventory-batches/paged?product_id={prod_id}", headers=h_gaia).json()
        assert len(p_gaia["items"]) == 1
        anon_row = p_gaia["items"][0]
        assert anon_row["id"] < 0 and anon_row["id"] != real_batch_id
        assert anon_row["purchase_date"] == expected_month
        assert Decimal(str(anon_row["purchase_price"])) == Decimal("13.80")
        assert Decimal(str(anon_row["unit_price"])) == Decimal("6.90")
        assert anon_row["supplier_id"] == sup_id and anon_row["brand_id"] == brand_id
        assert anon_row["unit_name"] is not None and anon_row["is_on_sale"] is True
        for forbidden_key in (
            "notes",
            "list_name",
            "shopping_list_id",
            "list_item_id",
            "created_by_user_id",
            "purchased_by_user_id",
        ):
            assert anon_row[forbidden_key] is None
        assert anon_row["is_own"] is False and anon_row["can_manage"] is False

        # Totali personali: per `dana.darc` `18.00 €`; per `gaia` `0.00 €`
        tot_dana = client.get("/shopping/inventory-batches/paged?limit=1", headers=h_dana).json()["summary"]
        tot_gaia = client.get("/shopping/inventory-batches/paged?limit=1", headers=h_gaia).json()["summary"]
        assert Decimal(str(tot_dana["total_amount"])) == Decimal("18.00")
        assert Decimal(str(tot_gaia["total_amount"])) == Decimal("0.00")

        pool_endpoints_for_gaia = [
            "/shopping/inventory-batches",
            "/shopping/products/price-summaries",
            f"/shopping/products?search={_TAG}_caffe",
            f"/shopping/products/{prod_id}",
            f"/shopping/products/{prod_id}/community-prices",
            f"/analytics/shopping/items/{gaia_item['id']}/supplier-prices",
            f"/analytics/shopping/items/{gaia_item['id']}/price-history",
        ]
        for ep in pool_endpoints_for_gaia:
            resp = client.get(ep, headers=h_gaia)
            assert resp.status_code == 200, f"{ep} failed: {resp.text}"
            raw_txt = json.dumps(resp.json())
            assert exact_day not in raw_txt and secret_note not in raw_txt and dana_list_name not in raw_txt
            assert expected_month in raw_txt

        # `/shopping/products/{id}/inventory-batches`, `/suppliers` e `/brands` espongono conteggi/liste PERSONALI (`0` per gaia)
        assert client.get(f"/shopping/products/{prod_id}/inventory-batches", headers=h_gaia).json() == []
        gaia_sups = client.get(f"/shopping/suppliers?search={_TAG}_negozio", headers=h_gaia).json()
        assert len(gaia_sups) == 1
        assert gaia_sups[0]["purchase_count"] == 0 and gaia_sups[0]["last_purchase_date"] is None
        assert gaia_sups[0]["global_batch_count"] == 2
        gaia_brands = client.get(f"/shopping/brands?search={_TAG}_marca", headers=h_gaia).json()
        assert len(gaia_brands) == 1
        assert gaia_brands[0]["purchase_count"] == 0 and gaia_brands[0]["last_purchase_date"] is None
        assert gaia_brands[0]["global_batch_count"] == 1

        # `/shopping/items/{id}/inventory-batches` ("Miei acquisti" / `v15.9.15` `useShoppingItemsPurchase`)
        # restituisce solo acquisti propri/condivisi con `id > 0` (`[]` per `gaia`, mai ID negativi altrui!)
        item_batches_gaia = client.get(f"/shopping/items/{gaia_item['id']}/inventory-batches", headers=h_gaia)
        assert item_batches_gaia.status_code == 200 and item_batches_gaia.json() == []

        # 2) Cursore cifrato non riutilizzabile tra utenti: riparte dalla 1ª pagina (`200 OK`, `cursor_reset=True`)
        cur_token = client.get("/shopping/inventory-batches/paged?limit=1", headers=h_dana).json()["next_cursor"]
        assert cur_token is not None and str(real_batch_id) not in cur_token and exact_day not in cur_token
        cross_cur = client.get(f"/shopping/inventory-batches/paged?limit=1&cursor={cur_token}", headers=h_gaia)
        assert cross_cur.status_code == 200 and cross_cur.json()["cursor_reset"] is True

        # 3) Anti-deduzione `search`, `start_date`/`end_date` e `today_rome`
        for term in (secret_note, dana_list_name):
            assert client.get(f"/shopping/inventory-batches/paged?search={term}", headers=h_gaia).json()["summary"]["total_count"] == 0
            assert client.get(f"/shopping/inventory-batches/paged?search={term}", headers=h_dana).json()["summary"]["total_count"] == 1

        probe_early = client.get(
            f"/shopping/inventory-batches/paged?product_id={prod_id}&start_date=2026-11-01&end_date=2026-11-10",
            headers=h_gaia,
        ).json()
        probe_late = client.get(
            f"/shopping/inventory-batches/paged?product_id={prod_id}&start_date=2026-11-21&end_date=2026-11-30",
            headers=h_gaia,
        ).json()
        assert len(probe_early["items"]) == 1 and len(probe_late["items"]) == 1

        with patch.object(paged_batches_service, "today_in_rome", return_value=date(2026, 11, 19)):
            assert client.get("/shopping/inventory-batches/paged?today_rome=true", headers=h_gaia).json()["summary"]["total_count"] == 0
            assert client.get("/shopping/inventory-batches/paged?today_rome=true", headers=h_dana).json()["summary"]["total_count"] == 2

        # 4) Protezione modifica/eliminazione acquisti altrui & `admin_view`
        for target_bid in (real_batch_id, qa_batch_id):
            assert client.patch(f"/shopping/inventory-batches/{target_bid}", json={"purchase_price": "1.00"}, headers=h_gaia).status_code == 403
            assert client.delete(f"/shopping/inventory-batches/{target_bid}", headers=h_gaia).status_code == 403
        assert client.delete(f"/shopping/inventory-batches/{anon_row['id']}", headers=h_gaia).status_code == 404
        assert client.get("/shopping/inventory-batches/paged?admin_view=true", headers=h_gaia).status_code == 403
        assert client.get(f"/shopping/items/{dana_item['id']}/inventory-batches", headers=h_gaia).status_code == 404
        assert client.get(f"/analytics/shopping/items/{dana_item['id']}/price-history", headers=h_gaia).status_code == 403

        # 5) Admin (`fap_distro`): anonimizzato fuori da `admin_view`; in `admin_view=true` (Blocco 4B)
        #    vede date/id/lista per manutenzione ma le note personali altrui sono mascherate `***` e protette (403)
        fap_user_view = client.get(f"/shopping/inventory-batches/paged?product_id={prod_id}", headers=h_fap).json()["items"][0]
        assert fap_user_view["purchase_date"] == expected_month and fap_user_view["id"] < 0 and fap_user_view["notes"] is None

        fap_admin_view = client.get(
            f"/shopping/inventory-batches/paged?product_id={prod_id}&admin_view=true", headers=h_fap
        ).json()["items"][0]
        assert fap_admin_view["id"] == real_batch_id and fap_admin_view["purchase_date"] == exact_day
        assert fap_admin_view["notes"] == "***" and fap_admin_view["is_notes_masked"] is True
        assert fap_admin_view["list_name"] == dana_list_name
        assert (
            client.get(
                f"/shopping/inventory-batches/paged?admin_view=true&search={secret_note}",
                headers=h_fap,
            ).json()["items"]
            == []
        )
        assert (
            client.patch(
                f"/shopping/inventory-batches/{real_batch_id}?admin_view=true",
                json={"notes": "***"},
                headers=h_fap,
            ).status_code
            == 403
        )
    finally:
        cleanup_b2_artifacts()
