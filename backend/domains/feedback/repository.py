"""Feedback domain repository for database operations (keyset pagination, zero OFFSET)."""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from sqlalchemy import and_, case, desc, func, or_
from sqlalchemy.orm import Session, contains_eager, joinedload

from backend.domains.admin.data_grid_cursor import (
    build_keyset_pair_predicate,
    decode_grid_cursor,
    encode_grid_cursor,
    is_sqlite_session,
)
from backend.domains.feedback.models import FeedbackReport
from backend.domains.users.models import User


def create(db: Session, report: FeedbackReport) -> FeedbackReport:
    """Persiste una nuova segnalazione di feedback/bug."""
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def get_by_id(db: Session, report_id: int) -> Optional[FeedbackReport]:
    """Recupera una segnalazione per ID con eager-loading dell'utente."""
    return (
        db.query(FeedbackReport)
        .options(joinedload(FeedbackReport.user))
        .filter(FeedbackReport.id == report_id)
        .first()
    )


def _apply_feedback_filters(
    query,
    *,
    status_filter: Optional[str] = None,
    severity_filter: Optional[str] = None,
    report_type_filter: Optional[str] = None,
    q: Optional[str] = None,
):
    if status_filter:
        query = query.filter(FeedbackReport.status == status_filter)
    if severity_filter:
        query = query.filter(FeedbackReport.severity == severity_filter)
    if report_type_filter:
        query = query.filter(FeedbackReport.report_type == report_type_filter)
    trimmed_q = (q or "").strip()
    if trimmed_q:
        pattern = f"%{trimmed_q}%"
        query = query.filter(
            or_(
                FeedbackReport.title.ilike(pattern),
                FeedbackReport.description.ilike(pattern),
                FeedbackReport.platform.ilike(pattern),
                FeedbackReport.app_version.ilike(pattern),
                FeedbackReport.current_route.ilike(pattern),
                User.username.ilike(pattern),
            )
        )
    return query


def get_feedback_kpis(db: Session) -> Dict[str, int]:
    """Calcola tutti i KPI delle segnalazioni con una singola aggregazione SQL (O(1))."""
    row = (
        db.query(
            func.count(FeedbackReport.id),
            func.coalesce(func.sum(case((FeedbackReport.status == "new", 1), else_=0)), 0),
            func.coalesce(func.sum(case((FeedbackReport.status == "in_progress", 1), else_=0)), 0),
            func.coalesce(func.sum(case((FeedbackReport.status == "resolved", 1), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                FeedbackReport.severity == "critical",
                                FeedbackReport.status != "resolved",
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        )
        .first()
    )
    if not row:
        return {
            "total": 0,
            "new_count": 0,
            "in_progress_count": 0,
            "resolved_count": 0,
            "critical_count": 0,
        }
    return {
        "total": int(row[0] or 0),
        "new_count": int(row[1] or 0),
        "in_progress_count": int(row[2] or 0),
        "resolved_count": int(row[3] or 0),
        "critical_count": int(row[4] or 0),
    }


def list_reports_page(
    db: Session,
    *,
    limit: int = 30,
    cursor: Optional[str] = None,
    status_filter: Optional[str] = None,
    severity_filter: Optional[str] = None,
    report_type_filter: Optional[str] = None,
    q: Optional[str] = None,
) -> Tuple[List[FeedbackReport], Optional[str], bool, bool, int, Dict[str, int]]:
    """Elenca segnalazioni paginate a cursore keyset (created_at DESC, id DESC)."""
    sqlite_mode = is_sqlite_session(db)
    kpis = get_feedback_kpis(db)

    base_q = db.query(FeedbackReport).outerjoin(User, FeedbackReport.user_id == User.id)
    filtered_q = _apply_feedback_filters(
        base_q,
        status_filter=status_filter,
        severity_filter=severity_filter,
        report_type_filter=report_type_filter,
        q=q,
    )

    has_filters = any(
        [
            bool(status_filter),
            bool(severity_filter),
            bool(report_type_filter),
            bool((q or "").strip()),
        ]
    )
    filtered_count = (
        int(filtered_q.with_entities(func.count(FeedbackReport.id)).scalar() or 0)
        if has_filters
        else kpis["total"]
    )

    decoded, cursor_reset = decode_grid_cursor(
        cursor,
        expected_sort_by="created_at",
        expected_sort_dir="desc",
        value_type="datetime",
        nullable=False,
        sqlite_mode=sqlite_mode,
    )

    page_q = filtered_q.options(contains_eager(FeedbackReport.user))
    if decoded is not None:
        page_q = page_q.filter(
            build_keyset_pair_predicate(
                FeedbackReport.created_at,
                FeedbackReport.id,
                sort_dir="desc",
                cursor_val=decoded["v"],
                cursor_id=decoded["id"],
            )
        )

    rows = (
        page_q.order_by(desc(FeedbackReport.created_at), desc(FeedbackReport.id))
        .limit(limit + 1)
        .all()
    )
    has_more = len(rows) > limit
    visible = rows[:limit]
    next_cursor: Optional[str] = None
    if has_more and visible:
        last_item = visible[-1]
        next_cursor = encode_grid_cursor(
            sort_by="created_at",
            sort_dir="desc",
            row_id=last_item.id,
            sort_value=last_item.created_at,
        )

    return visible, next_cursor, has_more, cursor_reset, filtered_count, kpis


def list_reports(
    db: Session,
    status_filter: Optional[str] = None,
    severity_filter: Optional[str] = None,
    report_type_filter: Optional[str] = None,
    limit: Optional[int] = None,
) -> List[FeedbackReport]:
    """Elenca le segnalazioni (endpoint legacy v15.9.18, senza OFFSET)."""
    query = db.query(FeedbackReport).options(joinedload(FeedbackReport.user))
    query = _apply_feedback_filters(
        query,
        status_filter=status_filter,
        severity_filter=severity_filter,
        report_type_filter=report_type_filter,
    )
    query = query.order_by(desc(FeedbackReport.created_at), desc(FeedbackReport.id))
    if limit is not None:
        query = query.limit(limit)
    return query.all()


def list_by_user(
    db: Session,
    user_id: int,
    limit: Optional[int] = None,
) -> List[FeedbackReport]:
    """Elenca le segnalazioni inviate da uno specifico utente."""
    query = (
        db.query(FeedbackReport)
        .filter(FeedbackReport.user_id == user_id)
        .order_by(desc(FeedbackReport.created_at), desc(FeedbackReport.id))
    )
    if limit is not None:
        query = query.limit(limit)
    return query.all()


def delete(db: Session, report: FeedbackReport) -> None:
    """Elimina definitivamente un report."""
    db.delete(report)
    db.commit()
