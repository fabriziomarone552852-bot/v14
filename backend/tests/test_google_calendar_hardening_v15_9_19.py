"""
Verifica approfondita Google Calendar (pre-Blocco 3 `v15.9.19`):
1. Eventi gia' sincronizzati con la `v15.9.18` (senza `vita_event_id` su Google):
   0 duplicati in Vita e 0 duplicati su Google alla prima sincronizzazione e su modifica.
2. Parita' esatta con `v15.9.18` su modifiche/eliminazioni bilaterali, ricorrenze `RRULE`,
   eventi multi-giorno (`all-day`) e cambio d'ora (`Europe/Rome` CET <-> CEST).
3. Due sincronizzazioni simultanee reali (telefono + PC su PostgreSQL 17 `test-smart`)
   + push singolo concorrente: 0 duplicati, 0 errori, 0 eventi persi.
4. Nessuna eliminazione di massa su elenco vuoto, risposta malformata/errore, elenco
   parziale con errore su pagina successiva (`nextPageToken`) o loop di token.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import threading
import time
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import backend.core.database as core_db
from backend.core.database import Base
from backend.core.external_cache import clear_external_ram_cache
from backend.core.models import import_all_models

import_all_models()

from backend.domains.events.models import Event
from backend.domains.google_calendar import http_client as gcal_http
from backend.domains.google_calendar import repository as gcal_repo
from backend.domains.google_calendar import service as gcal_service
from backend.domains.users import repository as users_repo
from backend.domains.users.models import User
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart


def _make_sqlite_session() -> Session:
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    return sessionmaker(bind=eng, autoflush=False, autocommit=False)()


def _seed_connected_user(db: Session, username: str) -> User:
    user = users_repo.create_user(db, username, f"{username}@example.com", "hash")
    gcal_repo.save_or_update_auth(
        db,
        user.id,
        google_email=f"{username}@gmail.com",
        access_token="tok_valid",
        refresh_token="ref_valid",
        token_expiry=datetime.now(timezone.utc) + timedelta(hours=1),
        sync_enabled=True,
    )
    return user


def _g_item(
    gid: str,
    summary: str,
    start: dict[str, str],
    end: dict[str, str],
    **extra: Any,
) -> dict[str, Any]:
    return {"id": gid, "status": "confirmed", "summary": summary, "start": start, "end": end, **extra}


# ============================================================================
# CASO 1: Eventi GIA' sincronizzati con v15.9.18 (senza vita_event_id su Google)
# ============================================================================


def test_case1_v15_9_18_legacy_synced_events_never_duplicate_in_vita_or_google(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_external_ram_cache()
    db = _make_sqlite_session()
    try:
        user = _seed_connected_user(db, "gcal_legacy_u")
        ev1 = Event(
            titolo="Dentista (v15.9.18)",
            descrizione="Controllo annuale",
            luogo="Milano",
            data_inizio=datetime(2026, 5, 10, 15, 0),
            data_fine=datetime(2026, 5, 10, 16, 0),
            tutto_il_giorno=False,
            google_event_id="g_legacy_101",
            user_id=user.id,
        )
        ev2 = Event(
            titolo="Ferie estive (v15.9.18)",
            data_inizio=datetime(2026, 8, 1, 0, 0, tzinfo=timezone.utc),
            data_fine=datetime(2026, 8, 5, 23, 59, 59, tzinfo=timezone.utc),
            tutto_il_giorno=True,
            google_event_id="g_legacy_102",
            user_id=user.id,
        )
        db.add_all([ev1, ev2])
        db.commit()

        posts: list[dict[str, Any]] = []
        puts: list[tuple[str, dict[str, Any]]] = []

        def _fake_google(url: str, method: str = "GET", data: Any = None, **_kw: Any) -> tuple[int, Any]:
            if method == "GET" and url.endswith("/calendars/primary"):
                return 200, {"timeZone": "Europe/Rome"}
            if method == "GET" and "/events?" in url:
                return 200, {
                    "items": [
                        _g_item(
                            "g_legacy_101",
                            "Dentista (v15.9.18)",
                            {"dateTime": "2026-05-10T15:00:00+02:00"},
                            {"dateTime": "2026-05-10T16:00:00+02:00"},
                            description="Controllo annuale",
                            location="Milano",
                        ),
                        _g_item(
                            "g_legacy_102",
                            "Ferie estive (v15.9.18)",
                            {"date": "2026-08-01"},
                            {"date": "2026-08-06"},
                        ),
                    ]
                }
            if method == "POST":
                posts.append(data)
                return 201, {"id": "g_unexpected_dup"}
            if method == "PUT":
                puts.append((url, data))
                return 200, {"id": "g_legacy_101"}
            return 200, {}

        monkeypatch.setattr(gcal_http, "_http_request", _fake_google)

        res = gcal_service.sync_bidirectional(db, user)
        assert (res["success"], res["imported_count"], res["pushed_count"], res["deleted_count"]) == (True, 0, 0, 0)
        assert res["updated_count"] == 2
        assert len(posts) == 0
        assert db.query(Event).filter(Event.user_id == user.id).count() == 2

        # Modifica successiva in Vita -> usa PUT sullo stesso ID (e aggiunge vita_event_id), mai POST
        db.refresh(ev1)
        ev1.titolo = "Dentista spostato"
        db.commit()
        gid = gcal_service.sync_event_to_google(db, user, ev1, time_zone="Europe/Rome")
        assert gid == "g_legacy_101"
        assert len(posts) == 0 and len(puts) == 1
        assert puts[0][0].endswith("/events/g_legacy_101")
        assert puts[0][1]["extendedProperties"]["private"]["vita_event_id"] == str(ev1.id)
    finally:
        clear_external_ram_cache()
        db.close()


# ============================================================================
# CASO 2: Modifiche/eliminazioni bilaterali, ricorrenti, multi-giorno e DST
# ============================================================================


def test_case2_modifications_deletions_recurring_multiday_and_dst_match_v15_9_18(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_external_ram_cache()
    db = _make_sqlite_session()
    try:
        user = _seed_connected_user(db, "gcal_parity_u")
        ev_upd = Event(
            titolo="Vecchio titolo",
            data_inizio=datetime(2026, 3, 28, 10, 0),
            data_fine=datetime(2026, 3, 28, 11, 0),
            tutto_il_giorno=False,
            google_event_id="g_mod_from_google",
            user_id=user.id,
        )
        ev_del = Event(
            titolo="Da cancellare",
            data_inizio=datetime(2026, 3, 28, 12, 0),
            data_fine=datetime(2026, 3, 28, 13, 0),
            tutto_il_giorno=False,
            google_event_id="g_del_from_google",
            user_id=user.id,
        )
        ev_local = Event(
            titolo="Modificato in Vita",
            data_inizio=datetime(2026, 3, 29, 9, 0),
            data_fine=datetime(2026, 3, 29, 10, 30),
            tutto_il_giorno=False,
            rrule="FREQ=WEEKLY;BYDAY=SU;COUNT=4",
            google_event_id="g_local_mod",
            user_id=user.id,
        )
        ev_multi = Event(
            titolo="Conferenza 3 giorni",
            data_inizio=datetime(2026, 7, 10, 0, 0, tzinfo=timezone.utc),
            data_fine=datetime(2026, 7, 12, 23, 59, 59, tzinfo=timezone.utc),
            tutto_il_giorno=True,
            google_event_id=None,
            user_id=user.id,
        )
        db.add_all([ev_upd, ev_del, ev_local, ev_multi])
        db.commit()

        reqs: list[tuple[str, str, Any]] = []

        def _fake_google(url: str, method: str = "GET", data: Any = None, **_kw: Any) -> tuple[int, Any]:
            reqs.append((method, url, data))
            if method == "GET" and url.endswith("/calendars/primary"):
                return 200, {"timeZone": "Europe/Rome"}
            if method == "GET" and "/events?" in url:
                return 200, {
                    "items": [
                        _g_item(
                            "g_mod_from_google",
                            "Titolo aggiornato su Google",
                            {"dateTime": "2026-03-28T11:30:00+01:00"},
                            {"dateTime": "2026-03-28T12:30:00+01:00"},
                            recurrence=["RRULE:FREQ=DAILY;COUNT=3"],
                        ),
                        {"id": "g_del_from_google", "status": "cancelled"},
                        _g_item("g_multiday_in", "Vacanza multi-giorno", {"date": "2026-07-10"}, {"date": "2026-07-13"}),
                        _g_item(
                            "g_dst_spring",
                            "Turno notte primavera DST",
                            {"dateTime": "2026-03-29T00:30:00Z"},
                            {"dateTime": "2026-03-29T01:30:00Z"},
                        ),
                        _g_item(
                            "g_dst_autumn",
                            "Turno notte autunno DST",
                            {"dateTime": "2026-10-25T00:30:00Z"},
                            {"dateTime": "2026-10-25T02:30:00Z"},
                        ),
                    ]
                }
            if method == "POST":
                return 201, {"id": "g_pushed_multiday"}
            if method == "PUT":
                return 200, {"id": "g_local_mod"}
            if method == "DELETE":
                return 204, {}
            return 200, {}

        monkeypatch.setattr(gcal_http, "_http_request", _fake_google)

        res = gcal_service.sync_bidirectional(db, user)
        assert (res["success"], res["deleted_count"], res["updated_count"], res["imported_count"], res["pushed_count"]) == (True, 1, 1, 3, 1)

        db.refresh(ev_upd)
        assert ev_upd.titolo == "Titolo aggiornato su Google"
        assert (ev_upd.data_inizio, ev_upd.data_fine, ev_upd.rrule) == (
            datetime(2026, 3, 28, 11, 30),
            datetime(2026, 3, 28, 12, 30),
            "FREQ=DAILY;COUNT=3",
        )
        assert db.get(Event, ev_del.id) is None

        md_ev = db.query(Event).filter(Event.google_event_id == "g_multiday_in").one()
        assert md_ev.tutto_il_giorno is True and md_ev.data_fine is not None
        assert md_ev.data_inizio.replace(tzinfo=None) == datetime(2026, 7, 10, 0, 0, 0)
        assert md_ev.data_fine.replace(tzinfo=None) == datetime(2026, 7, 12, 23, 59, 59)

        spring_ev = db.query(Event).filter(Event.google_event_id == "g_dst_spring").one()
        assert (spring_ev.data_inizio, spring_ev.data_fine) == (datetime(2026, 3, 29, 1, 30), datetime(2026, 3, 29, 3, 30))

        autumn_ev = db.query(Event).filter(Event.google_event_id == "g_dst_autumn").one()
        assert (autumn_ev.data_inizio, autumn_ev.data_fine) == (datetime(2026, 10, 25, 2, 30), datetime(2026, 10, 25, 3, 30))

        post_reqs = [p for m, _u, p in reqs if m == "POST"]
        assert len(post_reqs) == 1 and post_reqs[0]["start"] == {"date": "2026-07-10"} and post_reqs[0]["end"] == {"date": "2026-07-13"}

        gcal_service.sync_event_to_google(db, user, ev_local, time_zone="Europe/Rome")
        put_reqs = [p for m, _u, p in reqs if m == "PUT"]
        assert len(put_reqs) == 1
        assert put_reqs[0]["start"] == {"dateTime": "2026-03-29T09:00:00", "timeZone": "Europe/Rome"}
        assert put_reqs[0]["end"] == {"dateTime": "2026-03-29T10:30:00", "timeZone": "Europe/Rome"}
        assert put_reqs[0]["recurrence"] == ["RRULE:FREQ=WEEKLY;BYDAY=SU;COUNT=4"]

        gcal_service.delete_event_from_google(db, user, "g_local_mod")
        del_urls = [u for m, u, _p in reqs if m == "DELETE"]
        assert len(del_urls) == 1 and del_urls[0].endswith("/events/g_local_mod")
    finally:
        clear_external_ram_cache()
        db.close()


# ============================================================================
# CASO 3: Due sincronizzazioni simultanee (telefono + PC) su PostgreSQL 17
# ============================================================================


def test_case3_concurrent_phone_and_pc_sync_zero_duplicates_pg17(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    require_pg17_test_smart()
    clear_external_ram_cache()

    uname = f"gcal_conc_{int(time.time() * 1000)}"
    user_id: int | None = None
    local_ev_id: int | None = None
    with core_db.SessionLocal() as setup_db:
        user = _seed_connected_user(setup_db, uname)
        user_id = user.id
        local_ev = Event(
            titolo="Evento locale creato da telefono",
            data_inizio=datetime(2026, 12, 31, 18, 0),
            data_fine=datetime(2026, 12, 31, 19, 0),
            tutto_il_giorno=False,
            google_event_id=None,
            user_id=user.id,
        )
        setup_db.add(local_ev)
        setup_db.commit()
        local_ev_id = local_ev.id

    g_lock = threading.Lock()
    google_store: list[dict[str, Any]] = [
        _g_item("g_remote_pc_phone", "Evento remoto su Google", {"dateTime": "2027-01-02T10:00:00+01:00"}, {"dateTime": "2027-01-02T11:00:00+01:00"})
    ]
    post_count = 0
    active_http = 0
    max_parallel_http = 0

    def _fake_google_concurrent(url: str, method: str = "GET", data: Any = None, **_kw: Any) -> tuple[int, Any]:
        nonlocal post_count, active_http, max_parallel_http
        with g_lock:
            active_http += 1
            max_parallel_http = max(max_parallel_http, active_http)
        try:
            time.sleep(0.05)
            if method == "GET" and url.endswith("/calendars/primary"):
                return 200, {"timeZone": "Europe/Rome"}
            if method == "GET" and "/events?" in url:
                with g_lock:
                    return 200, {"items": [dict(x) for x in google_store]}
            if method == "POST" and url.endswith("/events"):
                with g_lock:
                    post_count += 1
                    new_id = f"g_created_{post_count}"
                    google_store.append(
                        _g_item(
                            new_id,
                            str(data.get("summary")),
                            {"dateTime": "2026-12-31T18:00:00+01:00"},
                            {"dateTime": "2026-12-31T19:00:00+01:00"},
                            extendedProperties=data.get("extendedProperties"),
                        )
                    )
                    return 201, {"id": new_id}
            if method == "PUT":
                return 200, {"id": url.rsplit("/", 1)[-1]}
            return 200, {}
        finally:
            with g_lock:
                active_http -= 1

    monkeypatch.setattr(gcal_http, "_http_request", _fake_google_concurrent)
    barrier = threading.Barrier(3)

    def _device_sync() -> dict[str, Any]:
        with core_db.SessionLocal() as dev_db:
            dev_user = dev_db.get(User, user_id)
            assert dev_user is not None
            barrier.wait(timeout=5.0)
            return gcal_service.sync_bidirectional(dev_db, dev_user)

    def _concurrent_single_push() -> str | None:
        with core_db.SessionLocal() as push_db:
            push_user = push_db.get(User, user_id)
            stale_ev = push_db.get(Event, local_ev_id)
            assert push_user is not None and stale_ev is not None
            assert stale_ev.google_event_id is None
            barrier.wait(timeout=5.0)
            return gcal_service.sync_event_to_google(push_db, push_user, stale_ev, time_zone="Europe/Rome")

    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            f_phone = pool.submit(_device_sync)
            f_pc = pool.submit(_device_sync)
            f_live = pool.submit(_concurrent_single_push)
            res_phone = f_phone.result(timeout=15.0)
            res_pc = f_pc.result(timeout=15.0)
            live_gid = f_live.result(timeout=15.0)

        assert res_phone["success"] is True and res_pc["success"] is True
        assert live_gid == "g_created_1"
        assert max_parallel_http == 1
        assert post_count == 1 and len(google_store) == 2

        with core_db.SessionLocal() as verify_db:
            all_ev = verify_db.query(Event).filter(Event.user_id == user_id).all()
            assert len(all_ev) == 2
            assert sorted(ev.titolo for ev in all_ev) == ["Evento locale creato da telefono", "Evento remoto su Google"]
            assert all(ev.google_event_id is not None for ev in all_ev)
    finally:
        clear_external_ram_cache()
        if user_id is not None:
            with core_db.SessionLocal() as cleanup_db:
                gcal_service.clear_sync_cache_for_user(cleanup_db, user_id, commit=False)
                u_obj = cleanup_db.get(User, user_id)
                if u_obj is not None:
                    cleanup_db.delete(u_obj)
                cleanup_db.commit()


# ============================================================================
# CASO 4: Nessuna eliminazione di massa su elenco vuoto o parziale per errore
# ============================================================================


def test_case4_no_mass_deletion_on_empty_malformed_or_partial_error_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_external_ram_cache()
    db = _make_sqlite_session()
    try:
        user = _seed_connected_user(db, "gcal_guard_u")
        for i in range(1, 7):
            db.add(
                Event(
                    titolo=f"Evento protetto #{i}",
                    data_inizio=datetime(2026, 6, i, 10, 0),
                    data_fine=datetime(2026, 6, i, 11, 0),
                    tutto_il_giorno=False,
                    google_event_id=f"g_keep_{i}",
                    user_id=user.id,
                )
            )
        db.commit()

        # 4a) Elenco vuoto {"items": []} -> 0 eliminati
        monkeypatch.setattr(
            gcal_http,
            "_http_request",
            lambda url, **_kw: (200, {"timeZone": "Europe/Rome"}) if url.endswith("/calendars/primary") else (200, {"items": []}),
        )
        res_empty = gcal_service.sync_bidirectional(db, user)
        assert res_empty["deleted_count"] == 0 and db.query(Event).filter(Event.user_id == user.id).count() == 6
        saved_ts = res_empty["last_synced_at"]

        # 4b) Body malformato / errore con status 200 -> fallback, 0 eliminati
        for bad_payload in ({}, {"error": {"code": 500, "message": "Backend Error"}}, {"items": None}):
            monkeypatch.setattr(
                gcal_http,
                "_http_request",
                lambda url, _p=bad_payload, **_kw: (200, {"timeZone": "Europe/Rome"}) if url.endswith("/calendars/primary") else (200, _p),
            )
            res_bad = gcal_service.sync_bidirectional(db, user)
            assert (res_bad["success"], res_bad["stale"], res_bad["deleted_count"], res_bad["last_synced_at"]) == (False, True, 0, saved_ts)
            assert db.query(Event).filter(Event.user_id == user.id).count() == 6

        # 4c) Elenco parziale: pagina 1 ha 4 "cancelled" + nextPageToken, pagina 2 da' 503 -> 0 eliminati
        def _partial_err(url: str, **_kw: Any) -> tuple[int, Any]:
            if url.endswith("/calendars/primary"):
                return 200, {"timeZone": "Europe/Rome"}
            if "pageToken" not in parse_qs(urlparse(url).query):
                return 200, {"items": [{"id": f"g_keep_{i}", "status": "cancelled"} for i in range(1, 5)], "nextPageToken": "p2"}
            return 503, {"error": {"message": "Temporary outage on page 2"}}

        monkeypatch.setattr(gcal_http, "_http_request", _partial_err)
        res_partial = gcal_service.sync_bidirectional(db, user)
        assert (res_partial["success"], res_partial["stale"], res_partial["deleted_count"], res_partial["last_synced_at"]) == (False, True, 0, saved_ts)
        assert db.query(Event).filter(Event.user_id == user.id).count() == 6

        # 4d) nextPageToken ripetuto in loop -> annulla tutto, 0 eliminati
        monkeypatch.setattr(
            gcal_http,
            "_http_request",
            lambda url, **_kw: (200, {"timeZone": "Europe/Rome"})
            if url.endswith("/calendars/primary")
            else (200, {"items": [{"id": "g_keep_1", "status": "cancelled"}], "nextPageToken": "loop_tok"}),
        )
        res_loop = gcal_service.sync_bidirectional(db, user)
        assert (res_loop["success"], res_loop["stale"], res_loop["deleted_count"]) == (False, True, 0)
        assert db.query(Event).filter(Event.user_id == user.id).count() == 6

        # 4e) Paginazione valida su 2 pagine -> importa anche la pagina 2
        def _two_pages(url: str, **_kw: Any) -> tuple[int, Any]:
            if url.endswith("/calendars/primary"):
                return 200, {"timeZone": "Europe/Rome"}
            if "pageToken" not in parse_qs(urlparse(url).query):
                return 200, {"items": [], "nextPageToken": "p2_ok"}
            return 200, {
                "items": [
                    _g_item("g_page2_item", "Evento da pagina 2", {"dateTime": "2026-06-20T10:00:00+02:00"}, {"dateTime": "2026-06-20T11:00:00+02:00"})
                ]
            }

        monkeypatch.setattr(gcal_http, "_http_request", _two_pages)
        res_p2 = gcal_service.sync_bidirectional(db, user)
        assert (res_p2["success"], res_p2["imported_count"], res_p2["deleted_count"]) == (True, 1, 0)
        assert db.query(Event).filter(Event.user_id == user.id).count() == 7
    finally:
        clear_external_ram_cache()
        db.close()
