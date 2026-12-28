"""Paginated, privacy-enforced Admin Data Grid service for Events."""
from __future__ import annotations

from datetime import date
from typing import List, Literal, Optional

from fastapi import HTTPException, status
from sqlalchemy import and_, case, func, literal, or_
from sqlalchemy.orm import Session, contains_eager, selectinload

from backend.domains.admin.data_grid_cursor import (
    SortDir,
    build_keyset_pair_predicate,
    build_nullable_keyset_predicate,
    decode_grid_cursor,
    encode_grid_cursor,
    is_sqlite_session,
    resolve_rome_date_bounds,
)
from backend.domains.admin.data_grid_privacy import (
    CROSS_USER_CATEGORY_FORBIDDEN_DETAIL,
    MASKED_TEXT,
    assert_private_text_mutation_allowed,
    can_viewer_read_owner_text,
    serialize_admin_event,
)
from backend.domains.admin.data_grid_schemas import (
    AdminBulkDeleteResponse,
    AdminEventItem,
    AdminEventsPageResponse,
    AdminEventUpdate,
)
from backend.domains.categories.models import CategoryGenre, UserCategory
from backend.domains.events.models import Event
from backend.domains.google_calendar.service import delete_event_from_google
from backend.domains.notifications import repository as notif_repo
from backend.domains.tasks import repository as tasks_repo
from backend.domains.tasks.models import Task
from backend.domains.users.models import User

EventSortBy = Literal["data_inizio", "titolo", "username", "category_name"]


def _event_anomaly_expr():
    missing_title = func.length(func.trim(func.coalesce(Event.titolo, ""))) == 0
    invalid_dates = and_(Event.data_fine.isnot(None), Event.data_fine < Event.data_inizio)
    return or_(missing_title, invalid_dates)


def _apply_event_filters(
    query,
    *,
    viewer_user_id: int,
    user_id: Optional[int],
    category_id: Optional[int],
    time_filter: Optional[str],
    only_anomalies: bool,
    q: Optional[str],
    start_bound,
    end_excl_bound,
):
    if user_id is not None:
        query = query.filter(Event.user_id == user_id)
    if category_id is not None:
        query = query.filter(Event.user_category_id == category_id)
    if time_filter == "all-day":
        query = query.filter(Event.tutto_il_giorno.is_(True))
    elif time_filter == "timed":
        query = query.filter(Event.tutto_il_giorno.is_(False))
    if start_bound is not None:
        query = query.filter(Event.data_inizio >= start_bound)
    if end_excl_bound is not None:
        query = query.filter(Event.data_inizio < end_excl_bound)
    if only_anomalies:
        query = query.filter(_event_anomaly_expr())

    trimmed_q = (q or "").strip()
    if trimmed_q:
        pattern = f"%{trimmed_q}%"
        own_text_match = and_(
            Event.user_id == viewer_user_id,
            or_(
                Event.titolo.ilike(pattern),
                Event.descrizione.ilike(pattern),
                Event.luogo.ilike(pattern),
            ),
        )
        metadata_terms = [
            User.username.ilike(pattern),
            UserCategory.category_name.ilike(pattern),
        ]
        if trimmed_q.isdigit():
            metadata_terms.append(Event.id == int(trimmed_q))
        query = query.filter(or_(own_text_match, *metadata_terms))
    return query


def list_admin_events_legacy(
    db: Session,
    *,
    viewer_user_id: int,
    user_id: Optional[int] = None,
) -> List[AdminEventItem]:
    """Endpoint legacy `/admin/events` (v15.9.18) con mascheramento server-side `'***'`."""
    query = (
        db.query(Event)
        .options(selectinload(Event.user), selectinload(Event.category))
        .order_by(Event.data_inizio.desc(), Event.id.desc())
    )
    if user_id is not None:
        query = query.filter(Event.user_id == user_id)
    return [serialize_admin_event(ev, viewer_user_id) for ev in query.all()]


