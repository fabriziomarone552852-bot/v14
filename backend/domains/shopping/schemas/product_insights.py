"""
Schemi Pydantic per `GET /shopping/products/{product_id}/price-insights` (`v15.9.17`, `SHOPPING-004`):
- Riepilogo generale calcolato lato server su tutto lo storico del prodotto;
- Raggruppamento per Brand con `lowest_price`, `latest_price`, `avg_price` e `batch_count` su tutto lo storico;
- Pagina cronologica (o per singolo Brand) a cursore keyset cifrato con anonimizzazione `YYYY-MM` sugli acquisti altrui.
"""
from __future__ import annotations

from decimal import Decimal
from typing import List, Literal, Optional

from pydantic import Field

from backend.core.schemas import ORMBaseModel
from .bulk_and_paged import PagedBatchItemResponse

ProductPriceInsightsScope = Literal["personal", "community"]


class ProductPriceOverallSummaryResponse(ORMBaseModel):
    """Statistiche complessive sul prodotto calcolate lato server sull'intero storico filtrato."""

    product_id: int
    product_name: str
    scope: ProductPriceInsightsScope = "personal"
    total_batches: int
    unfiltered_total_batches: int
    personal_unfiltered_batches: int = 0
    community_unfiltered_batches: int = 0
    valid_price_count: int = 0
    personal_batches: int = 0
    brands_count: int = 0
    primary_unit: Optional[str] = None
    has_mixed_units: bool = False
    distinct_units: List[str] = Field(default_factory=list)
    lowest_price: Optional[Decimal] = None
    lowest_supplier: Optional[str] = None
    lowest_date: Optional[str] = None
    lowest_unit: Optional[str] = None
    avg_price: Optional[Decimal] = None
    latest_price: Optional[Decimal] = None
    latest_supplier: Optional[str] = None
    latest_date: Optional[str] = None
    latest_brand_name: Optional[str] = None
    latest_unit: Optional[str] = None


class ProductBrandPriceGroupResponse(ORMBaseModel):
    """Statistiche complete e anteprima rilevazioni per una singola marca del prodotto."""

    brand_key: str
    brand_id: Optional[int] = None
    brand_name: str
    is_unbranded: bool = False
    brand_notes: Optional[str] = None
    brand_sentiment: Optional[Literal["positive", "negative", "neutral"]] = None
    brand_comment: Optional[str] = None
    batch_count: int
    valid_price_count: int = 0
    personal_batch_count: int = 0
    primary_unit: Optional[str] = None
    has_mixed_units: bool = False
    distinct_units: List[str] = Field(default_factory=list)
    lowest_price: Optional[Decimal] = None
    lowest_supplier: Optional[str] = None
    lowest_date: Optional[str] = None
    lowest_unit: Optional[str] = None
    avg_price: Optional[Decimal] = None
    latest_price: Optional[Decimal] = None
    latest_supplier: Optional[str] = None
    latest_date: Optional[str] = None
    latest_unit: Optional[str] = None
    preview_batches: List[PagedBatchItemResponse] = Field(default_factory=list)
    has_more_batches: bool = False
    next_cursor: Optional[str] = None


class ProductChronologicalPageResponse(ORMBaseModel):
    """Pagina a cursore keyset cifrato delle rilevazioni cronologiche (o filtrate per `brand_key`)."""

    items: List[PagedBatchItemResponse] = Field(default_factory=list)
    next_cursor: Optional[str] = None
    has_more: bool = False
    cursor_reset: bool = False


class ProductPriceInsightsResponse(ORMBaseModel):
    """Payload unificato (`1` sola GET all'apertura del modale dettaglio prodotto)."""

    overall_summary: ProductPriceOverallSummaryResponse
    brands: List[ProductBrandPriceGroupResponse] = Field(default_factory=list)
    chronological_page: ProductChronologicalPageResponse
