"""
Gestione condivisa del contesto TLS (`ssl.SSLContext`) per `httpx` (`v15.9.16`, `TECH-011`).

Motivazione misurata:
In `httpx`, ogni istanziazione `httpx.AsyncClient()` / `httpx.Client()` con `verify=True` (default)
invoca `ssl.create_default_context(cafile=certifi.where())` in modo sincrono sull'event loop,
leggendo e facendo il parsing dell'intero bundle `cacert.pem` da disco (~15-600 ms per client).
Sotto una raffica di 60-80 richieste esterne contemporanee questo congelava l'event loop per decine di secondi.

In Python la classe `ssl.SSLContext` è progettata per essere creata una sola volta e condivisa in modo
thread-safe tra tutte le connessioni TLS. Questo modulo costruisce e mette in cache il contesto TLS
predefinito (`verify=True, cert=None`), lasciando invariato qualsiasi caso personalizzato (`verify=False`,
percorsi custom o certificati client).
"""
from __future__ import annotations

import os
import ssl
import threading
from typing import Any

import httpx
import httpx._config
import httpx._transports.default

_ORIG_CREATE_SSL_CONTEXT = httpx._config.create_ssl_context
_SSL_CACHE_LOCK = threading.Lock()
_SSL_CONTEXT_CACHE: dict[tuple[bool, str, str], ssl.SSLContext] = {}
_INSTALLED = False


def get_shared_default_ssl_context(trust_env: bool = True) -> ssl.SSLContext:
    """Restituisce l'`ssl.SSLContext` predefinito condiviso, ricalcolandolo solo se cambiano `SSL_CERT_*`."""
    cert_file = os.environ.get("SSL_CERT_FILE", "") if trust_env else ""
    cert_dir = os.environ.get("SSL_CERT_DIR", "") if trust_env else ""
    cache_key = (bool(trust_env), cert_file, cert_dir)

    cached = _SSL_CONTEXT_CACHE.get(cache_key)
    if cached is not None:
        return cached

    with _SSL_CACHE_LOCK:
        cached = _SSL_CONTEXT_CACHE.get(cache_key)
        if cached is None:
            cached = _ORIG_CREATE_SSL_CONTEXT(verify=True, cert=None, trust_env=trust_env)
            _SSL_CONTEXT_CACHE[cache_key] = cached
        return cached


def _cached_create_ssl_context(
    verify: ssl.SSLContext | str | bool = True,
    cert: Any = None,
    trust_env: bool = True,
) -> ssl.SSLContext:
    if verify is True and cert is None:
        return get_shared_default_ssl_context(trust_env=trust_env)
    return _ORIG_CREATE_SSL_CONTEXT(verify=verify, cert=cert, trust_env=trust_env)


def install_shared_httpx_ssl_context() -> ssl.SSLContext:
    """
    Pre-riscalda il bundle CA una sola volta all'avvio e attiva il riuso automatico
    dell'`SSLContext` predefinito per tutti i client `httpx` dell'applicazione
    (incluse le 9 route Serie TV in allowlist senza modificarne il codice).
    """
    global _INSTALLED
    ctx = get_shared_default_ssl_context(trust_env=True)
    if not _INSTALLED:
        httpx.create_ssl_context = _cached_create_ssl_context  # type: ignore[assignment]
        httpx._config.create_ssl_context = _cached_create_ssl_context  # type: ignore[assignment]
        httpx._transports.default.create_ssl_context = _cached_create_ssl_context  # type: ignore[assignment]
        _INSTALLED = True
    return ctx
