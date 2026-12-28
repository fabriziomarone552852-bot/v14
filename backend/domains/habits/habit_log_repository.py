"""Repository per i log delle abitudini (dominio Habits) — solo accesso dati."""
from datetime import date
from typing import List, Optional, Tuple

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, selectinload

from backend.domains.habits.models import Habit, HabitLog, HabitPeriod


def get_owned_habit_with_periods(db: Session, habit_id: int, user_id: int) -> Optional[Habit]:
    return (
        db.query(Habit)
        .options(selectinload(Habit.periods))
        .filter(Habit.id == habit_id, Habit.user_id == user_id)
        .first()
    )


def get_active_period(db: Session, habit_id: int, data_rif: date, user_id: int) -> Optional[HabitPeriod]:
    return (
        db.query(HabitPeriod)
        .join(Habit, Habit.id == HabitPeriod.habit_id)
        .filter(
            HabitPeriod.habit_id == habit_id,
            Habit.user_id == user_id,
            HabitPeriod.data_inizio <= data_rif,
            HabitPeriod.data_fine.is_(None) | (HabitPeriod.data_fine >= data_rif),
        )
        .order_by(HabitPeriod.data_inizio.desc())
        .first()
    )


def get_log(db: Session, habit_id: int, data_rif: date) -> Optional[HabitLog]:
    return (
        db.query(HabitLog)
        .filter(HabitLog.habit_id == habit_id, HabitLog.data_riferimento == data_rif)
        .first()
    )


def get_owned_log(db: Session, habit_id: int, data_rif: date, user_id: int) -> Optional[HabitLog]:
    return (
        db.query(HabitLog)
        .join(Habit, Habit.id == HabitLog.habit_id)
        .filter(
            HabitLog.habit_id == habit_id,
            HabitLog.data_riferimento == data_rif,
            Habit.user_id == user_id,
        )
        .first()
    )


def list_logs(
    db: Session,
    user_id: int,
    habit_id: Optional[int] = None,
    dal: Optional[date] = None,
    al: Optional[date] = None,
) -> List[HabitLog]:
    query = (
        db.query(HabitLog)
        .join(Habit, Habit.id == HabitLog.habit_id)
        .filter(Habit.user_id == user_id)
    )
    if habit_id is not None:
        query = query.filter(HabitLog.habit_id == habit_id)
    if dal is not None:
        query = query.filter(HabitLog.data_riferimento >= dal)
    if al is not None:
        query = query.filter(HabitLog.data_riferimento <= al)
    return query.order_by(HabitLog.data_riferimento.desc(), HabitLog.id.desc()).all()


def list_logs_page(
    db: Session,
    habit_id: int,
    *,
    limit: int = 30,
    cursor_date: Optional[date] = None,
    cursor_id: Optional[int] = None,
) -> List[HabitLog]:
    """
    Carica una pagina keyset (`(data_riferimento DESC, id DESC)`) di `HabitLog`
    sfruttando l'indice esistente `idx_habit_log_habit_date` (zero OFFSET).
    Ritorna al massimo `limit + 1` righe per rilevare `has_more` in O(1).
    """
    query = db.query(HabitLog).filter(HabitLog.habit_id == habit_id)
    if cursor_date is not None and cursor_id is not None:
        query = query.filter(
            or_(
                HabitLog.data_riferimento < cursor_date,
                and_(
                    HabitLog.data_riferimento == cursor_date,
                    HabitLog.id < cursor_id,
                ),
            )
        )
    return (
        query.order_by(HabitLog.data_riferimento.desc(), HabitLog.id.desc())
        .limit(limit + 1)
        .all()
    )


def list_log_dates_and_counts(db: Session, habit_id: int) -> List[Tuple[date, int]]:
    """
    Estrae in una singola query Core leggera (zero idratazione ORM) tutte le coppie
    `(data_riferimento, count)` ordinate cronologicamente per calcolare statistiche
    e streak sull'INTERO storico dell'abitudine.
    """
    rows = db.execute(
        select(HabitLog.data_riferimento, HabitLog.count)
        .where(HabitLog.habit_id == habit_id)
        .order_by(HabitLog.data_riferimento.asc(), HabitLog.id.asc())
    ).all()
    return [(r[0], int(r[1])) for r in rows]


def add(db: Session, log: HabitLog) -> HabitLog:
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


def save(db: Session, log: HabitLog) -> HabitLog:
    db.commit()
    db.refresh(log)
    return log


def delete(db: Session, log: HabitLog) -> None:
    db.delete(log)
    db.commit()
