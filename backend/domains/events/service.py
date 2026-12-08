"""Service del dominio Events — regole di business ed espansione ricorrenze."""
from datetime import date, datetime, timezone
from typing import Optional, Sequence, Union

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.domains.categories import repository as categories_repo
from backend.domains.categories.models import CategoryGenre
from backend.domains.events import repository as repo
from backend.domains.events import schemas
from backend.domains.events.models import Event
from backend.domains.events.recurrence import expand_events_for_range
from backend.domains.notifications import repository as notif_repo
from backend.domains.notifications.reminder_types import normalize_reminders
from backend.domains.tasks import repository as tasks_repo
from backend.domains.tasks import service as tasks_service
from backend.domains.tasks.models import PrioritaEnum, Task
from backend.domains.google_calendar.service import (
    delete_event_from_google,
    sync_event_to_google,
)
from backend.domains.users.models import User

_NOT_FOUND = "Impegno non trovato o non accessibile"


def _event_deadline_utc(dt: datetime) -> datetime:
    """Restituisce la mezzanotte UTC della data di inizio evento per la scadenza task."""
    return datetime(dt.year, dt.month, dt.day, 0, 0, 0, tzinfo=timezone.utc)


def _sync_linked_task_on_event_update(
    db: Session,
    current_user: User,
    db_event: Event,
) -> None:
    """Mantiene allineati titolo e scadenza della task principale collegata all'evento."""
    linked_task = tasks_repo.get_by_event_id(db, db_event.id, current_user.id)
    if not linked_task:
        return

    new_deadline = _event_deadline_utc(db_event.data_inizio)
    linked_task.titolo = db_event.titolo

    old_deadline = linked_task.data_scadenza
    if old_deadline is not None and old_deadline.tzinfo is None:
        old_deadline = old_deadline.replace(tzinfo=timezone.utc)

    if old_deadline != new_deadline:
        linked_task.data_scadenza = new_deadline
        current_start = linked_task.data_start
        if current_start is not None:
            aware_start = (
                current_start.replace(tzinfo=timezone.utc)
                if current_start.tzinfo is None
                else current_start.astimezone(timezone.utc)
            )
            if aware_start > new_deadline:
                linked_task.data_start = new_deadline
        notif_repo.clear_reminder_dispatches(db, "task", linked_task.id)


def populate_category_name(
    obj: Union[Event, Sequence[Event], None],
) -> Union[Event, Sequence[Event], None]:
    """Copia il nome categoria user-scoped sull'attributo trasmesso al client."""
    if obj is None:
        return None

    if isinstance(obj, Event):
        if obj.category:
            obj.category_name = obj.category.category_name
        return obj

    for event in obj:
        if event.category:
            event.category_name = event.category.category_name

    return obj


def _validate_user_category(
    db: Session,
    current_user: User,
    user_category_id: int | None,
) -> None:
    """Verifica che la categoria appartenga all'utente e sia compatibile con gli eventi."""
    if user_category_id is None:
        return

    user_category = categories_repo.get_user_category(db, user_category_id, current_user.id)
    if not user_category:
        raise HTTPException(
            status_code=400,
            detail="Categoria evento non valida o non accessibile.",
        )

    if user_category.genre not in (CategoryGenre.EVENTS, CategoryGenre.COMMON):
        raise HTTPException(
            status_code=400,
            detail="La categoria selezionata non è utilizzabile per gli eventi.",
        )


def create_event(db: Session, current_user: User, event_in: schemas.EventCreate) -> Event:
    _validate_user_category(db, current_user, event_in.user_category_id)

    normalized_reminders = normalize_reminders(
        event_in.reminders,
        allow_subday=not event_in.tutto_il_giorno,
        allow_zero=True,
    )

    db_event = Event(
        titolo=event_in.titolo,
        descrizione=event_in.descrizione,
        data_inizio=event_in.data_inizio,
        data_fine=event_in.data_fine,
        tutto_il_giorno=event_in.tutto_il_giorno,
        luogo=event_in.luogo,
        user_category_id=event_in.user_category_id,
        user_id=current_user.id,
        rrule=event_in.rrule,
        reminders=normalized_reminders,
    )
    repo.add(db, db_event)

    db_event = repo.get_with_category(db, db_event.id)
    populate_category_name(db_event)

    # Sincronizzazione automatica su Google Calendar se collegato
    try:
        sync_event_to_google(db, current_user, db_event)
    except Exception:
        pass

    return db_event


def list_events(
    db: Session,
    current_user: User,
    *,
    titolo: Optional[str] = None,
    descrizione: Optional[str] = None,
    luogo: Optional[str] = None,
    user_category_id: Optional[int] = None,
    tutto_il_giorno: Optional[bool] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
) -> schemas.PaginatedEvents:
    total, events_db = repo.list_filtered(
        db,
        current_user.id,
        titolo=titolo,
        descrizione=descrizione,
        luogo=luogo,
        user_category_id=user_category_id,
        tutto_il_giorno=tutto_il_giorno,
        limit=limit,
        offset=offset,
    )

    populate_category_name(events_db)

    if start_date and end_date:
        items = expand_events_for_range(events_db, start_date, end_date)
    else:
        items = [schemas.EventResponse.model_validate(ev) for ev in events_db]

    return schemas.PaginatedEvents(
        items=items,
        total=total,
        limit=limit if limit is not None else max(len(items), 1),
        offset=offset if offset is not None else 0,
    )


