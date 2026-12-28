"""Mutations, linked-tasks count, and side-effect-safe deletion for Admin Events Data Grid."""
from __future__ import annotations

from typing import Callable, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from backend.domains.admin.data_grid_privacy import (
    CROSS_USER_CATEGORY_FORBIDDEN_DETAIL,
    assert_private_text_mutation_allowed,
    can_viewer_read_owner_text,
    serialize_admin_event,
)
from backend.domains.admin.data_grid_schemas import (
    AdminBulkDeleteResponse,
    AdminEventItem,
    AdminEventUpdate,
)
from backend.domains.categories.models import CategoryGenre, UserCategory
from backend.domains.events.models import Event
from backend.domains.google_calendar.service import delete_event_from_google
from backend.domains.notifications import repository as notif_repo
from backend.domains.tasks import repository as tasks_repo
from backend.domains.tasks.models import Task
from backend.domains.users.models import User


def count_linked_tasks_by_event_ids(db: Session, event_ids: List[int]) -> Dict[int, int]:
    """Conta in una singola query CTE O(1) tutte le attività e sotto-attività collegate agli eventi indicati."""
    if not event_ids:
        return {}
    base = (
        select(Task.id.label("task_id"), Task.event_id.label("root_event_id"))
        .where(Task.event_id.in_(event_ids))
        .cte(name="event_linked_tasks_cte", recursive=True)
    )
    recursive = select(Task.id.label("task_id"), base.c.root_event_id).join(
        base, Task.parent_id == base.c.task_id
    )
    cte = base.union_all(recursive)
    rows = db.execute(
        select(cte.c.root_event_id, func.count(cte.c.task_id)).group_by(cte.c.root_event_id)
    ).all()
    return {int(ev_id): int(cnt) for ev_id, cnt in rows if ev_id is not None}


def update_admin_event_record(
    db: Session,
    *,
    event_id: int,
    payload: AdminEventUpdate,
    viewer_user_id: int,
) -> AdminEventItem:
    """Aggiorna un evento da console Admin bloccando qualsiasi modifica ai testi altrui."""
    ev = (
        db.query(Event)
        .options(selectinload(Event.user), selectinload(Event.category))
        .filter(Event.id == event_id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Impegno non trovato")

    was_readable_before = can_viewer_read_owner_text(viewer_user_id, ev.user_id)
    assert_private_text_mutation_allowed(
        owner_user_id=ev.user_id,
        viewer_user_id=viewer_user_id,
        fields_set=set(payload.model_fields_set),
        payload_values=payload.model_dump(exclude_unset=True),
        payload_user_id=payload.user_id,
    )

    old_start = ev.data_inizio
    old_all_day = ev.tutto_il_giorno
    old_rrule = ev.rrule

    if was_readable_before:
        if "titolo" in payload.model_fields_set and payload.titolo is not None:
            val = payload.titolo.strip()
            if not val:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Il titolo non può essere vuoto",
                )
            ev.titolo = val
        if "descrizione" in payload.model_fields_set:
            ev.descrizione = payload.descrizione
        if "luogo" in payload.model_fields_set:
            ev.luogo = payload.luogo
        if "user_id" in payload.model_fields_set and payload.user_id is not None:
            target_user = db.query(User).filter(User.id == payload.user_id).first()
            if not target_user:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Utente assegnatario non trovato",
                )
            if payload.user_id != ev.user_id:
                ev.user_id = payload.user_id
                if ev.user_category_id is not None and "user_category_id" not in payload.model_fields_set:
                    ev.user_category_id = None

    if "data_inizio" in payload.model_fields_set and payload.data_inizio is not None:
        ev.data_inizio = payload.data_inizio
    if "data_fine" in payload.model_fields_set:
        ev.data_fine = payload.data_fine
    if "tutto_il_giorno" in payload.model_fields_set and payload.tutto_il_giorno is not None:
        ev.tutto_il_giorno = payload.tutto_il_giorno
    if "user_category_id" in payload.model_fields_set:
        if payload.user_category_id is None or payload.user_category_id == 0:
            ev.user_category_id = None
        else:
            cat = (
                db.query(UserCategory)
                .filter(UserCategory.id == payload.user_category_id)
                .first()
            )
            if not cat:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Categoria non trovata",
                )
            if cat.user_id != ev.user_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=CROSS_USER_CATEGORY_FORBIDDEN_DETAIL,
                )
            if cat.genre not in (CategoryGenre.EVENTS, CategoryGenre.COMMON):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="La categoria selezionata non è utilizzabile per gli eventi.",
                )
            ev.user_category_id = payload.user_category_id
    if "rrule" in payload.model_fields_set:
        ev.rrule = payload.rrule.strip() if payload.rrule else None

    if (
        ev.data_inizio != old_start
        or ev.tutto_il_giorno != old_all_day
        or ev.rrule != old_rrule
    ):
        notif_repo.clear_reminder_dispatches(db, "event", ev.id)

    db.commit()
    refreshed = (
        db.query(Event)
        .options(selectinload(Event.user), selectinload(Event.category))
        .filter(Event.id == event_id)
        .first()
    )
    linked_counts = count_linked_tasks_by_event_ids(db, [event_id])
    return serialize_admin_event(
        refreshed or ev,
        viewer_user_id,
        force_mask=not was_readable_before,
        linked_tasks_count=linked_counts.get(event_id, 0),
    )


