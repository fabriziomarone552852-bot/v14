from __future__ import annotations

import re
from typing import Iterator

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import backend.core.database as core_database
from backend.core.database import Base, engine as default_engine
import backend.domains.system_boot.guards as boot_guards
from backend.tests.sql_query_counter import SQLQueryCounter, count_sql_queries

_PG_WRITE_SQL_RE = re.compile(
    r"^\s*(?:WITH\b[\s\S]*?\b)?(INSERT|UPDATE|DELETE|TRUNCATE|CREATE|DROP|ALTER|MERGE|REPLACE|COPY|GRANT|REVOKE)\b",
    re.IGNORECASE,
)

_CURRENT_TEST_STATE: dict[str, object] = {
    "nodeid": None,
    "allow_pg_writes": True,
}


def _pg_write_guard_listener(conn, cursor, statement, parameters, context, executemany):
    if _CURRENT_TEST_STATE.get("allow_pg_writes", True):
        return
    sql_text = (statement or "").strip()
    if not sql_text:
        return
    # Rimozione commenti SQL iniziali prima del controllo verbo
    cleaned = re.sub(r"^(?:\s*--[^\n]*\n|\s*/\*[\s\S]*?\*/\s*)+", "", sql_text)
    if _PG_WRITE_SQL_RE.match(cleaned):
        nodeid = _CURRENT_TEST_STATE.get("nodeid") or "<sconosciuto>"
        preview = " ".join(cleaned.split())[:140]
        raise RuntimeError(
            f"BLOCCO PROTEZIONE PG17: il test '{nodeid}' non è dichiarato come test PG17 "
            f"(@pytest.mark.pg17 o 'pg17' nel nome) ma ha tentato una scrittura su PostgreSQL "
            f"({preview}). Usa `sqlite_isolated_session` oppure dichiara esplicitamente il test come PG17."
        )


if default_engine.dialect.name == "postgresql":
    event.listen(default_engine, "before_cursor_execute", _pg_write_guard_listener)


@pytest.fixture(autouse=True)
def _enforce_pg17_write_isolation(request: pytest.FixtureRequest) -> Iterator[None]:
    """
    Protezione globale: qualsiasi test NON marcato `@pytest.mark.pg17` e senza `pg17` nel nome/modulo
    non può mai eseguire scritture SQL sul database PostgreSQL reale (`test-smart`).
    """
    nodeid = request.node.nodeid
    is_pg17_declared = (
        request.node.get_closest_marker("pg17") is not None
        or request.node.get_closest_marker("load_pg17") is not None
        or "pg17" in nodeid.lower()
    )
    prev_nodeid = _CURRENT_TEST_STATE.get("nodeid")
    prev_allow = _CURRENT_TEST_STATE.get("allow_pg_writes", True)
    _CURRENT_TEST_STATE["nodeid"] = nodeid
    _CURRENT_TEST_STATE["allow_pg_writes"] = is_pg17_declared
    try:
        yield
    finally:
        _CURRENT_TEST_STATE["nodeid"] = prev_nodeid
        _CURRENT_TEST_STATE["allow_pg_writes"] = prev_allow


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
