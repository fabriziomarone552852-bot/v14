from __future__ import annotations

from typing import Iterator

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import backend.core.database as core_database
from backend.core.database import Base, engine as default_engine
import backend.domains.system_boot.guards as boot_guards
from backend.tests.sql_query_counter import SQLQueryCounter, count_sql_queries


@pytest.fixture()
def sql_query_counter():
    """Fixture pytest che espone una factory `with sql_query_counter(eng) as counter:`."""

    def _factory(target_engine: Engine = default_engine):
        return count_sql_queries(target_engine)

    return _factory


@pytest.fixture()
def sqlite_isolated_session(monkeypatch: pytest.MonkeyPatch) -> Iterator[Session]:
    """
    Sessione SQLite in-memory isolata che reindirizza `backend.core.database.SessionLocal`
    allo stesso engine SQLite in-memory.
    Impedisce a qualsiasi middleware o rotta async (`run_with_db_in_thread`, `POST /manual`, ecc.)
    di raggiungere accidentalmente PostgreSQL (`test-smart`) durante un test unitario.
    """
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocalSqlite = sessionmaker(bind=engine)
    monkeypatch.setattr(core_database, "SessionLocal", SessionLocalSqlite)
    monkeypatch.setattr(boot_guards, "_cached_ready", True)
    db = SessionLocalSqlite()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()
