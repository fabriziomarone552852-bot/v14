"""
Servizio `O(1)` per storico scontrini paginato a cursore keyset cifrato e pool comune anonimo
(`v15.9.17`, `PERF-003` + `Blocco B2`).

Vincoli rispettati:
- Zero `OFFSET`: cursore keyset deterministico cifrato con Fernet (`batch.id` e date mai esposti).
- Pool prezzi comune: tutti gli utenti vedono i prezzi di tutti; fuori da `admin_view`, gli acquisti altrui
  espongono solo prodotto, marca, negozio, prezzo, quantità, unità, offerta, data `YYYY-MM` e ID negativo opaco.
- Anti-deduzione: ricerca su `notes` e `list_name` attiva solo su acquisti propri/condivisi; filtri `start_date` /
  `end_date` / `ORDER BY` sugli acquisti altrui lavorano a granularità mensile; `today_rome` fuori da `admin_view`
  mostra solo acquisti propri/condivisi; `summary.total_amount` fuori da `admin_view` somma solo la spesa personale.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import Boolean, Case, Numeric, String, and_, case, cast, func, literal, or_, select
from sqlalchemy.orm import Session

from backend.domains.shopping.batches_query_core import (
    ROME_TZ,
    build_pool_batches_core,
    load_product_brand_lookup,
    month_floor_date,
    month_floor_sql,
    today_in_rome,
)
from backend.domains.shopping.models.catalog import ShoppingProduct, ShoppingSupplier
from backend.domains.shopping.models.groups import ShoppingGroup
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem
from backend.domains.shopping.paged_batches_serializer import (
    decode_paged_batch_cursor,
    encode_paged_batch_cursor,
    serialize_paged_batch_rows,
)
from backend.domains.shopping.schemas.bulk_and_paged import (
    BatchSortField,
    InventoryBatchesSummaryResponse,
    PagedInventoryBatchesResponse,
    SortOrder,
)
from backend.domains.users.models import User

__all__ = ["ROME_TZ", "today_in_rome", "list_paged_batches", "list_all_batches_anonymized"]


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
    only_personal: bool = False,
    admin_view: bool = False,
) -> PagedInventoryBatchesResponse:
    if admin_view and not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Accesso riservato agli amministratori.")

    core = build_pool_batches_core(db, current_user.id)
    sup, br_direct, sole_br = core.sup, core.br_direct, core.sole_br
    is_acc_expr = core.is_accessible_expr
    is_own_expr = core.is_own_expr

    eff_prod_name = case(
        (ShoppingProduct.name_normalized.is_not(None), ShoppingProduct.name_normalized),
        (and_(is_acc_expr.is_(True), ShoppingListItem.name_normalized.is_not(None)), ShoppingListItem.name_normalized),
        (and_(literal(admin_view), ShoppingListItem.name_normalized.is_not(None)), ShoppingListItem.name_normalized),
        else_=literal("Prodotto"),
    )
    eff_brand_id = func.coalesce(InventoryBatch.brand_id, sole_br.id)
    eff_brand_name = func.coalesce(br_direct.name_normalized, sole_br.name_normalized)
    eff_date_expr = (
        InventoryBatch.purchase_date
        if admin_view
        else case(
            (is_acc_expr.is_(True), InventoryBatch.purchase_date),
            else_=month_floor_sql(db, InventoryBatch.purchase_date),
        )
    )
    acc_rank_expr = literal(1) if admin_view else case((is_acc_expr.is_(True), 1), else_=0)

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
                InventoryBatch.purchase_price > literal(Decimal("45")) * InventoryBatch.quantity_purchased,
                InventoryBatch.purchase_price < literal(Decimal("0.15")) * InventoryBatch.quantity_purchased,
                and_(InventoryBatch.supplier_id.is_(None), sup.name_normalized.is_(None)),
            ),
            True,
        ),
        else_=False,
    )

    filters = [core.pool_cond]
    if only_personal and not admin_view:
        filters.append(is_own_expr.is_(True))
    if today_rome:
        if admin_view:
            filters.append(InventoryBatch.purchase_date == today_in_rome())
        else:
            filters.append(and_(is_own_expr.is_(True), InventoryBatch.purchase_date == today_in_rome()))
    else:
        if start_date is not None:
            if admin_view:
                filters.append(InventoryBatch.purchase_date >= start_date)
            else:
                m_start = month_floor_date(start_date)
                filters.append(
                    or_(
                        and_(is_acc_expr.is_(True), InventoryBatch.purchase_date >= start_date),
                        and_(is_acc_expr.is_(False), month_floor_sql(db, InventoryBatch.purchase_date) >= m_start),
                    )
                )
        if end_date is not None:
            if admin_view:
                filters.append(InventoryBatch.purchase_date <= end_date)
            else:
                m_end = month_floor_date(end_date)
                filters.append(
                    or_(
                        and_(is_acc_expr.is_(True), InventoryBatch.purchase_date <= end_date),
                        and_(is_acc_expr.is_(False), month_floor_sql(db, InventoryBatch.purchase_date) <= m_end),
                    )
                )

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
        list_gate = literal(True) if admin_view else is_acc_expr.is_(True)
        filters.append(
            or_(
                func.lower(eff_prod_name).like(pattern),
                func.lower(func.coalesce(eff_brand_name, literal(""))).like(pattern),
                func.lower(func.coalesce(sup.name_normalized, literal(""))).like(pattern),
                # Anti-deduzione note personali: anche in admin_view si cerca solo nelle note accessibili fuori Admin
                and_(is_acc_expr.is_(True), func.lower(func.coalesce(ShoppingListItem.notes, literal(""))).like(pattern)),
                and_(list_gate, func.lower(func.coalesce(ShoppingList.name, literal(""))).like(pattern)),
            )
        )

    unfiltered_total = int(
        db.scalar(core.base_from.with_only_columns(func.count(InventoryBatch.id)).where(core.pool_cond)) or 0
    )

    amount_expr = (
        InventoryBatch.purchase_price
        if admin_view
        else case((is_own_expr.is_(True), InventoryBatch.purchase_price), else_=Decimal("0.00"))
    )
    sum_row = db.execute(
        core.base_from.with_only_columns(
            func.count(InventoryBatch.id),
            func.coalesce(func.sum(case((is_own_expr.is_(True), 1), else_=0)), 0),
            func.coalesce(func.sum(amount_expr), Decimal("0.00")),
            func.coalesce(func.sum(case((anomaly_cond.is_(True), 1), else_=0)), 0),
            func.coalesce(func.sum(case((InventoryBatch.is_on_sale.is_(True), 1), else_=0)), 0),
        ).where(*filters)
    ).one()

    summary = InventoryBatchesSummaryResponse(
        total_count=int(sum_row[0] or 0),
        personal_count=int(sum_row[1] or 0),
        unfiltered_total_count=unfiltered_total,
        total_amount=Decimal(str(sum_row[2] or 0)).quantize(Decimal("0.01")),
        anomalies_count=int(sum_row[3] or 0),
        offers_count=int(sum_row[4] or 0),
    )

    effective_sort: BatchSortField = "purchaseDate" if (sort_by == "id" and not admin_view) else sort_by
    if effective_sort == "productName":
        sort_expr = func.lower(cast(eff_prod_name, String))
    elif effective_sort == "purchasePrice":
        sort_expr = InventoryBatch.purchase_price
    elif effective_sort == "unitPrice":
        sort_expr = eff_unit_price
    elif effective_sort == "quantityPurchased":
        sort_expr = InventoryBatch.quantity_purchased
    elif effective_sort == "id":
        sort_expr = InventoryBatch.id
    else:
        sort_expr = eff_date_expr

    page_filters = list(filters)
    is_desc = sort_order == "desc"
    cursor_reset = False
    if cursor:
        decoded_cursor = decode_paged_batch_cursor(
            current_user.id, admin_view, cursor, sort_by, sort_order
        )
        if decoded_cursor is None:
            cursor_reset = True
        else:
            raw_val, c_date, c_acc, c_id = decoded_cursor
            cmp_date = eff_date_expr < c_date if is_desc else eff_date_expr > c_date
            cmp_acc = acc_rank_expr < c_acc if is_desc else acc_rank_expr > c_acc
            cmp_id = InventoryBatch.id < c_id if is_desc else InventoryBatch.id > c_id
            tie_after_date = or_(
                cmp_date,
                and_(eff_date_expr == c_date, cmp_acc),
                and_(eff_date_expr == c_date, acc_rank_expr == c_acc, cmp_id),
            )
            if effective_sort == "purchaseDate":
                page_filters.append(tie_after_date)
            elif effective_sort == "id":
                c_int = int(raw_val)
                page_filters.append(InventoryBatch.id < c_int if is_desc else InventoryBatch.id > c_int)
            else:
                parsed_val: object = raw_val if effective_sort == "productName" else Decimal(raw_val)
                cmp_main = sort_expr < parsed_val if is_desc else sort_expr > parsed_val
                page_filters.append(or_(cmp_main, and_(sort_expr == parsed_val, tie_after_date)))

    date_tie_order = [
        eff_date_expr.desc() if is_desc else eff_date_expr.asc(),
        acc_rank_expr.desc() if is_desc else acc_rank_expr.asc(),
        InventoryBatch.id.desc() if is_desc else InventoryBatch.id.asc(),
    ]
    if effective_sort == "purchaseDate":
        order_clauses = date_tie_order
    elif effective_sort == "id":
        order_clauses = [InventoryBatch.id.desc() if is_desc else InventoryBatch.id.asc()]
    else:
        order_clauses = [sort_expr.desc() if is_desc else sort_expr.asc(), *date_tie_order]

    rows = db.execute(
        core.base_from.with_only_columns(
            InventoryBatch.id,
            InventoryBatch.product_id,
            ShoppingProduct.name_normalized,
            ShoppingListItem.name_normalized,
            InventoryBatch.brand_id,
            br_direct.name_normalized,
            InventoryBatch.purchase_date,
            eff_date_expr.label("eff_date"),
            acc_rank_expr.label("acc_rank"),
            InventoryBatch.quantity_purchased,
            InventoryBatch.purchase_price,
            InventoryBatch.supplier_id,
            sup.name_normalized,
            ShoppingListItem.unit_id,
            core.unit_cfg.code_value,
            core.unit_cfg.code_name,
            ShoppingListItem.shopping_list_id,
            ShoppingList.name,
            ShoppingList.deleted_at,
            ShoppingList.owner_id,
            ShoppingGroup.id,
            ShoppingGroup.owner_id,
            core.role_cfg.code_value,
            InventoryBatch.list_item_id,
            ShoppingListItem.deleted_at,
            InventoryBatch.created_by_user_id,
            InventoryBatch.purchased_by_user_id,
            ShoppingListItem.notes,
            InventoryBatch.is_on_sale,
            core.is_own_expr,
            is_acc_expr,
            sort_expr.label("cursor_sort_val"),
        )
        .where(*page_filters)
        .order_by(*order_clauses)
        .limit(limit + 1)
    ).all()

    has_more = len(rows) > limit
    page_rows = rows[:limit]
    pb_map = load_product_brand_lookup(db) if page_rows else {}
    items = serialize_paged_batch_rows(page_rows, pb_map, current_user, admin_view)

    next_cursor: Optional[str] = None
    if has_more and page_rows:
        last_r = page_rows[-1]
        next_cursor = encode_paged_batch_cursor(
            current_user.id,
            admin_view,
            sort_by,
            sort_order,
            last_r[31],
            last_r[7],
            int(last_r[8]),
            int(last_r[0]),
        )

    return PagedInventoryBatchesResponse(
        items=items,
        next_cursor=next_cursor,
        has_more=has_more,
        cursor_reset=cursor_reset,
        summary=summary,
    )


def list_all_batches_anonymized(db: Session, current_user: User) -> List[dict]:
    """Compatibilità `GET /shopping/inventory-batches` per APK `v15.9.15` con pool comune anonimizzato."""
    res = list_paged_batches(db, current_user, limit=10_000, admin_view=False)
    return [it.model_dump() for it in res.items]