def list_admin_events_page(
    db: Session,
    *,
    viewer_user_id: int,
    limit: int = 50,
    cursor: Optional[str] = None,
    sort_by: EventSortBy = "data_inizio",
    sort_dir: SortDir = "desc",
    date_preset: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    user_id: Optional[int] = None,
    category_id: Optional[int] = None,
    time_filter: Optional[str] = None,
    only_anomalies: bool = False,
    q: Optional[str] = None,
) -> AdminEventsPageResponse:
    """Elenco paginato keyset O(1) con privacy anti-deduzione su ricerca e ordinamento."""
    sqlite_mode = is_sqlite_session(db)
    start_bound, end_excl_bound = resolve_rome_date_bounds(
        date_preset=date_preset,
        start_date=start_date,
        end_date=end_date,
        sqlite_mode=sqlite_mode,
    )

    base_q = (
        db.query(Event)
        .outerjoin(User, Event.user_id == User.id)
        .outerjoin(UserCategory, Event.user_category_id == UserCategory.id)
    )
    filtered_q = _apply_event_filters(
        base_q,
        viewer_user_id=viewer_user_id,
        user_id=user_id,
        category_id=category_id,
        time_filter=time_filter,
        only_anomalies=only_anomalies,
        q=q,
        start_bound=start_bound,
        end_excl_bound=end_excl_bound,
    )

    total_count = int(db.query(func.count(Event.id)).scalar() or 0)
    agg_row = (
        filtered_q.with_entities(
            func.count(Event.id),
            func.coalesce(func.sum(case((_event_anomaly_expr(), 1), else_=0)), 0),
        ).first()
    )
    filtered_count = int(agg_row[0] or 0) if agg_row else 0
    anomalies_count = int(agg_row[1] or 0) if agg_row else 0

    nullable_sort = sort_by == "category_name"
    value_type: Literal["datetime", "str", "int"] = (
        "datetime" if sort_by == "data_inizio" else "str"
    )
    if sort_by == "data_inizio":
        sort_expr = Event.data_inizio
        is_null_expr = literal(0)
    elif sort_by == "titolo":
        sort_expr = case(
            (Event.user_id == viewer_user_id, func.lower(func.coalesce(Event.titolo, ""))),
            else_=literal(MASKED_TEXT),
        )
        is_null_expr = literal(0)
    elif sort_by == "username":
        sort_expr = func.lower(func.coalesce(User.username, ""))
        is_null_expr = literal(0)
    else:
        is_null_expr = case((UserCategory.category_name.is_(None), 1), else_=0)
        sort_expr = func.lower(func.coalesce(UserCategory.category_name, ""))

    decoded, cursor_reset = decode_grid_cursor(
        cursor,
        expected_sort_by=sort_by,
        expected_sort_dir=sort_dir,
        value_type=value_type,
        nullable=nullable_sort,
        sqlite_mode=sqlite_mode,
    )

    page_q = filtered_q.options(contains_eager(Event.user), contains_eager(Event.category))
    if decoded is not None:
        if nullable_sort:
            page_q = page_q.filter(
                build_nullable_keyset_predicate(
                    is_null_expr,
                    sort_expr,
                    Event.id,
                    sort_dir=sort_dir,
                    cursor_is_null=decoded["n"],
                    cursor_val=decoded["v"],
                    cursor_id=decoded["id"],
                )
            )
        else:
            page_q = page_q.filter(
                build_keyset_pair_predicate(
                    sort_expr,
                    Event.id,
                    sort_dir=sort_dir,
                    cursor_val=decoded["v"],
                    cursor_id=decoded["id"],
                )
            )

    order_clauses = []
    if nullable_sort:
        order_clauses.append(is_null_expr.asc())
    if sort_dir == "desc":
        order_clauses.extend([sort_expr.desc(), Event.id.desc()])
    else:
        order_clauses.extend([sort_expr.asc(), Event.id.asc()])

    rows = (
        page_q.add_columns(sort_expr, is_null_expr)
        .order_by(*order_clauses)
        .limit(limit + 1)
        .all()
    )

    has_more = len(rows) > limit
    visible_rows = rows[:limit]
    items = [serialize_admin_event(ev, viewer_user_id) for ev, _, _ in visible_rows]

    next_cursor: Optional[str] = None
    if has_more and visible_rows:
        last_ev, last_sort_val, last_is_null = visible_rows[-1]
        next_cursor = encode_grid_cursor(
            sort_by=sort_by,
            sort_dir=sort_dir,
            row_id=last_ev.id,
            sort_value=last_sort_val,
            is_null=int(last_is_null) if nullable_sort else None,
        )

    return AdminEventsPageResponse(
        items=items,
        next_cursor=next_cursor,
        has_more=has_more,
        cursor_reset=cursor_reset,
        total_count=total_count,
        filtered_count=filtered_count,
        anomalies_count=anomalies_count,
    )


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
    return serialize_admin_event(
        refreshed or ev,
        viewer_user_id,
        force_mask=not was_readable_before,
    )


def _delete_events_with_side_effects(db: Session, events: List[Event]) -> None:
    """Elimina uno o più eventi con parità totale rispetto a `events/service.delete_event`:
    - pulisce `ReminderDispatch` dell'evento (inclusi ricorrenti) e delle task/sottotask collegate;
    - rimuove le task/sottotask collegate in cascata;
    - sincronizza la cancellazione su Google Calendar (best-effort post-commit) per il proprietario.
    """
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
            delete_event_from_google(db, owner_user, google_event_id)
        except Exception:
            pass


def delete_admin_event_record(db: Session, *, event_id: int) -> None:
    ev = (
        db.query(Event)
        .options(selectinload(Event.user))
        .filter(Event.id == event_id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Impegno non trovato")
    _delete_events_with_side_effects(db, [ev])


def bulk_delete_admin_events(db: Session, *, ids: List[int]) -> AdminBulkDeleteResponse:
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
        _delete_events_with_side_effects(db, rows)
    return AdminBulkDeleteResponse(deleted_count=len(rows), missing_ids=missing_ids)
