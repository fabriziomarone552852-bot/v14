"""
Modello SQLAlchemy per la cache persistente dei servizi esterni (`v15.9.19`, `PERF-005`).

Tabella dedicata `external_service_cache` (separata da `config`) per conservare
l'ultima copia valida di Meteo Open-Meteo, Cinema ComingSoon e stato sincronizzazione
Google Calendar anche dopo riavvii del container, con potatura LRU O(1) per namespace
e campo `valid_for_date` per la validità giornaliera in `Europe/Rome`.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.core.database import Base


class ExternalServiceCache(Base):
    __tablename__ = "external_service_cache"

    cache_key: Mapped[str] = mapped_column(String(160), primary_key=True)
    namespace: Mapped[str] = mapped_column(String(40), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    cached_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    valid_for_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        Index("ix_external_service_cache_ns_cached", "namespace", "cached_at"),
    )
