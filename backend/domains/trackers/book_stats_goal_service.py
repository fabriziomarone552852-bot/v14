"""
Servizio Obiettivi Annuali Libri (`GET/PUT /trackers/books/goal`, Blocco 5 / rifinitura Blocco 6).

Separazione pulita senza alcuna modifica allo schema DB:
- `user_yearly_goals`: conserva SOLO i valori target numerici annuali:
  - `tracker_type = 'books'` -> obiettivo numero libri per quell'anno (compatibile con `/users/me/yearly-goals/books`)
  - `tracker_type = 'books_pages'` -> obiettivo pagine per quell'anno
- `users.module_preferences["books_goal_mode"]`: conserva la preferenza di modalità scelta dall'utente
  (`'books'`, `'pages'` o `'both'`; default `'books'`).

Garanzie:
- Un obiettivo distinto per ogni anno (nessuna ereditarietà silenziosa che falsi "0 su 0").
- Cambiare modalità non cancella mai i valori dell'altra modalità.
- Superare l'obiettivo è permesso e mostra sempre valore reale e percentuale reale (> 100%).
- Nessun obiettivo impostato -> `status = 'not_set'`, `is_configured = False`, `*_target = None` (mai `0 su 0`).
"""
from __future__ import annotations

from typing import Optional, Tuple

from sqlalchemy import Connection, and_, delete, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from backend.domains.trackers.book_stats_schemas import (
    BookGoalModeLiteral,
    BookGoalStatusLiteral,
    BookYearlyGoalResponse,
    BookYearlyGoalUpdateRequest,
)
from backend.domains.users.models import User, UserYearlyGoal

GOAL_KEY_BOOKS = "books"
GOAL_KEY_PAGES = "books_pages"
PREF_KEY_GOAL_MODE = "books_goal_mode"
_VALID_GOAL_MODES = ("books", "pages", "both")


def _extract_goal_mode_from_prefs(prefs: object) -> BookGoalModeLiteral:
    if isinstance(prefs, dict):
        raw = prefs.get(PREF_KEY_GOAL_MODE)
        if raw in _VALID_GOAL_MODES:
            return raw  # type: ignore[return-value]
    return "books"


def fetch_raw_book_goals_for_year(
    conn: Connection, user_id: int, year: int
) -> Tuple[BookGoalModeLiteral, Optional[int], Optional[int]]:
    """
    Legge in 1 sola query SQL Core `(mode, books_target, pages_target)` per l'anno esatto:
    - `mode` da `users.module_preferences.books_goal_mode` (default `'books'`);
    - `books_target` e `pages_target` da `user_yearly_goals` (`'books'` e `'books_pages'`).
    """
    rows = conn.execute(
        select(
            User.module_preferences,
            UserYearlyGoal.tracker_type,
            UserYearlyGoal.goal_value,
        )
        .select_from(User)
        .outerjoin(
            UserYearlyGoal,
            and_(
                UserYearlyGoal.user_id == User.id,
                UserYearlyGoal.year == year,
                UserYearlyGoal.tracker_type.in_((GOAL_KEY_BOOKS, GOAL_KEY_PAGES)),
            ),
        )
        .where(User.id == user_id)
    ).all()

    mode: BookGoalModeLiteral = "books"
    by_type: dict[str, int] = {}
    for prefs, tracker_type, goal_value in rows:
        mode = _extract_goal_mode_from_prefs(prefs)
        if tracker_type is not None and goal_value is not None:
            by_type[str(tracker_type)] = int(goal_value)

    b_raw = by_type.get(GOAL_KEY_BOOKS)
    p_raw = by_type.get(GOAL_KEY_PAGES)
    books_target = b_raw if (b_raw is not None and b_raw > 0) else None
    pages_target = p_raw if (p_raw is not None and p_raw > 0) else None
    return mode, books_target, pages_target


def build_book_yearly_goal_response(
    *,
    year: int,
    mode: BookGoalModeLiteral,
    books_target: Optional[int],
    pages_target: Optional[int],
    books_current: int,
    pages_current: int,
) -> BookYearlyGoalResponse:
    b_cur = max(0, int(books_current))
    p_cur = max(0, int(pages_current))

    b_pct = round((b_cur / books_target) * 100.0, 1) if (books_target and books_target > 0) else None
    b_rem = max(0, books_target - b_cur) if (books_target and books_target > 0) else None
    b_exc = max(0, b_cur - books_target) if (books_target and books_target > 0) else 0

    p_pct = round((p_cur / pages_target) * 100.0, 1) if (pages_target and pages_target > 0) else None
    p_rem = max(0, pages_target - p_cur) if (pages_target and pages_target > 0) else None
    p_exc = max(0, p_cur - pages_target) if (pages_target and pages_target > 0) else 0

    active_pairs = []
    if mode in ("books", "both") and books_target is not None:
        active_pairs.append((b_cur, books_target))
    if mode in ("pages", "both") and pages_target is not None:
        active_pairs.append((p_cur, pages_target))

    is_configured = len(active_pairs) > 0
    if not is_configured:
        goal_status: BookGoalStatusLiteral = "not_set"
    elif all(cur > tgt for cur, tgt in active_pairs) or (
        all(cur >= tgt for cur, tgt in active_pairs) and any(cur > tgt for cur, tgt in active_pairs)
    ):
        goal_status = "exceeded"
    elif all(cur >= tgt for cur, tgt in active_pairs):
        goal_status = "completed"
    else:
        goal_status = "in_progress"

    return BookYearlyGoalResponse(
        year=year,
        mode=mode,
        books_target=books_target,
        books_current=b_cur,
        books_percentage=b_pct,
        books_remaining=b_rem,
        books_exceeded_by=b_exc,
        pages_target=pages_target,
        pages_current=p_cur,
        pages_percentage=p_pct,
        pages_remaining=p_rem,
        pages_exceeded_by=p_exc,
        is_configured=is_configured,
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
    """
    Aggiorna modalità (in `users.module_preferences.books_goal_mode`) e/o target annuale Libri
    (in `user_yearly_goals`, solo `'books'` e `'books_pages'`) senza cancellare i valori dell'altra modalità.
    """
    if payload.mode is not None:
        user = db.get(User, user_id)
        if user is not None:
            prefs = dict(user.module_preferences or {})
            prefs[PREF_KEY_GOAL_MODE] = payload.mode
            user.module_preferences = prefs
            flag_modified(user, "module_preferences")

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
