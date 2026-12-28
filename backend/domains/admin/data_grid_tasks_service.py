"""Paginated, privacy-enforced Admin Data Grid service for Tasks."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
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
    normalize_db_datetime,
    resolve_rome_date_bounds,
)
from backend.domains.admin.data_grid_privacy import (
    CROSS_USER_CATEGORY_FORBIDDEN_DETAIL,
    MASKED_TEXT,
    assert_private_text_mutation_allowed,
    can_viewer_read_owner_text,
    serialize_admin_task,
)
from backend.domains.admin.data_grid_schemas import (
    AdminBulkDeleteResponse,
    AdminTaskItem,
    AdminTasksPageResponse,
    AdminTaskUpdate,
)
from backend.domains.categories.models import CategoryGenre, UserCategory
from backend.domains.notifications import repository as notif_repo
from backend.domains.tasks import repository as tasks_repo
from backend.domains.tasks.models import Task
from backend.domains.users.models import User

TaskSortBy = Literal["data_scadenza", "titolo", "priorita", "username", "fatto", "category_name"]


def _task_anomaly_expr(overdue_cutoff: datetime):
    missing_title = func.length(func.trim(func.coalesce(Task.titolo, ""))) == 0
    invalid_dates = and_(Task.data_scadenza.isnot(None), Task.data_scadenza < Task.data_start)
    overdue_60d = and_(
        Task.fatto.is_(False),
        Task.data_scadenza.isnot(None),
        Task.data_scadenza < overdue_cutoff,
    )
    return or_(missing_title, invalid_dates, overdue_60d)


def _apply_task_filters(
    query,
    *,
    viewer_user_id: int,
    user_id: Optional[int],
    category_id: Optional[int],
    priority: Optional[str],
    status_filter: Optional[str],
    only_anomalies: bool,
    q: Optional[str],
    start_bound,
    end_excl_bound,
    overdue_cutoff: datetime,
):
    if user_id is not None:
        query = query.filter(Task.user_id == user_id)
    if category_id is not None:
        query = query.filter(Task.user_category_id == category_id)
    if priority in ("Alta", "Media", "Bassa"):
        query = query.filter(Task.priorita == priority)
    if status_filter == "completed":
        query = query.filter(Task.fatto.is_(True))
    elif status_filter == "pending":
        query = query.filter(Task.fatto.is_(False))

    ref_date_col = func.coalesce(Task.data_scadenza, Task.data_start)
    if start_bound is not None:
        query = query.filter(ref_date_col >= start_bound)
    if end_excl_bound is not None:
        query = query.filter(ref_date_col < end_excl_bound)
    if only_anomalies:
        query = query.filter(_task_anomaly_expr(overdue_cutoff))

    trimmed_q = (q or "").strip()
    if trimmed_q:
        pattern = f"%{trimmed_q}%"
        own_text_match = and_(
            Task.user_id == viewer_user_id,
            or_(
                Task.titolo.ilike(pattern),
                Task.descrizione.ilike(pattern),
                Task.luogo.ilike(pattern),
            ),
        )
        metadata_terms = [
            User.username.ilike(pattern),
            UserCategory.category_name.ilike(pattern),
        ]
        if trimmed_q.isdigit():
            metadata_terms.append(Task.id == int(trimmed_q))
        query = query.filter(or_(own_text_match, *metadata_terms))
    return query


def list_admin_tasks_legacy(
    db: Session,
    *,
    viewer_user_id: int,
    user_id: Optional[int] = None,
) -> List[AdminTaskItem]:
    """Endpoint legacy `/admin/tasks` (v15.9.18) con mascheramento server-side `'***'`."""
    now_utc = datetime.now(timezone.utc)
    query = (
        db.query(Task)
        .options(selectinload(Task.user), selectinload(Task.category))
        .order_by(Task.id.desc())
    )
    if user_id is not None:
        query = query.filter(Task.user_id == user_id)
    return [serialize_admin_task(t, viewer_user_id, now_utc=now_utc) for t in query.all()]


def list_admin_tasks_page(
    db: Session,
    *,
    viewer_user_id: int,
    limit: int = 50,
    cursor: Optional[str] = None,
    sort_by: TaskSortBy = "data_scadenza",
    sort_dir: SortDir = "desc",
    date_preset: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    user_id: Optional[int] = None,
    category_id: Optional[int] = None,
    priority: Optional[str] = None,
    status_filter: Optional[str] = None,
    only_anomalies: bool = False,
    q: Optional[str] = None,
) -> AdminTasksPageResponse:
    """Elenco paginato keyset O(1) con privacy anti-deduzione su ricerca e ordinamento."""
    sqlite_mode = is_sqlite_session(db)
    now_utc = datetime.now(timezone.utc)
    overdue_cutoff = normalize_db_datetime(now_utc - timedelta(days=60), sqlite_mode=sqlite_mode)
    start_bound, end_excl_bound = resolve_rome_date_bounds(
        date_preset=date_preset,
        start_date=start_date,
        end_date=end_date,
        sqlite_mode=sqlite_mode,
        now_utc=now_utc,
    )

    base_q = (
        db.query(Task)
        .outerjoin(User, Task.user_id == User.id)
        .outerjoin(UserCategory, Task.user_category_id == UserCategory.id)
    )
    filtered_q = _apply_task_filters(
        base_q,
        viewer_user_id=viewer_user_id,
        user_id=user_id,
        category_id=category_id,
        priority=priority,
        status_filter=status_filter,
        only_anomalies=only_anomalies,
        q=q,
        start_bound=start_bound,
        end_excl_bound=end_excl_bound,
        overdue_cutoff=overdue_cutoff,
    )

    total_count = int(db.query(func.count(Task.id)).scalar() or 0)
    agg_row = (
        filtered_q.with_entities(
            func.count(Task.id),
            func.coalesce(func.sum(case((Task.fatto.is_(True), 1), else_=0)), 0),
            func.coalesce(func.sum(case((_task_anomaly_expr(overdue_cutoff), 1), else_=0)), 0),
        ).first()
    )
    filtered_count = int(agg_row[0] or 0) if agg_row else 0
    completed_count = int(agg_row[1] or 0) if agg_row else 0
    anomalies_count = int(agg_row[2] or 0) if agg_row else 0

    nullable_sort = sort_by in ("data_scadenza", "category_name")
    if sort_by == "data_scadenza":
        value_type: Literal["datetime", "str", "int"] = "datetime"
        is_null_expr = case((Task.data_scadenza.is_(None), 1), else_=0)
        sort_expr = Task.data_scadenza
    elif sort_by == "titolo":
        value_type = "str"
        is_null_expr = literal(0)
        sort_expr = case(
            (Task.user_id == viewer_user_id, func.lower(func.coalesce(Task.titolo, ""))),
            else_=literal(MASKED_TEXT),
        )
    elif sort_by == "priorita":
        value_type = "int"
        is_null_expr = literal(0)
        sort_expr = case(
            (Task.priorita == "Alta", 3),
            (Task.priorita == "Media", 2),
            (Task.priorita == "Bassa", 1),
            else_=0,
        )
    elif sort_by == "username":
        value_type = "str"
        is_null_expr = literal(0)
        sort_expr = func.lower(func.coalesce(User.username, ""))
    elif sort_by == "fatto":
        value_type = "int"
        is_null_expr = literal(0)
        sort_expr = case((Task.fatto.is_(True), 1), else_=0)
    else:
        value_type = "str"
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

    page_q = filtered_q.options(contains_eager(Task.user), contains_eager(Task.category))
    if decoded is not None:
        if nullable_sort:
            page_q = page_q.filter(
                build_nullable_keyset_predicate(
                    is_null_expr,
                    sort_expr,
                    Task.id,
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
                    Task.id,
                    sort_dir=sort_dir,
                    cursor_val=decoded["v"],
                    cursor_id=decoded["id"],
                )
            )

    order_clauses = []
    if nullable_sort:
        order_clauses.append(is_null_expr.asc())
    if sort_dir == "desc":
        order_clauses.extend([sort_expr.desc(), Task.id.desc()])
    else:
        order_clauses.extend([sort_expr.asc(), Task.id.asc()])

    rows = (
        page_q.add_columns(sort_expr, is_null_expr)
        .order_by(*order_clauses)
        .limit(limit + 1)
        .all()
    )

    has_more = len(rows) > limit
    visible_rows = rows[:limit]
    items = [serialize_admin_task(t, viewer_user_id, now_utc=now_utc) for t, _, _ in visible_rows]

    next_cursor: Optional[str] = None
    if has_more and visible_rows:
        last_task, last_sort_val, last_is_null = visible_rows[-1]
        next_cursor = encode_grid_cursor(
            sort_by=sort_by,
            sort_dir=sort_dir,
            row_id=last_task.id,
            sort_value=last_sort_val,
            is_null=int(last_is_null) if nullable_sort else None,
        )

    return AdminTasksPageResponse(
        items=items,
        next_cursor=next_cursor,
        has_more=has_more,
        cursor_reset=cursor_reset,
        total_count=total_count,
        filtered_count=filtered_count,
        completed_count=completed_count,
        anomalies_count=anomalies_count,
    )


def update_admin_task_record(
    db: Session,
    *,
    task_id: int,
    payload: AdminTaskUpdate,
    viewer_user_id: int,
) -> AdminTaskItem:
    """Aggiorna un'attività da console Admin bloccando qualsiasi modifica ai testi altrui."""
    t = (
        db.query(Task)
        .options(selectinload(Task.user), selectinload(Task.category))
        .filter(Task.id == task_id)
        .first()
    )
    if not t:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attività non trovata")

    was_readable_before = can_viewer_read_owner_text(viewer_user_id, t.user_id)
    assert_private_text_mutation_allowed(
        owner_user_id=t.user_id,
        viewer_user_id=viewer_user_id,
        fields_set=set(payload.model_fields_set),
        payload_values=payload.model_dump(exclude_unset=True),
        payload_user_id=payload.user_id,
    )

    old_scadenza = t.data_scadenza

    if was_readable_before:
        if "titolo" in payload.model_fields_set and payload.titolo is not None:
            val = payload.titolo.strip()
            if not val:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Il titolo non può essere vuoto",
                )
            t.titolo = val
        if "descrizione" in payload.model_fields_set:
            t.descrizione = payload.descrizione
        if "luogo" in payload.model_fields_set:
            t.luogo = payload.luogo
        if "user_id" in payload.model_fields_set and payload.user_id is not None:
            target_user = db.query(User).filter(User.id == payload.user_id).first()
            if not target_user:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Utente assegnatario non trovato",
                )
            if payload.user_id != t.user_id:
                t.user_id = payload.user_id
                if t.user_category_id is not None and "user_category_id" not in payload.model_fields_set:
                    t.user_category_id = None

    if "data_start" in payload.model_fields_set and payload.data_start is not None:
        t.data_start = payload.data_start
    if "data_scadenza" in payload.model_fields_set:
        t.data_scadenza = payload.data_scadenza
    if "priorita" in payload.model_fields_set and payload.priorita is not None:
        t.priorita = payload.priorita
    if "fatto" in payload.model_fields_set and payload.fatto is not None:
        t.fatto = payload.fatto
        if payload.fatto and not t.data_fatto:
            t.data_fatto = datetime.now(timezone.utc)
        elif not payload.fatto:
            t.data_fatto = None
    if "user_category_id" in payload.model_fields_set:
        if payload.user_category_id is None or payload.user_category_id == 0:
            t.user_category_id = None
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
            if cat.user_id != t.user_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=CROSS_USER_CATEGORY_FORBIDDEN_DETAIL,
                )
            if cat.genre not in (CategoryGenre.TASKS, CategoryGenre.COMMON):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="La categoria selezionata non è utilizzabile per le attività.",
                )
            t.user_category_id = payload.user_category_id

    if t.data_scadenza != old_scadenza:
        notif_repo.clear_reminder_dispatches(db, "task", t.id)

    db.commit()
    refreshed = (
        db.query(Task)
        .options(selectinload(Task.user), selectinload(Task.category))
        .filter(Task.id == task_id)
        .first()
    )
    return serialize_admin_task(
        refreshed or t,
        viewer_user_id,
        force_mask=not was_readable_before,
    )


