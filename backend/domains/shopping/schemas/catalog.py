"""
Schemas for canonical shopping products, product-brand links and suppliers/brands.
"""
from datetime import datetime, date
from decimal import Decimal
from typing import List, Literal, Optional
from pydantic import Field, field_validator, model_validator
from backend.core.schemas import ORMBaseModel, StrictBaseModel


class ShoppingSupplierSummary(ORMBaseModel):
    id: int
    name_normalized: str
    type_code: int


# ------------------------------------------------------------------ ProductBrand (tabella ponte)

class ShoppingProductBrandCreate(StrictBaseModel):
    """Crea o aggiorna un legame prodotto-brand e il giudizio personale dell'utente corrente."""
    brand_id: int
    notes: Optional[str] = Field(None, max_length=1000)
    sentiment: Optional[Literal["positive", "negative", "neutral"]] = None
    comment: Optional[str] = Field(None, max_length=1000)


class ShoppingProductBrandUpdate(StrictBaseModel):
    notes: Optional[str] = Field(None, max_length=1000)
    sentiment: Optional[Literal["positive", "negative", "neutral"]] = None
    comment: Optional[str] = Field(None, max_length=1000)


class ShoppingProductBrandResponse(ORMBaseModel):
    id: int
    product_id: int
    brand_id: int
    notes: Optional[str] = None
    sentiment: Optional[Literal["positive", "negative", "neutral"]] = None
    comment: Optional[str] = None
    brand: Optional[ShoppingSupplierSummary] = None
    last_price: Optional[Decimal] = None
    last_supplier_name: Optional[str] = None
    last_purchase_date: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    @model_validator(mode="before")
    @classmethod
    def _extract_personal_judgment_only(cls, data: object) -> object:
        """Fail-closed: per oggetti ORM legge solo il giudizio personale transitorio, mai `pb.notes`."""
        if isinstance(data, dict):
            return data
        return {
            "id": getattr(data, "id"),
            "product_id": getattr(data, "product_id"),
            "brand_id": getattr(data, "brand_id"),
            "notes": getattr(data, "user_brand_notes", None),
            "sentiment": getattr(data, "user_brand_sentiment", None),
            "comment": getattr(data, "user_brand_comment", None),
            "brand": getattr(data, "brand", None),
            "last_price": getattr(data, "last_price", None),
            "last_supplier_name": getattr(data, "last_supplier_name", None),
            "last_purchase_date": getattr(data, "last_purchase_date", None),
            "created_at": getattr(data, "created_at"),
            "updated_at": getattr(data, "user_judgment_updated_at", None)
            or getattr(data, "updated_at", None),
        }

    @field_validator("last_purchase_date", mode="before")
    @classmethod
    def _coerce_pb_date(cls, value: object) -> Optional[str]:
        if value is None:
            return None
        return value.isoformat() if isinstance(value, date) else str(value)


# ------------------------------------------------------------------ Product

class ShoppingProductCreate(StrictBaseModel):
    name: str = Field(..., min_length=1, max_length=255)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Il nome del prodotto non può essere vuoto.")
        return value


class ShoppingProductUpdate(StrictBaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("Il nome del prodotto non può essere vuoto.")
        return value


class ShoppingProductResponse(ORMBaseModel):
    id: int
    name_normalized: str
    # Lista dei brand associati con le relative note e ultimi prezzi
    product_brands: List[ShoppingProductBrandResponse] = []
    last_purchase_price: Optional[Decimal] = None
    last_supplier_id: Optional[int] = None
    last_supplier_name: Optional[str] = None
    last_purchase_date: Optional[str] = None
    user_purchase_count: int = 0
    user_last_unit_price: Optional[Decimal] = None
    user_last_supplier_name: Optional[str] = None
    user_last_purchase_date: Optional[str] = None
    user_last_unit_name: Optional[str] = None
    global_batch_count: int = 0

    @field_validator("last_purchase_date", "user_last_purchase_date", mode="before")
    @classmethod
    def _coerce_prod_dates(cls, value: object) -> Optional[str]:
        if value is None:
            return None
        return value.isoformat() if isinstance(value, date) else str(value)
    created_by_user_id: int
    updated_by_user_id: Optional[int] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None


# ------------------------------------------------------------------ Supplier

class ShoppingSupplierCreate(StrictBaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    type_code: int = Field(1, ge=1, le=3, description="1=Fornitore, 2=Produttore/Brand, 3=Entrambi")
    status_id: Optional[int] = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Il nome del fornitore/brand non può essere vuoto.")
        return value


class ShoppingSupplierUpdate(StrictBaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    type_code: Optional[int] = Field(None, ge=1, le=3, description="1=Fornitore, 2=Produttore/Brand, 3=Entrambi")
    status_id: Optional[int] = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("Il nome del fornitore/brand non può essere vuoto.")
        return value


class ShoppingSupplierResponse(ORMBaseModel):
    id: int
    name_normalized: str
    type_code: int = 1
    status_id: int
    purchase_count: int = 0
    last_purchase_date: Optional[str] = None
    global_batch_count: int = 0

    @field_validator("last_purchase_date", mode="before")
    @classmethod
    def _coerce_sup_date(cls, value: object) -> Optional[str]:
        if value is None:
            return None
        return value.isoformat() if isinstance(value, date) else str(value)
    created_by_user_id: int
    updated_by_user_id: Optional[int] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None


# ------------------------------------------------------------------ Product Merge (Deduplicazione)

class ShoppingProductMergeRequest(StrictBaseModel):
    source_product_id: int = Field(..., description="ID del prodotto duplicato da eliminare")
    target_product_id: int = Field(..., description="ID del prodotto principale da mantenere")


class ShoppingProductMergeResponse(StrictBaseModel):
    source_product_id: int
    target_product_id: int
    target_product_name: str
    moved_batches_count: int
    moved_items_count: int
    message: str

