"""
Test completi Blocco 2 `v15.9.19` (`PERF-005` — Resilienza Servizi Esterni):
1. Cache persistente a 2 livelli (`external_service_cache` RAM + DB) + potatura LRU per namespace.
2. Meteo Open-Meteo (Precisazione 8):
   - hit RAM -> riavvio simulato (svuotamento RAM) -> sopravvivenza da DB;
   - fallback stale-on-error entro 24h con `cached_at` e rimozione di ore e giorni passati (`Europe/Rome`);
   - oltre 24h di età -> `503 Previsioni non disponibili` (mai dati vecchi di oltre 24h);
   - storico meteo persistente con fallback stale-on-error.
3. Cinema ComingSoon (Precisazione 7):
   - validità stretta sulla data italiana (`Europe/Rome`) per provincia, orari film e palinsesto cinema;
   - fallback stale-on-error nello stesso giorno con data/ora e header `X-Vita-Cache-Stale` / `X-Vita-Cached-At`;
   - giorno successivo (cache di ieri) + ComingSoon irraggiungibile -> MAI orari di ieri, `503 Orari di oggi non disponibili`.
4. Google Calendar (Precisazione 9):
   - zero `urllib.request.urlopen` in `backend/domains/google_calendar/`;
   - fallback `200 OK` con data dell'ultima sincronizzazione valida quando Google non risponde (0 eventi toccati);
   - pull atomico: errore a metà transazione fa rollback completo (0 eventi persi);
   - push idempotente: sincronizzazione interrotta dopo creazione su Google non crea duplicati al giro successivo (`vita_event_id`);
   - rimozione riga cache `gcal_sync` su disconnessione E su eliminazione account (soft-delete, toggle-active admin, purge).
5. Verifica reale su PostgreSQL 17 (`test-smart`, `vita_test`) della tabella `external_service_cache`.
"""
from __future__ import annotations

import ast
import asyncio
from datetime import date, datetime, timedelta, timezone
import pathlib
from typing import Any

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session, sessionmaker

import backend.core.database as core_db
from backend.core.database import Base
from backend.core.external_cache import (
    clear_external_ram_cache,
    make_storage_key,
    read_db_cache_entry_sync,
    write_db_cache_entry_sync,
)
from backend.core.external_cache_models import ExternalServiceCache
from backend.core.models import import_all_models

import_all_models()

from backend.domains.admin import router as admin_router
from backend.domains.events.models import Event
from backend.domains.google_calendar import http_client as gcal_http
from backend.domains.google_calendar import repository as gcal_repo
from backend.domains.google_calendar import router as gcal_router
from backend.domains.google_calendar import service as gcal_service
from backend.domains.trackers import cinema_service
from backend.domains.trackers.movie_router import get_movie_showtimes
from backend.domains.users import repository as users_repo
from backend.domains.users.models import User
from backend.domains.weather import history as weather_history
from backend.domains.weather import service as weather_service
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart


def _make_sqlite_session() -> Session:
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    return sessionmaker(bind=eng, autoflush=False, autocommit=False)()


