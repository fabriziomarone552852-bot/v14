"""Router HTTP per i log delle abitudini (prefix /habit-log)."""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.core import deps
from backend.domains.habits import habit_log_service as service
from backend.domains.habits import schemas
from backend.domains.users.models import User

router = APIRouter(prefix="/habit-log", tags=["habit_log"])


@router.get("", response_model=List[schemas.HabitLogResponse])
@router.get("/", response_model=List[schemas.HabitLogResponse], include_in_schema=False)
def list_habit_logs(
    habit_id: Optional[int] = Query(default=None),
    dal: Optional[date] = Query(default=None),
    al: Optional[date] = Query(default=None),
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    return service.list_logs(db, current_user, habit_id, dal, al)


@router.get("/page", response_model=schemas.HabitLogPageResponse)
@router.get("/page/", response_model=schemas.HabitLogPageResponse, include_in_schema=False)
def list_habit_logs_page(
    habit_id: int = Query(..., ge=1),
    limit: int = Query(default=30, ge=1, le=100),
    cursor: Optional[str] = Query(default=None),
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    return service.list_logs_page(db, current_user, habit_id, limit=limit, cursor=cursor)


@router.get("/{habit_id}/{data_riferimento}", response_model=schemas.HabitLogToggleResponse)
@router.get("/{habit_id}/{data_riferimento}/", response_model=schemas.HabitLogToggleResponse, include_in_schema=False)
def get_habit_log(
    habit_id: int,
    data_riferimento: date,
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    return service.get_log_state(db, current_user, habit_id, data_riferimento)


@router.post("", response_model=schemas.HabitLogToggleResponse, status_code=status.HTTP_201_CREATED)
@router.post("/", response_model=schemas.HabitLogToggleResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_or_increment_habit_log(
    log_in: schemas.HabitLogCreate,
    habit_id: int = Query(...),
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    return service.increment(db, current_user, habit_id, log_in.data_riferimento)


@router.post("/toggle", response_model=schemas.HabitLogToggleResponse)
@router.post("/toggle/", response_model=schemas.HabitLogToggleResponse, include_in_schema=False)
def toggle_habit_log(
    log_in: schemas.HabitLogCreate,
    habit_id: int = Query(...),
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    return service.increment(db, current_user, habit_id, log_in.data_riferimento)


@router.post("/decrement", response_model=schemas.HabitLogToggleResponse)
@router.post("/decrement/", response_model=schemas.HabitLogToggleResponse, include_in_schema=False)
def decrement_habit_log(
    log_in: schemas.HabitLogCreate,
    habit_id: int = Query(...),
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    return service.decrement(db, current_user, habit_id, log_in.data_riferimento)


@router.delete("/{habit_id}/{data_riferimento}", status_code=status.HTTP_204_NO_CONTENT)
@router.delete("/{habit_id}/{data_riferimento}/", status_code=status.HTTP_204_NO_CONTENT, include_in_schema=False)
def delete_habit_log(
    habit_id: int,
    data_riferimento: date,
    current_user: User = Depends(deps.get_current_app_user),
    db: Session = Depends(deps.get_db),
):
    service.delete_log(db, current_user, habit_id, data_riferimento)
