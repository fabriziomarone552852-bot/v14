"""
Schemas for shopping lists and items.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, ROUND_DOWN
from typing import List, Optional

from pydantic import Field, computed_field, field_validator, model_validator

from backend.core.schemas import ORMBaseModel, StrictBaseModel
from .inventory import InventoryBatchResponse


def _truncate_2_decimals(value: object) -> Decimal:
    dec = Decimal(str(value))
    return dec.quantize(Decimal("0.01"), rounding=ROUND_DOWN)


def _truncate_quantity(value: object) -> Decimal:
    dec = Decimal(str(value))
    return dec.quantize(Decimal("0.001"), rounding=ROUND_DOWN)


class ShoppingListCreate(StrictBaseModel):
    group_id: Optional[int] = None
    visibility_id: int
    status_id: Optional[int] = None
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    is_completed: Optional[bool] = False
    pin_status: Optional[str] = Field(None, max_length=2)
    is_default: Optional[bool] = False

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Il nome della lista non può essere vuoto.")
        return value

    @field_validator("pin_status")
    @classmethod
    def validate_pin_status(cls, value: Optional[str]) -> Optional[str]:
        if value is None or value == "":
            return None
        upper_val = value.strip().upper()
        if upper_val not in ("PN", "FV", "PF"):
            raise ValueError("pin_status deve essere 'PN' (pinnata), 'FV' (favorita), 'PF' (pinnata e favorita) oppure None.")
        return upper_val


class ShoppingListUpdate(StrictBaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    visibility_id: Optional[int] = None
    status_id: Optional[int] = None
    group_id: Optional[int] = None
    is_completed: Optional[bool] = None
    pin_status: Optional[str] = Field(None, max_length=2)
    is_default: Optional[bool] = None
    closed_at: Optional[datetime] = None
    archived_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None

    @field_validator("pin_status")
    @classmethod
    def validate_pin_status(cls, value: Optional[str]) -> Optional[str]:
        if value is None or value == "":
            return None
        upper_val = value.strip().upper()
        if upper_val not in ("PN", "FV", "PF"):
            raise ValueError("pin_status deve essere 'PN' (pinnata), 'FV' (favorita), 'PF' (pinnata e favorita) oppure None.")
        return upper_val


    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("Il nome della lista non può essere vuoto.")
        return value


class ShoppingListItemCreate(StrictBaseModel):
    shopping_list_id: int
    product_name: str = Field(..., min_length=1, max_length=255)
    brand_name: Optional[str] = Field(None, max_length=255)
    brand_id: Optional[int] = None
    quantity: Optional[Decimal] = Field(
        default=None,
        max_digits=12,
        decimal_places=3,
        ge=Decimal("0"),
    )
    unit_id: Optional[int] = None
    notes: Optional[str] = None
    brand_notes: Optional[str] = None

    @field_validator("product_name")
    @classmethod
    def validate_product_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Il nome del prodotto non può essere vuoto.")
        return value

    @field_validator("brand_name")
    @classmethod
    def normalize_brand_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value if value else None

    @field_validator("quantity", mode="before")
    @classmethod
    def truncate_quantity(cls, value: object) -> object:
        if value is None or value == "":
            return value
        return _truncate_quantity(value)


class ShoppingListItemUpdate(StrictBaseModel):
    shopping_list_id: Optional[int] = None
    product_name: Optional[str] = Field(None, min_length=1, max_length=255)
    brand_name: Optional[str] = Field(None, max_length=255)
    brand_id: Optional[int] = None
    quantity: Optional[Decimal] = Field(
        default=None,
        max_digits=12,
        decimal_places=3,
        ge=Decimal("0"),
    )
    unit_id: Optional[int] = None
    notes: Optional[str] = None
    brand_notes: Optional[str] = None
    is_purchased: Optional[bool] = None

    @field_validator("product_name")
    @classmethod
    def validate_product_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("Il nome del prodotto non può essere vuoto.")
        return value

    @field_validator("brand_name")
    @classmethod
    def normalize_brand_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value if value else None

    @field_validator("quantity", mode="before")
    @classmethod
    def truncate_quantity(cls, value: object) -> object:
        if value is None or value == "":
            return value
        return _truncate_quantity(value)


class _ShoppingSupplierLiteResponse(ORMBaseModel):
    id: int
    name_normalized: str


class _ShoppingProductBrandLiteResponse(ORMBaseModel):
    id: int
    product_id: int
    brand_id: int
    notes: Optional[str] = None
    brand: Optional[_ShoppingSupplierLiteResponse] = None

    @model_validator(mode="before")
    @classmethod
    def _extract_personal_judgment_only(cls, data: object) -> object:
        """Fail-closed: espone in `brand_notes` solo il giudizio personale dell'utente corrente."""
        if isinstance(data, dict):
            return data
        return {
            "id": getattr(data, "id"),
            "product_id": getattr(data, "product_id"),
            "brand_id": getattr(data, "brand_id"),
            "notes": getattr(data, "user_brand_notes", None),
            "brand": getattr(data, "brand", None),
        }


