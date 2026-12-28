"""Paginated, privacy-enforced Admin Data Grid service for Events."""
from __future__ import annotations

from datetime import date
from typing import List, Literal, Optional

from sqlalchemy import and_, case, func, literal, or_, select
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
from backend.domains.admin.data_grid_events_mutations import (
    bulk_delete_admin_events as _bulk_delete_admin_events_impl,
    count_linked_tasks_by_event_ids,
    delete_admin_event_record as _delete_admin_event_record_impl,
    update_admin_event_record,
)
from backend.domains.admin.data_grid_privacy import (
    MASKED_TEXT,
    serialize_admin_event,
)
from backend.domains.admin.data_grid_schemas import (
    AdminBulkDeleteResponse,
    AdminEventItem,
    AdminEventsPageResponse,
)
from backend.domains.categories.models import UserCategory
from backend.domains.events.models import Event
from backend.domains.google_calendar.service import delete_event_from_google
from backend.domains.users.models import User

__all__ = [
    "EventSortBy",
    "list_admin_events_legacy",
    "list_admin_events_page",
    "update_admin_event_record",
    "delete_admin_event_record",
    "bulk_delete_admin_events",
]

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
    events = query.all()
    linked_counts = count_linked_tasks_by_event_ids(db, [ev.id for ev in events])
    return [
        serialize_admin_event(
            ev,
            viewer_user_id,
            linked_tasks_count=linked_counts.get(ev.id, 0),
        )
        for ev in events
    ]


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

    total_subq = db.query(func.count(Event.id)).scalar_subquery()
    agg_row = (
        filtered_q.with_entities(
            total_subq,
            func.count(Event.id),
            func.coalesce(func.sum(case((_event_anomaly_expr(), 1), else_=0)), 0),
        ).first()
    )
    total_count = int(agg_row[0] or 0) if agg_row else 0
    filtered_count = int(agg_row[1] or 0) if agg_row else 0
    anomalies_count = int(agg_row[2] or 0) if agg_row else 0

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
    linked_counts = count_linked_tasks_by_event_ids(db, [ev.id for ev, _, _ in visible_rows])
    items = [
        serialize_admin_event(
            ev,
            viewer_user_id,
            linked_tasks_count=linked_counts.get(ev.id, 0),
        )
        for ev, _, _ in visible_rows
    ]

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


def delete_admin_event_record(db: Session, *, event_id: int) -> None:
    _delete_admin_event_record_impl(
        db, event_id=event_id, delete_gcal_fn=delete_event_from_google
    )


def bulk_delete_admin_events(db: Session, *, ids: List[int]) -> AdminBulkDeleteResponse:
    return _bulk_delete_admin_events_impl(
        db, ids=ids, delete_gcal_fn=delete_event_from_google
    )
