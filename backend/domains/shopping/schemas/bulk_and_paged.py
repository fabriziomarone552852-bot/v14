"""
Schemi Pydantic per paginazione a cursore storico scontrini, riepiloghi prezzi 1:1
e azioni multiple atomiche/per-differenza sugli articoli spesa (`v15.9.17`, `PERF-003`).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import List, Literal, Optional

from pydantic import Field

from backend.core.schemas import ORMBaseModel, StrictBaseModel
from .lists import ShoppingListItemResponse

BatchSortField = Literal[
    "purchaseDate",
    "productName",
    "purchasePrice",
    "unitPrice",
    "quantityPurchased",
    "id",
]
SortOrder = Literal["asc", "desc"]
BulkSkipReason = Literal["already_open_in_target", "duplicate_in_selection"]


def _coerce_date_str(value: object) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


class PagedBatchItemResponse(ORMBaseModel):
    """Singolo scontrino/lotto restituito da `/shopping/inventory-batches/paged`."""

    id: int
    product_id: Optional[int] = None
    product_name: Optional[str] = None
    brand_id: Optional[int] = None
    brand_name: Optional[str] = None
    purchase_date: str
    quantity_purchased: Decimal
    purchase_price: Decimal
    unit_price: Optional[Decimal] = None
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    unit_id: Optional[int] = None
    unit_name: Optional[str] = None
    shopping_list_id: Optional[int] = None
    list_name: Optional[str] = None
    list_item_id: Optional[int] = None
    created_by_user_id: Optional[int] = None
    purchased_by_user_id: Optional[int] = None
    is_seed: Optional[bool] = False
    is_own: bool = False
    is_accessible: bool = False
    can_manage: bool = False
    notes: Optional[str] = None
    is_notes_masked: bool = False
    is_on_sale: bool = False


class InventoryBatchesSummaryResponse(ORMBaseModel):
    """Totali calcolati dal server su tutto lo storico filtrato (`total_amount` solo personale fuori da `admin_view`)."""

    total_count: int
    personal_count: int = 0
    unfiltered_total_count: int
    total_amount: Decimal
    anomalies_count: int
    offers_count: int


class PagedInventoryBatchesResponse(ORMBaseModel):
    """Pagina a cursore dello storico scontrini con totali lato server."""

    items: List[PagedBatchItemResponse]
    next_cursor: Optional[str] = None
    has_more: bool = False
    cursor_reset: bool = False
    summary: InventoryBatchesSummaryResponse


class ProductPriceSummaryItemResponse(ORMBaseModel):
    """Riepilogo prezzi 1:1 per singolo prodotto nella tab Storico Prezzi."""

    product_id: int
    product_name: str
    batch_count: int
    personal_batch_count: int = 0
    lowest_price: Optional[Decimal] = None
    lowest_supplier: Optional[str] = None
    lowest_date: Optional[str] = None
    avg_price: Optional[Decimal] = None
    latest_price: Optional[Decimal] = None
    latest_supplier: Optional[str] = None
    latest_date: Optional[str] = None
    latest_brand_name: Optional[str] = None
    unit_name: Optional[str] = None


class ShoppingItemsBulkDeleteRequest(StrictBaseModel):
    """Eliminazione multipla atomica e idempotente di articoli spesa."""

    item_ids: List[int] = Field(..., min_length=1, max_length=500)
    shopping_list_id: Optional[int] = None
    client_operation_id: Optional[str] = Field(None, max_length=128)


class ShoppingItemsBulkDeleteResponse(ORMBaseModel):
    """Esito dell'eliminazione multipla."""

    deleted_ids: List[int]
    already_deleted_ids: List[int] = Field(default_factory=list)
    deleted_count: int


class ShoppingItemsBulkMoveOrCopyRequest(StrictBaseModel):
    """Spostamento o copia multipla per differenza verso una lista di destinazione."""

    source_list_id: Optional[int] = None
    target_list_id: int
    item_ids: List[int] = Field(..., min_length=1, max_length=500)
    client_operation_id: Optional[str] = Field(None, max_length=128)


class BulkSkippedItemResponse(ORMBaseModel):
    """Articolo saltato durante `bulk-move` o `bulk-copy` per differenza."""

    source_item_id: int
    product_name: str
    name_normalized: str
    reason: BulkSkipReason


class ShoppingItemsBulkMoveOrCopyResponse(ORMBaseModel):
    """Risposta canonica di `bulk-move` e `bulk-copy` per differenza."""

    action: Literal["move", "copy"]
    target_list_id: int
    processed_items: List[ShoppingListItemResponse]
    processed_ids: List[int]
    skipped_items: List[BulkSkippedItemResponse]
    processed_count: int
    skipped_count: int