class _ShoppingProductLiteResponse(ORMBaseModel):
    id: int
    name_normalized: str
    brand_id: Optional[int] = None
    brand: Optional[_ShoppingSupplierLiteResponse] = None
    product_brands: List[_ShoppingProductBrandLiteResponse] = Field(default_factory=list)


class _ShoppingUnitLiteResponse(ORMBaseModel):
    id: int
    code_name: str


class ShoppingListItemResponse(ORMBaseModel):
    id: int
    shopping_list_id: int
    product_id: int
    name_normalized: str
    quantity: Optional[Decimal] = None
    unit_id: Optional[int] = None
    notes: Optional[str] = None
    is_purchased: bool
    created_by_user_id: int
    updated_by_user_id: Optional[int] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
    inventory_batches: List[InventoryBatchResponse] = Field(default_factory=list)

    # Relazioni ORM rese disponibili al modello Pydantic
    # ma escluse dalla serializzazione pubblica.
    product: Optional[_ShoppingProductLiteResponse] = Field(
        default=None,
        exclude=True,
    )
    unit: Optional[_ShoppingUnitLiteResponse] = Field(
        default=None,
        exclude=True,
    )

    @computed_field
    @property
    def product_name(self) -> str:
        return self.product.name_normalized if self.product else self.name_normalized

    @computed_field
    @property
    def brand_id(self) -> Optional[int]:
        if self.product and getattr(self.product, "product_brands", None):
            if self.name_normalized and "(" in self.name_normalized and ")" in self.name_normalized:
                candidate = self.name_normalized.split("(")[-1].split(")")[0].strip().lower()
                for pb in self.product.product_brands:
                    if getattr(pb, "brand", None) and pb.brand.name_normalized.lower() == candidate:
                        return pb.brand.id
            if len(self.product.product_brands) == 1:
                pb = self.product.product_brands[0]
                if getattr(pb, "brand", None):
                    return pb.brand.id
        return None

    @computed_field
    @property
    def brand_name(self) -> Optional[str]:
        if self.product and getattr(self.product, "product_brands", None):
            if self.name_normalized and "(" in self.name_normalized and ")" in self.name_normalized:
                candidate = self.name_normalized.split("(")[-1].split(")")[0].strip().lower()
                for pb in self.product.product_brands:
                    if getattr(pb, "brand", None) and pb.brand.name_normalized.lower() == candidate:
                        return pb.brand.name_normalized
            if len(self.product.product_brands) == 1:
                pb = self.product.product_brands[0]
                if getattr(pb, "brand", None):
                    return pb.brand.name_normalized
        return None

    @computed_field
    @property
    def brand_notes(self) -> Optional[str]:
        if self.product and getattr(self.product, "product_brands", None):
            target_bid = self.brand_id
            for pb in self.product.product_brands:
                if target_bid is not None:
                    if pb.brand_id == target_bid:
                        return pb.notes
                elif getattr(pb, "notes", None):
                    return pb.notes
        return None

    @computed_field
    @property
    def unit_name(self) -> Optional[str]:
        return self.unit.code_name if self.unit else None


class _ShoppingGroupLiteResponse(ORMBaseModel):
    id: int
    name: str


class ShoppingListResponse(ORMBaseModel):
    id: int
    owner_id: int
    group_id: Optional[int] = None
    visibility_id: int
    status_id: int
    name: str
    description: Optional[str] = None
    is_completed: bool = False
    pin_status: Optional[str] = None
    is_default: bool = False
    created_at: datetime
    updated_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    archived_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
    items: List[ShoppingListItemResponse] = Field(default_factory=list)

    group: Optional[_ShoppingGroupLiteResponse] = Field(
        default=None,
        exclude=True,
    )

    @computed_field
    @property
    def group_name(self) -> Optional[str]:
        return self.group.name if self.group else None



_ShoppingSupplierLiteResponse.model_rebuild()
_ShoppingProductLiteResponse.model_rebuild()
_ShoppingUnitLiteResponse.model_rebuild()
_ShoppingGroupLiteResponse.model_rebuild()
ShoppingListItemResponse.model_rebuild()
ShoppingListResponse.model_rebuild()
