"""
Test d'integrazione PostgreSQL 17 (`test-smart`) per Commit B della `v15.9.18` (`PRIV-001`):
Permessi catalogo comune (Negozi, Marche, Prodotti) & chiusura bypass rinomina globale.

Copre:
1. Matrice Utente normale vs Admin su negozi, marche, prodotti e scollegamento prodotto-brand:
   - tutti possono creare negozi, marche e prodotti;
   - solo gli Admin possono modificare/eliminare/downgradare negozi e marche, rinominare/unire prodotti
     e scollegare un brand dal catalogo comune (`403` chiaro in italiano per i non-Admin);
2. Marche non eliminabili per acquisti/giudizi: messaggi chiari in italiano che NON rivelano mai
   di chi siano i giudizi o gli acquisti;
3. Chiusura bypass `PATCH /shopping/inventory-batches/{id}`: cambiare `product_name` su un proprio
   acquisto NON rinomina il `ShoppingProduct` condiviso per gli altri utenti;
4. Verifica backfill `id=46` con `updated_at = 2026-12-22 17:09:23 UTC` (come in produzione):
   abbinato a `marcello` senza confronto date, preservando `updated_at` reale del DB.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
import os
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text

os.environ["APP_ENV"] = "test"

from backend.core import database as core_db  # noqa: E402
from backend.core.models import import_all_models  # noqa: E402

import_all_models()

from backend.domains.shopping import repository as shopping_repo  # noqa: E402
from backend.domains.shopping.models.catalog import (  # noqa: E402
    ShoppingProduct,
    ShoppingProductBrand,
    ShoppingSupplier,
    ShoppingUserBrandJudgment,
)
from backend.domains.shopping.models.inventory import InventoryBatch  # noqa: E402
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem  # noqa: E402
from backend.main import app  # noqa: E402
from backend.scripts.backfill_v15_9_18_brand_judgments import build_backfill_plan  # noqa: E402
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart  # noqa: E402
from backend.tests.test_pg17_shopping_privacy_v15_9_17 import headers_for, resolve_meta  # noqa: E402


def test_pg17_stores_brands_products_permissions_matrix() -> None:
    require_pg17_test_smart()
    _admin_id, h_admin = headers_for("fap_distro")
    _user_id, h_user = headers_for("dana.darc")

    tag = f"t18b_perm_{uuid.uuid4().hex[:8]}"
    created_product_ids: list[int] = []
    created_supplier_ids: list[int] = []

    try:
        with TestClient(app) as client:
            # 1) Tutti gli utenti possono CREARE negozi, marche e prodotti
            res_sup = client.post(
                "/shopping/suppliers",
                json={"name": f"{tag}_negozio", "type_code": 1},
                headers=h_user,
            )
            assert res_sup.status_code == 201
            sup_id = int(res_sup.json()["id"])
            created_supplier_ids.append(sup_id)

            res_brand = client.post(
                "/shopping/brands",
                json={"name": f"{tag}_marca"},
                headers=h_user,
            )
            assert res_brand.status_code == 201
            brand_id = int(res_brand.json()["id"])
            created_supplier_ids.append(brand_id)

            res_prod = client.post(
                "/shopping/products",
                json={"name": f"{tag}_prodotto"},
                headers=h_user,
            )
            assert res_prod.status_code == 201
            prod_id = int(res_prod.json()["id"])
            created_product_ids.append(prod_id)

            res_prod2 = client.post(
                "/shopping/products",
                json={"name": f"{tag}_prodotto_dup"},
                headers=h_user,
            )
            assert res_prod2.status_code == 201
            prod2_id = int(res_prod2.json()["id"])
            created_product_ids.append(prod2_id)

            # L'utente normale puo' collegare una marca + giudizio personale
            res_link = client.post(
                f"/shopping/products/{prod_id}/brands",
                json={"brand_id": brand_id, "notes": "👍 Ottimo"},
                headers=h_user,
            )
            assert res_link.status_code == 201

            # 2) Utente normale NON puo' modificare/eliminare negozi, marche, prodotti o scollegare link globali
            r_patch_sup = client.patch(
                f"/shopping/suppliers/{sup_id}",
                json={"name": f"{tag}_negozio_hacker"},
                headers=h_user,
            )
            assert r_patch_sup.status_code == 403
            assert "amministratori" in r_patch_sup.json()["detail"].lower()

            r_patch_brand = client.patch(
                f"/shopping/suppliers/{brand_id}",
                json={"name": f"{tag}_marca_hacker"},
                headers=h_user,
            )
            assert r_patch_brand.status_code == 403
            assert "amministratori" in r_patch_brand.json()["detail"].lower()

            r_del_sup = client.delete(f"/shopping/suppliers/{sup_id}", headers=h_user)
            assert r_del_sup.status_code == 403
            assert "amministratori" in r_del_sup.json()["detail"].lower()

            r_del_brand_as2 = client.delete(
                f"/shopping/suppliers/{brand_id}", params={"as_type": 2}, headers=h_user
            )
            assert r_del_brand_as2.status_code == 403

            r_patch_prod = client.patch(
                f"/shopping/products/{prod_id}",
                json={"name": f"{tag}_prod_hacker"},
                headers=h_user,
            )
            assert r_patch_prod.status_code == 403

            r_merge_prod = client.post(
                "/shopping/products/merge",
                json={"source_product_id": prod2_id, "target_product_id": prod_id},
                headers=h_user,
            )
            assert r_merge_prod.status_code == 403

            r_unlink = client.delete(
                f"/shopping/products/{prod_id}/brands/{brand_id}", headers=h_user
            )
            assert r_unlink.status_code == 403
            assert "amministratori" in r_unlink.json()["detail"].lower()

            # Ma l'utente normale PUO' rimuovere il proprio giudizio personale
            r_del_my_judg = client.delete(
                f"/shopping/products/{prod_id}/brands/{brand_id}/judgment", headers=h_user
            )
            assert r_del_my_judg.status_code == 204

            # 3) Admin PUO' rinominare negozi/marche, scollegare link globali ed eliminare entita' libere
            a_patch_sup = client.patch(
                f"/shopping/suppliers/{sup_id}",
                json={"name": f"{tag}_negozio_ok"},
                headers=h_admin,
            )
            assert a_patch_sup.status_code == 200
            assert a_patch_sup.json()["name_normalized"] == f"{tag}_negozio_ok"

            a_unlink = client.delete(
                f"/shopping/products/{prod_id}/brands/{brand_id}", headers=h_admin
            )
            assert a_unlink.status_code == 204

            a_del_brand = client.delete(f"/shopping/suppliers/{brand_id}", headers=h_admin)
            assert a_del_brand.status_code == 204
            created_supplier_ids.remove(brand_id)

            a_del_sup = client.delete(f"/shopping/suppliers/{sup_id}", headers=h_admin)
            assert a_del_sup.status_code == 204
            created_supplier_ids.remove(sup_id)
    finally:
        with core_db.SessionLocal() as db:
            if created_product_ids:
                db.execute(
                    delete(ShoppingUserBrandJudgment).where(
                        ShoppingUserBrandJudgment.product_id.in_(created_product_ids)
                    )
                )
                db.execute(
                    delete(ShoppingProductBrand).where(
                        ShoppingProductBrand.product_id.in_(created_product_ids)
                    )
                )
                db.execute(delete(ShoppingProduct).where(ShoppingProduct.id.in_(created_product_ids)))
            if created_supplier_ids:
                db.execute(
                    delete(ShoppingUserBrandJudgment).where(
                        ShoppingUserBrandJudgment.brand_id.in_(created_supplier_ids)
                    )
                )
                db.execute(
                    delete(ShoppingSupplier).where(ShoppingSupplier.id.in_(created_supplier_ids))
                )
            db.commit()


def test_pg17_brand_delete_blocked_messages_privacy_safe() -> None:
    require_pg17_test_smart()
    admin_id, h_admin = headers_for("fap_distro")
    dana_id, _h_dana = headers_for("dana.darc")

    tag = f"t18b_msg_{uuid.uuid4().hex[:8]}"
    created_product_ids: list[int] = []
    created_supplier_ids: list[int] = []
    created_batch_ids: list[int] = []

    try:
        with core_db.SessionLocal() as db:
            sup_status_id = shopping_repo.active_supplier_status_id(db) or 1
            prod = ShoppingProduct(name_normalized=f"{tag}_pasta", created_by_user_id=admin_id)
            store = ShoppingSupplier(
                name_normalized=f"{tag}_store",
                type_code=1,
                status_id=int(sup_status_id),
                created_by_user_id=admin_id,
            )
            b_judg = ShoppingSupplier(
                name_normalized=f"{tag}_solo_judg",
                type_code=3,
                status_id=int(sup_status_id),
                created_by_user_id=admin_id,
            )
            b_purch = ShoppingSupplier(
                name_normalized=f"{tag}_solo_purch",
                type_code=2,
                status_id=int(sup_status_id),
                created_by_user_id=admin_id,
            )
            b_both = ShoppingSupplier(
                name_normalized=f"{tag}_entrambi",
                type_code=2,
                status_id=int(sup_status_id),
                created_by_user_id=admin_id,
            )
            db.add_all([prod, store, b_judg, b_purch, b_both])
            db.flush()
            created_product_ids.append(int(prod.id))
            created_supplier_ids.extend(
                [int(store.id), int(b_judg.id), int(b_purch.id), int(b_both.id)]
            )

            db.add_all(
                [
                    ShoppingUserBrandJudgment(
                        user_id=dana_id,
                        product_id=prod.id,
                        brand_id=b_judg.id,
                        sentiment="positive",
                        notes="Segreto di Dana",
                    ),
                    ShoppingUserBrandJudgment(
                        user_id=dana_id,
                        product_id=prod.id,
                        brand_id=b_both.id,
                        sentiment="negative",
                        notes="Altro segreto di Dana",
                    ),
                ]
            )
            batch1 = InventoryBatch(
                product_id=prod.id,
                supplier_id=store.id,
                brand_id=b_purch.id,
                purchase_date=date(2026, 12, 10),
                quantity_purchased=1,
                purchase_price=2.50,
                purchased_by_user_id=dana_id,
                created_by_user_id=dana_id,
                created_at=date(2026, 12, 10),
                updated_at=date(2026, 12, 10),
            )
            batch2 = InventoryBatch(
                product_id=prod.id,
                supplier_id=store.id,
                brand_id=b_both.id,
                purchase_date=date(2026, 12, 11),
                quantity_purchased=1,
                purchase_price=3.00,
                purchased_by_user_id=dana_id,
                created_by_user_id=dana_id,
                created_at=date(2026, 12, 11),
                updated_at=date(2026, 12, 11),
            )
            db.add_all([batch1, batch2])
            db.flush()
            created_batch_ids.extend([int(batch1.id), int(batch2.id)])
            db.commit()
            store_id, b_judg_id, b_purch_id, b_both_id = (
                int(store.id),
                int(b_judg.id),
                int(b_purch.id),
                int(b_both.id),
            )

        with TestClient(app) as client:
            for resp, expected_phrase in (
                (
                    client.delete(f"/shopping/suppliers/{b_judg_id}", params={"as_type": 2}, headers=h_admin),
                    "giudizi",
                ),
                (client.delete(f"/shopping/suppliers/{b_judg_id}", headers=h_admin), "giudizi"),
                (client.delete(f"/shopping/suppliers/{b_purch_id}", headers=h_admin), "acquisti"),
                (
                    client.delete(f"/shopping/suppliers/{b_both_id}", headers=h_admin),
                    "acquisti e giudizi",
                ),
                (client.delete(f"/shopping/suppliers/{store_id}", headers=h_admin), "acquisti"),
            ):
                assert resp.status_code == 400
                detail = resp.json()["detail"]
                assert expected_phrase in detail.lower()
                # Privacy: nessun nome utente, ID o testo del giudizio nel messaggio di blocco
                assert "dana" not in detail.lower()
                assert "segreto" not in detail.lower()
                assert str(dana_id) not in detail
    finally:
        with core_db.SessionLocal() as db:
            if created_batch_ids:
                db.execute(delete(InventoryBatch).where(InventoryBatch.id.in_(created_batch_ids)))
            if created_product_ids:
                db.execute(
                    delete(ShoppingUserBrandJudgment).where(
                        ShoppingUserBrandJudgment.product_id.in_(created_product_ids)
                    )
                )
                db.execute(
                    delete(ShoppingProductBrand).where(
                        ShoppingProductBrand.product_id.in_(created_product_ids)
                    )
                )
                db.execute(delete(ShoppingProduct).where(ShoppingProduct.id.in_(created_product_ids)))
            if created_supplier_ids:
                db.execute(
                    delete(ShoppingSupplier).where(ShoppingSupplier.id.in_(created_supplier_ids))
                )
            db.commit()


def test_pg17_inventory_batch_product_name_edit_never_renames_global_product() -> None:
    require_pg17_test_smart()
    priv_vis_id, _grp_vis, _ed, _rd, _unit_id = resolve_meta()
    dana_id, h_dana = headers_for("dana.darc")

    tag = f"t18b_ren_{uuid.uuid4().hex[:8]}"
    created_list_ids: list[int] = []
    created_batch_ids: list[int] = []
    created_product_ids: list[int] = []

    try:
        with core_db.SessionLocal() as db:
            list_status_id = shopping_repo.active_list_status_id(db) or 1
            orig_prod = ShoppingProduct(
                name_normalized=f"{tag}_originale",
                created_by_user_id=dana_id,
            )
            slist = ShoppingList(
                owner_id=dana_id,
                name=f"{tag}_lista",
                visibility_id=int(priv_vis_id),
                status_id=int(list_status_id),
            )
            db.add_all([orig_prod, slist])
            db.flush()
            created_product_ids.append(int(orig_prod.id))
            created_list_ids.append(int(slist.id))

            item = ShoppingListItem(
                shopping_list_id=slist.id,
                product_id=orig_prod.id,
                name_normalized=f"{tag}_originale",
                quantity=1,
                is_purchased=True,
                created_by_user_id=dana_id,
                updated_by_user_id=dana_id,
            )
            db.add(item)
            db.flush()

            batch = InventoryBatch(
                list_item_id=item.id,
                product_id=orig_prod.id,
                purchase_date=date(2026, 12, 12),
                quantity_purchased=1,
                purchase_price=4.90,
                purchased_by_user_id=dana_id,
                created_by_user_id=dana_id,
                created_at=date(2026, 12, 12),
                updated_at=date(2026, 12, 12),
            )
            db.add(batch)
            db.flush()
            created_batch_ids.append(int(batch.id))
            db.commit()
            orig_prod_id, batch_id = int(orig_prod.id), int(batch.id)

        with TestClient(app) as client:
            patch_res = client.patch(
                f"/shopping/inventory-batches/{batch_id}",
                json={"product_name": f"{tag}_rinominato"},
                headers=h_dana,
            )
            assert patch_res.status_code == 200
            new_prod_id = int(patch_res.json()["product_id"])
            assert new_prod_id != orig_prod_id
            created_product_ids.append(new_prod_id)

        with core_db.SessionLocal() as db:
            orig_after = db.execute(
                select(ShoppingProduct).where(ShoppingProduct.id == orig_prod_id)
            ).scalar_one()
            new_after = db.execute(
                select(ShoppingProduct).where(ShoppingProduct.id == new_prod_id)
            ).scalar_one()
            assert orig_after.name_normalized == f"{tag}_originale"
            assert new_after.name_normalized == f"{tag}_rinominato"
    finally:
        with core_db.SessionLocal() as db:
            if created_batch_ids:
                db.execute(delete(InventoryBatch).where(InventoryBatch.id.in_(created_batch_ids)))
            if created_list_ids:
                db.execute(
                    delete(ShoppingListItem).where(
                        ShoppingListItem.shopping_list_id.in_(created_list_ids)
                    )
                )
                db.execute(delete(ShoppingList).where(ShoppingList.id.in_(created_list_ids)))
            if created_product_ids:
                db.execute(delete(ShoppingProduct).where(ShoppingProduct.id.in_(created_product_ids)))
            db.commit()


def test_pg17_backfill_preserves_live_prod_updated_at_without_date_matching() -> None:
    """Verifica in transazione con rollback che id=46 con updated_at di prod (2026-12-22 17:09:23 UTC)
    venga mappato a marcello conservando la data reale senza mai risultare 'autore incerto'."""
    require_pg17_test_smart()
    prod_ts = datetime(2026, 12, 22, 17, 9, 23, tzinfo=timezone.utc)

    with core_db.engine.connect() as conn:
        tx = conn.begin()
        try:
            with core_db.SessionLocal(bind=conn) as db:
                row46 = db.execute(
                    text(
                        """
                        SELECT pb.id, pb.product_id, pb.brand_id
                        FROM shopping_product_brands pb
                        JOIN shopping_products p ON p.id = pb.product_id
                        JOIN shopping_suppliers s ON s.id = pb.brand_id
                        WHERE lower(btrim(p.name_normalized)) = 'panini integrali'
                          AND lower(btrim(s.name_normalized)) = 'panificio caruso'
                        LIMIT 1
                        """
                    )
                ).first()
                if row46 is None:
                    pytest.skip("Coppia panini integrali / panificio caruso assente su test-smart.")

                db.execute(
                    text("UPDATE shopping_product_brands SET updated_at = :ts WHERE id = :id"),
                    {"ts": prod_ts, "id": row46.id},
                )
                db.execute(
                    text(
                        "DELETE FROM shopping_user_brand_judgments "
                        "WHERE product_id = :pid AND brand_id = :bid"
                    ),
                    {"pid": row46.product_id, "bid": row46.brand_id},
                )

                plan = build_backfill_plan(db)
                matched = [
                    r
                    for r in plan.planned
                    if r.product_name == "panini integrali" and r.brand_name == "panificio caruso"
                ]
                assert len(matched) == 1
                assert matched[0].target_username == "marcello"
                assert matched[0].updated_at == prod_ts
                assert not any(
                    u.product_name == "panini integrali" and u.brand_name == "panificio caruso"
                    for u in plan.unassigned
                )
        finally:
            tx.rollback()