def _sample_open_meteo_payload(base_day: date) -> dict[str, Any]:
    prev_day = base_day - timedelta(days=1)
    next_day = base_day + timedelta(days=1)
    days = [prev_day, base_day, next_day]

    hourly_times: list[str] = []
    temps: list[float] = []
    codes: list[int] = []
    is_days: list[int] = []
    precips: list[float] = []
    probs: list[int] = []
    hums: list[float] = []
    winds: list[float] = []
    uvs: list[float] = []
    press: list[float] = []
    clouds: list[float] = []

    for d_idx, d in enumerate(days):
        for h in range(24):
            hourly_times.append(f"{d.isoformat()}T{h:02d}:00")
            temps.append(10.0 + d_idx + h * 0.2)
            codes.append(1 if 8 <= h <= 17 else 0)
            is_days.append(1 if 7 <= h <= 17 else 0)
            precips.append(0.0)
            probs.append(10)
            hums.append(60.0)
            winds.append(8.0)
            uvs.append(2.0 if 10 <= h <= 15 else 0.0)
            press.append(1015.0)
            clouds.append(20.0)

    return {
        "timezone": "Europe/Rome",
        "timezone_abbreviation": "CET",
        "elevation": 122.0,
        "current": {
            "time": f"{base_day.isoformat()}T10:00",
            "temperature_2m": 12.0,
            "apparent_temperature": 11.0,
            "relative_humidity_2m": 60,
            "is_day": 1,
            "precipitation": 0.0,
            "weather_code": 1,
            "cloud_cover": 20,
            "pressure_msl": 1015.0,
            "wind_speed_10m": 8.0,
            "wind_direction_10m": 180,
            "wind_gusts_10m": 12.0,
        },
        "hourly": {
            "time": hourly_times,
            "temperature_2m": temps,
            "apparent_temperature": temps,
            "relative_humidity_2m": hums,
            "precipitation_probability": probs,
            "precipitation": precips,
            "weather_code": codes,
            "wind_speed_10m": winds,
            "uv_index": uvs,
            "pressure_msl": press,
            "cloud_cover": clouds,
            "is_day": is_days,
        },
        "daily": {
            "time": [d.isoformat() for d in days],
            "weather_code": [2, 1, 0],
            "temperature_2m_min": [4.0, 5.0, 6.0],
            "temperature_2m_max": [12.0, 14.0, 15.0],
            "apparent_temperature_min": [3.0, 4.0, 5.0],
            "apparent_temperature_max": [11.0, 13.0, 14.0],
            "sunrise": [f"{d.isoformat()}T07:55" for d in days],
            "sunset": [f"{d.isoformat()}T16:50" for d in days],
            "uv_index_max": [2.0, 2.5, 3.0],
            "precipitation_sum": [0.0, 0.0, 0.0],
            "precipitation_probability_max": [10, 15, 5],
            "wind_speed_10m_max": [10.0, 12.0, 9.0],
            "wind_gusts_10m_max": [18.0, 20.0, 14.0],
            "wind_direction_10m_dominant": [180.0, 175.0, 190.0],
        },
    }


def _make_fake_async_client(response_factory: Any) -> type[Any]:
    class _FakeAsyncClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "_FakeAsyncClient":
            return self

        async def __aexit__(self, *args: Any) -> None:
            return None

        async def get(self, url: str, **kwargs: Any) -> Any:
            return response_factory(url, kwargs)

    return _FakeAsyncClient


class _FakeHttpResp:
    def __init__(self, status_code: int, *, json_data: Any = None, text: str = "") -> None:
        self.status_code = status_code
        self._json = json_data
        self.text = text

    def json(self) -> Any:
        return self._json


def test_external_cache_lru_pruning_per_namespace() -> None:
    clear_external_ram_cache()
    db = _make_sqlite_session()
    try:
        t0 = datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc)
        for i in range(5):
            write_db_cache_entry_sync(
                db,
                "ns_test",
                f"k{i}",
                {"v": i},
                cached_at=t0 + timedelta(minutes=i),
                max_entries=3,
            )
        write_db_cache_entry_sync(
            db,
            "ns_other",
            "keep_me",
            {"ok": True},
            cached_at=t0,
            max_entries=3,
        )

        rows_test = list(
            db.execute(
                select(ExternalServiceCache.cache_key).where(
                    ExternalServiceCache.namespace == "ns_test"
                )
            )
            .scalars()
            .all()
        )
        assert sorted(rows_test) == [
            make_storage_key("ns_test", "k2"),
            make_storage_key("ns_test", "k3"),
            make_storage_key("ns_test", "k4"),
        ]
        assert read_db_cache_entry_sync(db, "ns_other", "keep_me") is not None
    finally:
        clear_external_ram_cache()
        db.close()


