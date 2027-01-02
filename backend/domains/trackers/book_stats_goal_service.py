"""
Servizio Obiettivi Annuali Libri (`GET/PUT /trackers/books/goal`, Blocco 7C-BIS).

Stesso meccanismo dei valori predefiniti di Film e Serie TV, senza alcuna migrazione DB:
- `user_yearly_goals`: conserva i target salvati dall'utente per `'books'` e `'books_pages'`.
- Obiettivi predefiniti per tutti: **24 libri** e **7.200 pagine** all'anno.
- Chi ha già impostato un obiettivo lo conserva (con fallback sull'anno più recente `<= year`,
  identico a `users/repository.py`); se ha impostato solo uno dei due, l'altro usa il predefinito.
- Entrambi gli obiettivi esistono sempre (`mode = 'both'`, `is_configured = True`).
"""
from __future__ import annotations

from typing import Optional, Tuple

from sqlalchemy import Connection, and_, delete, select
from sqlalchemy.orm import Session

from backend.domains.trackers.book_stats_schemas import (
    BookGoalModeLiteral,
    BookGoalStatusLiteral,
    BookYearlyGoalResponse,
    BookYearlyGoalUpdateRequest,
)
from backend.domains.users.models import UserYearlyGoal

GOAL_KEY_BOOKS = "books"
GOAL_KEY_PAGES = "books_pages"
DEFAULT_BOOKS_YEARLY_GOAL = 24
DEFAULT_BOOK_PAGES_YEARLY_GOAL = 7200


def fetch_raw_book_goals_for_year(
    conn: Connection, user_id: int, year: int
) -> Tuple[BookGoalModeLiteral, int, int]:
    """
    Legge in 1 sola query SQL Core `('both', books_target, pages_target)` per l'anno richiesto:
    - usa il valore salvato più recente con `year <= target_year` (identico a Film e Serie TV);
    - se assente, applica i valori predefiniti `24` libri e `7200` pagine.
    """
    rows = conn.execute(
        select(
            UserYearlyGoal.tracker_type,
            UserYearlyGoal.year,
            UserYearlyGoal.goal_value,
        )
        .select_from(UserYearlyGoal)
        .where(
            UserYearlyGoal.user_id == user_id,
            UserYearlyGoal.year <= year,
            UserYearlyGoal.tracker_type.in_((GOAL_KEY_BOOKS, GOAL_KEY_PAGES)),
        )
        .order_by(UserYearlyGoal.year.desc())
    ).all()

    by_type: dict[str, int] = {}
    for tracker_type, _yr, goal_value in rows:
        key = str(tracker_type)
        if key not in by_type and goal_value is not None and int(goal_value) > 0:
            by_type[key] = int(goal_value)

    books_target = by_type.get(GOAL_KEY_BOOKS, DEFAULT_BOOKS_YEARLY_GOAL)
    pages_target = by_type.get(GOAL_KEY_PAGES, DEFAULT_BOOK_PAGES_YEARLY_GOAL)
    return "both", books_target, pages_target


def build_book_yearly_goal_response(
    *,
    year: int,
    mode: BookGoalModeLiteral = "both",
    books_target: Optional[int],
    pages_target: Optional[int],
    books_current: int,
    pages_current: int,
) -> BookYearlyGoalResponse:
    del mode  # Entrambi gli obiettivi esistono sempre (Blocco 7C-BIS)
    b_tgt = int(books_target) if (books_target is not None and books_target > 0) else DEFAULT_BOOKS_YEARLY_GOAL
    p_tgt = int(pages_target) if (pages_target is not None and pages_target > 0) else DEFAULT_BOOK_PAGES_YEARLY_GOAL
    b_cur = max(0, int(books_current))
    p_cur = max(0, int(pages_current))

    b_pct = round((b_cur / b_tgt) * 100.0, 1)
    b_rem = max(0, b_tgt - b_cur)
    b_exc = max(0, b_cur - b_tgt)

    p_pct = round((p_cur / p_tgt) * 100.0, 1)
    p_rem = max(0, p_tgt - p_cur)
    p_exc = max(0, p_cur - p_tgt)

    if b_cur >= b_tgt and p_cur >= p_tgt and (b_cur > b_tgt or p_cur > p_tgt):
        goal_status: BookGoalStatusLiteral = "exceeded"
    elif b_cur >= b_tgt and p_cur >= p_tgt:
        goal_status = "completed"
    else:
        goal_status = "in_progress"

    return BookYearlyGoalResponse(
        year=year,
        mode="both",
        books_target=b_tgt,
        books_current=b_cur,
        books_percentage=b_pct,
        books_remaining=b_rem,
        books_exceeded_by=b_exc,
        pages_target=p_tgt,
        pages_current=p_cur,
        pages_percentage=p_pct,
        pages_remaining=p_rem,
        pages_exceeded_by=p_exc,
        is_configured=True,
        status=goal_status,
    )


def _upsert_goal_row_sync(
    db: Session, *, user_id: int, year: int, tracker_type: str, value: int
) -> None:
    existing = db.execute(
        select(UserYearlyGoal).where(
            UserYearlyGoal.user_id == user_id,
            UserYearlyGoal.year == year,
            UserYearlyGoal.tracker_type == tracker_type,
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.goal_value = int(value)
    else:
        db.add(
            UserYearlyGoal(
                user_id=user_id,
                year=year,
                tracker_type=tracker_type,
                goal_value=int(value),
            )
        )


def _delete_goal_row_sync(db: Session, *, user_id: int, year: int, tracker_type: str) -> None:
    db.execute(
        delete(UserYearlyGoal).where(
            and_(
                UserYearlyGoal.user_id == user_id,
                UserYearlyGoal.year == year,
                UserYearlyGoal.tracker_type == tracker_type,
            )
        )
    )


def upsert_book_yearly_goal_sync(
    db: Session,
    *,
    user_id: int,
    payload: BookYearlyGoalUpdateRequest,
    books_current: int,
    pages_current: int,
) -> BookYearlyGoalResponse:
    """Aggiorna obiettivo libri e/o pagine per l'anno scelto senza cancellare l'altro target."""
    if payload.clear_books_target:
        _delete_goal_row_sync(db, user_id=user_id, year=payload.year, tracker_type=GOAL_KEY_BOOKS)
    elif payload.books_target is not None:
        _upsert_goal_row_sync(
            db,
            user_id=user_id,
            year=payload.year,
            tracker_type=GOAL_KEY_BOOKS,
            value=payload.books_target,
        )

    if payload.clear_pages_target:
        _delete_goal_row_sync(db, user_id=user_id, year=payload.year, tracker_type=GOAL_KEY_PAGES)
    elif payload.pages_target is not None:
        _upsert_goal_row_sync(
            db,
            user_id=user_id,
            year=payload.year,
            tracker_type=GOAL_KEY_PAGES,
            value=payload.pages_target,
        )

    db.commit()
    mode, b_tgt, p_tgt = fetch_raw_book_goals_for_year(db.connection(), user_id, payload.year)
    return build_book_yearly_goal_response(
        year=payload.year,
        mode=mode,
        books_target=b_tgt,
        pages_target=p_tgt,
        books_current=books_current,
        pages_current=pages_current,
    )
