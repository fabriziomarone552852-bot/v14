"""
Test d'integrazione reali su PostgreSQL 17 (`test-smart`, utente `vita_test`) per `v15.9.17` (`PERF-003`):
1. Controllo statico `0` `lazy="selectin"` nei modelli `shopping` + budget query SQL costante `O(1)`.
2. Parità `1:1` su `test-smart` per `fap_distro` e `dana.darc` tra sistema vecchio (`list_all_batches` /
   calcolo client `computePriceStatistics` / arricchimento ORM) e sistema nuovo (`/inventory-batches/paged`,
   `/products/price-summaries`, `/products`, `/suppliers`, `/brands`).
3. Completezza paginazione a cursore keyset su tutti gli ordinamenti (`purchaseDate`, `productName`,
   `purchasePrice`, `unitPrice`, `quantityPurchased`, `id`, `asc`/`desc`) inclusi pareggi su stessa data
   e stesso prezzo (`0` scontrini mancanti, `0` ripetuti) + filtro `today_rome` in `Europe/Rome`.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select

import backend.core.database as core_db
from backend.core.deps import create_access_token
from backend.core.models import import_all_models

import_all_models()

from backend.domains.shopping import (
    paged_batches_service,
    price_summary_service,
    repository as shop_repo,
    service as shop_svc,
)
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.users.models import User
from backend.main import app
from backend.scripts.stress_env_guard import assert_test_smart_only
from backend.tests.sql_query_counter import count_sql_queries
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart


def _legacy_compute_price_summaries(
    products: list,
    batches: list[dict],
    min_date: Optional[date],
) -> Dict[int, dict]:
    """Replica esatta della logica legacy client (`useShoppingArchivePricesLogic.ts` + `computePriceStatistics`)."""
    buckets: Dict[str, dict] = {}
    name_to_key: Dict[str, str] = {}
    for p in products:
        clean = (p.name_normalized or "").strip()
        if not clean:
            continue
        k = str(p.id)
        buckets[k] = {
            "product_id": int(p.id),
            "product_name": clean,
            "batches": [],
            "units": set(),
            "first_brand": None,
        }
        name_to_key.setdefault(clean.lower(), k)

    for b in batches:
        pid = b["product_id"]
        pname = (b["product_name"] or "Prodotto").strip()
        tk = str(pid) if (pid is not None and str(pid) in buckets) else None
        if tk is None and pname:
            tk = name_to_key.get(pname.lower())
        if tk is None:
            tk = str(pid) if pid is not None else f"name-{pname.lower()}"
            buckets[tk] = {
                "product_id": int(pid or 0),
                "product_name": pname,
                "batches": [],
                "units": set(),
                "first_brand": None,
            }
            if pname:
                name_to_key.setdefault(pname.lower(), tk)
        bkt = buckets[tk]
        if not bkt["batches"]:
            bkt["first_brand"] = b["brand_name"]
        bkt["batches"].append(b)
        if b["unit_name"]:
            bkt["units"].add(b["unit_name"])

    def _stats(
        rows: list[dict], cutoff: Optional[date]
    ) -> Tuple[int, Optional[float], Optional[str], Optional[str], Optional[float], Optional[float], Optional[str], Optional[str]]:
        cutoff_month = date(cutoff.year, cutoff.month, 1) if cutoff is not None else None
        valid = []
        for r in rows:
            up = float(r["unit_price"] if r["unit_price"] is not None else r["purchase_price"])
            d_raw = str(r["purchase_date"])
            is_full = len(d_raw) == 10
            eff_d = date.fromisoformat(d_raw) if is_full else date.fromisoformat(f"{d_raw}-01")
            passes_date = (
                cutoff is None
                or (eff_d >= cutoff if is_full else (cutoff_month is not None and eff_d >= cutoff_month))
            )
            if up > 0 and passes_date:
                valid.append((up, r["supplier_name"], d_raw, eff_d, 1 if is_full else 0))
        if not valid:
            return 0, None, None, None, None, None, None, None
        tot = 0.0
        best = valid[0]
        lat = valid[0]
        for rec in valid:
            if rec[0] < best[0]:
                best = rec
            if (rec[3], rec[4]) > (lat[3], lat[4]):
                lat = rec
            tot += rec[0]
        return len(valid), best[0], best[1], best[2], tot / len(valid), lat[0], lat[1], lat[2]

    out: Dict[int, dict] = {}
    for bkt in buckets.values():
        if not bkt["batches"]:
            continue
        st = _stats(bkt["batches"], min_date)
        if st[0] == 0:
            st = _stats(bkt["batches"], None)
        u_set = bkt["units"]
        out[bkt["product_id"]] = {
            "product_name": bkt["product_name"],
            "batch_count": len(bkt["batches"]),
            "lowest_price": round(st[1], 4) if st[1] is not None else None,
            "lowest_supplier": st[2],
            "lowest_date": st[3],
            "avg_price": round(st[4], 6) if st[4] is not None else None,
            "latest_price": round(st[5], 4) if st[5] is not None else None,
            "latest_supplier": st[6],
            "latest_date": st[7],
            "latest_brand_name": bkt["first_brand"],
            "unit_name": next(iter(u_set)) if len(u_set) == 1 else None,
        }
    return out


def test_zero_lazy_selectin_in_shopping_models_and_constant_sql_budget() -> None:
    require_pg17_test_smart()
    models_dir = Path(__file__).resolve().parents[1] / "domains" / "shopping" / "models"
    for py_file in models_dir.glob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        assert 'lazy="selectin"' not in text and "lazy='selectin'" not in text, (
            f"Trovato lazy='selectin' vietato in {py_file.name}"
        )

    client = TestClient(app)
    with core_db.SessionLocal() as db:
        u_fap = db.execute(select(User).where(User.username == "fap_distro")).scalar_one()
        headers = {
            "Authorization": f"Bearer {create_access_token({'sub': u_fap.username, 'scope': 'app'})}"
        }

    # Warm-up iniziale una-tantum per completare `ensure_database_schema_compat()`
    assert client.get("/shopping/groups", headers=headers).status_code == 200

    budgets = [
        ("/shopping/inventory-batches/paged?limit=50", 7),
        ("/shopping/products/price-summaries", 6),
        ("/shopping/products", 8),
        ("/shopping/lists", 11),
        ("/shopping/groups", 5),
        ("/shopping/suppliers?type_code=1", 6),
        ("/shopping/brands", 7),
    ]
    for path, max_q in budgets:
        with count_sql_queries(core_db.engine) as counter:
            resp = client.get(path, headers=headers)
        assert resp.status_code == 200, f"{path} status={resp.status_code}: {resp.text}"
        assert counter.count <= max_q, f"{path} ha eseguito {counter.count} query SQL (> {max_q})"


def test_pg17_full_data_parity_fap_distro_and_dana_darc() -> None:
    require_pg17_test_smart()
    cutoff_1y = date.today() - timedelta(days=365)

    for uname in ("fap_distro", "dana.darc"):
        with core_db.SessionLocal() as db:
            user = db.execute(select(User).where(User.username == uname)).scalar_one()
            legacy_batches = shop_svc.list_all_batches(db, user)

            # 1) Parità totali e righe su `/inventory-batches/paged`
            collected = []
            cursor: Optional[str] = None
            first_summary = None
            while True:
                page = paged_batches_service.list_paged_batches(
                    db, user, cursor=cursor, limit=100, sort_by="purchaseDate", sort_order="desc"
                )
                if first_summary is None:
                    first_summary = page.summary
                collected.extend(page.items)
                if not page.has_more:
                    break
                cursor = page.next_cursor

            assert first_summary is not None
            assert first_summary.total_count == len(legacy_batches)
            assert first_summary.unfiltered_total_count == len(legacy_batches)
            # Blocco B2: fuori da `admin_view`, `total_amount` somma SOLO gli acquisti personali dell'utente
            expected_personal_sum = sum(
                (
                    Decimal(str(b["purchase_price"]))
                    for b in legacy_batches
                    if (
                        b.get("purchased_by_user_id") == user.id
                        or (b.get("purchased_by_user_id") is None and b.get("created_by_user_id") == user.id)
                    )
                ),
                Decimal("0.00"),
            ).quantize(Decimal("0.01"))
            assert first_summary.total_amount == expected_personal_sum
            if user.is_superuser:
                admin_page = paged_batches_service.list_paged_batches(
                    db, user, limit=1, admin_view=True
                )
                expected_pool_sum = sum(
                    (Decimal(str(b["purchase_price"])) for b in legacy_batches), Decimal("0.00")
                ).quantize(Decimal("0.01"))
                assert admin_page.summary.total_amount == expected_pool_sum
            expected_offers = sum(1 for b in legacy_batches if b["is_on_sale"])
            assert first_summary.offers_count == expected_offers
            assert len(collected) == len(legacy_batches)

            legacy_by_id = {b["id"]: b for b in legacy_batches}
            for item in collected:
                old = legacy_by_id[item.id]
                assert item.product_id == old["product_id"]
                assert item.product_name == old["product_name"]
                assert item.brand_id == old["brand_id"]
                assert item.brand_name == old["brand_name"]
                assert item.purchase_date == old["purchase_date"]
                assert item.quantity_purchased == old["quantity_purchased"]
                assert item.purchase_price == old["purchase_price"]
                assert item.unit_price == old["unit_price"]
                assert item.supplier_id == old["supplier_id"]
                assert item.supplier_name == old["supplier_name"]
                assert item.unit_name == old["unit_name"]
                assert item.list_name == old["list_name"]
                assert item.is_on_sale == old["is_on_sale"]

            # 2) Parità `1:1` su `/products/price-summaries` (con e senza min_date)
            raw_products = shop_repo.list_products(db)
            for cutoff in (cutoff_1y, None):
                legacy_map = _legacy_compute_price_summaries(raw_products, legacy_batches, cutoff)
                new_list = price_summary_service.list_product_price_summaries(
                    db, user, min_date=cutoff
                )
                new_map = {r.product_id: r for r in new_list}
                assert set(new_map.keys()) == set(legacy_map.keys())
                for pid, old_s in legacy_map.items():
                    ns = new_map[pid]
                    assert ns.batch_count == old_s["batch_count"]
                    assert (
                        float(ns.lowest_price) if ns.lowest_price is not None else None
                    ) == old_s["lowest_price"]
                    assert ns.lowest_supplier == old_s["lowest_supplier"]
                    assert ns.lowest_date == old_s["lowest_date"]
                    if old_s["avg_price"] is None:
                        assert ns.avg_price is None
                    else:
                        assert ns.avg_price is not None
                        assert abs(float(ns.avg_price) - old_s["avg_price"]) < 1e-4
                    assert (
                        float(ns.latest_price) if ns.latest_price is not None else None
                    ) == old_s["latest_price"]
                    assert ns.latest_supplier == old_s["latest_supplier"]
                    assert ns.latest_date == old_s["latest_date"]
                    assert ns.unit_name == old_s["unit_name"]

            # 3) Parità arricchimento catalogo `/products`, `/suppliers`, `/brands` (con date `YYYY-MM` sugli altrui)
            prods_old = shop_svc._enrich_products_with_last_purchases(db, shop_repo.list_products(db))
            old_prod_snap = {
                p.id: (
                    p.last_purchase_price,
                    p.last_purchase_date,
                    p.last_supplier_id,
                    p.last_supplier_name,
                    [
                        (pb.brand_id, pb.last_price, pb.last_purchase_date, pb.last_supplier_name)
                        for pb in p.product_brands
                    ],
                )
                for p in prods_old
            }
            prods_new = shop_svc.list_products(db, user_id=user.id)
            for pn in prods_new:
                snap = old_prod_snap[pn.id]
                assert (pn.last_purchase_price is None) == (snap[0] is None)
                if snap[1] is None:
                    assert pn.last_purchase_date is None
                else:
                    assert pn.last_purchase_date in (
                        snap[1].isoformat(),
                        f"{snap[1].year:04d}-{snap[1].month:02d}",
                    )
                assert len(pn.product_brands) == len(snap[4])

            sups = shop_svc.list_suppliers(db, user, type_code=1)
            expected_personal_sup_counts: Dict[int, int] = {}
            expected_global_sup_counts: Dict[int, int] = {}
            for b in legacy_batches:
                if b["supplier_id"] is not None:
                    expected_global_sup_counts[b["supplier_id"]] = (
                        expected_global_sup_counts.get(b["supplier_id"], 0) + 1
                    )
                    if b.get("is_own") is True:
                        expected_personal_sup_counts[b["supplier_id"]] = (
                            expected_personal_sup_counts.get(b["supplier_id"], 0) + 1
                        )
            for s in sups:
                assert s.purchase_count == expected_personal_sup_counts.get(s.id, 0)
                assert s.global_batch_count == expected_global_sup_counts.get(s.id, 0)


def test_pg17_cursor_pagination_all_sorts_with_ties_and_today_rome() -> None:
    require_pg17_test_smart()
    tie_date = date(2026, 12, 24)
    tie_price = Decimal("3.49")

    with core_db.SessionLocal() as db:
        assert_test_smart_only(db)
        user = db.execute(select(User).where(User.username == "fap_distro")).scalar_one()
        sample_prod_id = db.scalar(
            select(InventoryBatch.product_id).where(InventoryBatch.product_id.is_not(None)).limit(1)
        )

        created_tie_ids: List[int] = []
        for idx in range(5):
            b = InventoryBatch(
                product_id=sample_prod_id,
                quantity_purchased=Decimal("1.00"),
                purchase_price=tie_price,
                purchase_date=tie_date,
                created_at=tie_date,
                updated_at=tie_date,
                is_on_sale=(idx % 2 == 0),
                created_by_user_id=user.id,
                purchased_by_user_id=user.id,
            )
            db.add(b)
            db.flush()
            created_tie_ids.append(b.id)

        try:
            expected_all_ids = {b["id"] for b in shop_svc.list_all_batches(db, user)}
            assert set(created_tie_ids).issubset(expected_all_ids)

            sorts = [
                ("purchaseDate", "desc"),
                ("purchaseDate", "asc"),
                ("productName", "asc"),
                ("productName", "desc"),
                ("purchasePrice", "desc"),
                ("purchasePrice", "asc"),
                ("unitPrice", "asc"),
                ("quantityPurchased", "desc"),
                ("id", "desc"),
            ]
            for s_field, s_order in sorts:
                seen_ids: List[int] = []
                cursor: Optional[str] = None
                while True:
                    res = paged_batches_service.list_paged_batches(
                        db,
                        user,
                        cursor=cursor,
                        limit=37,
                        sort_by=s_field,  # type: ignore[arg-type]
                        sort_order=s_order,  # type: ignore[arg-type]
                    )
                    seen_ids.extend(it.id for it in res.items)
                    if not res.has_more:
                        break
                    assert res.next_cursor is not None
                    cursor = res.next_cursor

                assert len(seen_ids) == len(set(seen_ids)), f"Duplicati trovati in {s_field} {s_order}"
                assert set(seen_ids) == expected_all_ids, f"Scontrini mancanti in {s_field} {s_order}"

            # Verifica `today_rome=True` al confine mezzanotte: 2026-12-23 23:30 UTC == 2026-12-24 00:30 Europe/Rome
            fake_utc = datetime(2026, 12, 23, 23, 30, 0, tzinfo=timezone.utc)
            rome_dt = fake_utc.astimezone(paged_batches_service.ROME_TZ)
            assert rome_dt.date() == tie_date
            with patch.object(paged_batches_service, "today_in_rome", return_value=rome_dt.date()):
                today_page = paged_batches_service.list_paged_batches(
                    db, user, today_rome=True, limit=100
                )
            returned_today_ids = {it.id for it in today_page.items}
            assert set(created_tie_ids).issubset(returned_today_ids)
            assert all(it.purchase_date == tie_date.isoformat() for it in today_page.items)
        finally:
            db.rollback()
