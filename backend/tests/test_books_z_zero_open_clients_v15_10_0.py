"""
Test finale (ordinato per ultimo tra `test_books_*.py`) che garantisce
0 `httpx.AsyncClient` / `httpx.Client` aperti e `_shared_clients` vuoto
dopo l'esecuzione dei test Libri.
"""
from __future__ import annotations

import gc

import httpx

from backend.domains.trackers import book_provider_runtime as rt


def test_books_zero_open_httpx_clients_remaining():
    gc.collect()
    open_clients = [
        o
        for o in gc.get_objects()
        if isinstance(o, (httpx.Client, httpx.AsyncClient)) and not getattr(o, "is_closed", True)
    ]
    assert len(rt._shared_clients) == 0, f"_shared_clients non vuoto: {len(rt._shared_clients)}"
    assert open_clients == [], f"Trovati {len(open_clients)} client httpx rimasti aperti: {open_clients!r}"
