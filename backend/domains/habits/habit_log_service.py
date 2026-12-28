"""Service per i log delle abitudini — regole di business (incremento/toggle/decremento/paginazione)."""
import base64
from datetime import date, datetime, timedelta
import logging
from typing import List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.domains.habits import habit_log_repository as repo
from backend.domains.habits import schemas
from backend.domains.habits.models import HabitLog, HabitPeriod
from backend.domains.users.models import User

logger = logging.getLogger(__name__)
ROME_TZ = ZoneInfo("Europe/Rome")


def _encode_cursor(data_riferimento: date, log_id: int) -> str:
    raw = f"{data_riferimento.isoformat()}|{int(log_id)}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(cursor: Optional[str]) -> Optional[Tuple[date, int]]:
    """Decodifica il cursore keyset; qualsiasi valore malformato riparte dalla prima pagina."""
    if not cursor or not cursor.strip():
        return None
    try:
        token = cursor.strip()
        padded = token + "=" * (-len(token) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        parts = decoded.split("|")
        if len(parts) != 2:
            return None
        parsed_date = date.fromisoformat(parts[0])
        parsed_id = int(parts[1])
        if parsed_id < 0:
            return None
        return parsed_date, parsed_id
    except Exception:
        logger.debug("Cursore /habit-log/page non valido ignorato: riparto dalla prima pagina.")
        return None


def _resolve_target_for_date(periods: Sequence[HabitPeriod], target_day: date) -> int:
    # Ordiniamo i periodi dal più recente al più vecchio come in get_active_period
    matched = [
        p
        for p in periods
        if p.data_inizio <= target_day and (p.data_fine is None or p.data_fine >= target_day)
    ]
    if matched:
        matched.sort(key=lambda p: (p.data_inizio, p.id), reverse=True)
        return max(1, int(matched[0].target))
    if periods:
        return max(1, int(periods[0].target))
    return 1


def compute_full_history_stats(
    periods: Sequence[HabitPeriod],
    date_counts: Sequence[Tuple[date, int]],
    *,
    today_rome: Optional[date] = None,
) -> schemas.HabitLogStatsSummary:
    """
    Calcola totali e streak sull'INTERO storico dell'abitudine (Precisazione 10):
    - `total_logs`: numero giorni con `count > 0`
    - `completed_days`: numero giorni con `count >= target` del periodo attivo
    - `longest_streak`: serie consecutiva più lunga (giorni adiacenti con `count > 0`)
    - `current_streak`: serie consecutiva attiva fino a oggi/ieri in `Europe/Rome`
    """
    positive_dates: list[date] = []
    seen_dates: set[date] = set()
    completed_days = 0

    for ref_day, count in date_counts:
        if count <= 0:
            continue
        if ref_day not in seen_dates:
            seen_dates.add(ref_day)
            positive_dates.append(ref_day)
            target = _resolve_target_for_date(periods, ref_day)
            if count >= target:
                completed_days += 1

    if not positive_dates:
        return schemas.HabitLogStatsSummary()

    positive_dates.sort()
    longest_streak = 1
    running = 1
    for i in range(1, len(positive_dates)):
        if (positive_dates[i] - positive_dates[i - 1]).days == 1:
            running += 1
            if running > longest_streak:
                longest_streak = running
        else:
            running = 1

    ref_today = today_rome or datetime.now(ROME_TZ).date()
    yesterday = ref_today - timedelta(days=1)
    anchor: Optional[date] = None
    if ref_today in seen_dates:
        anchor = ref_today
    elif yesterday in seen_dates:
        anchor = yesterday

    current_streak = 0
    if anchor is not None:
        cursor_day = anchor
        while cursor_day in seen_dates:
            current_streak += 1
            cursor_day -= timedelta(days=1)

    return schemas.HabitLogStatsSummary(
        total_logs=len(positive_dates),
        completed_days=completed_days,
        current_streak=current_streak,
        longest_streak=longest_streak,
    )


def _toggle_response(habit_id: int, data_riferimento: date, count: int, target: int) -> schemas.HabitLogToggleResponse:
    return schemas.HabitLogToggleResponse(
        habit_id=habit_id,
        data_riferimento=data_riferimento,
        count=count,
        target=target,
        completed=count >= target,
    )


def _require_active_period(db: Session, habit_id: int, data_rif: date, user_id: int):
    period = repo.get_active_period(db, habit_id, data_rif, user_id)
    if not period:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La habit non è attiva nella data indicata o non esiste.",
        )
    return period