def _delete_events_with_side_effects(
    db: Session,
    events: List[Event],
    *,
    delete_gcal_fn: Optional[Callable[[Session, User, str], object]] = None,
) -> None:
    """Elimina uno o più eventi con parità totale rispetto a `events/service.delete_event`:
    - pulisce `ReminderDispatch` dell'evento (inclusi ricorrenti) e delle task/sottotask collegate;
    - rimuove le task/sottotask collegate in cascata;
    - sincronizza la cancellazione su Google Calendar (best-effort post-commit) per il proprietario.
    """
    gcal_delete = delete_gcal_fn or delete_event_from_google
    gcal_targets: List[tuple[User, str]] = []
    for ev in events:
        linked_tasks = db.query(Task).filter(Task.event_id == ev.id).all()
        for lt in linked_tasks:
            subtree_ids = tasks_repo.get_subtree_ids(db, lt.id)
            for tid in subtree_ids:
                notif_repo.clear_reminder_dispatches(db, "task", tid)
            for tid in reversed(subtree_ids):
                sub_obj = db.query(Task).filter(Task.id == tid).first()
                if sub_obj is not None:
                    db.delete(sub_obj)
        notif_repo.clear_reminder_dispatches(db, "event", ev.id)
        if ev.google_event_id and ev.user is not None:
            gcal_targets.append((ev.user, ev.google_event_id))
        db.delete(ev)

    db.commit()

    for owner_user, google_event_id in gcal_targets:
        try:
            gcal_delete(db, owner_user, google_event_id)
        except Exception:
            pass


def delete_admin_event_record(
    db: Session,
    *,
    event_id: int,
    delete_gcal_fn: Optional[Callable[[Session, User, str], object]] = None,
) -> None:
    ev = (
        db.query(Event)
        .options(selectinload(Event.user))
        .filter(Event.id == event_id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Impegno non trovato")
    _delete_events_with_side_effects(db, [ev], delete_gcal_fn=delete_gcal_fn)


def bulk_delete_admin_events(
    db: Session,
    *,
    ids: List[int],
    delete_gcal_fn: Optional[Callable[[Session, User, str], object]] = None,
) -> AdminBulkDeleteResponse:
    unique_ids = list(dict.fromkeys(ids))
    rows = (
        db.query(Event)
        .options(selectinload(Event.user))
        .filter(Event.id.in_(unique_ids))
        .all()
    )
    found_ids = {ev.id for ev in rows}
    missing_ids = [item_id for item_id in unique_ids if item_id not in found_ids]
    if rows:
        _delete_events_with_side_effects(db, rows, delete_gcal_fn=delete_gcal_fn)
    return AdminBulkDeleteResponse(deleted_count=len(rows), missing_ids=missing_ids)
