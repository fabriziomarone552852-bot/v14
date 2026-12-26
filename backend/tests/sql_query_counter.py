"""
Contatore riutilizzabile di query SQL (`TECH-011` / `docs/PERFORMANCE_GUIDE.md` A.4)
per verificare nei test automatici che gli endpoint eseguano un numero costante `O(1)`
di query SQL indipendentemente dal numero di elementi (`N=10` vs `N=200`).
"""
from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TypeVar

from sqlalchemy import event
from sqlalchemy.engine import Engine

R = TypeVar("R")


@dataclass
class SQLQueryCounter:
    """Raccoglie in modo thread-safe tutte le istruzioni SQL eseguite su un Engine."""

    statements: list[str] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.statements)

    def reset(self) -> None:
        self.statements.clear()


@contextmanager
def count_sql_queries(target_engine: Engine) -> Iterator[SQLQueryCounter]:
    counter = SQLQueryCounter()

    def _on_before_cursor_execute(
        _conn: object,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _executemany: bool,
    ) -> None:
        counter.statements.append(statement)

    event.listen(target_engine, "before_cursor_execute", _on_before_cursor_execute)
    try:
        yield counter
    finally:
        event.remove(target_engine, "before_cursor_execute", _on_before_cursor_execute)


def assert_constant_sql_queries(
    target_engine: Engine,
    run_small: Callable[[], R],
    run_large: Callable[[], R],
    *,
    max_queries: int | None = None,
) -> int:
    """
    Esegue `run_small` (es. 10 elementi) e `run_large` (es. 200 elementi) verificando che
    il numero di query SQL sia identico (`O(1)`, zero N+1) ed entro `max_queries` se indicato.
    """
    with count_sql_queries(target_engine) as small_counter:
        run_small()
    with count_sql_queries(target_engine) as large_counter:
        run_large()

    if small_counter.count != large_counter.count:
        raise AssertionError(
            f"Violazione O(1): query SQL cresciute da {small_counter.count} a {large_counter.count}.\n"
            f"Prime query: {large_counter.statements[:10]}"
        )
    if max_queries is not None and large_counter.count > max_queries:
        raise AssertionError(
            f"Troppe query SQL: {large_counter.count} > max_queries={max_queries}.\n"
            f"Query: {large_counter.statements}"
        )
    return large_counter.count
