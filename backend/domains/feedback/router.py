"""HTTP Router for the Feedback domain (prefix /feedback)."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from backend.core import deps
from backend.domains.feedback import schemas, service
from backend.domains.users.models import User

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post(
    "/reports",
    response_model=schemas.FeedbackReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Invia una nuova segnalazione di bug, errore o suggerimento",
)
def create_feedback_report(
    payload: schemas.FeedbackReportCreate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_app_user),
):
    return service.create_report(db, current_user, payload)


@router.get(
    "/reports/page",
    response_model=schemas.FeedbackReportsPageResponse,
    summary="Elenca le segnalazioni paginate a cursore con KPI SQL (Solo SuperUser)",
)
def list_feedback_reports_page(
    limit: int = Query(30, ge=1, le=100),
    cursor: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    severity_filter: Optional[str] = Query(None, alias="severity"),
    report_type_filter: Optional[str] = Query(None, alias="type"),
    q: Optional[str] = Query(None, max_length=200),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    return service.list_reports_page(
        db,
        limit=limit,
        cursor=cursor,
        status_filter=None if status_filter in (None, "all") else status_filter,
        severity_filter=None if severity_filter in (None, "all") else severity_filter,
        report_type_filter=None if report_type_filter in (None, "all") else report_type_filter,
        q=q,
    )


@router.get(
    "/reports",
    response_model=List[schemas.FeedbackReportResponse],
    deprecated=True,
    summary="Elenca tutte le segnalazioni (Legacy v15.9.18, Solo SuperUser)",
)
def list_feedback_reports(
    status_filter: Optional[str] = Query(None, alias="status", description="Filtra per status: new, in_progress, resolved, dismissed"),
    severity_filter: Optional[str] = Query(None, alias="severity", description="Filtra per gravità: low, medium, high, critical"),
    report_type_filter: Optional[str] = Query(None, alias="type", description="Filtra per tipologia: bug, visual, feature_request, other"),
    limit: Optional[int] = Query(None, ge=1, le=1000),
    offset: Optional[int] = Query(None, ge=0, deprecated=True),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    _ = offset
    return service.list_reports(
        db,
        status_filter=status_filter,
        severity_filter=severity_filter,
        report_type_filter=report_type_filter,
        limit=limit,
    )


@router.get(
    "/my-reports",
    response_model=List[schemas.FeedbackReportResponse],
    summary="Elenca le proprie segnalazioni inviate",
)
def list_my_reports(
    limit: Optional[int] = Query(None, ge=1, le=1000),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_app_user),
):
    return service.list_my_reports(db, current_user, limit=limit)


@router.get(
    "/reports/{report_id}",
    response_model=schemas.FeedbackReportResponse,
    summary="Dettaglio di una singola segnalazione",
)
def get_feedback_report(
    report_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_app_user),
):
    return service.get_report_by_id(db, current_user, report_id)


@router.patch(
    "/reports/{report_id}",
    response_model=schemas.FeedbackReportResponse,
    summary="Aggiorna stato e note amministrative (Solo SuperUser)",
)
def update_feedback_report(
    report_id: int,
    payload: schemas.FeedbackReportUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    return service.update_report(db, report_id, payload)


@router.delete(
    "/reports/{report_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Elimina definitivamente una segnalazione (Solo SuperUser)",
)
def delete_feedback_report(
    report_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    service.delete_report(db, report_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
