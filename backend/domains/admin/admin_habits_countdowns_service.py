"""Mascheramento privacy ('***') e guardie in scrittura per Abitudini, Routine e Countdown Admin."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import case, func, literal
from sqlalchemy.orm import Session, selectinload

from backend.domains.admin.data_grid_privacy import MASKED_TEXT, can_viewer_read_owner_text
from backend.domains.countdowns.models import Countdown
from backend.domains.habits.models import Habit, HabitLog, HabitPeriod


def list_admin_habits_masked(
    db: Session,
    *,
    viewer_user_id: int,
    q: Optional[str] = None,
) -> List[dict]:
    """Elenca abitudini/routine mascherando i titoli altrui con '***' e ordinamento anti-deduzione."""
    sort_title = case(
        (Habit.user_id == viewer_user_id, func.lower(func.coalesce(Habit.titolo, ""))),
        else_=literal(MASKED_TEXT),
    )
    habits = (
        db.query(Habit)
        .options(selectinload(Habit.user), selectinload(Habit.periods))
        .order_by(sort_title.asc(), Habit.id.asc())
        .all()
    )
    log_counts = dict(
        db.query(HabitLog.habit_id, func.count(HabitLog.id)).group_by(HabitLog.habit_id).all()
    )
    trimmed_q = (q or "").strip().lower()
    results: List[dict] = []
    for h in habits:
        can_read = can_viewer_read_owner_text(viewer_user_id, h.user_id)
        username = h.user.username if h.user else f"User #{h.user_id}"
        if trimmed_q:
            match_own = can_read and trimmed_q in (h.titolo or "").lower()
            match_meta = trimmed_q in username.lower() or str(h.id) == trimmed_q
            if not (match_own or match_meta):
                continue
        target = h.periods[0].target if h.periods else 1
        results.append(
            {
                "id": h.id,
                "user_id": h.user_id,
                "username": username,
                "titolo": h.titolo if can_read else MASKED_TEXT,
                "tipo": h.tipo,
                "rrule": h.rrule,
                "target": target,
                "logs_count": log_counts.get(h.id, 0),
                "is_text_masked": not can_read,
            }
        )
    return results


def update_admin_habit_masked(
    db: Session,
    *,
    habit_id: int,
    payload,
    viewer_user_id: int,
) -> dict:
    """Aggiorna un'abitudine/routine da Admin bloccando modifiche al titolo altrui (403)."""
    habit = (
        db.query(Habit)
        .options(selectinload(Habit.user), selectinload(Habit.periods))
        .filter(Habit.id == habit_id)
        .first()
    )
    if not habit:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Abitudine/Routine non trovata",
        )

    can_read = can_viewer_read_owner_text(viewer_user_id, habit.user_id)
    if not can_read and "titolo" in set(payload.model_fields_set):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Non puoi modificare il titolo di abitudini o routine di altri utenti.",
        )

    update_data = payload.model_dump(exclude_unset=True)
    if can_read and "titolo" in update_data and update_data["titolo"] is not None:
        val = update_data["titolo"].strip()
        if not val:
            raise HTTPException(status_code=400, detail="Il titolo non può essere vuoto")
        habit.titolo = val
    if "tipo" in update_data and update_data["tipo"] is not None:
        habit.tipo = update_data["tipo"]
    if "rrule" in update_data:
        habit.rrule = update_data["rrule"]
    if "target" in update_data and update_data["target"] is not None:
        if habit.periods:
            habit.periods[0].target = update_data["target"]
        else:
            p = HabitPeriod(
                habit_id=habit.id,
                data_inizio=datetime.now(timezone.utc).date(),
                target=update_data["target"],
            )
            db.add(p)

    db.commit()
    db.refresh(habit)
    logs_count = db.query(func.count(HabitLog.id)).filter(HabitLog.habit_id == habit.id).scalar() or 0
    target = habit.periods[0].target if habit.periods else 1
    return {
        "id": habit.id,
        "user_id": habit.user_id,
        "username": habit.user.username if habit.user else f"User #{habit.user_id}",
        "titolo": habit.titolo if can_read else MASKED_TEXT,
        "tipo": habit.tipo,
        "rrule": habit.rrule,
        "target": target,
        "logs_count": logs_count,
        "is_text_masked": not can_read,
    }


def list_admin_countdowns_masked(
    db: Session,
    *,
    viewer_user_id: int,
    q: Optional[str] = None,
) -> List[dict]:
    """Elenca countdown mascherando i titoli altrui con '***' (ordinamento solo per data/id)."""
    countdowns = (
        db.query(Countdown)
        .options(selectinload(Countdown.user))
        .order_by(Countdown.target_date.asc(), Countdown.id.asc())
        .all()
    )
    trimmed_q = (q or "").strip().lower()
    results: List[dict] = []
    for c in countdowns:
        can_read = can_viewer_read_owner_text(viewer_user_id, c.user_id)
        username = c.user.username if c.user else f"User #{c.user_id}"
        if trimmed_q:
            match_own = can_read and trimmed_q in (c.title or "").lower()
            match_meta = trimmed_q in username.lower() or str(c.id) == trimmed_q
            if not (match_own or match_meta):
                continue
        results.append(
            {
                "id": c.id,
                "user_id": c.user_id,
                "username": username,
                "title": c.title if can_read else MASKED_TEXT,
                "target_date": c.target_date,
                "status": c.status,
                "created_at": c.created_at,
                "closed_at": c.closed_at,
                "is_text_masked": not can_read,
            }
        )
    return results


def update_admin_countdown_masked(
    db: Session,
    *,
    countdown_id: int,
    payload,
    viewer_user_id: int,
) -> dict:
    """Aggiorna un countdown da Admin bloccando modifiche al titolo altrui (403)."""
    cd = (
        db.query(Countdown)
        .options(selectinload(Countdown.user))
        .filter(Countdown.id == countdown_id)
        .first()
    )
    if not cd:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Countdown non trovato")

    can_read = can_viewer_read_owner_text(viewer_user_id, cd.user_id)
    if not can_read and "title" in set(payload.model_fields_set):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Non puoi modificare il titolo di traguardi o countdown di altri utenti.",
        )

    update_data = payload.model_dump(exclude_unset=True)
    if can_read and "title" in update_data and update_data["title"] is not None:
        val = update_data["title"].strip()
        if not val:
            raise HTTPException(status_code=400, detail="Il titolo non può essere vuoto")
        cd.title = val
    if "target_date" in update_data and update_data["target_date"] is not None:
        cd.target_date = update_data["target_date"]
    if "status" in update_data and update_data["status"] is not None:
        cd.status = update_data["status"]
        if cd.status == "closed" and not cd.closed_at:
            cd.closed_at = datetime.now(timezone.utc)
        elif cd.status == "active":
            cd.closed_at = None

    cd.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(cd)
    return {
        "id": cd.id,
        "user_id": cd.user_id,
        "username": cd.user.username if cd.user else f"User #{cd.user_id}",
        "title": cd.title if can_read else MASKED_TEXT,
        "target_date": cd.target_date,
        "status": cd.status,
        "created_at": cd.created_at,
        "closed_at": cd.closed_at,
        "is_text_masked": not can_read,
    }