def test_weather_2tier_cache_prunes_past_rome_and_rejects_over_24h(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    weather_service.clear_weather_ram_cache()
    db = _make_sqlite_session()
    try:
        base_day = date(2026, 12, 28)
        t_fetch_utc = datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc)  # 10:00 Europe/Rome
        payload = _sample_open_meteo_payload(base_day)
        calls = 0

        def _ok_resp(_url: str, _kwargs: Any) -> _FakeHttpResp:
            nonlocal calls
            calls += 1
            return _FakeHttpResp(200, json_data=payload)

        def _timeout_resp(_url: str, _kwargs: Any) -> _FakeHttpResp:
            nonlocal calls
            calls += 1
            raise httpx.ConnectTimeout("timeout")

        # 1) Live fetch: salva in RAM + external_service_cache DB
        monkeypatch.setattr(weather_service.httpx, "AsyncClient", _make_fake_async_client(_ok_resp))
        live = asyncio.run(
            weather_service.get_weather_forecast(
                45.4642, 9.19, "Milano", db=db, now_override_utc=t_fetch_utc
            )
        )
        assert calls == 1
        assert live.from_cache is False
        assert live.stale is False
        assert live.cached_at == t_fetch_utc.isoformat()

        # 2) Riavvio simulato (svuotamento RAM) dopo 10 min -> hit DB, 0 HTTP, ore/giorni passati rimossi
        weather_service.clear_weather_ram_cache()
        monkeypatch.setattr(weather_service.httpx, "AsyncClient", _make_fake_async_client(_timeout_resp))
        t_10m_utc = t_fetch_utc + timedelta(minutes=10)  # 10:10 Europe/Rome
        from_db = asyncio.run(
            weather_service.get_weather_forecast(
                45.4642, 9.19, "Milano", db=db, now_override_utc=t_10m_utc
            )
        )
        assert calls == 1  # zero nuove chiamate HTTP
        assert from_db.from_cache is True
        assert from_db.stale is False
        assert all(d.date >= "2026-12-28" for d in from_db.daily)
        assert all(h.time[:13] >= "2026-12-28T10" for h in from_db.hourly)

        # 3) Dopo 5 ore (> 30m TTL, <= 24h) + Open-Meteo down -> stale fallback filtrato alle 15:00 Rome
        weather_service.clear_weather_ram_cache()
        t_5h_utc = t_fetch_utc + timedelta(hours=5)  # 15:00 Europe/Rome
        stale_res = asyncio.run(
            weather_service.get_weather_forecast(
                45.4642, 9.19, "Milano", db=db, now_override_utc=t_5h_utc
            )
        )
        assert calls == 2
        assert stale_res.from_cache is True
        assert stale_res.stale is True
        assert stale_res.cached_at == t_fetch_utc.isoformat()
        assert stale_res.updated_at == t_fetch_utc.isoformat()
        assert all(d.date >= "2026-12-28" for d in stale_res.daily)
        assert all(h.time[:13] >= "2026-12-28T15" for h in stale_res.hourly)
        assert stale_res.current.time == "2026-12-28T15:00"

        # 4) Dopo 25 ore (> 24h max stale) + Open-Meteo down -> 503 "Previsioni non disponibili"
        weather_service.clear_weather_ram_cache()
        t_25h_utc = t_fetch_utc + timedelta(hours=25)
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(
                weather_service.get_weather_forecast(
                    45.4642, 9.19, "Milano", db=db, now_override_utc=t_25h_utc
                )
            )
        assert exc_info.value.status_code == 503
        assert exc_info.value.detail == "Previsioni non disponibili"

        # 5) Weather History: persistenza DB + fallback stale-on-error
        monkeypatch.setattr(weather_history.httpx, "AsyncClient", _make_fake_async_client(_ok_resp))
        hist_live = asyncio.run(
            weather_history.get_weather_history(
                45.4642, 9.19, "2026-12-20", "2026-12-22", db=db, now_override_utc=t_fetch_utc
            )
        )
        assert hist_live.from_cache is False and hist_live.stale is False

        weather_service.clear_weather_ram_cache()
        monkeypatch.setattr(weather_history.httpx, "AsyncClient", _make_fake_async_client(_timeout_resp))
        hist_stale = asyncio.run(
            weather_history.get_weather_history(
                45.4642,
                9.19,
                "2026-12-20",
                "2026-12-22",
                db=db,
                now_override_utc=t_fetch_utc + timedelta(hours=20),
            )
        )
        assert hist_stale.from_cache is True and hist_stale.stale is True
    finally:
        weather_service.clear_weather_ram_cache()
        db.close()


_SAMPLE_PROVINCE_HTML = """
<a class="cs-btn secondary tag" href="/cinema/milano/anteo-palazzo/826/" title="Anteo">Anteo Palazzo</a>
<div class="header-scheda streaming min no-bg container-fluid pbm">
  <a href="/cinema/milano/?idf=22579" class="titolo h1">Dune Parte Due</a>
  <b>Genere:</b><span>Fantascienza</span>
</div>
"""

