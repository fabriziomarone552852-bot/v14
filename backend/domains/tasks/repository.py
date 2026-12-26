"""Repository del dominio Tasks — solo accesso ai dati."""
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, selectinload

from backend.domains.tasks.models import Task
from backend.domains.users.models import User

ROME_TZ = ZoneInfo("Europe/Rome")


def recent_completed_task_cutoff_utc(
    lookback_days: int = 90,
    *,
    now_utc: Optional[datetime] = None,
) -> datetime:
    """
    Calcola in UTC la mezzanotte italiana (`00:00:00 Europe/Rome`, ora legale inclusa)
    di `oggi_roma - lookback_days` giorni (zero `AT TIME ZONE` in SQL).
    """
    ref_utc = now_utc if now_utc is not None else datetime.now(timezone.utc)
    if ref_utc.tzinfo is None:
        ref_utc = ref_utc.replace(tzinfo=timezone.utc)
    rome_today = ref_utc.astimezone(ROME_TZ).date()
    cutoff_day = rome_today - timedelta(days=lookback_days)
    rome_midnight = datetime(
        cutoff_day.year, cutoff_day.month, cutoff_day.day, 0, 0, 0, tzinfo=ROME_TZ
    )
    return rome_midnight.astimezone(timezone.utc)


def _with_relations(query):
    return query.options(selectinload(Task.category), selectinload(Task.subtasks))


def list_active(
    db: Session,
    user_id: int,
    lookback_days: int = 90,
    *,
    now_utc: Optional[datetime] = None,
) -> List[Task]:
    threshold = recent_completed_task_cutoff_utc(lookback_days, now_utc=now_utc)
    query = (
        db.query(Task)
        .filter(Task.user_id == user_id)
        .filter(
            or_(
                Task.fatto.is_(False),
                and_(Task.fatto.is_(True), Task.data_fatto >= threshold),
            )
        )
    )
    return _with_relations(query).all()


def get_with_relations(db: Session, task_id: int) -> Optional[Task]:
    return _with_relations(db.query(Task).filter(Task.id == task_id)).first()


def get_family(db: Session, task_id: int, user_id: int) -> Optional[Task]:
    return _with_relations(
        db.query(Task).filter(Task.id == task_id, Task.user_id == user_id)
    ).first()


def get_by_event_id(db: Session, event_id: int, user_id: int) -> Optional[Task]:
    """Recupera l'eventuale task principale collegata a un evento dell'utente."""
    return _with_relations(
        db.query(Task).filter(Task.event_id == event_id, Task.user_id == user_id)
    ).first()


def get_subtree_ids(db: Session, root_task_id: int) -> List[int]:
    """Restituisce gli ID della task radice e di tutte le sue discendenti."""
    subtree_cte = (
        select(Task.id)
        .where(Task.id == root_task_id)
        .cte(name="task_subtree_ids", recursive=True)
    )
    recursive_part = select(Task.id).join(
        subtree_cte,
        Task.parent_id == subtree_cte.c.id,
    )
    subtree_cte = subtree_cte.union_all(recursive_part)
    rows = db.execute(select(subtree_cte.c.id)).scalars().all()
    return list(rows)


def add(db: Session, task: Task) -> Task:
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def commit(db: Session) -> None:
    db.commit()


def delete(db: Session, task: Task) -> None:
    db.delete(task)
    db.commit()


def get_owned(task_id: int, current_user: User, db: Session) -> Task:
    """Recupera un task verificando che appartenga all'utente. Solleva 404 se non trovato."""
    stmt = select(Task).where(Task.id == task_id, Task.user_id == current_user.id)
    task = db.execute(stmt).scalar_one_or_none()
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task non trovato o non accessibile",
        )
    return task


def would_create_cycle(
    task_id: int,
    new_parent_id: int | None,
    current_user: User,
    db: Session,
) -> bool:
    """Verifica se impostare new_parent_id come genitore di task_id creerebbe un ciclo."""
    if new_parent_id is None:
        return False
    if task_id == new_parent_id:
        return True

    ancestor_cte = (
        select(Task.id, Task.parent_id)
        .where(Task.id == new_parent_id, Task.user_id == current_user.id)
        .cte(name="cycle_ancestors", recursive=True)
    )
    recursive_part = (
        select(Task.id, Task.parent_id)
        .join(ancestor_cte, Task.id == ancestor_cte.c.parent_id)
        .where(Task.user_id == current_user.id)
    )
    ancestor_cte = ancestor_cte.union_all(recursive_part)
    cycle_query = select(ancestor_cte.c.id).where(ancestor_cte.c.id == task_id)
    return db.execute(cycle_query).first() is not None
