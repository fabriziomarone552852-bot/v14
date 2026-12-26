"""
Servizio `O(1)` per storico scontrini paginato a cursore keyset (`v15.9.17`, `PERF-003`).

Vincoli rispettati:
- Zero `OFFSET`: cursore keyset deterministico `(sort_val, purchase_date, id)`.
- Totali (`summary`) e filtri/ricerca calcolati dal server su tutto lo storico filtrato.
- `"Scontrini di oggi"` calcolati sul server con `ZoneInfo("Europe/Rome")`.
"""
from __future__ import annotations

import base64
from datetime import date
from decimal import Decimal
import json
from typing import List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import Boolean, Case, Numeric, String, and_, case, cast, func, literal, or_, select
from sqlalchemy.orm import Session

from backend.domains.config import ConfigCode
from backend.domains.shopping.batches_query_core import (
    ROME_TZ,
    build_visible_batches_core,
    load_product_brand_lookup,
    resolve_fallback_brand,
    today_in_rome,
)
from backend.domains.shopping.models.catalog import ShoppingProduct, ShoppingSupplier
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem
from backend.domains.shopping.schemas.bulk_and_paged import (
    BatchSortField,
    InventoryBatchesSummaryResponse,
    PagedBatchItemResponse,
    PagedInventoryBatchesResponse,
    SortOrder,
)
from backend.domains.users.models import User

__all__ = ["ROME_TZ", "today_in_rome", "list_paged_batches"]


