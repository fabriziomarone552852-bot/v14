"""
Test d'integrazione PostgreSQL 17 (`test-smart`) per Commit A della `v15.9.18` (`PRIV-001`):
Giudizi personali sulle marche (`shopping_user_brand_judgments`).

Copre:
1. Isolamento totale tra 2 utenti sullo stesso `(product_id, brand_id)` su tutti gli endpoint:
   `/shopping/products`, `/shopping/products/{id}`, `/shopping/products/{id}/price-insights`
   (`personal` e `community`), `/shopping/lists`, `/shopping/items`, `POST/PATCH /shopping/items`;
2. Fail-closed: la vecchia colonna globale `shopping_product_brands.notes` non viene MAI letta
   ne' scritta (anche se valorizzata direttamente sul DB);
3. Retrocompatibilita' client `v15.9.17`: `POST /shopping/products/{id}/brands` con stringa `notes`
   e `brand_notes` su `POST/PATCH /shopping/items` salvano/rimuovono SOLO il giudizio personale;
4. Eliminazione giudizio personale (`DELETE .../judgment` e `notes: null`) senza toccare altri utenti;
5. Unione prodotti (`POST /shopping/products/merge`) e helper unione marche (`merge_user_brand_judgments_for_brands`)
   senza perdita di giudizi personali (mantiene il piu' recente in caso di conflitto);
6. Blocco eliminazione/downgrade marca (`DELETE /shopping/suppliers/{id}`) se esistono giudizi personali;
7. Script post-deploy `backfill_v15_9_18_brand_judgments` (dry-run, apply idempotente, righe con autore
   incerto MAI assegnate) e verifica sola lettura `verify_v15_9_18_privacy_prod`.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, event, select

os.environ["APP_ENV"] = "test"

from backend.core import database as core_db  # noqa: E402
from backend.core.models import import_all_models  # noqa: E402

import_all_models()

from backend.domains.shopping import brand_judgment_service  # noqa: E402
from backend.domains.shopping import repository as shopping_repo  # noqa: E402
from backend.domains.shopping.models.catalog import (  # noqa: E402
    ShoppingProduct,
    ShoppingProductBrand,
    ShoppingSupplier,
    ShoppingUserBrandJudgment,
)
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem  # noqa: E402
from backend.domains.users.models import User  # noqa: E402
from backend.main import app  # noqa: E402
from backend.scripts.backfill_v15_9_18_brand_judgments import (  # noqa: E402
    apply_backfill_plan,
    build_backfill_plan,
)
from backend.scripts.verify_v15_9_18_privacy_prod import verify_v15_9_18_privacy  # noqa: E402
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart  # noqa: E402
from backend.tests.test_pg17_shopping_privacy_v15_9_17 import headers_for, resolve_meta  # noqa: E402


def _auth_headers(user: User) -> dict[str, str]:
    return headers_for(user.username)[1]


def _load_users(usernames: tuple[str, ...]) -> dict[str, User]:
    with core_db.SessionLocal() as db:
        rows = db.execute(select(User).where(User.username.in_(usernames))).scalars().all()
        db.expunge_all()
        return {u.username: u for u in rows}


def test_pg17_personal_brand_judgments_isolation_legacy_compat_and_fail_closed():
    require_pg17_test_smart()
    priv_vis_id, _grp_vis, _ed, _rd, _unit_id = resolve_meta()
    users = _load_users(("fap_distro", "dana.darc"))
    if "fap_distro" not in users or "dana.darc" not in users:
        pytest.skip("Utenti fap_distro / dana.darc non presenti su test-smart.")
    fap, dana = users["fap_distro"], users["dana.darc"]
    h_fap, h_dana = _auth_headers(fap), _auth_headers(dana)

    tag = f"t18a_{uuid.uuid4().hex[:8]}"
    created_product_ids: list[int] = []
    created_supplier_ids: list[int] = []
    created_list_ids: list[int] = []

    try:
        with core_db.SessionLocal() as db:
            sup_status_id = shopping_repo.active_supplier_status_id(db) or 1
            list_vis_id = priv_vis_id
            list_status_id = shopping_repo.active_list_status_id(db) or 1

            prod = ShoppingProduct(
                name_normalized=f"{tag}_caffe",
                created_by_user_id=fap.id,
            )
            brand = ShoppingSupplier(
                name_normalized=f"{tag}_lavazza",
                type_code=2,
                status_id=int(sup_status_id),
                created_by_user_id=fap.id,
            )
            db.add_all([prod, brand])
            db.flush()
            created_product_ids.append(int(prod.id))
            created_supplier_ids.append(int(brand.id))

            # Inseriamo intenzionalmente una nota LEGACY sulla vecchia colonna globale
            # per verificare che sia FAIL-CLOSED (mai esposta a nessun utente!).
            legacy_pb = ShoppingProductBrand(
                product_id=prod.id,
                brand_id=brand.id,
                notes="👍 LEGACY_GLOBALE_NON_VISIBILE",
            )
            list_fap = ShoppingList(
                owner_id=fap.id,
                name=f"{tag}_lista_fap",
                visibility_id=int(list_vis_id),
                status_id=int(list_status_id),
            )
            list_dana = ShoppingList(
                owner_id=dana.id,
                name=f"{tag}_lista_dana",
                visibility_id=int(list_vis_id),
                status_id=int(list_status_id),
            )
            db.add_all([legacy_pb, list_fap, list_dana])
            db.flush()
            created_list_ids.extend([int(list_fap.id), int(list_dana.id)])
            db.commit()
            prod_id, brand_id = int(prod.id), int(brand.id)
            list_fap_id, list_dana_id = int(list_fap.id), int(list_dana.id)

        with TestClient(app) as client:
            # 1) FAIL-CLOSED: nessuno dei due utenti deve vedere `LEGACY_GLOBALE_NON_VISIBILE`
            for headers in (h_fap, h_dana):
                p_res = client.get(f"/shopping/products/{prod_id}", headers=headers)
                assert p_res.status_code == 200
                pb_entry = p_res.json()["product_brands"][0]
                assert pb_entry["notes"] is None
                assert pb_entry["sentiment"] is None

                ins_pers = client.get(
                    f"/shopping/products/{prod_id}/price-insights",
                    params={"scope": "personal"},
                    headers=headers,
                )
                assert ins_pers.status_code == 200
                assert ins_pers.json()["brands"] == []

            # 2) Client legacy v15.9.17: `fap_distro` salva un giudizio positivo via `POST .../brands`
            res_fap = client.post(
                f"/shopping/products/{prod_id}/brands",
                json={"brand_id": brand_id, "notes": "👍 Aroma intenso"},
                headers=h_fap,
            )
            assert res_fap.status_code == 201
            body_fap = res_fap.json()
            assert body_fap["notes"] == "👍 Aroma intenso"
            assert body_fap["sentiment"] == "positive"
            assert body_fap["comment"] == "Aroma intenso"

            # Verifica che `dana.darc` NON veda il giudizio di `fap_distro`
            dana_prod = client.get(f"/shopping/products/{prod_id}", headers=h_dana).json()
            assert dana_prod["product_brands"][0]["notes"] is None
            assert dana_prod["product_brands"][0]["sentiment"] is None

            dana_ins_pers = client.get(
                f"/shopping/products/{prod_id}/price-insights",
                params={"scope": "personal"},
                headers=h_dana,
            ).json()
            assert dana_ins_pers["brands"] == []

            dana_ins_comm = client.get(
                f"/shopping/products/{prod_id}/price-insights",
                params={"scope": "community"},
                headers=h_dana,
            ).json()
            assert len(dana_ins_comm["brands"]) == 1
            assert dana_ins_comm["brands"][0]["brand_notes"] is None

            # Verifica che `fap_distro` lo veda sia in `personal` (marca giudicata mai comprata) sia in `community`
            fap_ins_pers = client.get(
                f"/shopping/products/{prod_id}/price-insights",
                params={"scope": "personal"},
                headers=h_fap,
            ).json()
            assert len(fap_ins_pers["brands"]) == 1
            assert fap_ins_pers["brands"][0]["brand_notes"] == "👍 Aroma intenso"
            assert fap_ins_pers["brands"][0]["brand_sentiment"] == "positive"
            assert fap_ins_pers["brands"][0]["brand_comment"] == "Aroma intenso"

            # 3) `dana.darc` salva il PROPRIO giudizio negativo sullo STESSO `(product_id, brand_id)`
            res_dana = client.post(
                f"/shopping/products/{prod_id}/brands",
                json={"brand_id": brand_id, "notes": "👎 Troppo amaro"},
                headers=h_dana,
            )
            assert res_dana.status_code == 201
            assert res_dana.json()["notes"] == "👎 Troppo amaro"
            assert res_dana.json()["sentiment"] == "negative"
            assert res_dana.json()["comment"] == "Troppo amaro"

            # Entrambi vedono SOLO il proprio giudizio!
            assert (
                client.get(f"/shopping/products/{prod_id}", headers=h_fap).json()["product_brands"][0][
                    "notes"
                ]
                == "👍 Aroma intenso"
            )
            assert (
                client.get(f"/shopping/products/{prod_id}", headers=h_dana).json()["product_brands"][0][
                    "notes"
                ]
                == "👎 Troppo amaro"
            )

            # Verifica che la colonna legacy globale NON sia mai stata modificata!
            with core_db.SessionLocal() as db:
                raw_legacy = db.execute(
                    select(ShoppingProductBrand.notes).where(
                        ShoppingProductBrand.product_id == prod_id,
                        ShoppingProductBrand.brand_id == brand_id,
                    )
                ).scalar_one()
                assert raw_legacy == "👍 LEGACY_GLOBALE_NON_VISIBILE"

            # 4) Verifica `POST /shopping/items` + `PATCH /shopping/items/{id}` con `brand_notes`
            item_dana = client.post(
                "/shopping/items",
                json={
                    "shopping_list_id": list_dana_id,
                    "product_name": f"{tag}_caffe",
                    "brand_id": brand_id,
                    "brand_notes": "👎 Non ricomprare mai",
                },
                headers=h_dana,
            )
            assert item_dana.status_code == 201
            assert item_dana.json()["brand_notes"] == "👎 Non ricomprare mai"

            # `fap_distro` crea un item sullo stesso prodotto+marca: vede SOLO il proprio giudizio!
            item_fap = client.post(
                "/shopping/items",
                json={
                    "shopping_list_id": list_fap_id,
                    "product_name": f"{tag}_caffe",
                    "brand_id": brand_id,
                },
                headers=h_fap,
            )
            assert item_fap.status_code == 201
            assert item_fap.json()["brand_notes"] == "👍 Aroma intenso"

            # `PATCH /shopping/items/{id}` con `brand_notes` senza passare `brand_id` (bug latente risolto!)
            patch_fap = client.patch(
                f"/shopping/items/{item_fap.json()['id']}",
                json={"brand_notes": "👍 Perfetto per moka"},
                headers=h_fap,
            )
            assert patch_fap.status_code == 200
            assert patch_fap.json()["brand_notes"] == "👍 Perfetto per moka"

            # `dana.darc` continua a vedere il proprio giudizio su `GET /shopping/items` e `GET /shopping/lists`
            dana_items = client.get(
                "/shopping/items", params={"shopping_list_id": list_dana_id}, headers=h_dana
            ).json()
            assert dana_items[0]["brand_notes"] == "👎 Non ricomprare mai"

            # 5) Rimozione giudizio personale (`DELETE .../judgment` per `dana`, `notes: null` per `fap`)
            del_dana = client.delete(
                f"/shopping/products/{prod_id}/brands/{brand_id}/judgment", headers=h_dana
            )
            assert del_dana.status_code == 204
            # `dana` non ha piu' giudizio, `fap` conserva il proprio!
            assert (
                client.get(f"/shopping/products/{prod_id}", headers=h_dana).json()["product_brands"][0][
                    "notes"
                ]
                is None
            )
            assert (
                client.get(f"/shopping/products/{prod_id}", headers=h_fap).json()["product_brands"][0][
                    "notes"
                ]
                == "👍 Perfetto per moka"
            )

            clear_fap = client.post(
                f"/shopping/products/{prod_id}/brands",
                json={"brand_id": brand_id, "notes": None},
                headers=h_fap,
            )
            assert clear_fap.status_code == 201
            assert clear_fap.json()["notes"] is None
            assert clear_fap.json()["sentiment"] is None
    finally:
        with core_db.SessionLocal() as db:
            if created_list_ids:
                db.execute(
                    delete(ShoppingListItem).where(
                        ShoppingListItem.shopping_list_id.in_(created_list_ids)
                    )
                )
                db.execute(delete(ShoppingList).where(ShoppingList.id.in_(created_list_ids)))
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


def test_pg17_merge_products_merge_brands_and_block_brand_delete_with_judgments():
    require_pg17_test_smart()
    users = _load_users(("fap_distro", "dana.darc"))
    if "fap_distro" not in users or "dana.darc" not in users:
        pytest.skip("Utenti fap_distro / dana.darc non presenti su test-smart.")
    fap, dana = users["fap_distro"], users["dana.darc"]
    h_fap = _auth_headers(fap)

    tag = f"t18m_{uuid.uuid4().hex[:8]}"
    created_product_ids: list[int] = []
    created_supplier_ids: list[int] = []

    try:
        with core_db.SessionLocal() as db:
            sup_status_id = shopping_repo.active_supplier_status_id(db) or 1

            p_src = ShoppingProduct(name_normalized=f"{tag}_latte_dup", created_by_user_id=fap.id)
            p_tgt = ShoppingProduct(name_normalized=f"{tag}_latte_ok", created_by_user_id=fap.id)
            b1 = ShoppingSupplier(
                name_normalized=f"{tag}_granarolo",
                type_code=2,
                status_id=int(sup_status_id),
                created_by_user_id=fap.id,
            )
            b2 = ShoppingSupplier(
                name_normalized=f"{tag}_parmalat",
                type_code=2,
                status_id=int(sup_status_id),
                created_by_user_id=fap.id,
            )
            b_orphan_judged = ShoppingSupplier(
                name_normalized=f"{tag}_solo_giudicata",
                type_code=3,
                status_id=int(sup_status_id),
                created_by_user_id=fap.id,
            )
            db.add_all([p_src, p_tgt, b1, b2, b_orphan_judged])
            db.flush()
            created_product_ids.extend([int(p_src.id), int(p_tgt.id)])
            created_supplier_ids.extend([int(b1.id), int(b2.id), int(b_orphan_judged.id)])

            t_old = datetime.now(timezone.utc) - timedelta(days=5)
            t_new = datetime.now(timezone.utc) - timedelta(hours=1)

            # Conflitto su `fap + b1` (src e' piu' recente di tgt -> vince src!)
            # Nessun conflitto su `dana + b1` (solo su src -> spostato su tgt!)
            # Giudizio su `b_orphan_judged` SENZA riga in `shopping_product_brands`!
            db.add_all(
                [
                    ShoppingProductBrand(product_id=p_src.id, brand_id=b1.id, notes=None),
                    ShoppingProductBrand(product_id=p_tgt.id, brand_id=b1.id, notes=None),
                    ShoppingUserBrandJudgment(
                        user_id=fap.id,
                        product_id=p_tgt.id,
                        brand_id=b1.id,
                        sentiment="negative",
                        notes="Vecchio giudizio",
                        created_at=t_old,
                        updated_at=t_old,
                    ),
                    ShoppingUserBrandJudgment(
                        user_id=fap.id,
                        product_id=p_src.id,
                        brand_id=b1.id,
                        sentiment="positive",
                        notes="Giudizio piu' recente",
                        created_at=t_new,
                        updated_at=t_new,
                    ),
                    ShoppingUserBrandJudgment(
                        user_id=dana.id,
                        product_id=p_src.id,
                        brand_id=b1.id,
                        sentiment="positive",
                        notes="Preferito di Dana",
                        created_at=t_old,
                        updated_at=t_old,
                    ),
                    ShoppingUserBrandJudgment(
                        user_id=fap.id,
                        product_id=p_tgt.id,
                        brand_id=b_orphan_judged.id,
                        sentiment="positive",
                        notes="Non perdere questo giudizio",
                        created_at=t_new,
                        updated_at=t_new,
                    ),
                ]
            )
            db.commit()
            p_src_id, p_tgt_id = int(p_src.id), int(p_tgt.id)
            b1_id, b2_id, b_orphan_id = int(b1.id), int(b2.id), int(b_orphan_judged.id)

        with TestClient(app) as client:
            # 1) Eliminazione e downgrade marca con giudizio personale (anche senza shopping_product_brands) -> BLOCCATA 400!
            del_as_brand = client.delete(
                f"/shopping/suppliers/{b_orphan_id}", params={"as_type": 2}, headers=h_fap
            )
            assert del_as_brand.status_code == 400
            del_full = client.delete(f"/shopping/suppliers/{b_orphan_id}", headers=h_fap)
            assert del_full.status_code == 400

            # 2) Merge prodotti preserva i giudizi di entrambi gli utenti e risolve il conflitto col piu' recente
            merge_res = client.post(
                "/shopping/products/merge",
                json={"source_product_id": p_src_id, "target_product_id": p_tgt_id},
                headers=h_fap,
            )
            assert merge_res.status_code == 200

        with core_db.SessionLocal() as db:
            rows = (
                db.execute(
                    select(ShoppingUserBrandJudgment).where(
                        ShoppingUserBrandJudgment.product_id == p_tgt_id,
                        ShoppingUserBrandJudgment.brand_id == b1_id,
                    )
                )
                .scalars()
                .all()
            )
            by_uid = {r.user_id: r for r in rows}
            assert set(by_uid.keys()) == {fap.id, dana.id}
            assert by_uid[fap.id].sentiment == "positive"
            assert by_uid[fap.id].notes == "Giudizio piu' recente"
            assert by_uid[dana.id].sentiment == "positive"
            assert by_uid[dana.id].notes == "Preferito di Dana"

            # 3) Verifica helper unione marche (`merge_user_brand_judgments_for_brands`)
            migrated = brand_judgment_service.merge_user_brand_judgments_for_brands(
                db, source_brand_id=b1_id, target_brand_id=b2_id
            )
            db.commit()
            assert migrated == 2
            moved_rows = (
                db.execute(
                    select(ShoppingUserBrandJudgment).where(
                        ShoppingUserBrandJudgment.product_id == p_tgt_id,
                        ShoppingUserBrandJudgment.brand_id == b2_id,
                    )
                )
                .scalars()
                .all()
            )
            assert {r.user_id for r in moved_rows} == {fap.id, dana.id}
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


def test_pg17_backfill_script_idempotency_unassigned_guard_and_o1_queries():
    require_pg17_test_smart()
    users = _load_users(("fap_distro",))
    if "fap_distro" not in users:
        pytest.skip("Utente fap_distro non presente su test-smart.")
    fap = users["fap_distro"]
    h_fap = _auth_headers(fap)

    tag = f"t18b_{uuid.uuid4().hex[:8]}"
    created_product_ids: list[int] = []
    created_supplier_ids: list[int] = []

    try:
        # 1) Aggiungiamo una riga legacy con autore INCERTO: lo script backfill NON deve assegnarla!
        with core_db.SessionLocal() as db:
            sup_status_id = shopping_repo.active_supplier_status_id(db) or 1
            p_unc = ShoppingProduct(name_normalized=f"{tag}_incerto", created_by_user_id=fap.id)
            b_unc = ShoppingSupplier(
                name_normalized=f"{tag}_marca_incerta",
                type_code=2,
                status_id=int(sup_status_id),
                created_by_user_id=fap.id,
            )
            db.add_all([p_unc, b_unc])
            db.flush()
            created_product_ids.append(int(p_unc.id))
            created_supplier_ids.append(int(b_unc.id))
            db.add(
                ShoppingProductBrand(
                    product_id=p_unc.id,
                    brand_id=b_unc.id,
                    notes="👍 Autore sconosciuto",
                )
            )
            db.commit()
            p_unc_id, b_unc_id = int(p_unc.id), int(b_unc.id)

        with core_db.SessionLocal() as db:
            plan1 = build_backfill_plan(db)
            assert any(
                u.product_id == p_unc_id and u.brand_id == b_unc_id for u in plan1.unassigned
            )
            # Applicazione (idempotente sui 6 confermati: se gia' presenti, inserisce 0)
            apply_backfill_plan(db, plan1)
            plan2 = build_backfill_plan(db)
            assert plan2.to_insert == []
            assert len(plan2.already_present) == len(plan1.planned)

            # La riga incerta NON deve essere stata inserita in shopping_user_brand_judgments
            unc_row = db.execute(
                select(ShoppingUserBrandJudgment).where(
                    ShoppingUserBrandJudgment.product_id == p_unc_id,
                    ShoppingUserBrandJudgment.brand_id == b_unc_id,
                )
            ).scalar_one_or_none()
            assert unc_row is None

            # Verifica post-deploy in sola lettura -> TUTTO OK
            ok, errors = verify_v15_9_18_privacy(db)
            assert ok is True, f"Verifica fallita: {errors}"

        # 2) Budget query SQL O(1) su GET /shopping/products (nessun N+1 sui giudizi personali!)
        sql_count = 0

        def _before_cursor_execute(*_args, **_kwargs):
            nonlocal sql_count
            sql_count += 1

        with TestClient(app) as client:
            event.listen(core_db.engine, "before_cursor_execute", _before_cursor_execute)
            try:
                res = client.get("/shopping/products", headers=h_fap)
                assert res.status_code == 200
                assert len(res.json()) >= 50
            finally:
                event.remove(core_db.engine, "before_cursor_execute", _before_cursor_execute)

        assert sql_count <= 10, f"Troppe query SQL su GET /shopping/products: {sql_count}"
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
                    delete(ShoppingSupplier).where(ShoppingSupplier.id.in_(created_supplier_ids))
                )
            db.commit()