_SAMPLE_SHOWTIMES_HTML = """
<div class="cs-box col-xs-12 mbm">
  <a href="/cinema/milano/anteo-palazzo/826/"><div class="h2 titolo">Anteo Palazzo</div></a>
  <p class="descrizione p-small">Piazza XXV Aprile 8</p>
  <div class="meta mbm"><b>Sala 1</b><b>Posti</b> 220<b>Orari e prezzi:</b> 17:30 - 20:45</div>
</div>
"""

_SAMPLE_SCHEDULE_HTML = """
<h1 class="h1">Anteo Palazzo</h1><p>telefono: <span>02 6597732</span></p>
<div class="header-scheda streaming min no-bg container-fluid pbm">
  <a href="/cinema/milano/?idf=22579" class="titolo h1">Dune Parte Due</a>
  <i class="fx"></i> Sala 1</span><span><i class="fx clock"></i> 17:30 - 20:45</span>
</div>
"""


def test_cinema_same_day_validity_headers_and_never_serves_yesterday(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cinema_service.clear_cinema_ram_cache()
    db = _make_sqlite_session()
    try:
        t_today_10 = datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc)  # 10:00 Rome
        t_today_14 = datetime(2026, 12, 28, 13, 0, tzinfo=timezone.utc)  # 14:00 Rome (> 2h TTL, stesso giorno)
        t_tomorrow_08 = datetime(2026, 12, 29, 7, 0, tzinfo=timezone.utc)  # 08:00 Rome (giorno dopo!)

        def _ok_html(url: str, _kwargs: Any) -> _FakeHttpResp:
            if "?idf=" in url:
                return _FakeHttpResp(200, text=_SAMPLE_SHOWTIMES_HTML)
            if "/anteo-palazzo/826/" in url:
                return _FakeHttpResp(200, text=_SAMPLE_SCHEDULE_HTML)
            return _FakeHttpResp(200, text=_SAMPLE_PROVINCE_HTML)

        def _down_html(_url: str, _kwargs: Any) -> _FakeHttpResp:
            raise httpx.ConnectTimeout("comingsoon down")

        monkeypatch.setattr(cinema_service.httpx, "AsyncClient", _make_fake_async_client(_ok_html))

        # 1) Popola cache di oggi (2026-12-28)
        prov = asyncio.run(
            cinema_service.fetch_province_cinemas_and_movies("milano", db=db, now_override_utc=t_today_10)
        )
        assert prov.stale is False and prov.valid_for_date == "2026-12-28"
        assert len(prov.movies) == 1 and prov.movies[0].idf == "22579"

        st_items, st_meta = asyncio.run(
            cinema_service.fetch_movie_showtimes_with_meta("milano", "22579", db=db, now_override_utc=t_today_10)
        )
        assert st_meta.stale is False and len(st_items) == 1
        assert st_items[0].rooms[0].showtimes == ["17:30", "20:45"]

        sched = asyncio.run(
            cinema_service.fetch_cinema_schedule("milano", "anteo-palazzo", "826", db=db, now_override_utc=t_today_10)
        )
        assert sched.stale is False and len(sched.movies) == 1

        # 2) Stesso giorno dopo 4 ore (> 2h TTL) + riavvio RAM + ComingSoon down -> serve cache di OGGI con stale=True
        cinema_service.clear_cinema_ram_cache()
        monkeypatch.setattr(cinema_service.httpx, "AsyncClient", _make_fake_async_client(_down_html))

        prov_stale = asyncio.run(
            cinema_service.fetch_province_cinemas_and_movies("milano", db=db, now_override_utc=t_today_14)
        )
        assert prov_stale.from_cache is True and prov_stale.stale is True
        assert prov_stale.cached_at == t_today_10.isoformat()
        assert prov_stale.valid_for_date == "2026-12-28"

        st_stale, st_stale_meta = asyncio.run(
            cinema_service.fetch_movie_showtimes_with_meta("milano", "22579", db=db, now_override_utc=t_today_14)
        )
        assert st_stale_meta.from_cache is True and st_stale_meta.stale is True
        assert len(st_stale) == 1

        sched_stale = asyncio.run(
            cinema_service.fetch_cinema_schedule("milano", "anteo-palazzo", "826", db=db, now_override_utc=t_today_14)
        )
        assert sched_stale.from_cache is True and sched_stale.stale is True

        # 3) Verifica header X-Vita-* sulla route /cinema/province/{slug}/movie/{idf}
        from fastapi import Response as FastAPIResponse

        async def _fake_with_meta(**_kw: Any):
            return st_stale, st_stale_meta

        with monkeypatch.context() as mp:
            mp.setattr(cinema_service, "fetch_movie_showtimes_with_meta", _fake_with_meta)
            resp_obj = FastAPIResponse()
            route_items = asyncio.run(
                get_movie_showtimes("milano", "22579", resp_obj, current_user=User(id=1, username="u", email="u@x", password_hash="x"))
            )
        assert len(route_items) == 1
        assert resp_obj.headers["X-Vita-Cache-Stale"] == "true"
        assert resp_obj.headers["X-Vita-From-Cache"] == "true"
        assert resp_obj.headers["X-Vita-Cached-At"] == t_today_10.isoformat()
        assert resp_obj.headers["X-Vita-Valid-Date"] == "2026-12-28"
    finally:
        cinema_service.clear_cinema_ram_cache()
        db.close()

    # 4) Giorno successivo (cache di ieri!) + ComingSoon down -> MAI orari di ieri!
    db2 = _make_sqlite_session()
    try:
        t_yesterday = datetime(2026, 12, 28, 18, 0, tzinfo=timezone.utc)
        t_next_day = datetime(2026, 12, 29, 7, 0, tzinfo=timezone.utc)

        monkeypatch.setattr(cinema_service.httpx, "AsyncClient", _make_fake_async_client(_ok_html))
        asyncio.run(cinema_service.fetch_province_cinemas_and_movies("milano", db=db2, now_override_utc=t_yesterday))
        asyncio.run(cinema_service.fetch_movie_showtimes("milano", "22579", db=db2, now_override_utc=t_yesterday))
        asyncio.run(cinema_service.fetch_cinema_schedule("milano", "anteo-palazzo", "826", db=db2, now_override_utc=t_yesterday))

        cinema_service.clear_cinema_ram_cache()
        monkeypatch.setattr(cinema_service.httpx, "AsyncClient", _make_fake_async_client(_down_html))

        for coro_fn in (
            lambda: cinema_service.fetch_province_cinemas_and_movies("milano", db=db2, now_override_utc=t_next_day),
            lambda: cinema_service.fetch_movie_showtimes("milano", "22579", db=db2, now_override_utc=t_next_day),
            lambda: cinema_service.fetch_cinema_schedule("milano", "anteo-palazzo", "826", db=db2, now_override_utc=t_next_day),
        ):
            with pytest.raises(HTTPException) as exc_info:
                asyncio.run(coro_fn())
            assert exc_info.value.status_code == 503
            assert exc_info.value.detail == "Orari di oggi non disponibili"
    finally:
        cinema_service.clear_cinema_ram_cache()
        db2.close()