def _increment(db: Session, habit_id: int, data_riferimento: date, user_id: int) -> schemas.HabitLogToggleResponse:
    period = _require_active_period(db, habit_id, data_riferimento, user_id)

    log = repo.get_log(db, habit_id, data_riferimento)
    if not log:
        log = HabitLog(habit_id=habit_id, data_riferimento=data_riferimento, count=1)
        repo.add(db, log)
        return _toggle_response(habit_id, log.data_riferimento, log.count, period.target)

    if log.count < period.target:
        log.count += 1
        repo.save(db, log)

    return _toggle_response(habit_id, log.data_riferimento, log.count, period.target)


def list_logs(
    db: Session,
    current_user: User,
    habit_id: Optional[int] = None,
    dal: Optional[date] = None,
    al: Optional[date] = None,
) -> List[HabitLog]:
    return repo.list_logs(db, current_user.id, habit_id, dal, al)


def list_logs_page(
    db: Session,
    current_user: User,
    habit_id: int,
    *,
    limit: int = 30,
    cursor: Optional[str] = None,
) -> schemas.HabitLogPageResponse:
    habit = repo.get_owned_habit_with_periods(db, habit_id, current_user.id)
    if not habit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Habit non trovata.")

    decoded = _decode_cursor(cursor)
    cursor_date = decoded[0] if decoded else None
    cursor_id = decoded[1] if decoded else None

    rows = repo.list_logs_page(
        db,
        habit_id,
        limit=limit,
        cursor_date=cursor_date,
        cursor_id=cursor_id,
    )
    has_more = len(rows) > limit
    page_items = rows[:limit]
    next_cursor = (
        _encode_cursor(page_items[-1].data_riferimento, page_items[-1].id)
        if has_more and page_items
        else None
    )

    all_date_counts = repo.list_log_dates_and_counts(db, habit_id)
    stats = compute_full_history_stats(habit.periods, all_date_counts)

    return schemas.HabitLogPageResponse(
        items=[schemas.HabitLogResponse.model_validate(item) for item in page_items],
        next_cursor=next_cursor,
        has_more=has_more,
        total_count=len(all_date_counts),
        stats=stats,
    )


def get_log_state(db: Session, current_user: User, habit_id: int, data_riferimento: date) -> schemas.HabitLogToggleResponse:
    period = _require_active_period(db, habit_id, data_riferimento, current_user.id)
    log = repo.get_log(db, habit_id, data_riferimento)
    count = log.count if log else 0
    return _toggle_response(habit_id, data_riferimento, count, period.target)


def increment(db: Session, current_user: User, habit_id: int, data_riferimento: date) -> schemas.HabitLogToggleResponse:
    return _increment(db, habit_id, data_riferimento, current_user.id)


def decrement(db: Session, current_user: User, habit_id: int, data_riferimento: date) -> schemas.HabitLogToggleResponse:
    period = _require_active_period(db, habit_id, data_riferimento, current_user.id)

    log = repo.get_log(db, habit_id, data_riferimento)
    if not log:
        return _toggle_response(habit_id, data_riferimento, 0, period.target)

    if log.count > 1:
        log.count -= 1
        repo.save(db, log)
        return _toggle_response(habit_id, log.data_riferimento, log.count, period.target)

    repo.delete(db, log)
    return _toggle_response(habit_id, data_riferimento, 0, period.target)


def delete_log(db: Session, current_user: User, habit_id: int, data_riferimento: date) -> None:
    log = repo.get_owned_log(db, habit_id, data_riferimento, current_user.id)
    if not log:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Habit log non trovato.")
    repo.delete(db, log)
