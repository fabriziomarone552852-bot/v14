"""Business logic per la sincronizzazione giornaliera delle citazioni e CRUD personali."""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.domains.quotes import repository as repo
from backend.domains.quotes import schemas
from backend.domains.quotes.csv_loader import BaseQuoteEntry, load_base_quotes
from backend.domains.quotes.models import DailyQuoteSelection, UserQuote
from backend.domains.users.models import User

DEFAULT_PERSONAL_AUTHOR = "Personale"
GLOBAL_SCOPE_KEY = "global"


@dataclass(frozen=True)
class _PoolCandidate:
    source: str  # "base" | "personal"
    ref_id: str
    text: str
    author: str


def _normalize_personal_author(author: Optional[str]) -> str:
    cleaned = (author or "").strip()
    return cleaned if cleaned else DEFAULT_PERSONAL_AUTHOR


def _clean_optional_author_for_storage(author: Optional[str]) -> Optional[str]:
    cleaned = (author or "").strip()
    return cleaned if cleaned else None


def _user_scope_key(user_id: int) -> str:
    return f"user:{user_id}"


def _build_combined_pool(
    base_quotes: Tuple[BaseQuoteEntry, ...],
    personal_quotes: List[UserQuote],
) -> List[_PoolCandidate]:
    pool: List[_PoolCandidate] = [
        _PoolCandidate(
            source="base",
            ref_id=item.ref_id,
            text=item.text,
            author=item.author,
        )
        for item in base_quotes
    ]
    for pq in personal_quotes:
        pool.append(
            _PoolCandidate(
                source="personal",
                ref_id=str(pq.id),
                text=pq.text,
                author=_normalize_personal_author(pq.author),
            )
        )
    return pool


def _selection_to_daily_response(
    selection: DailyQuoteSelection,
    base_count: int,
    personal_count: int,
) -> schemas.DailyQuoteResponse:
    return schemas.DailyQuoteResponse(
        id=selection.id,
        text=selection.quote_text,
        author=selection.quote_author,
        quote_date=selection.quote_date,
        is_personal=(selection.quote_source == "personal"),
        base_count=base_count,
        personal_count=personal_count,
    )