def _encode_cursor(
    sort_by: BatchSortField,
    sort_order: SortOrder,
    sort_val: object,
    purchase_date: date,
    batch_id: int,
) -> str:
    payload = {
        "s": sort_by,
        "o": sort_order,
        "v": str(sort_val) if sort_val is not None else "",
        "d": purchase_date.isoformat(),
        "i": int(batch_id),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(
    cursor: str,
    expected_sort_by: BatchSortField,
    expected_sort_order: SortOrder,
) -> Tuple[str, date, int]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if data.get("s") != expected_sort_by or data.get("o") != expected_sort_order:
            raise ValueError("Il cursore non corrisponde all'ordinamento richiesto.")
        return str(data["v"]), date.fromisoformat(str(data["d"])), int(data["i"])
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Cursore non valido: {exc}")


def list_paged_batches(
    db: Session,
    current_user: User,
    *,
    cursor: Optional[str] = None,
    limit: int = 50,
    sort_by: BatchSortField = "purchaseDate",
    sort_order: SortOrder = "desc",
    search: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    today_rome: bool = False,
    supplier_id: Optional[int] = None,
    brand_id: Optional[int] = None,
    product_id: Optional[int] = None,
    only_offers: bool = False,
    only_anomalies: bool = False,
) -> PagedInventoryBatchesResponse:
    base_from, vis_cond, sup, br_direct, sole_br = build_visible_batches_core(db, current_user.id)

    eff_prod_name = func.coalesce(
        ShoppingProduct.name_normalized,
        ShoppingListItem.name_normalized,
        literal("Prodotto"),
    )
    eff_brand_id = func.coalesce(InventoryBatch.brand_id, sole_br.id)
    eff_brand_name = func.coalesce(br_direct.name_normalized, sole_br.name_normalized)
    eff_unit_price = case(
        (
            InventoryBatch.quantity_purchased > 0,
            func.round(
                cast(InventoryBatch.purchase_price, Numeric(14, 4))
                / cast(InventoryBatch.quantity_purchased, Numeric(14, 4)),
                2,
            ),
        ),
        else_=InventoryBatch.purchase_price,
    )
    anomaly_cond: Case[Boolean] = case(
        (
            or_(
                InventoryBatch.quantity_purchased <= 0,
                InventoryBatch.purchase_price <= 0,
                InventoryBatch.purchase_price
                > literal(Decimal("45")) * InventoryBatch.quantity_purchased,
                InventoryBatch.purchase_price
                < literal(Decimal("0.15")) * InventoryBatch.quantity_purchased,
                and_(InventoryBatch.supplier_id.is_(None), sup.name_normalized.is_(None)),
            ),
            True,
        ),
        else_=False,
    )

    filters = [vis_cond]
    if today_rome:
        filters.append(InventoryBatch.purchase_date == today_in_rome())
    else:
        if start_date is not None:
            filters.append(InventoryBatch.purchase_date >= start_date)
        if end_date is not None:
            filters.append(InventoryBatch.purchase_date <= end_date)

    if supplier_id is not None:
        filters.append(InventoryBatch.supplier_id == supplier_id)
    if product_id is not None:
        filters.append(InventoryBatch.product_id == product_id)
    if brand_id is not None:
        target_brand_name = db.scalar(
            select(ShoppingSupplier.name_normalized).where(ShoppingSupplier.id == brand_id)
        )
        if target_brand_name:
            b_low = target_brand_name.strip().lower()
            filters.append(
                or_(
                    eff_brand_id == brand_id,
                    func.lower(eff_brand_name) == b_low,
                    and_(
                        InventoryBatch.brand_id.is_(None),
                        func.lower(ShoppingListItem.name_normalized).like(f"%({b_low})%"),
                    ),
                )
            )
        else:
            filters.append(eff_brand_id == brand_id)

    if only_offers:
        filters.append(InventoryBatch.is_on_sale.is_(True))
    if only_anomalies:
        filters.append(anomaly_cond.is_(True))

    if search and search.strip():
        pattern = f"%{search.strip().lower()}%"
        filters.append(
            or_(
                func.lower(eff_prod_name).like(pattern),
                func.lower(func.coalesce(eff_brand_name, literal(""))).like(pattern),
                func.lower(func.coalesce(sup.name_normalized, literal(""))).like(pattern),
                func.lower(func.coalesce(ShoppingListItem.notes, literal(""))).like(pattern),
            )
        )

    unfiltered_total = int(
        db.scalar(base_from.with_only_columns(func.count(InventoryBatch.id)).where(vis_cond)) or 0
    )

    sum_row = db.execute(
        base_from.with_only_columns(
            func.count(InventoryBatch.id),
            func.coalesce(func.sum(InventoryBatch.purchase_price), Decimal("0.00")),
            func.coalesce(func.sum(case((anomaly_cond.is_(True), 1), else_=0)), 0),
            func.coalesce(func.sum(case((InventoryBatch.is_on_sale.is_(True), 1), else_=0)), 0),
        ).where(*filters)
    ).one()

    summary = InventoryBatchesSummaryResponse(
        total_count=int(sum_row[0] or 0),
        unfiltered_total_count=unfiltered_total,
        total_amount=Decimal(str(sum_row[1] or 0)).quantize(Decimal("0.01")),
        anomalies_count=int(sum_row[2] or 0),
        offers_count=int(sum_row[3] or 0),
    )

    if sort_by == "productName":
        sort_expr = func.lower(cast(eff_prod_name, String))
    elif sort_by == "purchasePrice":
        sort_expr = InventoryBatch.purchase_price
    elif sort_by == "unitPrice":
        sort_expr = eff_unit_price
    elif sort_by == "quantityPurchased":
        sort_expr = InventoryBatch.quantity_purchased
    elif sort_by == "id":
        sort_expr = InventoryBatch.id
    else:
        sort_expr = InventoryBatch.purchase_date

    page_filters = list(filters)
    is_desc = sort_order == "desc"
    if cursor:
        raw_val, c_date, c_id = _decode_cursor(cursor, sort_by, sort_order)
        if sort_by == "purchaseDate":
            page_filters.append(
                or_(
                    InventoryBatch.purchase_date < c_date
                    if is_desc
                    else InventoryBatch.purchase_date > c_date,
                    and_(
                        InventoryBatch.purchase_date == c_date,
                        InventoryBatch.id < c_id if is_desc else InventoryBatch.id > c_id,
                    ),
                )
            )
        elif sort_by == "id":
            c_int = int(raw_val)
            page_filters.append(InventoryBatch.id < c_int if is_desc else InventoryBatch.id > c_int)
        else:
            parsed_val: object = raw_val if sort_by == "productName" else Decimal(raw_val)
            cmp_main = sort_expr < parsed_val if is_desc else sort_expr > parsed_val
            cmp_date = (
                InventoryBatch.purchase_date < c_date
                if is_desc
                else InventoryBatch.purchase_date > c_date
            )
            cmp_id = InventoryBatch.id < c_id if is_desc else InventoryBatch.id > c_id
            page_filters.append(
                or_(
                    cmp_main,
                    and_(sort_expr == parsed_val, cmp_date),
                    and_(sort_expr == parsed_val, InventoryBatch.purchase_date == c_date, cmp_id),
                )
            )

    if sort_by == "purchaseDate":
        order_clauses = [
            InventoryBatch.purchase_date.desc() if is_desc else InventoryBatch.purchase_date.asc(),
            InventoryBatch.id.desc() if is_desc else InventoryBatch.id.asc(),
        ]
    elif sort_by == "id":
        order_clauses = [InventoryBatch.id.desc() if is_desc else InventoryBatch.id.asc()]
    else:
        order_clauses = [
            sort_expr.desc() if is_desc else sort_expr.asc(),
            InventoryBatch.purchase_date.desc() if is_desc else InventoryBatch.purchase_date.asc(),
            InventoryBatch.id.desc() if is_desc else InventoryBatch.id.asc(),
        ]

    rows = db.execute(
        base_from.with_only_columns(
            InventoryBatch.id,
            InventoryBatch.product_id,
            ShoppingProduct.name_normalized,
            ShoppingListItem.name_normalized,
            InventoryBatch.brand_id,
            br_direct.name_normalized,
            InventoryBatch.purchase_date,
            InventoryBatch.quantity_purchased,
            InventoryBatch.purchase_price,
            InventoryBatch.supplier_id,
            sup.name_normalized,
            ShoppingListItem.unit_id,
            ConfigCode.code_value,
            ConfigCode.code_name,
            ShoppingListItem.shopping_list_id,
            ShoppingList.name,
            InventoryBatch.list_item_id,
            InventoryBatch.created_by_user_id,
            InventoryBatch.purchased_by_user_id,
            ShoppingListItem.notes,
            InventoryBatch.is_on_sale,
            sort_expr.label("cursor_sort_val"),
        )
        .where(*page_filters)
        .order_by(*order_clauses)
        .limit(limit + 1)
    ).all()

    has_more = len(rows) > limit
    page_rows = rows[:limit]
    pb_map = load_product_brand_lookup(db) if page_rows else {}

    items: List[PagedBatchItemResponse] = []
    for r in page_rows:
        bid_val, pid_val, prod_norm, item_norm = r[0], r[1], r[2], r[3]
        direct_bid, direct_bname, p_date, qty, p_price = r[4], r[5], r[6], r[7], r[8]
        u_price = (p_price / qty).quantize(Decimal("0.01")) if qty else None
        resolved_bid, resolved_bname = (
            (direct_bid, direct_bname)
            if direct_bid is not None
            else resolve_fallback_brand(pb_map, pid_val, item_norm)
        )
        unit_name = (r[12] or r[13]) if (r[12] or r[13]) else None
        items.append(
            PagedBatchItemResponse(
                id=bid_val,
                product_id=pid_val,
                product_name=prod_norm or item_norm or "Prodotto",
                brand_id=resolved_bid,
                brand_name=resolved_bname,
                purchase_date=p_date,
                quantity_purchased=qty,
                purchase_price=p_price,
                unit_price=u_price,
                supplier_id=r[9],
                supplier_name=r[10],
                unit_id=r[11],
                unit_name=unit_name,
                shopping_list_id=r[14],
                list_name=r[15],
                list_item_id=r[16],
                created_by_user_id=r[17],
                purchased_by_user_id=r[18],
                is_seed=bool(bid_val <= 41),
                notes=r[19],
                is_on_sale=bool(r[20]),
            )
        )

    next_cursor: Optional[str] = None
    if has_more and page_rows:
        last_r = page_rows[-1]
        next_cursor = _encode_cursor(sort_by, sort_order, last_r[21], last_r[6], last_r[0])

    return PagedInventoryBatchesResponse(
        items=items,
        next_cursor=next_cursor,
        has_more=has_more,
        summary=summary,
    )
