"""
Aggregazioni leggere `O(1)` (senza idratazione ORM di `InventoryBatch`) per:
1. `GET /shopping/products/price-summaries` (tab Storico Prezzi — parità `1:1` con `computePriceStatistics`);
2. Arricchimento `GET /shopping/products` (`last_purchase_*` catalogo + `user_purchase_count` / `global_batch_count`);
3. Arricchimento `GET /shopping/suppliers` e `GET /shopping/brands` (`purchase_count`, `last_purchase_date`).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.domains.shopping.batches_query_core import (
    fetch_visible_batch_tuples,
    load_product_brand_lookup,
    resolve_fallback_brand,
)
from backend.domains.shopping.models.catalog import ShoppingProduct, ShoppingSupplier
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.shopping.models.lists import ShoppingListItem
from backend.domains.shopping.schemas.bulk_and_paged import ProductPriceSummaryItemResponse
from backend.domains.users.models import User


def _compute_stats_tuple(
    records: List[Tuple[float, Optional[str], date, Optional[str]]],
    min_date: Optional[date],
) -> Tuple[
    int,
    Optional[float],
    Optional[str],
    Optional[date],
    Optional[float],
    Optional[float],
    Optional[str],
    Optional[date],
]:
    valid = [r for r in records if r[0] > 0 and (min_date is None or r[2] >= min_date)]
    if not valid:
        return 0, None, None, None, None, None, None, None

    total = 0.0
    best = valid[0]
    latest = valid[0]
    for rec in valid:
        p = rec[0]
        if p < best[0]:
            best = rec
        if rec[2] > latest[2]:
            latest = rec
        total += p

    return (
        len(valid),
        best[0],
        best[1],
        best[2],
        total / len(valid),
        latest[0],
        latest[1],
        latest[2],
    )


def list_product_price_summaries(
    db: Session,
    current_user: User,
    *,
    min_date: Optional[date] = None,
) -> List[ProductPriceSummaryItemResponse]:
    prod_rows = db.execute(
        select(ShoppingProduct.id, ShoppingProduct.name_normalized)
        .where(ShoppingProduct.deleted_at.is_(None))
        .order_by(ShoppingProduct.name_normalized.asc())
    ).all()

    buckets: Dict[str, dict] = {}
    name_to_key: Dict[str, str] = {}
    for pid, pname in prod_rows:
        clean = (pname or "").strip()
        if not clean:
            continue
        key = str(pid)
        buckets[key] = {
            "product_id": int(pid),
            "product_name": clean,
            "batch_count": 0,
            "units": set(),
            "first_brand": None,
            "has_first": False,
            "records": [],
        }
        name_to_key.setdefault(clean.lower(), key)

    pb_map = load_product_brand_lookup(db)
    batch_rows = fetch_visible_batch_tuples(db, current_user.id)

    for r in batch_rows:
        pid, prod_norm, item_norm, direct_bid, direct_bname = r[1], r[2], r[3], r[4], r[5]
        p_date, qty, p_price, sup_name = r[6], r[7], r[8], r[10]
        unit_name: Optional[str] = (r[11] or r[12]) if (r[11] or r[12]) else None

        prod_label = (prod_norm or item_norm or "Prodotto").strip()
        target_key = str(pid) if (pid is not None and str(pid) in buckets) else None
        if target_key is None and prod_label:
            target_key = name_to_key.get(prod_label.lower())
        if target_key is None:
            target_key = str(pid) if pid is not None else f"name-{prod_label.lower()}"
            buckets[target_key] = {
                "product_id": int(pid or 0),
                "product_name": prod_label,
                "batch_count": 0,
                "units": set(),
                "first_brand": None,
                "has_first": False,
                "records": [],
            }
            if prod_label:
                name_to_key.setdefault(prod_label.lower(), target_key)

        bkt = buckets[target_key]
        bkt["batch_count"] += 1
        if unit_name:
            bkt["units"].add(unit_name)

        if not bkt["has_first"]:
            bkt["has_first"] = True
            if direct_bid is not None:
                bkt["first_brand"] = direct_bname
            else:
                _, fb_name = resolve_fallback_brand(pb_map, pid, item_norm)
                bkt["first_brand"] = fb_name

        u_dec = (p_price / qty).quantize(Decimal("0.01")) if qty else p_price
        bkt["records"].append((float(u_dec), sup_name, p_date, unit_name))

    out: List[ProductPriceSummaryItemResponse] = []
    for bkt in buckets.values():
        if bkt["batch_count"] == 0:
            continue
        stats = _compute_stats_tuple(bkt["records"], min_date)
        if stats[0] == 0:
            stats = _compute_stats_tuple(bkt["records"], None)

        units_set = bkt["units"]
        single_unit = next(iter(units_set)) if len(units_set) == 1 else None
        out.append(
            ProductPriceSummaryItemResponse(
                product_id=bkt["product_id"],
                product_name=bkt["product_name"],
                batch_count=bkt["batch_count"],
                lowest_price=Decimal(str(round(stats[1], 4))) if stats[1] is not None else None,
                lowest_supplier=stats[2],
                lowest_date=stats[3],
                avg_price=Decimal(str(round(stats[4], 6))) if stats[4] is not None else None,
                latest_price=Decimal(str(round(stats[5], 4))) if stats[5] is not None else None,
                latest_supplier=stats[6],
                latest_date=stats[7],
                latest_brand_name=bkt["first_brand"],
                unit_name=single_unit,
            )
        )
    return out


def enrich_products_fast(
    db: Session,
    products: List[ShoppingProduct],
    user_id: Optional[int] = None,
) -> List[ShoppingProduct]:
    """Arricchisce `GET /shopping/products` con query tuple SQL `O(1)` senza idratare `InventoryBatch`."""
    if not products:
        return products

    product_ids = [p.id for p in products]
    products_by_id = {p.id: p for p in products}

    all_counts = dict(
        db.execute(
            select(InventoryBatch.product_id, func.count(InventoryBatch.id))
            .where(InventoryBatch.product_id.in_(product_ids), InventoryBatch.deleted_at.is_(None))
            .group_by(InventoryBatch.product_id)
        ).all()
    )

    rows = db.execute(
        select(
            InventoryBatch.product_id,
            InventoryBatch.purchase_price,
            InventoryBatch.purchase_date,
            InventoryBatch.supplier_id,
            ShoppingSupplier.name_normalized,
            InventoryBatch.brand_id,
            ShoppingListItem.name_normalized,
        )
        .outerjoin(ShoppingSupplier, ShoppingSupplier.id == InventoryBatch.supplier_id)
        .outerjoin(ShoppingListItem, ShoppingListItem.id == InventoryBatch.list_item_id)
        .where(
            InventoryBatch.product_id.in_(product_ids),
            InventoryBatch.deleted_at.is_(None),
            InventoryBatch.purchase_price > 0,
        )
        .order_by(InventoryBatch.purchase_date.desc(), InventoryBatch.id.desc())
    ).all()

    latest_by_prod: Dict[int, Tuple[Decimal, date, Optional[int], Optional[str]]] = {}
    latest_by_pb: Dict[Tuple[int, int], Tuple[Decimal, date, Optional[str]]] = {}

    for pid, p_price, p_date, sup_id, sup_norm, b_brand_id, li_norm in rows:
        if pid not in latest_by_prod:
            latest_by_prod[pid] = (p_price, p_date, sup_id, sup_norm)

        p = products_by_id.get(pid)
        if not p or not p.product_brands:
            continue

        item_name = (li_norm or "").strip().lower()
        extracted_brand = (
            item_name.split("(")[-1].split(")")[0].strip().lower()
            if ("(" in item_name and ")" in item_name)
            else None
        )
        sup_low = (sup_norm or "").strip().lower()

        for pb in p.product_brands:
            b_id = pb.brand_id
            b_name = (
                pb.brand.name_normalized.strip().lower()
                if pb.brand and pb.brand.name_normalized
                else ""
            )
            key = (pid, b_id)
            if key in latest_by_pb:
                continue
            is_match = (
                (b_brand_id is not None and b_brand_id == b_id)
                or (sup_id and b_id and sup_id == b_id)
                or (sup_low and b_name and sup_low == b_name)
                or (extracted_brand and b_name and extracted_brand == b_name)
                or (b_name and len(b_name) >= 3 and b_name in item_name)
                or (len(p.product_brands) == 1)
            )
            if is_match:
                latest_by_pb[key] = (p_price, p_date, sup_norm)

    user_stats: Dict[int, Tuple[int, Optional[Decimal], Optional[str], Optional[date], Optional[str]]] = {}
    if user_id is not None:
        for r in fetch_visible_batch_tuples(db, user_id):
            pid = r[1]
            if pid is None or pid not in products_by_id:
                continue
            prev = user_stats.get(pid)
            if prev is None:
                qty, p_price = r[7], r[8]
                u_price = (p_price / qty).quantize(Decimal("0.01")) if qty else p_price
                u_name = (r[11] or r[12]) if (r[11] or r[12]) else None
                user_stats[pid] = (1, u_price, r[10], r[6], u_name)
            else:
                user_stats[pid] = (prev[0] + 1, prev[1], prev[2], prev[3], prev[4])

    for p in products:
        p.global_batch_count = int(all_counts.get(p.id, 0))
        ov = latest_by_prod.get(p.id)
        if ov:
            p.last_purchase_price, p.last_purchase_date, p.last_supplier_id, p.last_supplier_name = ov
        else:
            p.last_purchase_price = None
            p.last_purchase_date = None
            p.last_supplier_id = None
            p.last_supplier_name = None

        u_st = user_stats.get(p.id)
        if u_st:
            p.user_purchase_count = u_st[0]
            p.user_last_unit_price = u_st[1]
            p.user_last_supplier_name = u_st[2] or p.last_supplier_name
            p.user_last_purchase_date = u_st[3] or p.last_purchase_date
            p.user_last_unit_name = u_st[4]
        else:
            p.user_purchase_count = 0
            p.user_last_unit_price = p.last_purchase_price
            p.user_last_supplier_name = p.last_supplier_name
            p.user_last_purchase_date = p.last_purchase_date
            p.user_last_unit_name = None

        if p.product_brands:
            for pb in p.product_brands:
                bb = latest_by_pb.get((p.id, pb.brand_id))
                if bb:
                    pb.last_price, pb.last_purchase_date, pb.last_supplier_name = bb
                elif ov and len(p.product_brands) == 1:
                    pb.last_price, pb.last_purchase_date, _, pb.last_supplier_name = ov
                else:
                    pb.last_price = None
                    pb.last_purchase_date = None
                    pb.last_supplier_name = None

    return products


def enrich_suppliers_or_brands_fast(
    db: Session,
    entities: List[ShoppingSupplier],
    user_id: int,
    *,
    as_brands: bool,
) -> List[ShoppingSupplier]:
    if not entities:
        return entities

    e_ids = [e.id for e in entities]
    col = InventoryBatch.brand_id if as_brands else InventoryBatch.supplier_id
    global_counts = dict(
        db.execute(
            select(col, func.count(InventoryBatch.id))
            .where(col.in_(e_ids), InventoryBatch.deleted_at.is_(None))
            .group_by(col)
        ).all()
    )

    vis_rows = fetch_visible_batch_tuples(db, user_id)
    if not as_brands:
        by_sup: Dict[int, Tuple[int, date]] = {}
        for r in vis_rows:
            sid = r[9]
            if sid is None:
                continue
            p_date: date = r[6]
            cur = by_sup.get(sid)
            by_sup[sid] = (1, p_date) if cur is None else (cur[0] + 1, max(p_date, cur[1]))

        for ent in entities:
            st = by_sup.get(ent.id)
            ent.purchase_count = st[0] if st else 0
            ent.last_purchase_date = st[1] if st else None
            ent.global_batch_count = int(global_counts.get(ent.id, 0))
        return entities

    pb_map = load_product_brand_lookup(db)
    by_bid: Dict[int, set[int]] = {}
    by_bname: Dict[str, set[int]] = {}
    date_by_batch: Dict[int, date] = {}

    for r in vis_rows:
        batch_id, pid, item_norm, direct_bid, direct_bname, p_date = int(r[0]), r[1], r[3], r[4], r[5], r[6]
        date_by_batch[batch_id] = p_date
        eff_bid, eff_bname = (
            (int(direct_bid), direct_bname)
            if direct_bid is not None
            else resolve_fallback_brand(pb_map, pid, item_norm)
        )
        if eff_bid is not None:
            by_bid.setdefault(eff_bid, set()).add(batch_id)
        if eff_bname:
            by_bname.setdefault(eff_bname.strip().lower(), set()).add(batch_id)

    for ent in entities:
        matched_ids = set(by_bid.get(ent.id, set())) | set(
            by_bname.get((ent.name_normalized or "").strip().lower(), set())
        )
        ent.purchase_count = len(matched_ids)
        ent.last_purchase_date = (
            max(date_by_batch[bid] for bid in matched_ids) if matched_ids else None
        )
        ent.global_batch_count = int(global_counts.get(ent.id, 0))
    return entities