def test_google_calendar_resilience_atomic_idempotent_and_cache_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_external_ram_cache()

    # 1) Verifica statica AST: zero chiamate/import urllib.request.urlopen in google_calendar
    gcal_dir = pathlib.Path(__file__).resolve().parents[1] / "domains" / "google_calendar"
    for py_file in gcal_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=py_file.name)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "urlopen":
                pytest.fail(f"Trovata chiamata urlopen in {py_file.name}:{node.lineno}")
            if isinstance(node, ast.Name) and node.id == "urlopen":
                pytest.fail(f"Trovato riferimento urlopen in {py_file.name}:{node.lineno}")

    db = _make_sqlite_session()
    try:
        user = users_repo.create_user(db, "gcal_user", "gcal@example.com", "hash")
        admin = users_repo.create_user(db, "gcal_admin", "admin@example.com", "hash")
        admin.is_superuser = True
        db.commit()

        gcal_repo.save_or_update_auth(
            db,
            user.id,
            google_email="gcal@gmail.com",
            access_token="tok_valid",
            refresh_token="ref_tok",
            token_expiry=datetime.now(timezone.utc) + timedelta(hours=1),
            sync_enabled=True,
        )

        # Evento locale da inviare
        local_ev = Event(
            titolo="Visita medica",
            data_inizio=datetime(2026, 12, 30, 10, 0),
            data_fine=datetime(2026, 12, 30, 11, 0),
            tutto_il_giorno=False,
            user_id=user.id,
        )
        db.add(local_ev)
        db.commit()
        db.refresh(local_ev)

        posted_payloads: list[dict[str, Any]] = []

        def _fake_gcal_ok(url: str, method: str = "GET", data: Any = None, **_kw: Any) -> tuple[int, Any]:
            if method == "GET" and url.endswith("/calendars/primary"):
                return 200, {"timeZone": "Europe/Rome"}
            if method == "GET" and "/events?" in url:
                return 200, {
                    "items": [
                        {
                            "id": "g_remote_1",
                            "status": "confirmed",
                            "summary": "Cena con amici",
                            "start": {"dateTime": "2026-12-31T20:00:00+01:00"},
                            "end": {"dateTime": "2026-12-31T22:00:00+01:00"},
                        }
                    ]
                }
            if method == "POST" and url.endswith("/events"):
                posted_payloads.append(data)
                return 201, {"id": "g_pushed_1"}
            return 200, {}

        monkeypatch.setattr(gcal_http, "_http_request", _fake_gcal_ok)

        # 2) Prima sync riuscita: salva metadati in external_service_cache + invia vita_event_id
        res_ok = gcal_service.sync_bidirectional(db, user)
        assert res_ok["success"] is True
        assert res_ok["stale"] is False
        assert res_ok["imported_count"] == 1
        assert res_ok["pushed_count"] == 1
        assert res_ok["last_synced_at"] is not None
        assert res_ok["cached_events_count"] == 2
        assert posted_payloads[0]["extendedProperties"]["private"]["vita_event_id"] == str(local_ev.id)

        status_resp = gcal_router.get_status(current_user=user, db=db)
        assert status_resp.is_connected is True
        assert status_resp.last_synced_at == res_ok["last_synced_at"]
        assert status_resp.cached_events_count == 2

        # 3) Google irraggiungibile: fallback 200 OK con ultima data valida e 0 eventi persi/modificati
        def _fake_gcal_down(url: str, method: str = "GET", **_kw: Any) -> tuple[int, Any]:
            return 0, "ConnectTimeout"

        monkeypatch.setattr(gcal_http, "_http_request", _fake_gcal_down)
        res_down = gcal_service.sync_bidirectional(db, user)
        assert res_down["success"] is False
        assert res_down["stale"] is True
        assert res_down["from_cache"] is True
        assert res_down["last_synced_at"] == res_ok["last_synced_at"]
        assert db.query(Event).filter(Event.user_id == user.id).count() == 2

        # 4) Sync interrotta dopo POST su Google (google_event_id perso localmente): re-sync ricollega senza duplicati!
        ev_orphan = Event(
            titolo="Riunione interrotta",
            data_inizio=datetime(2027, 1, 5, 9, 0),
            data_fine=datetime(2027, 1, 5, 10, 0),
            tutto_il_giorno=False,
            google_event_id=None,
            user_id=user.id,
        )
        db.add(ev_orphan)
        db.commit()
        db.refresh(ev_orphan)

        post_calls_after_recovery = 0

        def _fake_gcal_recovery(url: str, method: str = "GET", **_kw: Any) -> tuple[int, Any]:
            nonlocal post_calls_after_recovery
            if method == "GET" and url.endswith("/calendars/primary"):
                return 200, {"timeZone": "Europe/Rome"}
            if method == "GET" and "/events?" in url:
                return 200, {
                    "items": [
                        {
                            "id": "g_already_created_before_crash",
                            "status": "confirmed",
                            "summary": "Riunione interrotta",
                            "start": {"dateTime": "2027-01-05T09:00:00+01:00"},
                            "end": {"dateTime": "2027-01-05T10:00:00+01:00"},
                            "extendedProperties": {
                                "private": {"vita_event_id": str(ev_orphan.id)}
                            },
                        }
                    ]
                }
            if method == "POST":
                post_calls_after_recovery += 1
                return 201, {"id": "g_should_not_happen"}
            return 200, {}

        monkeypatch.setattr(gcal_http, "_http_request", _fake_gcal_recovery)
        res_rec = gcal_service.sync_bidirectional(db, user)
        assert res_rec["success"] is True
        assert res_rec["imported_count"] == 0  # ricollegato, NON duplicato!
        assert res_rec["pushed_count"] == 0
        assert post_calls_after_recovery == 0
        db.refresh(ev_orphan)
        assert ev_orphan.google_event_id == "g_already_created_before_crash"
        assert db.query(Event).filter(Event.user_id == user.id).count() == 3

        # 5) Pull atomico: errore a metà pull fa rollback completo (nessun evento cancellato)
        def _fake_gcal_with_delete(url: str, method: str = "GET", **_kw: Any) -> tuple[int, Any]:
            if method == "GET" and url.endswith("/calendars/primary"):
                return 200, {"timeZone": "Europe/Rome"}
            if method == "GET" and "/events?" in url:
                return 200, {
                    "items": [
                        {"id": "g_remote_1", "status": "cancelled"},
                        {
                            "id": "g_new_2",
                            "status": "confirmed",
                            "summary": "Trigger error",
                            "start": {"dateTime": "2027-01-06T09:00:00+01:00"},
                        },
                    ]
                }
            return 200, {}

        monkeypatch.setattr(gcal_http, "_http_request", _fake_gcal_with_delete)
        orig_commit = db.commit

        def _boom_commit() -> None:
            raise RuntimeError("DB disconnect mid-pull")

        monkeypatch.setattr(db, "commit", _boom_commit)
        with pytest.raises(RuntimeError, match="DB disconnect mid-pull"):
            gcal_service.sync_bidirectional(db, user)
        monkeypatch.setattr(db, "commit", orig_commit)
        # Tutti e 3 gli eventi locali sono rimasti intatti grazie al rollback atomico!
        assert db.query(Event).filter(Event.user_id == user.id).count() == 3

        # 6) Pulizia riga cache su disconnect_google (Precisazione 9)
        assert gcal_service.get_sync_cache_status(db, user.id) is not None
        gcal_service.disconnect_google(db, user)
        assert gcal_service.get_sync_cache_status(db, user.id) is None

        # 7) Pulizia riga cache su soft_delete_user (Precisazione 9)
        write_db_cache_entry_sync(db, "gcal_sync", f"user:{user.id}", {"last_synced_at": "2026-12-28T10:00:00+00:00"})
        assert gcal_service.get_sync_cache_status(db, user.id) is not None
        users_repo.soft_delete_user(db, user, deleted_by_user_id=user.id)
        assert gcal_service.get_sync_cache_status(db, user.id) is None

        # 8) Pulizia riga cache su toggle_user_active_status (disattivazione admin) & purge_deleted_user
        users_repo.restore_user(db, user)
        write_db_cache_entry_sync(db, "gcal_sync", f"user:{user.id}", {"last_synced_at": "2026-12-28T10:00:00+00:00"})
        admin_router.toggle_user_active_status(user.id, db=db, current_user=admin)
        assert gcal_service.get_sync_cache_status(db, user.id) is None

        write_db_cache_entry_sync(db, "gcal_sync", f"user:{user.id}", {"last_synced_at": "2026-12-28T10:00:00+00:00"})
        admin_router.purge_deleted_user(user.id, db=db, current_user=admin)
        assert gcal_service.get_sync_cache_status(db, user.id) is None
    finally:
        clear_external_ram_cache()
        db.close()


