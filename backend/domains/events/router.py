"""Router HTTP del dominio Events (prefix /events)."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from backend.core import deps
from backend.domains.events import schemas, service
from backend.domains.users.models import User

router = APIRouter(prefix="/events", tags=["events"])


@router.post("", response_model=schemas.EventResponse, status_code=status.HTTP_201_CREATED)
def create_event(
    event_in: schemas.EventCreate,
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    return service.create_event(db, current_user, event_in)


@router.get("", response_model=schemas.PaginatedEvents)
def get_events(
    start_date: Optional[date] = Query(
        None,
        description="Inizio range per espandere ricorrenze",
    ),
    end_date: Optional[date] = Query(
        None,
        description="Fine range per espandere ricorrenze",
    ),
    titolo: Optional[str] = None,
    descrizione: Optional[str] = None,
    luogo: Optional[str] = None,
    user_category_id: Optional[int] = Query(
        None,
        description="ID della categoria utente da usare come filtro",
    ),
    tutto_il_giorno: Optional[bool] = None,
    limit: Optional[int] = Query(default=None, ge=1, le=5000),
    offset: Optional[int] = Query(default=None, ge=0),
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    return service.list_events(
        db,
        current_user,
        titolo=titolo,
        descrizione=descrizione,
        luogo=luogo,
        user_category_id=user_category_id,
        tutto_il_giorno=tutto_il_giorno,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=offset,
    )


@router.patch("/{event_id}", response_model=schemas.EventResponse)
def update_event(
    event_id: int,
    event_in: schemas.EventUpdate,
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    return service.update_event(db, current_user, event_id, event_in)


@router.post(
    "/{event_id}/tasks",
    response_model=schemas.EventTaskCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_event_task(
    event_id: int,
    task_in: schemas.EventTaskQuickCreate,
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    return service.create_event_task(db, current_user, event_id, task_in)


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_event(
    event_id: int,
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    service.delete_event(db, current_user, event_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)