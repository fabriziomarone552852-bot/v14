"""
Sub-router per gli endpoint scalabili della Spesa (`v15.9.17`, `PERF-003`):
- `GET /shopping/inventory-batches/paged`
- `GET /shopping/products/price-summaries`
- `GET /shopping/products/{product_id}/inventory-batches`
- `GET /shopping/products/{product_id}/price-insights`
- `POST /shopping/items/bulk-delete`
- `POST /shopping/items/bulk-move`
- `POST /shopping/items/bulk-copy`
"""
from __future__ import annotations

from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.core import deps
from backend.domains.shopping import (
    bulk_items_service,
    paged_batches_service,
    price_summary_service,
    product_price_detail_service,
)
from backend.domains.shopping.schemas.bulk_and_paged import (
    BatchSortField,
    PagedBatchItemResponse,
    PagedInventoryBatchesResponse,
    ProductPriceSummaryItemResponse,
    ShoppingItemsBulkDeleteRequest,
    ShoppingItemsBulkDeleteResponse,
    ShoppingItemsBulkMoveOrCopyRequest,
    ShoppingItemsBulkMoveOrCopyResponse,
    SortOrder,
)
from backend.domains.shopping.schemas.product_insights import (
    ProductPriceInsightsResponse,
    ProductPriceInsightsScope,
)
from backend.domains.users.models import User

router = APIRouter(tags=["shopping"])


@router.get(
    "/inventory-batches/paged",
    response_model=PagedInventoryBatchesResponse,
)
def get_paged_inventory_batches(
    cursor: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=250),
    sort_by: BatchSortField = Query("purchaseDate"),
    sort_order: SortOrder = Query("desc"),
    search: Optional[str] = Query(None, max_length=255),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    today_rome: bool = Query(False),
    supplier_id: Optional[int] = Query(None),
    brand_id: Optional[int] = Query(None),
    product_id: Optional[int] = Query(None),
    only_offers: bool = Query(False),
    only_anomalies: bool = Query(False),
    only_personal: bool = Query(False),
    admin_view: bool = Query(False),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_app_user),
) -> PagedInventoryBatchesResponse:
    return paged_batches_service.list_paged_batches(
        db,
        current_user,
        cursor=cursor,
        limit=limit,
        sort_by=sort_by,
        sort_order=sort_order,
        search=search,
        start_date=start_date,
        end_date=end_date,
        today_rome=today_rome,
        supplier_id=supplier_id,
        brand_id=brand_id,
        product_id=product_id,
        only_offers=only_offers,
        only_anomalies=only_anomalies,
        only_personal=only_personal,
        admin_view=admin_view,
    )


@router.get(
    "/products/price-summaries",
    response_model=List[ProductPriceSummaryItemResponse],
)
def get_product_price_summaries(
    min_date: Optional[date] = Query(None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_app_user),
) -> List[ProductPriceSummaryItemResponse]:
    return price_summary_service.list_product_price_summaries(
        db,
        current_user,
        min_date=min_date,
    )


@router.get(
    "/products/{product_id}/inventory-batches",
    response_model=List[PagedBatchItemResponse],
)
def get_product_inventory_batches(
    product_id: int,
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_app_user),
) -> List[PagedBatchItemResponse]:
    res = paged_batches_service.list_paged_batches(
        db,
        current_user,
        product_id=product_id,
        only_personal=True,
        limit=limit,
        sort_by="purchaseDate",
        sort_order="desc",
    )
    return res.items


@router.get(
    "/products/{product_id}/price-insights",
    response_model=ProductPriceInsightsResponse,
)
def get_product_price_insights(
    product_id: int,
    scope: ProductPriceInsightsScope = Query("personal"),
    search: Optional[str] = Query(None, max_length=255),
    brand_key: Optional[str] = Query(None, max_length=128),
    cursor: Optional[str] = Query(None),
    limit: int = Query(40, ge=1, le=200),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_app_user),
) -> ProductPriceInsightsResponse:
    return product_price_detail_service.get_product_price_insights(
        db,
        current_user,
        product_id,
        scope=scope,
        search=search,
        brand_key=brand_key,
        cursor=cursor,
        limit=limit,
    )


@router.post(
    "/items/bulk-delete",
    response_model=ShoppingItemsBulkDeleteResponse,
)
def bulk_delete_shopping_items(
    payload: ShoppingItemsBulkDeleteRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_app_user),
) -> ShoppingItemsBulkDeleteResponse:
    return bulk_items_service.bulk_delete_items(db, current_user, payload)


@router.post(
    "/items/bulk-move",
    response_model=ShoppingItemsBulkMoveOrCopyResponse,
)
def bulk_move_shopping_items(
    payload: ShoppingItemsBulkMoveOrCopyRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_app_user),
) -> ShoppingItemsBulkMoveOrCopyResponse:
    return bulk_items_service.bulk_move_or_copy_items(
        db,
        current_user,
        payload,
        action="move",
    )


@router.post(
    "/items/bulk-copy",
    response_model=ShoppingItemsBulkMoveOrCopyResponse,
)
def bulk_copy_shopping_items(
    payload: ShoppingItemsBulkMoveOrCopyRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_app_user),
) -> ShoppingItemsBulkMoveOrCopyResponse:
    return bulk_items_service.bulk_move_or_copy_items(
        db,
        current_user,
        payload,
        action="copy",
    )
