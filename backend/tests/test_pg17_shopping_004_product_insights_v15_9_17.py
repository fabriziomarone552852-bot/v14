"""
Test d'integrazione PostgreSQL 17 (`test-smart`, utente `vita_test`) per `SHOPPING-004` (`v15.9.17` Commit 4):
1. Ricerca server-side su TUTTO lo storico del prodotto (> 50 rilevazioni, es. 65 righe):
   - per marca e negozio su tutti i prezzi del pool comune (trovando anche la riga #62 oltre le prime 50);
   - per lista e note SOLO sui propri acquisti / liste condivise accessibili (`0` deduzioni sugli acquisti altrui).
2. Statistiche per marca (`lowest_price`, `latest_price`, `avg_price`, `batch_count`) calcolate dal server
   sull'intero storico del prodotto.
3. Confronto omogeneo di quantità e unità per `"miglior prezzo"` (`g` / `hg` / `kg` -> `€/kg`, `ml` / `cl` / `lt` -> `€/lt`),
   separazione confezioni/unità incompatibili (`conf` vs `kg`, `has_mixed_units=True`) ed esclusione prezzi a `0 €`.
4. Anonimizzazione acquisti altrui (`YYYY-MM`, ID negativo Feistel `<= MAX_SAFE_INTEGER`, `can_manage=False`,
   `notes=None`, `list_name=None`), paginazione completa a cursore cifrato (`0` mancanti, `0` duplicati,
   fallback `200 OK` / `cursor_reset=True` su cursore invalido) e budget SQL `O(1)` (`<= 5` query).
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

import backend.core.database as core_db
from backend.core.deps import create_access_token
from backend.core.models import import_all_models

import_all_models()

from backend.domains.config import ConfigCode
from backend.domains.shopping.batch_crypto import JS_MAX_SAFE_INTEGER
from backend.domains.shopping.models.catalog import (
    ShoppingProduct,
    ShoppingProductBrand,
    ShoppingSupplier,
    ShoppingUserBrandJudgment,
)
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem
from backend.domains.shopping.product_price_detail_service import get_product_price_insights
from backend.domains.users.models import User
from backend.main import app
from backend.scripts.stress_env_guard import assert_test_smart_only
from backend.tests.sql_query_counter import count_sql_queries
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart


def _auth_headers(username: str) -> dict[str, str]:
    token = create_access_token(data={"sub": username, "scope": "app"})
    return {"Authorization": f"Bearer {token}"}


def test_pg17_shopping_004_full_history_search_units_and_privacy() -> None:
    require_pg17_test_smart()
    with core_db.SessionLocal() as guard_db:
        assert_test_smart_only(guard_db)

    tag = f"s004_{uuid.uuid4().hex[:8]}"
    created_batch_ids: list[int] = []
    created_item_ids: list[int] = []
    created_list_ids: list[int] = []
    created_pb_ids: list[int] = []
    created_supplier_ids: list[int] = []
    created_product_id: int | None = None

    with core_db.SessionLocal() as db:
        user_a = db.scalar(select(User).where(User.username == "fap_distro"))
        user_b = db.scalar(select(User).where(User.username == "dana.darc"))
        assert user_a is not None and user_b is not None

        active_sup_status = db.scalar(
            select(ConfigCode.id).where(ConfigCode.code_type == "shopping_supplier_status")
        ) or db.scalar(select(ConfigCode.id))
        assert active_sup_status is not None

        list_vis_id = db.scalar(
            select(ConfigCode.id).where(ConfigCode.code_type == "shopping_visibility")
        ) or active_sup_status
        list_status_id = db.scalar(
            select(ConfigCode.id).where(ConfigCode.code_type == "shopping_list_status")
        ) or active_sup_status

        unit_g = db.scalar(
            select(ConfigCode.id).where(
                ConfigCode.code_type == "shopping_unit", ConfigCode.code_value == "g"
            )
        )
        unit_hg = db.scalar(
            select(ConfigCode.id).where(
                ConfigCode.code_type == "shopping_unit", ConfigCode.code_value == "hg"
            )
        )
        unit_kg = db.scalar(
            select(ConfigCode.id).where(
                ConfigCode.code_type == "shopping_unit", ConfigCode.code_value == "kg"
            )
        )
        unit_conf = db.scalar(
            select(ConfigCode.id).where(
                ConfigCode.code_type == "shopping_unit", ConfigCode.code_value == "conf"
            )
        )
        assert unit_g and unit_hg and unit_kg and unit_conf

        try:
            prod = ShoppingProduct(
                name_normalized=f"prodotto test {tag}",
                created_by_user_id=user_a.id,
            )
            db.add(prod)
            db.flush()
            created_product_id = int(prod.id)

            brand_alpha = ShoppingSupplier(
                name_normalized=f"marca alpha {tag}",
                type_code=2,
                status_id=int(active_sup_status),
                created_by_user_id=user_a.id,
            )
            brand_beta = ShoppingSupplier(
                name_normalized=f"marca beta {tag}",
                type_code=2,
                status_id=int(active_sup_status),
                created_by_user_id=user_a.id,
            )
            store_common = ShoppingSupplier(
                name_normalized=f"emporio centrale {tag}",
                type_code=1,
                status_id=int(active_sup_status),
                created_by_user_id=user_a.id,
            )
            store_deep = ShoppingSupplier(
                name_normalized=f"bottega storica62 {tag}",
                type_code=1,
                status_id=int(active_sup_status),
                created_by_user_id=user_a.id,
            )
            db.add_all([brand_alpha, brand_beta, store_common, store_deep])
            db.flush()
            created_supplier_ids.extend(
                [int(brand_alpha.id), int(brand_beta.id), int(store_common.id), int(store_deep.id)]
            )

            pb_link = ShoppingProductBrand(
                product_id=prod.id,
                brand_id=brand_alpha.id,
                notes=None,
            )
            db.add(pb_link)
            db.add(
                ShoppingUserBrandJudgment(
                    user_id=user_a.id,
                    product_id=prod.id,
                    brand_id=brand_alpha.id,
                    sentiment="positive",
                    notes="Ottima tenuta in cottura",
                )
            )
            db.flush()
            created_pb_ids.append(int(pb_link.id))

            list_a = ShoppingList(
                owner_id=user_a.id,
                name=f"Dispensa SegretaA {tag}",
                visibility_id=int(list_vis_id),
                status_id=int(list_status_id),
            )
            list_b = ShoppingList(
                owner_id=user_b.id,
                name=f"Spesa PrivataB {tag}",
                visibility_id=int(list_vis_id),
                status_id=int(list_status_id),
            )
            db.add_all([list_a, list_b])
            db.flush()
            created_list_ids.extend([int(list_a.id), int(list_b.id)])

            def _add_purchase(
                *,
                owner: User,
                slist: ShoppingList,
                brand_id: int | None,
                supplier_id: int,
                p_date: date,
                qty: str,
                price: str,
                unit_id: int,
                notes: str | None = None,
            ) -> int:
                li = ShoppingListItem(
                    shopping_list_id=slist.id,
                    created_by_user_id=owner.id,
                    product_id=prod.id,
                    name_normalized=prod.name_normalized,
                    quantity=Decimal(qty),
                    unit_id=unit_id,
                    is_purchased=True,
                    notes=notes,
                )
                db.add(li)
                db.flush()
                created_item_ids.append(int(li.id))

                b = InventoryBatch(
                    product_id=prod.id,
                    list_item_id=li.id,
                    purchase_date=p_date,
                    quantity_purchased=Decimal(qty),
                    purchase_price=Decimal(price),
                    supplier_id=supplier_id,
                    brand_id=brand_id,
                    is_on_sale=False,
                    created_by_user_id=owner.id,
                    updated_by_user_id=owner.id,
                    purchased_by_user_id=owner.id,
                    created_at=p_date,
                    updated_at=p_date,
                )
                db.add(b)
                db.flush()
                created_batch_ids.append(int(b.id))
                return int(b.id)

            base_day = date(2026, 11, 25)

            # 1) Marca Alpha: test conversione omogenea g / hg / kg + confezione conf + prezzo a 0 €
            # 500 g a 2.00 € => 4.00 €/kg (MIGLIOR PREZZO omogeneo in kg!)
            _add_purchase(
                owner=user_a,
                slist=list_a,
                brand_id=brand_alpha.id,
                supplier_id=store_common.id,
                p_date=base_day,
                qty="500",
                price="2.00",
                unit_id=int(unit_g),
                notes="scorta formato 500g",
            )
            # 2 hg a 1.00 € => 5.00 €/kg
            _add_purchase(
                owner=user_b,
                slist=list_b,
                brand_id=brand_alpha.id,
                supplier_id=store_common.id,
                p_date=base_day - timedelta(days=1),
                qty="2",
                price="1.00",
                unit_id=int(unit_hg),
                notes="nota privata dana non visibile a fap",
            )
            # 1 kg a 4.50 € => 4.50 €/kg
            _add_purchase(
                owner=user_a,
                slist=list_a,
                brand_id=brand_alpha.id,
                supplier_id=store_common.id,
                p_date=base_day - timedelta(days=2),
                qty="1",
                price="4.50",
                unit_id=int(unit_kg),
            )
            # 1 conf a 1.20 € => unità incompatibile con kg! NON deve battere i 4.00 €/kg
            _add_purchase(
                owner=user_b,
                slist=list_b,
                brand_id=brand_alpha.id,
                supplier_id=store_common.id,
                p_date=base_day - timedelta(days=3),
                qty="1",
                price="1.20",
                unit_id=int(unit_conf),
            )
            # Prezzo a 0.00 € (omaggio) => contato in batch_count ma ESCLUSO dal miglior prezzo!
            _add_purchase(
                owner=user_a,
                slist=list_a,
                brand_id=brand_alpha.id,
                supplier_id=store_common.id,
                p_date=base_day + timedelta(days=1),
                qty="1",
                price="0.00",
                unit_id=int(unit_kg),
            )

            # 2) Marca Beta: 60 rilevazioni storiche per superare quota 50 e verificare ricerca + cursore
            for idx in range(60):
                d = date(2026, 9, 30) - timedelta(days=idx * 2)
                is_deep_62 = idx == 57  # Posizione #63 sull'intero storico (> 50!)
                _add_purchase(
                    owner=user_a if is_deep_62 else (user_b if idx % 2 == 0 else user_a),
                    slist=list_a if (is_deep_62 or idx % 2 == 1) else list_b,
                    brand_id=brand_beta.id,
                    supplier_id=store_deep.id if is_deep_62 else store_common.id,
                    p_date=d,
                    qty="1",
                    price="2.90" if is_deep_62 else "6.40",
                    unit_id=int(unit_kg),
                    notes="promemoria segreto cantina62" if is_deep_62 else None,
                )

            db.commit()
            _ = user_a.id, user_a.is_superuser

            # A. Verifica budget query SQL O(1) <= 5 su 65 rilevazioni (scope=community + scope=personal)
            with count_sql_queries(core_db.engine) as qcnt:
                res_a = get_product_price_insights(db, user_a, created_product_id, scope="community")
            assert qcnt.count <= 5, f"Budget SQL O(1) superato: {qcnt.count} query"

            assert res_a.overall_summary.scope == "community"
            assert res_a.overall_summary.total_batches == 65
            assert res_a.overall_summary.unfiltered_total_batches == 65
            assert res_a.overall_summary.community_unfiltered_batches == 65
            assert res_a.overall_summary.personal_unfiltered_batches == 33  # 3 Alpha + 30 Beta di user_a
            assert res_a.overall_summary.valid_price_count == 64  # lo 0.00 € è escluso!

            res_a_personal = get_product_price_insights(db, user_a, created_product_id, scope="personal")
            assert res_a_personal.overall_summary.scope == "personal"
            assert res_a_personal.overall_summary.total_batches == 33
            assert res_a_personal.overall_summary.unfiltered_total_batches == 33
            assert res_a_personal.overall_summary.personal_unfiltered_batches == 33
            assert res_a_personal.overall_summary.community_unfiltered_batches == 65
            assert all(row.is_own is True for row in res_a_personal.chronological_page.items)

            # B. Verifica statistiche omogenee per Marca Alpha (g/hg/kg vs conf + esclusione 0 €)
            alpha_id = created_supplier_ids[0]
            beta_id = created_supplier_ids[1]
            store_deep_name = f"bottega storica62 {tag}"
            alpha_grp = next(g for g in res_a.brands if g.brand_id == alpha_id)
            assert alpha_grp.batch_count == 5
            assert alpha_grp.valid_price_count == 4
            assert alpha_grp.has_mixed_units is True
            assert set(alpha_grp.distinct_units) == {"conf", "kg"}
            assert alpha_grp.primary_unit == "kg"
            assert alpha_grp.lowest_unit == "kg"
            assert alpha_grp.lowest_price == Decimal("4.00")  # 500g @ 2.00€ = 4.00€/kg (né 0.00€ né 1.20€/conf!)
            assert alpha_grp.brand_notes == "👍 Ottima tenuta in cottura"

            # C. Verifica Marca Beta: miglior prezzo 2.90 €/kg trovato alla riga #63 oltre le prime 50!
            beta_grp = next(g for g in res_a.brands if g.brand_id == beta_id)
            assert beta_grp.batch_count == 60
            assert beta_grp.lowest_price == Decimal("2.90")
            assert beta_grp.lowest_supplier == store_deep_name
            assert beta_grp.has_more_batches is True

            # D. Verifiche HTTP complete tramite TestClient (ricerca anti-deduzione, altrui YYYY-MM, cursore)
            client = TestClient(app)

            # 1. Ricerca per negozio alla posizione #63 (> 50): trovata in Community sia da user_a sia da user_b
            for uname in ("fap_distro", "dana.darc"):
                r_store = client.get(
                    f"/shopping/products/{created_product_id}/price-insights",
                    params={"scope": "community", "search": "storica62"},
                    headers=_auth_headers(uname),
                )
                assert r_store.status_code == 200
                body_store = r_store.json()
                assert body_store["overall_summary"]["total_batches"] == 1
                assert body_store["overall_summary"]["unfiltered_total_batches"] == 65

            # 2. Ricerca per NOTE ("cantina62") e LISTA ("SegretaA"): trovata SOLO dal proprietario fap_distro,
            #    MAI da dana.darc (0 deduzioni su note/liste altrui!)
            for term in ("cantina62", "SegretaA"):
                r_own = client.get(
                    f"/shopping/products/{created_product_id}/price-insights",
                    params={"scope": "community", "search": term},
                    headers=_auth_headers("fap_distro"),
                )
                assert r_own.status_code == 200
                assert r_own.json()["overall_summary"]["total_batches"] >= 1

                r_other = client.get(
                    f"/shopping/products/{created_product_id}/price-insights",
                    params={"scope": "community", "search": term},
                    headers=_auth_headers("dana.darc"),
                )
                assert r_other.status_code == 200
                assert r_other.json()["overall_summary"]["total_batches"] == 0

            # 3. Ricerca per nota privata di dana.darc ("non visibile a fap"): 0 risultati per fap_distro
            r_dana_note = client.get(
                f"/shopping/products/{created_product_id}/price-insights",
                params={"scope": "community", "search": "non visibile a fap"},
                headers=_auth_headers("fap_distro"),
            )
            assert r_dana_note.status_code == 200
            assert r_dana_note.json()["overall_summary"]["total_batches"] == 0

            # 4. Paginazione completa a cursore su tutte le 65 rilevazioni (Community) + verifica anonimizzazione altrui
            seen_ids: list[int] = []
            cursor: str | None = None
            for _ in range(5):
                params: dict[str, object] = {"scope": "community", "limit": 25}
                if cursor:
                    params["cursor"] = cursor
                resp = client.get(
                    f"/shopping/products/{created_product_id}/price-insights",
                    params=params,
                    headers=_auth_headers("fap_distro"),
                )
                assert resp.status_code == 200
                cp = resp.json()["chronological_page"]
                for row in cp["items"]:
                    seen_ids.append(int(row["id"]))
                    if not row["is_own"]:
                        assert -JS_MAX_SAFE_INTEGER <= int(row["id"]) < 0
                        assert len(row["purchase_date"]) == 7  # YYYY-MM
                        assert row["is_accessible"] is False
                        assert row["can_manage"] is False
                        assert row["list_name"] is None
                        assert row["notes"] is None
                        assert row["created_by_user_id"] is None
                    else:
                        assert int(row["id"]) > 0
                        assert row["is_accessible"] is True
                        assert len(row["purchase_date"]) == 10  # YYYY-MM-DD
                if not cp["has_more"]:
                    break
                cursor = cp["next_cursor"]
                assert cursor

            assert len(seen_ids) == 65
            assert len(set(seen_ids)) == 65  # 0 duplicati e 0 mancanti!

            # 5. Cursore non valido o proveniente da altro scope -> riparte dalla prima pagina con 200 OK e cursor_reset=True
            r_bad_cur = client.get(
                f"/shopping/products/{created_product_id}/price-insights",
                params={"scope": "community", "cursor": "cursore-scaduto-o-manomesso", "limit": 10},
                headers=_auth_headers("fap_distro"),
            )
            assert r_bad_cur.status_code == 200
            assert r_bad_cur.json()["chronological_page"]["cursor_reset"] is True
            assert len(r_bad_cur.json()["chronological_page"]["items"]) == 10

        finally:
            with core_db.SessionLocal() as cleanup_db:
                if created_batch_ids:
                    cleanup_db.execute(
                        delete(InventoryBatch).where(InventoryBatch.id.in_(created_batch_ids))
                    )
                if created_item_ids:
                    cleanup_db.execute(
                        delete(ShoppingListItem).where(ShoppingListItem.id.in_(created_item_ids))
                    )
                if created_list_ids:
                    cleanup_db.execute(
                        delete(ShoppingList).where(ShoppingList.id.in_(created_list_ids))
                    )
                if created_pb_ids:
                    cleanup_db.execute(
                        delete(ShoppingProductBrand).where(ShoppingProductBrand.id.in_(created_pb_ids))
                    )
                if created_product_id is not None:
                    cleanup_db.execute(
                        delete(ShoppingProduct).where(ShoppingProduct.id == created_product_id)
                    )
                if created_supplier_ids:
                    cleanup_db.execute(
                        delete(ShoppingSupplier).where(ShoppingSupplier.id.in_(created_supplier_ids))
                    )
                cleanup_db.commit()
