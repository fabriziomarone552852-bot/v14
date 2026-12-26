"""
Canonical product and supplier entities.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.database import Base

if TYPE_CHECKING:
    from backend.domains.config import ConfigCode
    from backend.domains.users.models import User
    from .inventory import InventoryBatch
    from .lists import ShoppingListItem


class ShoppingProduct(Base):
    """Canonical product entity used by shopping items and inventory batches.

    Catalogo asettico: un solo record per prodotto (es. una sola 'farina').
    Il legame con i brand/fornitori è gestito dalla tabella ponte ShoppingProductBrand.
    """

    __tablename__ = "shopping_products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    name_normalized: Mapped[str] = mapped_column(String(255), nullable=False, index=True, unique=True)

    created_by_user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    updated_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        onupdate=lambda: datetime.now(timezone.utc),
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_by_user: Mapped["User"] = relationship(
        "User",
        foreign_keys=[created_by_user_id],
        back_populates="shopping_products_created",
    )
    updated_by_user: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[updated_by_user_id],
        back_populates="shopping_products_updated",
    )

    # Relazione N:N con i brand tramite tabella ponte
    product_brands: Mapped[List["ShoppingProductBrand"]] = relationship(
        "ShoppingProductBrand",
        back_populates="product",
        cascade="all, delete-orphan",
    )

    list_items: Mapped[List["ShoppingListItem"]] = relationship(
        "ShoppingListItem",
        back_populates="product",
        passive_deletes="all",
    )
    inventory_batches: Mapped[List["InventoryBatch"]] = relationship(
        "InventoryBatch",
        back_populates="product",
        passive_deletes="all",
    )

    def __repr__(self) -> str:
        return f"<ShoppingProduct id={self.id} name_normalized={self.name_normalized!r}>"


class ShoppingProductBrand(Base):
    """Tabella ponte N:N tra prodotti canonici e brand/fornitori.

    Memorizza la relazione specifica prodotto-brand con note persistenti
    (es. 'ottimo', 'da non comprare più') che sopravvivono tra una lista e l'altra.
    Tracciato: id | product_id | brand_id | notes
    """

    __tablename__ = "shopping_product_brands"

    __table_args__ = (
        UniqueConstraint("product_id", "brand_id", name="uq_shopping_product_brands"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    product_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("shopping_products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    brand_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("shopping_suppliers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        onupdate=lambda: datetime.now(timezone.utc),
    )

    product: Mapped["ShoppingProduct"] = relationship(
        "ShoppingProduct",
        back_populates="product_brands",
    )
    brand: Mapped["ShoppingSupplier"] = relationship(
        "ShoppingSupplier",
        back_populates="product_brands",
    )

    def __repr__(self) -> str:
        return (
            f"<ShoppingProductBrand id={self.id} product_id={self.product_id} "
            f"brand_id={self.brand_id} notes={self.notes!r}>"
        )


class ShoppingUserBrandJudgment(Base):
    """Giudizio personale per utente su una marca di un prodotto (solo pollice + testo personale).

    Sostituisce la vecchia colonna globale `shopping_product_brands.notes` (conservata per
    compatibilita' Expand/Contract con i rollback ma non piu' letta ne' scritta).
    """

    __tablename__ = "shopping_user_brand_judgments"

    __table_args__ = (
        UniqueConstraint("user_id", "product_id", "brand_id", name="uq_shopping_user_brand_judgment"),
        CheckConstraint(
            "sentiment IN ('positive', 'negative', 'neutral')",
            name="ck_shopping_user_brand_judgments_sentiment",
        ),
        Index("ix_shopping_user_brand_judgments_user_product", "user_id", "product_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("shopping_products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    brand_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("shopping_suppliers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    sentiment: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="neutral",
        server_default="neutral",
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user: Mapped["User"] = relationship("User")
    product: Mapped["ShoppingProduct"] = relationship("ShoppingProduct")
    brand: Mapped["ShoppingSupplier"] = relationship("ShoppingSupplier")

    def __repr__(self) -> str:
        return (
            f"<ShoppingUserBrandJudgment id={self.id} user_id={self.user_id} "
            f"product_id={self.product_id} brand_id={self.brand_id} sentiment={self.sentiment!r}>"
        )


class ShoppingSupplier(Base):
    """Supplier or Brand entity used for inventory purchases and product branding."""

    __tablename__ = "shopping_suppliers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    name_normalized: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    # 1 = Fornitore / Punto vendita, 2 = Produttore / Brand, 3 = Entrambi (es. Private Label)
    type_code: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        index=True,
    )

    status_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("config_codes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    created_by_user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    updated_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        onupdate=lambda: datetime.now(timezone.utc),
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    status: Mapped["ConfigCode"] = relationship(
        "ConfigCode",
        foreign_keys=[status_id],
    )

    created_by_user: Mapped["User"] = relationship(
        "User",
        foreign_keys=[created_by_user_id],
        back_populates="shopping_suppliers_created",
    )
    updated_by_user: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[updated_by_user_id],
        back_populates="shopping_suppliers_updated",
    )

    inventory_batches: Mapped[List["InventoryBatch"]] = relationship(
        "InventoryBatch",
        foreign_keys="[InventoryBatch.supplier_id]",
        back_populates="supplier",
    )

    # Relazione verso la tabella ponte N:N
    product_brands: Mapped[List["ShoppingProductBrand"]] = relationship(
        "ShoppingProductBrand",
        back_populates="brand",
    )

    def __repr__(self) -> str:
        return f"<ShoppingSupplier id={self.id} name_normalized={self.name_normalized!r} type_code={self.type_code}>"
