"""Pydantic schemas for Admin Events and Tasks paginated data grids (PERF-007)."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class AdminEventItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    username: str
    titolo: str
    descrizione: Optional[str] = None
    data_inizio: datetime
    data_fine: Optional[datetime] = None
    tutto_il_giorno: bool = False
    luogo: Optional[str] = None
    user_category_id: Optional[int] = None
    category_name: Optional[str] = None
    rrule: Optional[str] = None
    linked_tasks_count: int = 0
    is_text_masked: bool = False
    has_anomaly: bool = False
    anomaly_types: List[str] = Field(default_factory=list)


class AdminEventUpdate(BaseModel):
    titolo: Optional[str] = None
    descrizione: Optional[str] = None
    data_inizio: Optional[datetime] = None
    data_fine: Optional[datetime] = None
    tutto_il_giorno: Optional[bool] = None
    luogo: Optional[str] = None
    user_category_id: Optional[int] = None
    user_id: Optional[int] = None
    rrule: Optional[str] = None


class AdminEventsPageResponse(BaseModel):
    items: List[AdminEventItem]
    next_cursor: Optional[str] = None
    has_more: bool = False
    cursor_reset: bool = False
    total_count: int = 0
    filtered_count: int = 0
    anomalies_count: int = 0


class AdminTaskItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    username: str
    titolo: str
    descrizione: Optional[str] = None
    data_start: datetime
    data_scadenza: Optional[datetime] = None
    priorita: str
    fatto: bool = False
    data_fatto: Optional[datetime] = None
    luogo: Optional[str] = None
    user_category_id: Optional[int] = None
    category_name: Optional[str] = None
    parent_id: Optional[int] = None
    is_text_masked: bool = False
    has_anomaly: bool = False
    anomaly_types: List[str] = Field(default_factory=list)


class AdminTaskUpdate(BaseModel):
    titolo: Optional[str] = None
    descrizione: Optional[str] = None
    data_start: Optional[datetime] = None
    data_scadenza: Optional[datetime] = None
    priorita: Optional[str] = None
    fatto: Optional[bool] = None
    luogo: Optional[str] = None
    user_category_id: Optional[int] = None
    user_id: Optional[int] = None


class AdminTasksPageResponse(BaseModel):
    items: List[AdminTaskItem]
    next_cursor: Optional[str] = None
    has_more: bool = False
    cursor_reset: bool = False
    total_count: int = 0
    filtered_count: int = 0
    completed_count: int = 0
    anomalies_count: int = 0


class AdminBulkDeletePayload(BaseModel):
    ids: List[int] = Field(..., min_length=1, max_length=200)


class AdminBulkDeleteResponse(BaseModel):
    deleted_count: int
    missing_ids: List[int] = Field(default_factory=list)