def _to_personal_response(record: UserQuote) -> schemas.PersonalQuoteResponse:
    return schemas.PersonalQuoteResponse(
        id=record.id,
        text=record.text,
        author=record.author,
        display_author=_normalize_personal_author(record.author),
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _sync_existing_selection_if_needed(
    db: Session,
    existing: DailyQuoteSelection,
    base_map: Dict[str, BaseQuoteEntry],
    personal_map: Dict[str, UserQuote],
) -> Optional[DailyQuoteSelection]:
    """
    Verifica che la selezione già salvata per oggi punti ancora a una citazione esistente
    ed eventualmente aggiorna testo/autore se la sorgente è stata modificata.
    Restituisce None se la citazione personale collegata è stata eliminata.
    """
    if existing.quote_source == "personal":
        pq = personal_map.get(existing.quote_ref_id)
        if pq is None:
            db.delete(existing)
            db.commit()
            return None

        expected_author = _normalize_personal_author(pq.author)
        if existing.quote_text != pq.text or existing.quote_author != expected_author:
            existing.quote_text = pq.text
            existing.quote_author = expected_author
            db.commit()
            db.refresh(existing)
        return existing

    base_entry = base_map.get(existing.quote_ref_id)
    if base_entry is not None and (
        existing.quote_text != base_entry.text
        or existing.quote_author != base_entry.author
    ):
        existing.quote_text = base_entry.text
        existing.quote_author = base_entry.author
        db.commit()
        db.refresh(existing)
    return existing


def get_daily_quote(
    db: Session,
    current_user: User,
    target_date: date,
) -> schemas.DailyQuoteResponse:
    """
    Restituisce la citazione del giorno sincronizzata dal DB.
    - Utenti senza citazioni personali usano lo scope condiviso 'global'.
    - Utenti con almeno 1 citazione personale usano lo scope 'user:<id>'
      estraendo casualmente dal mazzo unito (quotes.csv + citazioni personali)
      senza ripetizioni; quando il mazzo finisce, lo storico dello scope viene svuotato.
    """
    base_quotes = load_base_quotes()
    personal_quotes = repo.list_user_quotes(db, current_user.id)

    base_count = len(base_quotes)
    personal_count = len(personal_quotes)
    scope_key = _user_scope_key(current_user.id) if personal_count > 0 else GLOBAL_SCOPE_KEY

    base_map = {q.ref_id: q for q in base_quotes}
    personal_map = {str(pq.id): pq for pq in personal_quotes}

    existing = repo.get_selection_for_date(db, scope_key, target_date)
    if existing is not None:
        synced = _sync_existing_selection_if_needed(db, existing, base_map, personal_map)
        if synced is not None:
            return _selection_to_daily_response(synced, base_count, personal_count)

    # Se l'utente ha appena iniziato a usare citazioni personali oggi ma per oggi
    # aveva già visto la citazione globale, la preserva fino a mezzanotte per stabilità.
    if scope_key != GLOBAL_SCOPE_KEY and repo.count_selections_for_scope(db, scope_key) == 0:
        global_today = repo.get_selection_for_date(db, GLOBAL_SCOPE_KEY, target_date)
        if global_today is not None:
            inherited = DailyQuoteSelection(
                scope_key=scope_key,
                quote_date=target_date,
                quote_source=global_today.quote_source,
                quote_ref_id=global_today.quote_ref_id,
                quote_text=global_today.quote_text,
                quote_author=global_today.quote_author,
            )
            db.add(inherited)
            try:
                db.commit()
                db.refresh(inherited)
                return _selection_to_daily_response(inherited, base_count, personal_count)
            except IntegrityError:
                db.rollback()
                reread = repo.get_selection_for_date(db, scope_key, target_date)
                if reread is not None:
                    return _selection_to_daily_response(reread, base_count, personal_count)

    pool = (
        _build_combined_pool(base_quotes, personal_quotes)
        if scope_key != GLOBAL_SCOPE_KEY
        else _build_combined_pool(base_quotes, [])
    )

    previous_selections = repo.list_selections_for_scope(db, scope_key)
    used_keys = {(s.quote_source, s.quote_ref_id) for s in previous_selections}
    candidates = [item for item in pool if (item.source, item.ref_id) not in used_keys]

    if not candidates:
        last_key = (
            (previous_selections[0].quote_source, previous_selections[0].quote_ref_id)
            if previous_selections
            else None
        )
        # Mazzo completato: svuota le selezioni precedenti per questo scope prima del nuovo ciclo
        repo.clear_selections_for_scope(db, scope_key)
        candidates = (
            [item for item in pool if (item.source, item.ref_id) != last_key]
            if len(pool) > 1 and last_key is not None
            else pool
        )
        if not candidates:
            candidates = pool

    selected = random.choice(candidates)
    new_selection = DailyQuoteSelection(
        scope_key=scope_key,
        quote_date=target_date,
        quote_source=selected.source,
        quote_ref_id=selected.ref_id,
        quote_text=selected.text,
        quote_author=selected.author,
    )
    db.add(new_selection)

    try:
        db.commit()
        db.refresh(new_selection)
        return _selection_to_daily_response(new_selection, base_count, personal_count)
    except IntegrityError:
        db.rollback()
        concurrent = repo.get_selection_for_date(db, scope_key, target_date)
        if concurrent is None:
            raise
        return _selection_to_daily_response(concurrent, base_count, personal_count)


def list_personal_quotes(
    db: Session, current_user: User
) -> schemas.PersonalQuotesOverviewResponse:
    base_quotes = load_base_quotes()
    items = repo.list_user_quotes(db, current_user.id)
    return schemas.PersonalQuotesOverviewResponse(
        items=[_to_personal_response(item) for item in items],
        base_items=[
            schemas.BaseQuoteResponse(
                ref_id=item.ref_id,
                text=item.text,
                author=item.author,
            )
            for item in base_quotes
        ],
        base_count=len(base_quotes),
        personal_count=len(items),
    )


def create_personal_quote(
    db: Session,
    current_user: User,
    payload: schemas.PersonalQuoteCreate,
) -> schemas.PersonalQuoteResponse:
    cleaned_text = payload.text.strip()
    if not cleaned_text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Il testo della citazione non può essere vuoto.",
        )

    cleaned_author = _clean_optional_author_for_storage(payload.author)
    record = repo.create_user_quote(
        db=db,
        user_id=current_user.id,
        text=cleaned_text,
        author=cleaned_author,
    )
    db.commit()
    db.refresh(record)
    return _to_personal_response(record)


def update_personal_quote(
    db: Session,
    current_user: User,
    quote_id: int,
    payload: schemas.PersonalQuoteUpdate,
) -> schemas.PersonalQuoteResponse:
    record = repo.get_user_quote_by_id(db, current_user.id, quote_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Citazione personale non trovata.",
        )

    fields_set = payload.model_fields_set
    if "text" in fields_set:
        cleaned_text = (payload.text or "").strip()
        if not cleaned_text:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Il testo della citazione non può essere vuoto.",
            )
        record.text = cleaned_text

    if "author" in fields_set:
        record.author = _clean_optional_author_for_storage(payload.author)

    record.updated_at = datetime.now(timezone.utc)
    repo.update_selections_for_personal_quote(
        db=db,
        user_id=current_user.id,
        quote_id=record.id,
        quote_text=record.text,
        quote_author=_normalize_personal_author(record.author),
    )

    db.commit()
    db.refresh(record)
    return _to_personal_response(record)


def delete_personal_quote(
    db: Session,
    current_user: User,
    quote_id: int,
) -> None:
    record = repo.get_user_quote_by_id(db, current_user.id, quote_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Citazione personale non trovata.",
        )

    repo.delete_selections_for_personal_quote(db, current_user.id, record.id)
    db.delete(record)
    db.commit()
