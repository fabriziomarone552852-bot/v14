"""Time Capsules domain Pydantic schemas."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import Field, field_validator

from backend.core.schemas import ORMBaseModel, StrictBaseModel


class TimeCapsuleCreate(StrictBaseModel):
    """Payload per sigillare una nuova capsula temporale."""

    title: Optional[str] = Field(None, max_length=200)
    content: str = Field(..., min_length=1)
    unlock_at: datetime

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None

    @field_validator("content")
    @classmethod
    def _validate_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Il contenuto della lettera non può essere vuoto.")
        return cleaned


class TimeCapsuleResponse(ORMBaseModel):
    """Capsula temporale già sbloccata (mai restituita prima di unlock_at)."""

    id: int
    user_id: int
    title: Optional[str] = None
    content: str
    created_at: datetime
    unlock_at: datetime
    unlock_notified_at: Optional[datetime] = None
    read_at: Optional[datetime] = None


class TimeCapsuleOverviewResponse(StrictBaseModel):
    """Panoramica capsule: contatore anonimo delle sigillate + elenco delle sbloccate."""

    sealed_count: int
    unlocked: List[TimeCapsuleResponse]


class TimeCapsuleSealReceiptResponse(StrictBaseModel):
    """Conferma minima di sigillatura senza esporre nuovamente il testo."""

    id: int
    created_at: datetime
    unlock_at: datetime
    sealed_count: int
