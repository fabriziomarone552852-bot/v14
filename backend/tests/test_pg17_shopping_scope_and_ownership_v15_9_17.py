"""
Test d'integrazione PostgreSQL 17 (`test-smart`) per la separazione rigorosa Personale / Community
e proprietà degli acquisti Spesa (`v15.9.17` post-SHOPPING-004):
1. Utente con acquisti propri + marca giudicata ma mai comprata (`batch_count == 0` inclusa in `Personale`);
2. Utente senza acquisti (`0` in `Personale`, pool completo anonimo in `Community`);
3. Membro di lista condivisa (`editor` e `reader`): gli acquisti di un altro membro della lista condivisa
   stanno in `Community` con dettagli completi (`YYYY-MM-DD`, lista, note, `is_own=False`, `is_accessible=True`),
   e NON in `Personale` né nei totali personali;
4. `SuperUser` (`fap_distro`): fuori dalle sezioni Admin (`admin_view=False`) si comporta in modo identico
   a un utente normale (`0` privilegi su acquisti altrui/seed, `403` su PATCH/DELETE senza `admin_view=true`);
5. Parità 1:1 dei numeri reali di `fap_distro` su `test-smart` confrontati direttamente con il database.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete, func, or_, select

import backend.core.database as core_db
from backend.core.models import import_all_models

import_all_models()

from backend.domains.shopping.models.catalog import (
    ShoppingProduct,
    ShoppingProductBrand,
    ShoppingSupplier,
    ShoppingUserBrandJudgment,
)
from backend.domains.shopping.models.groups import ShoppingGroup, ShoppingGroupMember
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem
from backend.domains.users.models import User
from backend.main import app
from backend.scripts.stress_env_guard import assert_test_smart_only
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart
from backend.tests.test_pg17_shopping_privacy_v15_9_17 import headers_for, resolve_meta


def test_pg17_personal_vs_community_shared_list_superuser_and_judged_unpurchased_brand() -> None:
    require_pg17_test_smart()
    with core_db.SessionLocal() as guard_db:
        assert_test_smart_only(guard_db)

    client = TestClient(app)
    tag = f"own_{uuid.uuid4().hex[:8]}"
    created_batch_ids: list[int] = []
    created_item_ids: list[int] = []
    created_list_ids: list[int] = []
    created_group_ids: list[int] = []
    created_pb_ids: list[int] = []
    created_sup_ids: list[int] = []
    created_prod_id: int | None = None

    try:
        dana_id, h_dana = headers_for("dana.darc")
        gaia_id, h_gaia = headers_for("gaia")
        lia_id, h_lia = headers_for("lia")
        signore_id, h_signore = headers_for("signore")
        fap_id, h_fap = headers_for("fap_distro")
        assert len({dana_id, gaia_id, lia_id, signore_id, fap_id}) == 5
        priv_vis, grp_vis, editor_role, reader_role, unit_id = resolve_meta()

        # Setup: gruppo condiviso (dana owner, gaia editor, lia reader); signore non membro; fap_distro SuperUser non membro
        grp_id = client.post(
            "/shopping/groups", json={"name": f"{tag}_grp"}, headers=h_dana
        ).json()["id"]
        created_group_ids.append(int(grp_id))
        with core_db.SessionLocal() as db:
            db.add_all(
                [
                    ShoppingGroupMember(
                        group_id=grp_id, user_id=gaia_id, role_id=editor_role, added_by_user_id=dana_id
                    ),
                    ShoppingGroupMember(
                        group_id=grp_id, user_id=lia_id, role_id=reader_role, added_by_user_id=dana_id
                    ),
                ]
            )
            db.commit()

        shared_list_id = client.post(
            "/shopping/lists",
            json={"name": f"{tag}_lista_condivisa", "group_id": grp_id, "visibility_id": grp_vis},
            headers=h_dana,
        ).json()["id"]
        created_list_ids.append(int(shared_list_id))

        sup_id = client.post(
            "/shopping/suppliers", json={"name": f"{tag}_coop", "type_code": 1}, headers=h_dana
        ).json()["id"]
        brand_bought_id = client.post(
            "/shopping/brands", json={"name": f"{tag}_barilla", "type_code": 2}, headers=h_dana
        ).json()["id"]
        brand_judged_only_id = client.post(
            "/shopping/brands", json={"name": f"{tag}_garofalo", "type_code": 2}, headers=h_dana
        ).json()["id"]
        brand_unjudged_id = client.post(
            "/shopping/brands", json={"name": f"{tag}_voiello", "type_code": 2}, headers=h_dana
        ).json()["id"]
        created_sup_ids.extend([int(sup_id), int(brand_bought_id), int(brand_judged_only_id), int(brand_unjudged_id)])

        shared_item = client.post(
            "/shopping/items",
            json={
                "shopping_list_id": shared_list_id,
                "product_name": f"{tag}_fusilli",
                "brand_id": brand_bought_id,
                "quantity": "1",
                "unit_id": unit_id,
                "notes": "nota condivisa famiglia",
            },
            headers=h_dana,
        ).json()
        created_item_ids.append(int(shared_item["id"]))
        created_prod_id = int(shared_item["product_id"])

        # Collega 2 marche al prodotto: una GIUDICATA personalmente da Dana (mai comprata) e una NON giudicata
        with core_db.SessionLocal() as db:
            pb_judged = ShoppingProductBrand(
                product_id=created_prod_id,
                brand_id=brand_judged_only_id,
                notes=None,
            )
            pb_plain = ShoppingProductBrand(
                product_id=created_prod_id,
                brand_id=brand_unjudged_id,
                notes=None,
            )
            db.add_all([pb_judged, pb_plain])
            db.add(
                ShoppingUserBrandJudgment(
                    user_id=dana_id,
                    product_id=created_prod_id,
                    brand_id=brand_judged_only_id,
                    sentiment="positive",
                    notes="Da provare presto",
                )
            )
            db.commit()
            created_pb_ids.extend([int(pb_judged.id), int(pb_plain.id)])

        # Dana compra sulla lista condivisa (1 acquisto proprio di Dana)
        dana_batch = client.post(
            f"/shopping/items/{shared_item['id']}/inventory-batches",
            json={
                "purchase_date": "2026-10-18",
                "quantity_purchased": "1",
                "purchase_price": "2.40",
                "supplier_id": sup_id,
                "brand_id": brand_bought_id,
            },
            headers=h_dana,
        ).json()
        dana_batch_id = int(dana_batch["id"])
        created_batch_ids.append(dana_batch_id)

        # 1) UTENTE CON ACQUISTI PROPRI (`dana.darc`): vede il proprio acquisto + la marca giudicata mai comprata in Personale
        dana_pers = client.get(
            f"/shopping/products/{created_prod_id}/price-insights",
            params={"scope": "personal"},
            headers=h_dana,
        ).json()
        assert dana_pers["overall_summary"]["scope"] == "personal"
        assert dana_pers["overall_summary"]["total_batches"] == 1
        assert dana_pers["overall_summary"]["personal_unfiltered_batches"] == 1
        assert dana_pers["overall_summary"]["community_unfiltered_batches"] == 1
        assert Decimal(str(dana_pers["overall_summary"]["lowest_price"])) == Decimal("2.40")
        pers_brand_ids = {b["brand_id"] for b in dana_pers["brands"]}
        assert brand_bought_id in pers_brand_ids
        assert brand_judged_only_id in pers_brand_ids  # Giudicata ma mai comprata compare in Personale!
        assert brand_unjudged_id not in pers_brand_ids  # Non comprata e non giudicata NON compare in Personale
        judged_card = next(b for b in dana_pers["brands"] if b["brand_id"] == brand_judged_only_id)
        assert judged_card["batch_count"] == 0
        assert judged_card["brand_notes"] == "👍 Da provare presto"

        # 2) MEMBRI DI LISTA CONDIVISA (`gaia` editor, `lia` reader):
        #    - In `Personale`: 0 acquisti (l'acquisto è di Dana, non loro!)
        #    - In `Community`: vedono l'acquisto di Dana COMPLETO (GG/MM/AAAA, lista, note, is_own=False, is_accessible=True)
        for h_mem, expected_can_manage in ((h_gaia, True), (h_lia, False)):
            mem_pers = client.get(
                f"/shopping/products/{created_prod_id}/price-insights",
                params={"scope": "personal"},
                headers=h_mem,
            ).json()
            assert mem_pers["overall_summary"]["total_batches"] == 0
            assert mem_pers["overall_summary"]["personal_unfiltered_batches"] == 0
            assert mem_pers["overall_summary"]["community_unfiltered_batches"] == 1
            assert mem_pers["overall_summary"]["lowest_price"] is None
            assert mem_pers["chronological_page"]["items"] == []

            mem_comm = client.get(
                f"/shopping/products/{created_prod_id}/price-insights",
                params={"scope": "community"},
                headers=h_mem,
            ).json()
            assert mem_comm["overall_summary"]["total_batches"] == 1
            assert len(mem_comm["chronological_page"]["items"]) == 1
            row = mem_comm["chronological_page"]["items"][0]
            assert row["id"] == dana_batch_id
            assert row["is_own"] is False
            assert row["is_accessible"] is True
            assert row["can_manage"] is expected_can_manage
            assert row["purchase_date"] == "2026-10-18"
            assert row["list_name"] == f"{tag}_lista_condivisa"
            assert row["notes"] == "nota condivisa famiglia"

            # Totali personali / prodotti / negozi: 0 per il membro che non ha fatto l'acquisto
            mem_paged_pers = client.get(
                f"/shopping/inventory-batches/paged?product_id={created_prod_id}&only_personal=true",
                headers=h_mem,
            ).json()
            assert mem_paged_pers["summary"]["total_count"] == 0
            assert mem_paged_pers["summary"]["personal_count"] == 0
            assert Decimal(str(mem_paged_pers["summary"]["total_amount"])) == Decimal("0.00")

            mem_prod = client.get(f"/shopping/products/{created_prod_id}", headers=h_mem).json()
            assert mem_prod["user_purchase_count"] == 0
            assert mem_prod["global_batch_count"] == 1

        # 3) UTENTE SENZA ACQUISTI NON MEMBRO (`signore`): 0 in Personale, anonimo YYYY-MM in Community
        sig_pers = client.get(
            f"/shopping/products/{created_prod_id}/price-insights",
            params={"scope": "personal"},
            headers=h_signore,
        ).json()
        assert sig_pers["overall_summary"]["total_batches"] == 0
        assert sig_pers["overall_summary"]["personal_unfiltered_batches"] == 0
        assert sig_pers["overall_summary"]["community_unfiltered_batches"] == 1

        sig_comm = client.get(
            f"/shopping/products/{created_prod_id}/price-insights",
            params={"scope": "community"},
            headers=h_signore,
        ).json()
        sig_row = sig_comm["chronological_page"]["items"][0]
        assert sig_row["id"] < 0
        assert sig_row["is_own"] is False
        assert sig_row["is_accessible"] is False
        assert sig_row["can_manage"] is False
        assert sig_row["purchase_date"] == "2026-10"
        assert sig_row["list_name"] is None
        assert sig_row["notes"] is None

        # 4) SUPERUSER (`fap_distro`) FUORI DA ADMIN: identico a un utente normale!
        fap_pers = client.get(
            f"/shopping/products/{created_prod_id}/price-insights",
            params={"scope": "personal"},
            headers=h_fap,
        ).json()
        assert fap_pers["overall_summary"]["total_batches"] == 0
        assert fap_pers["overall_summary"]["personal_unfiltered_batches"] == 0
        assert fap_pers["overall_summary"]["community_unfiltered_batches"] == 1

        fap_comm = client.get(
            f"/shopping/products/{created_prod_id}/price-insights",
            params={"scope": "community"},
            headers=h_fap,
        ).json()
        fap_row = fap_comm["chronological_page"]["items"][0]
        assert fap_row["id"] < 0
        assert fap_row["is_own"] is False
        assert fap_row["is_accessible"] is False
        assert fap_row["can_manage"] is False
        assert fap_row["purchase_date"] == "2026-10"
        assert fap_row["list_name"] is None
        assert fap_row["notes"] is None

        # SuperUser NON può modificare/eliminare l'acquisto di Dana senza `admin_view=true`!
        assert (
            client.patch(
                f"/shopping/inventory-batches/{dana_batch_id}",
                json={"purchase_price": "9.99"},
                headers=h_fap,
            ).status_code
            == 403
        )
        assert (
            client.delete(
                f"/shopping/inventory-batches/{dana_batch_id}",
                headers=h_fap,
            ).status_code
            == 403
        )
        # Con `admin_view=true` (sezioni Admin), SuperUser può operare mentre utente normale riceve 403
        assert (
            client.patch(
                f"/shopping/inventory-batches/{dana_batch_id}?admin_view=true",
                json={"purchase_price": "2.45"},
                headers=h_signore,
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/shopping/inventory-batches/{dana_batch_id}?admin_view=true",
                json={"purchase_price": "2.45"},
                headers=h_fap,
            ).status_code
            == 200
        )

        # Verifica che nemmeno sui record seed (id <= 41, di admin id=1) fap_distro abbia privilegi fuori da Admin
        with core_db.SessionLocal() as db:
            seed_batch = db.scalar(
                select(InventoryBatch)
                .where(
                    InventoryBatch.id <= 41,
                    InventoryBatch.deleted_at.is_(None),
                    InventoryBatch.created_by_user_id != fap_id,
                    InventoryBatch.purchased_by_user_id != fap_id,
                )
                .limit(1)
            )
            seed_id = int(seed_batch.id) if seed_batch is not None else None
            seed_pid = int(seed_batch.product_id) if seed_batch and seed_batch.product_id else None

        if seed_id is not None and seed_pid is not None:
            fap_seed_comm = client.get(
                f"/shopping/products/{seed_pid}/price-insights",
                params={"scope": "community", "limit": 100},
                headers=h_fap,
            ).json()
            for r in fap_seed_comm["chronological_page"]["items"]:
                if not r["is_own"]:
                    assert r["can_manage"] is False
            assert (
                client.patch(
                    f"/shopping/inventory-batches/{seed_id}",
                    json={"purchase_price": "1.00"},
                    headers=h_fap,
                ).status_code
                == 403
            )

    finally:
        with core_db.SessionLocal() as cleanup_db:
            if created_batch_ids:
                cleanup_db.execute(delete(InventoryBatch).where(InventoryBatch.id.in_(created_batch_ids)))
            if created_item_ids:
                cleanup_db.execute(delete(ShoppingListItem).where(ShoppingListItem.id.in_(created_item_ids)))
            if created_list_ids:
                cleanup_db.execute(delete(ShoppingList).where(ShoppingList.id.in_(created_list_ids)))
            if created_group_ids:
                cleanup_db.execute(
                    delete(ShoppingGroupMember).where(ShoppingGroupMember.group_id.in_(created_group_ids))
                )
                cleanup_db.execute(delete(ShoppingGroup).where(ShoppingGroup.id.in_(created_group_ids)))
            if created_pb_ids:
                cleanup_db.execute(delete(ShoppingProductBrand).where(ShoppingProductBrand.id.in_(created_pb_ids)))
            if created_prod_id is not None:
                cleanup_db.execute(delete(ShoppingProduct).where(ShoppingProduct.id == created_prod_id))
            if created_sup_ids:
                cleanup_db.execute(delete(ShoppingSupplier).where(ShoppingSupplier.id.in_(created_sup_ids)))
            cleanup_db.commit()


def test_pg17_fap_distro_real_db_numbers_parity() -> None:
    """Confronta 1:1 i numeri API di `fap_distro` (SuperUser) con le righe reali del DB `test-smart`."""
    require_pg17_test_smart()
    with core_db.SessionLocal() as db:
        assert_test_smart_only(db)
        fap = db.scalar(select(User).where(User.username == "fap_distro"))
        assert fap is not None and fap.is_superuser is True

        own_cond = (
            InventoryBatch.deleted_at.is_(None),
            or_(
                InventoryBatch.purchased_by_user_id == fap.id,
                InventoryBatch.created_by_user_id == fap.id,
            ),
        )
        db_own_count, db_own_sum = db.execute(
            select(
                func.count(InventoryBatch.id),
                func.coalesce(func.sum(InventoryBatch.purchase_price), Decimal("0.00")),
            ).where(*own_cond)
        ).one()
        db_own_count = int(db_own_count)
        db_own_sum = Decimal(str(db_own_sum)).quantize(Decimal("0.01"))

        db_pool_count = int(
            db.scalar(select(func.count(InventoryBatch.id)).where(InventoryBatch.deleted_at.is_(None))) or 0
        )
        db_own_with_sup = int(
            db.scalar(
                select(func.count(InventoryBatch.id)).where(
                    *own_cond, InventoryBatch.supplier_id.is_not(None)
                )
            )
            or 0
        )

        # Un prodotto comprato da fap_distro e uno MAI comprato da fap_distro (ma con acquisti community)
        own_pid = db.scalar(
            select(InventoryBatch.product_id)
            .where(*own_cond, InventoryBatch.product_id.is_not(None))
            .limit(1)
        )
        own_pid_set = {
            int(pid)
            for (pid,) in db.execute(
                select(InventoryBatch.product_id)
                .where(*own_cond, InventoryBatch.product_id.is_not(None))
                .distinct()
            ).all()
        }
        other_only_pid = db.scalar(
            select(InventoryBatch.product_id)
            .where(
                InventoryBatch.deleted_at.is_(None),
                InventoryBatch.product_id.is_not(None),
                InventoryBatch.product_id.not_in(own_pid_set) if own_pid_set else True,
            )
            .limit(1)
        )
        assert own_pid is not None and other_only_pid is not None

    client = TestClient(app)
    _, h_fap = headers_for("fap_distro")

    # 1. `/inventory-batches/paged`: pool totale vs personal_count & total_amount
    paged_all = client.get("/shopping/inventory-batches/paged?limit=1", headers=h_fap).json()
    assert paged_all["summary"]["total_count"] == db_pool_count
    assert paged_all["summary"]["personal_count"] == db_own_count
    assert Decimal(str(paged_all["summary"]["total_amount"])) == db_own_sum

    # 2. `/inventory-batches/paged?only_personal=true`: SOLO i suoi acquisti reali
    paged_own = client.get(
        "/shopping/inventory-batches/paged?only_personal=true&limit=100", headers=h_fap
    ).json()
    assert paged_own["summary"]["total_count"] == db_own_count
    assert len(paged_own["items"]) == db_own_count
    assert all(row["is_own"] is True and row["id"] > 0 for row in paged_own["items"])

    # 3. `/shopping/products`: somma di `user_purchase_count` == db_own_count (non il pool!)
    prods = client.get("/shopping/products", headers=h_fap).json()
    assert sum(int(p["user_purchase_count"]) for p in prods) == db_own_count
    assert sum(int(p["global_batch_count"]) for p in prods) == db_pool_count

    # 4. `/shopping/suppliers`: somma `purchase_count` == acquisti personali con fornitore
    sups = client.get("/shopping/suppliers", headers=h_fap).json()
    assert sum(int(s["purchase_count"]) for s in sups) == db_own_with_sup

    # 5. `/price-insights` su prodotto comprato da fap_distro vs prodotto mai comprato da fap_distro
    ins_own = client.get(
        f"/shopping/products/{own_pid}/price-insights", params={"scope": "personal"}, headers=h_fap
    ).json()
    assert ins_own["overall_summary"]["personal_unfiltered_batches"] >= 1
    assert ins_own["overall_summary"]["total_batches"] == ins_own["overall_summary"]["personal_unfiltered_batches"]

    ins_other_pers = client.get(
        f"/shopping/products/{other_only_pid}/price-insights",
        params={"scope": "personal"},
        headers=h_fap,
    ).json()
    assert ins_other_pers["overall_summary"]["personal_unfiltered_batches"] == 0
    assert ins_other_pers["overall_summary"]["total_batches"] == 0
    assert ins_other_pers["overall_summary"]["community_unfiltered_batches"] >= 1
    assert ins_other_pers["chronological_page"]["items"] == []

    ins_other_comm = client.get(
        f"/shopping/products/{other_only_pid}/price-insights",
        params={"scope": "community"},
        headers=h_fap,
    ).json()
    assert ins_other_comm["overall_summary"]["total_batches"] == ins_other_pers["overall_summary"]["community_unfiltered_batches"]
    assert all(r["is_own"] is False and r["can_manage"] is False for r in ins_other_comm["chronological_page"]["items"])