def update_event(
    db: Session,
    current_user: User,
    event_id: int,
    event_in: schemas.EventUpdate,
) -> Event:
    db_event = repo.get_owned(db, event_id, current_user.id)
    if not db_event:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)

    if event_in.user_category_id is not None:
        _validate_user_category(db, current_user, event_in.user_category_id)

    old_start = db_event.data_inizio
    old_all_day = db_event.tutto_il_giorno
    old_rrule = db_event.rrule
    old_esclusioni = db_event.esclusioni
    old_reminders = db_event.reminders

    update_data = event_in.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_event, key, value)

    if "reminders" in update_data or ("tutto_il_giorno" in update_data and db_event.tutto_il_giorno):
        db_event.reminders = normalize_reminders(
            db_event.reminders,
            allow_subday=not db_event.tutto_il_giorno,
            allow_zero=True,
        )

    if (
        db_event.data_inizio != old_start
        or db_event.tutto_il_giorno != old_all_day
        or db_event.rrule != old_rrule
        or db_event.esclusioni != old_esclusioni
        or db_event.reminders != old_reminders
    ):
        notif_repo.clear_reminder_dispatches(db, "event", db_event.id)

    _sync_linked_task_on_event_update(db, current_user, db_event)

    repo.commit(db)
    db.refresh(db_event)

    db_event = repo.get_with_category(db, db_event.id)
    populate_category_name(db_event)

    # Sincronizzazione automatica aggiornamento su Google Calendar
    try:
        sync_event_to_google(db, current_user, db_event)
    except Exception:
        pass

    return db_event


def delete_event(db: Session, current_user: User, event_id: int) -> None:
    db_event = repo.get_owned(db, event_id, current_user.id)
    if not db_event:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)

    linked_task = tasks_repo.get_by_event_id(db, db_event.id, current_user.id)
    if linked_task:
        for task_id in tasks_repo.get_subtree_ids(db, linked_task.id):
            notif_repo.clear_reminder_dispatches(db, "task", task_id)

    google_event_id = db_event.google_event_id
    notif_repo.clear_reminder_dispatches(db, "event", db_event.id)
    repo.delete(db, db_event)

    # Sincronizzazione automatica cancellazione su Google Calendar
    if google_event_id:
        try:
            delete_event_from_google(db, current_user, google_event_id)
        except Exception:
            pass


def create_event_task(
    db: Session,
    current_user: User,
    event_id: int,
    task_in: schemas.EventTaskQuickCreate,
) -> schemas.EventTaskCreateResponse:
    """Crea una sottotask sotto l'evento, generando automaticamente la task principale se assente."""
    db_event = repo.get_owned(db, event_id, current_user.id)
    if not db_event:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)

    tasks_service._validate_user_category(db, current_user, task_in.user_category_id)

    if task_in.data_start and task_in.data_scadenza and task_in.data_scadenza < task_in.data_start:
        raise HTTPException(
            status_code=400,
            detail="data_scadenza non può essere precedente a data_start.",
        )

    now_utc = datetime.now(timezone.utc)
    root_task = tasks_repo.get_by_event_id(db, db_event.id, current_user.id)

    if root_task is None:
        event_deadline = _event_deadline_utc(db_event.data_inizio)
        root_category_id = (
            db_event.user_category_id
            if db_event.category and db_event.category.genre == CategoryGenre.COMMON
            else None
        )
        root_task = Task(
            titolo=db_event.titolo,
            data_start=min(now_utc, event_deadline),
            data_scadenza=event_deadline,
            priorita=PrioritaEnum.MEDIA.value,
            user_category_id=root_category_id,
            user_id=current_user.id,
            event_id=db_event.id,
        )
        db.add(root_task)
        db.flush()

    max_depth = tasks_service.get_effective_max_depth(current_user, db)
    if max_depth < 2:
        raise HTTPException(
            status_code=400,
            detail=(
                "Impossibile creare la sottotask dell'evento. "
                f"Limite massimo di annidamento insufficiente (Max Livello: {max_depth})."
            ),
        )

    normalized_reminders = (
        normalize_reminders(task_in.reminders, allow_subday=False, allow_zero=False)
        if task_in.data_scadenza is not None
        else None
    )

    child_start = task_in.data_start or (
        min(now_utc, task_in.data_scadenza) if task_in.data_scadenza else now_utc
    )

    child_task = Task(
        titolo=task_in.titolo,
        descrizione=task_in.descrizione,
        data_start=child_start,
        data_scadenza=task_in.data_scadenza,
        priorita=task_in.priorita.value,
        user_category_id=task_in.user_category_id,
        luogo=task_in.luogo,
        user_id=current_user.id,
        parent_id=root_task.id,
        reminders=normalized_reminders,
    )
    db.add(child_task)
    db.commit()

    loaded_root = tasks_repo.get_with_relations(db, root_task.id)
    loaded_child = tasks_repo.get_with_relations(db, child_task.id)
    tasks_service.populate_category_name(loaded_root)
    tasks_service.populate_category_name(loaded_child)
    if loaded_root and loaded_root.subtasks:
        tasks_service.populate_category_name(loaded_root.subtasks)

    return schemas.EventTaskCreateResponse(
        root_task=loaded_root,
        created_task=loaded_child,
    )