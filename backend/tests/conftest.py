from __future__ import annotations

import pytest
from sqlalchemy.engine import Engine

from backend.core.database import engine as default_engine
from backend.tests.sql_query_counter import SQLQueryCounter, count_sql_queries


@pytest.fixture()
def sql_query_counter():
    """Fixture pytest che espone una factory `with sql_query_counter(eng) as counter:`."""

    def _factory(target_engine: Engine = default_engine):
        return count_sql_queries(target_engine)

    return _factory
