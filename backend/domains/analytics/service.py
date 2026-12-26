"""Analytics domain service (`v15.9.17`, Blocco B2: pool comune con anonimizzazione date/ID sugli acquisti altrui)."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core import models
from backend.domains.shopping import ShoppingListItem, repository as shop_repo
from backend.domains.shopping.batches_query_core import (
    build_pool_batches_core,
    format_batch_date,
    month_floor_date,
    opaque_anon_batch_id,
)
from backend.domains.shopping.models.catalog import ShoppingProduct
from backend.domains.shopping.models.inventory import InventoryBatch


@dataclass(frozen=True)
class _AnalyticsBatchRow:
    batch_id: int
    supplier_id: Optional[int]
    supplier_name: Optional[str]
    raw_date: date
    eff_date: date
    is_accessible: bool
    purchase_price: Decimal
    quantity_purchased: Decimal
    is_on_sale: bool


@dataclass(frozen=True)
class SupplierPriceMetrics:
    supplier_id: int
    supplier_name: str
    last_batch: _AnalyticsBatchRow
    best_batch: _AnalyticsBatchRow
    avg_normal_price: Optional[Decimal]


def _get_item_accessible_or_raise(
    db: Session,
    shopping_list_item_id: int,
    user_id: int,
) -> ShoppingListItem:
    item = shop_repo.get_item_accessible(db, shopping_list_item_id, user_id)
    if not item:
        raw_exists = (
            db.query(ShoppingListItem.id)
            .filter(ShoppingListItem.id == shopping_list_item_id)
            .first()
        )
        if raw_exists:
            raise HTTPException(status_code=403, detail="Non autorizzato")
        raise HTTPException(status_code=404, detail="Item non trovato")
    return item


def _load_pool_batches_for_product(
    db: Session,
    product_id: int,
    viewer_id: int,
) -> List[_AnalyticsBatchRow]:
    prod_norm = db.scalar(
        select(ShoppingProduct.name_normalized).where(ShoppingProduct.id == product_id)
    )
    matching_ids = [product_id]
    if prod_norm:
        same_ids = [
            int(pid)
            for (pid,) in db.execute(
                select(ShoppingProduct.id).where(
                    ShoppingProduct.name_normalized == prod_norm,
                    ShoppingProduct.deleted_at.is_(None),
                )
            ).all()
        ]
        if same_ids:
            matching_ids = same_ids

    core = build_pool_batches_core(db, viewer_id)
    rows = db.execute(
        core.base_from.with_only_columns(
            InventoryBatch.id,
            InventoryBatch.supplier_id,
            core.sup.name_normalized,
            InventoryBatch.purchase_date,
            InventoryBatch.purchase_price,
            InventoryBatch.quantity_purchased,
            InventoryBatch.is_on_sale,
            core.is_accessible_expr,
        )
        .where(
            core.pool_cond,
            InventoryBatch.product_id.in_(matching_ids),
        )
    ).all()

    out: List[_AnalyticsBatchRow] = []
    for r in rows:
        raw_d: date = r[3]
        is_acc = bool(r[7])
        out.append(
            _AnalyticsBatchRow(
                batch_id=int(r[0]),
                supplier_id=r[1],
                supplier_name=r[2],
                raw_date=raw_d,
                eff_date=raw_d if is_acc else month_floor_date(raw_d),
                is_accessible=is_acc,
                purchase_price=r[4],
                quantity_purchased=r[5],
                is_on_sale=bool(r[6]),
            )
        )
    return out


def _group_metrics_by_supplier(
    batches: List[_AnalyticsBatchRow],
) -> List[SupplierPriceMetrics]:
    grouped: dict[int, List[_AnalyticsBatchRow]] = defaultdict(list)

    for batch in batches:
        if batch.supplier_id is None or not batch.supplier_name:
            continue
        grouped[int(batch.supplier_id)].append(batch)

    metrics: List[SupplierPriceMetrics] = []
    for supplier_id, supplier_batches in grouped.items():
        priced = [
            b for b in supplier_batches
            if b.purchase_price is not None and b.purchase_price > Decimal("0")
        ]
        if not priced:
            continue

        priced.sort(
            key=lambda b: (b.eff_date, 1 if b.is_accessible else 0, b.batch_id),
            reverse=True,
        )
        last_batch = priced[0]
        best_batch = min(
            priced,
            key=lambda b: (b.purchase_price, b.eff_date),
        )

        normal_batches = [b for b in priced if not b.is_on_sale]
        avg_normal_price: Optional[Decimal] = None
        if normal_batches:
            total = sum((b.purchase_price for b in normal_batches), Decimal("0"))
            avg_normal_price = total / Decimal(len(normal_batches))

        metrics.append(
            SupplierPriceMetrics(
                supplier_id=supplier_id,
                supplier_name=str(last_batch.supplier_name),
                last_batch=last_batch,
                best_batch=best_batch,
                avg_normal_price=avg_normal_price,
            )
        )

    metrics.sort(key=lambda m: m.supplier_name.lower())
    return metrics


def get_supplier_price_summaries(
    db: Session,
    current_user: models.User,
    shopping_list_item_id: int,
) -> list[dict]:
    item = _get_item_accessible_or_raise(db, shopping_list_item_id, current_user.id)
    batches = _load_pool_batches_for_product(db, item.product_id, current_user.id)
    metrics = _group_metrics_by_supplier(batches)

    return [
        {
            "supplier_id": metric.supplier_id,
            "supplier_name": metric.supplier_name,
            "last_price": metric.last_batch.purchase_price,
            "last_purchase_date": format_batch_date(
                metric.last_batch.raw_date,
                metric.last_batch.is_accessible,
            ),
            "best_price": metric.best_batch.purchase_price,
            "best_purchase_date": format_batch_date(
                metric.best_batch.raw_date,
                metric.best_batch.is_accessible,
            ),
            "avg_normal_price": metric.avg_normal_price,
            "is_last_price_on_sale": metric.last_batch.is_on_sale,
        }
        for metric in metrics
    ]


def get_price_history(
    db: Session,
    current_user: models.User,
    shopping_list_item_id: int,
) -> list[dict]:
    item = _get_item_accessible_or_raise(db, shopping_list_item_id, current_user.id)
    batches = _load_pool_batches_for_product(db, item.product_id, current_user.id)

    history = []
    ordered = sorted(
        batches,
        key=lambda b: (b.eff_date, 1 if b.is_accessible else 0, b.batch_id),
    )
    for batch in ordered:
        if not batch.purchase_price or batch.purchase_price <= Decimal("0"):
            continue
        pub_id = (
            batch.batch_id
            if batch.is_accessible
            else opaque_anon_batch_id(current_user.id, batch.batch_id)
        )
        fmt_date = format_batch_date(batch.raw_date, batch.is_accessible)
        history.append(
            {
                "id": pub_id,
                "batch_id": pub_id,
                "date": fmt_date,
                "purchase_date": fmt_date,
                "price": batch.purchase_price,
                "purchase_price": batch.purchase_price,
                "quantity_purchased": batch.quantity_purchased,
                "supplier_id": batch.supplier_id,
                "supplier_name": batch.supplier_name,
                "is_on_sale": batch.is_on_sale,
            }
        )
    return history
