"""
Servizio dedicato ai giudizi personali sulle marche (`v15.9.18`, `PRIV-001`).

Regole non negoziabili:
- Ogni utente vede e modifica SOLO il proprio giudizio (`shopping_user_brand_judgments`)
  composto da pollice (`sentiment`: positive/negative/neutral) e testo personale (`notes`).
- La vecchia colonna globale `shopping_product_brands.notes` non viene mai letta ne' scritta
  (resta nel DB solo per compatibilita' Expand/Contract in caso di rollback).
- I giudizi personali vengono attaccati ai link ORM solo come attributi transitori
  (`user_brand_notes`, `user_brand_sentiment`, `user_brand_comment`) cosi' SQLAlchemy non puo'
  mai sovrascrivere accidentalmente la colonna legacy globale al commit.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.domains.shopping.brand_judgment_parser import (
    VALID_BRAND_SENTIMENTS,
    format_legacy_brand_notes,
    parse_legacy_brand_notes,
)
from backend.domains.shopping.models.catalog import (
    ShoppingProduct,
    ShoppingProductBrand,
    ShoppingUserBrandJudgment,
)
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem


@dataclass(frozen=True)
class BrandJudgmentDTO:
    sentiment: str
    notes: Optional[str]
    formatted_notes: Optional[str]
    updated_at: Optional[datetime]


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def make_judgment_dto(row: ShoppingUserBrandJudgment) -> BrandJudgmentDTO:
    return BrandJudgmentDTO(
        sentiment=row.sentiment,
        notes=row.notes,
        formatted_notes=format_legacy_brand_notes(row.sentiment, row.notes),
        updated_at=row.updated_at or row.created_at,
    )


def load_user_brand_judgments_by_products(
    db: Session,
    user_id: Optional[int],
    product_ids: Iterable[int],
) -> Dict[Tuple[int, int], BrandJudgmentDTO]:
    """Carica in 1 sola query indicizzata (`user_id`, `product_id`) tutti i giudizi personali."""
    if user_id is None:
        return {}
    pid_list = sorted({int(pid) for pid in product_ids if pid is not None})
    if not pid_list:
        return {}

    rows = db.execute(
        select(
            ShoppingUserBrandJudgment.product_id,
            ShoppingUserBrandJudgment.brand_id,
            ShoppingUserBrandJudgment.sentiment,
            ShoppingUserBrandJudgment.notes,
            ShoppingUserBrandJudgment.created_at,
            ShoppingUserBrandJudgment.updated_at,
        ).where(
            ShoppingUserBrandJudgment.user_id == user_id,
            ShoppingUserBrandJudgment.product_id.in_(pid_list),
        )
    ).all()

    result: Dict[Tuple[int, int], BrandJudgmentDTO] = {}
    for pid, bid, sentiment, notes, created_at, updated_at in rows:
        result[(int(pid), int(bid))] = BrandJudgmentDTO(
            sentiment=str(sentiment),
            notes=notes,
            formatted_notes=format_legacy_brand_notes(str(sentiment), notes),
            updated_at=updated_at or created_at,
        )
    return result


def apply_judgment_dto_to_link(
    link: ShoppingProductBrand,
    dto: Optional[BrandJudgmentDTO],
) -> None:
    """Applica il giudizio personale come attributi transitori senza mai toccare `link.notes`."""
    link.user_brand_notes = dto.formatted_notes if dto else None  # type: ignore[attr-defined]
    link.user_brand_sentiment = dto.sentiment if dto else None  # type: ignore[attr-defined]
    link.user_brand_comment = dto.notes if dto else None  # type: ignore[attr-defined]
    link.user_judgment_updated_at = dto.updated_at if dto else None  # type: ignore[attr-defined]


def attach_user_brand_judgments_to_products(
    db: Session,
    products: Iterable[ShoppingProduct],
    user_id: Optional[int],
) -> None:
    prod_list = [p for p in products if p is not None]
    if not prod_list:
        return
    judgments = load_user_brand_judgments_by_products(
        db,
        user_id,
        (p.id for p in prod_list),
    )
    for prod in prod_list:
        for pb in getattr(prod, "product_brands", None) or ():
            apply_judgment_dto_to_link(pb, judgments.get((prod.id, pb.brand_id)))


def attach_user_brand_judgments_to_items(
    db: Session,
    items: Iterable[ShoppingListItem],
    user_id: Optional[int],
) -> None:
    seen: Dict[int, ShoppingProduct] = {}
    for item in items:
        prod = getattr(item, "product", None)
        if prod is not None and prod.id not in seen:
            seen[prod.id] = prod
    if seen:
        attach_user_brand_judgments_to_products(db, seen.values(), user_id)


def attach_user_brand_judgments_to_lists(
    db: Session,
    lists: Iterable[ShoppingList],
    user_id: Optional[int],
) -> None:
    items: List[ShoppingListItem] = []
    for lst in lists:
        if lst is not None and getattr(lst, "items", None):
            items.extend(lst.items)
    if items:
        attach_user_brand_judgments_to_items(db, items, user_id)


def delete_user_brand_judgment(
    db: Session,
    *,
    user_id: int,
    product_id: int,
    brand_id: int,
) -> bool:
    existing = (
        db.query(ShoppingUserBrandJudgment)
        .filter(
            ShoppingUserBrandJudgment.user_id == user_id,
            ShoppingUserBrandJudgment.product_id == product_id,
            ShoppingUserBrandJudgment.brand_id == brand_id,
        )
        .first()
    )
    if existing is None:
        return False
    db.delete(existing)
    db.flush()
    return True


def upsert_user_brand_judgment(
    db: Session,
    *,
    user_id: int,
    product_id: int,
    brand_id: int,
    raw_notes: Optional[str] = None,
    sentiment: Optional[str] = None,
    comment: Optional[str] = None,
) -> Optional[ShoppingUserBrandJudgment]:
    """Inserisce, aggiorna o elimina (se svuotato) il giudizio personale dell'utente corrente."""
    resolved_sentiment: Optional[str]
    resolved_notes: Optional[str]

    if sentiment is not None:
        clean_sent = sentiment.strip().lower()
        if clean_sent not in VALID_BRAND_SENTIMENTS:
            raise ValueError(f"Sentiment non valido: {sentiment!r}")
        clean_comment = (comment or "").strip() or None
        if clean_sent == "neutral" and clean_comment is None:
            delete_user_brand_judgment(
                db, user_id=user_id, product_id=product_id, brand_id=brand_id
            )
            return None
        resolved_sentiment = clean_sent
        resolved_notes = clean_comment
    else:
        parsed = parse_legacy_brand_notes(raw_notes)
        if parsed is None:
            delete_user_brand_judgment(
                db, user_id=user_id, product_id=product_id, brand_id=brand_id
            )
            return None
        resolved_sentiment, resolved_notes = parsed

    now = _now_utc()
    existing = (
        db.query(ShoppingUserBrandJudgment)
        .filter(
            ShoppingUserBrandJudgment.user_id == user_id,
            ShoppingUserBrandJudgment.product_id == product_id,
            ShoppingUserBrandJudgment.brand_id == brand_id,
        )
        .first()
    )
    if existing is not None:
        existing.sentiment = resolved_sentiment
        existing.notes = resolved_notes
        existing.updated_at = now
        db.flush()
        return existing

    candidate = ShoppingUserBrandJudgment(
        user_id=user_id,
        product_id=product_id,
        brand_id=brand_id,
        sentiment=resolved_sentiment,
        notes=resolved_notes,
        created_at=now,
        updated_at=now,
    )
    try:
        with db.begin_nested():
            db.add(candidate)
            db.flush()
        return candidate
    except IntegrityError:
        existing = (
            db.query(ShoppingUserBrandJudgment)
            .filter(
                ShoppingUserBrandJudgment.user_id == user_id,
                ShoppingUserBrandJudgment.product_id == product_id,
                ShoppingUserBrandJudgment.brand_id == brand_id,
            )
            .first()
        )
        if existing is not None:
            existing.sentiment = resolved_sentiment
            existing.notes = resolved_notes
            existing.updated_at = now
            db.flush()
            return existing
        raise