def _delete_tasks_with_side_effects(db: Session, tasks: List[Task]) -> None:
    """Elimina una o più attività con parità totale rispetto a `tasks/service.delete_task`:
    - pulisce `ReminderDispatch` di ogni task e dell'intero sottoalbero di sottotask;
    - elimina in ordine bottom-up senza doppie cancellazioni se padre e figlio sono nella stessa selezione.
    """
    all_subtree_ids_ordered: List[int] = []
    seen_ids: set[int] = set()
    for t in tasks:
        for tid in reversed(tasks_repo.get_subtree_ids(db, t.id)):
            if tid not in seen_ids:
                seen_ids.add(tid)
                all_subtree_ids_ordered.append(tid)

    for tid in all_subtree_ids_ordered:
        notif_repo.clear_reminder_dispatches(db, "task", tid)

    for tid in all_subtree_ids_ordered:
        obj = db.query(Task).filter(Task.id == tid).first()
        if obj is not None:
            db.delete(obj)
    db.commit()


def delete_admin_task_record(db: Session, *, task_id: int) -> None:
    t = db.query(Task).filter(Task.id == task_id).first()
    if not t:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attività non trovata")
    _delete_tasks_with_side_effects(db, [t])


def bulk_delete_admin_tasks(db: Session, *, ids: List[int]) -> AdminBulkDeleteResponse:
    unique_ids = list(dict.fromkeys(ids))
    rows = db.query(Task).filter(Task.id.in_(unique_ids)).all()
    found_ids = {t.id for t in rows}
    missing_ids = [item_id for item_id in unique_ids if item_id not in found_ids]
    if rows:
        _delete_tasks_with_side_effects(db, rows)
    return AdminBulkDeleteResponse(deleted_count=len(rows), missing_ids=missing_ids)