def test_pg17_external_service_cache_table_and_index_on_test_smart() -> None:
    require_pg17_test_smart()
    insp = inspect(core_db.engine)
    assert insp.has_table("external_service_cache")
    cols = {col["name"] for col in insp.get_columns("external_service_cache")}
    assert {
        "cache_key",
        "namespace",
        "payload_json",
        "cached_at",
        "valid_for_date",
        "updated_at",
    }.issubset(cols)
    idx_names = {idx["name"] for idx in insp.get_indexes("external_service_cache")}
    assert "ix_external_service_cache_ns_cached" in idx_names

    # Verifica scrittura, lettura e pulizia con ruolo non-superuser vita_test
    with core_db.SessionLocal() as db:
        key = "smoke_test_v15_9_19"
        write_db_cache_entry_sync(
            db,
            "smoke_ns",
            key,
            {"ok": True},
            valid_for_date=date(2026, 12, 28),
            commit=True,
        )
        got = read_db_cache_entry_sync(db, "smoke_ns", key)
        assert got is not None
        assert got.payload == {"ok": True}
        assert got.valid_for_date == date(2026, 12, 28)

        from backend.core.external_cache import delete_cache_entry_sync

        assert delete_cache_entry_sync(db, "smoke_ns", key, commit=True) is True
        assert read_db_cache_entry_sync(db, "smoke_ns", key) is None
