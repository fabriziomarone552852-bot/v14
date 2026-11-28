"""Pydantic schemas for the Quotes domain."""
from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class DailyQuoteResponse(BaseModel):
    """Citazione del giorno sincronizzata lato server."""

    id: int
    text: str
    author: str
    quote_date: date
    is_personal: bool = False
    base_count: int = 0
    personal_count: int = 0


class PersonalQuoteCreate(BaseModel):
    """Payload per creare una citazione personale."""

    text: str = Field(..., min_length=1, max_length=2000)
    author: Optional[str] = Field(None, max_length=200)


class PersonalQuoteUpdate(BaseModel):
    """Payload per aggiornare una citazione personale."""

    text: Optional[str] = Field(None, min_length=1, max_length=2000)
    author: Optional[str] = Field(None, max_length=200)


class PersonalQuoteResponse(BaseModel):
    """Singola citazione personale dell'utente."""

    id: int
    text: str
    author: Optional[str] = None
    display_author: str
    created_at: datetime
    updated_at: Optional[datetime] = None


class BaseQuoteResponse(BaseModel):
    """Singola citazione base letta dal file quotes.csv."""

    ref_id: str
    text: str
    author: str


class PersonalQuotesOverviewResponse(BaseModel):
    """Lista citazioni personali e base con conteggi informativi del mazzo."""

    items: List[PersonalQuoteResponse]
    base_items: List[BaseQuoteResponse]
    base_count: int
    personal_count: int