def _row_ts(row: ShoppingUserBrandJudgment) -> datetime:
    ts = row.updated_at or row.created_at
    if ts is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    return ts if ts.tzinfo is not None else ts.replace(tzinfo=timezone.utc)


def merge_user_brand_judgments_for_products(
    db: Session,
    source_product_id: int,
    target_product_id: int,
) -> int:
    """Migra tutti i giudizi personali durante l'unione di due prodotti senza perderne nessuno."""
    source_rows = (
        db.query(ShoppingUserBrandJudgment)
        .filter(ShoppingUserBrandJudgment.product_id == source_product_id)
        .all()
    )
    if not source_rows:
        return 0

    target_rows = (
        db.query(ShoppingUserBrandJudgment)
        .filter(ShoppingUserBrandJudgment.product_id == target_product_id)
        .all()
    )
    target_by_key = {(r.user_id, r.brand_id): r for r in target_rows}

    migrated = 0
    for src in source_rows:
        tgt = target_by_key.get((src.user_id, src.brand_id))
        if tgt is None:
            src.product_id = target_product_id
            migrated += 1
        else:
            if _row_ts(src) > _row_ts(tgt):
                tgt.sentiment = src.sentiment
                tgt.notes = src.notes
                tgt.updated_at = src.updated_at or src.created_at
            db.delete(src)
            migrated += 1
    db.flush()
    return migrated


def merge_user_brand_judgments_for_brands(
    db: Session,
    source_brand_id: int,
    target_brand_id: int,
) -> int:
    """Migra tutti i giudizi personali durante l'eventuale unione di due marche senza perdite."""
    source_rows = (
        db.query(ShoppingUserBrandJudgment)
        .filter(ShoppingUserBrandJudgment.brand_id == source_brand_id)
        .all()
    )
    if not source_rows:
        return 0

    target_rows = (
        db.query(ShoppingUserBrandJudgment)
        .filter(ShoppingUserBrandJudgment.brand_id == target_brand_id)
        .all()
    )
    target_by_key = {(r.user_id, r.product_id): r for r in target_rows}

    migrated = 0
    for src in source_rows:
        tgt = target_by_key.get((src.user_id, src.product_id))
        if tgt is None:
            src.brand_id = target_brand_id
            migrated += 1
        else:
            if _row_ts(src) > _row_ts(tgt):
                tgt.sentiment = src.sentiment
                tgt.notes = src.notes
                tgt.updated_at = src.updated_at or src.created_at
            db.delete(src)
            migrated += 1
    db.flush()
    return migrated
