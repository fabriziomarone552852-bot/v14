"""
Test Blocco 3 (`v15.9.19`, `PERF-006`, Precisazione 10):
1. Paginazione keyset `GET /habit-log/page` (0 duplicati, 0 buchi, cursore invalido -> pagina 1,
   isolamento cross-utente 404, numero query SQL costante O(1)).
2. Statistiche su TUTTO lo storico (`total_count`, `total_logs`, `completed_days`, `current_streak`,
   `longest_streak`) identiche anche quando si carica solo la prima pagina da 10 o 30 voci.
3. Parita' reale su PostgreSQL 17 (`test-smart`) per TUTTI gli utenti attivi:
   - `GET /habit-log` integrale vs scorrimento completo di `GET /habit-log/page` (limit=5 e limit=30);
   - `GET /sync/month-review` e `GET /sync/year` vs calcolo diretto su tutto lo storico (`habit_log`);
   - Retrocompatibilita' `v15.9.18` su `GET /habit-log`.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Header
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.core.database as core_db
from backend.core.database import Base
from backend.core.deps import create_access_token, get_current_app_user, get_db
from backend.core.models import import_all_models

import_all_models()

from backend.domains.habits.models import Habit, HabitLog, HabitPeriod
from backend.domains.habits.router import router as habits_domain_router
from backend.domains.users import repository as users_repo
from backend.domains.users.models import User
from backend.main import app
from backend.scripts.stress_env_guard import assert_test_smart_only
from backend.tests.sql_query_counter import count_sql_queries
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart

ROME_TZ = ZoneInfo("Europe/Rome")


def _compute_reference_stats(
    periods: list[dict[str, Any]],
    logs: list[dict[str, Any]],
    today_rome: date,
) -> dict[str, int]:
    """Calcolo di riferimento indipendente su TUTTO lo storico grezzo."""
    sorted_periods = sorted(periods, key=lambda p: (p["data_inizio"], p["id"]), reverse=True)

    def _target_for(d_iso: str) -> int:
        for p in sorted_periods:
            start = p["data_inizio"][:10]
            end = p["data_fine"][:10] if p.get("data_fine") else None
            if start <= d_iso and (end is None or end >= d_iso):
                return max(1, int(p["target"]))
        return max(1, int(sorted_periods[0]["target"])) if sorted_periods else 1

    positive_by_date: dict[date, int] = {}
    for row in logs:
        c = int(row["count"])
        if c <= 0:
            continue
        d = date.fromisoformat(row["data_riferimento"][:10])
        positive_by_date[d] = c

    if not positive_by_date:
        return {"total_logs": 0, "completed_days": 0, "current_streak": 0, "longest_streak": 0}

    completed_days = sum(
        1 for d, c in positive_by_date.items() if c >= _target_for(d.isoformat())
    )
    dates_asc = sorted(positive_by_date.keys())
    longest = 1
    running = 1
    for i in range(1, len(dates_asc)):
        if (dates_asc[i] - dates_asc[i - 1]).days == 1:
            running += 1
            longest = max(longest, running)
        else:
            running = 1

    anchor = (
        today_rome
        if today_rome in positive_by_date
        else (today_rome - timedelta(days=1) if (today_rome - timedelta(days=1)) in positive_by_date else None)
    )
    current = 0
    if anchor is not None:
        cur = anchor
        while cur in positive_by_date:
            current += 1
            cur -= timedelta(days=1)

    return {
        "total_logs": len(positive_by_date),
        "completed_days": completed_days,
        "current_streak": current,
        "longest_streak": longest,
    }


def _compute_year_longest_streak(logs: list[dict[str, Any]], year: int) -> tuple[int, int]:
    year_dates = sorted(
        {
            date.fromisoformat(l["data_riferimento"][:10])
            for l in logs
            if int(l["count"]) > 0 and int(l["data_riferimento"][:4]) == year
        }
    )
    if not year_dates:
        return 0, 0
    longest = 1
    running = 1
    for i in range(1, len(year_dates)):
        if (year_dates[i] - year_dates[i - 1]).days == 1:
            running += 1
            longest = max(longest, running)
        else:
            running = 1
    return len(year_dates), longest


def test_habit_log_page_keyset_full_history_stats_invalid_cursor_and_o1_queries() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    test_app = FastAPI()
    test_app.include_router(habits_domain_router)

    def _override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    try:
        today_rome = datetime.now(ROME_TZ).date()
        with TestingSession() as db:
            owner = users_repo.create_user(db, "habit_owner_p3", "ho@example.com", "hash")
            other = users_repo.create_user(db, "habit_other_p3", "hx@example.com", "hash")
            owner_id = owner.id
            other_id = other.id

            habit = Habit(
                user_id=owner_id,
                titolo="Corsa mattutina",
                tipo="R",
                rrule="FREQ=DAILY;INTERVAL=1",
            )
            db.add(habit)
            db.flush()
            habit_id = habit.id

            # Due periodi storici con target diversi (vecchio target=1, nuovo target=2)
            split_day = today_rome - timedelta(days=40)
            db.add_all(
                [
                    HabitPeriod(
                        habit_id=habit_id,
                        data_inizio=today_rome - timedelta(days=120),
                        data_fine=split_day - timedelta(days=1),
                        target=1,
                    ),
                    HabitPeriod(
                        habit_id=habit_id,
                        data_inizio=split_day,
                        data_fine=None,
                        target=2,
                    ),
                ]
            )

            # 75 log su 100 giorni:
            # - blocco recente consecutivo di 5 giorni fino a oggi (current_streak = 5)
            # - blocco storico più lungo di 45 giorni consecutivi 50..94 giorni fa (longest_streak = 45,
            #   molto oltre la prima pagina da 30 righe!)
            # - log sparsi parziali nel periodo target=2
            seeded_days: dict[date, int] = {}
            for offset in range(0, 5):
                seeded_days[today_rome - timedelta(days=offset)] = 2
            for offset in range(7, 32):
                if offset % 3 != 0:
                    seeded_days[today_rome - timedelta(days=offset)] = 1
            for offset in range(50, 95):
                seeded_days[today_rome - timedelta(days=offset)] = 1

            for d, cnt in sorted(seeded_days.items()):
                db.add(HabitLog(habit_id=habit_id, data_riferimento=d, count=cnt))
            db.commit()

        def _override_current_user(x_test_user: str = Header(default="owner")) -> User:
            with TestingSession() as udb:
                u = udb.get(User, owner_id if x_test_user == "owner" else other_id)
                assert u is not None
                udb.expunge(u)
                return u

        test_app.dependency_overrides[get_db] = _override_get_db
        test_app.dependency_overrides[get_current_app_user] = _override_current_user

        client = TestClient(test_app)
        h_owner = {"X-Test-User": "owner"}
        h_other = {"X-Test-User": "other"}

        # 1) Isolamento cross-utente: 404 per un altro utente
        assert client.get(f"/habit-log/page?habit_id={habit_id}", headers=h_other).status_code == 404

        # 2) Elenco integrale legacy (retrocompatibilita' v15.9.18)
        legacy_resp = client.get(f"/habit-log?habit_id={habit_id}", headers=h_owner)
        assert legacy_resp.status_code == 200
        legacy_items = legacy_resp.json()
        assert len(legacy_items) == len(seeded_days)

        periods_payload = client.get(f"/habits/{habit_id}/periods", headers=h_owner).json()
        expected_stats = _compute_reference_stats(periods_payload, legacy_items, today_rome)
        assert expected_stats["current_streak"] == 5
        assert expected_stats["longest_streak"] == 45  # oltre le prime 30 voci!

        # 3) Paginazione a cursore con limit=10: stats su TUTTO lo storico gia' alla pagina 1
        walked: list[dict[str, Any]] = []
        cursor: str | None = None
        pages = 0
        while True:
            url = f"/habit-log/page?habit_id={habit_id}&limit=10"
            if cursor:
                url += f"&cursor={cursor}"
            with count_sql_queries(engine) as counter:
                resp = client.get(url, headers=h_owner)
            assert resp.status_code == 200
            # Auth + ownership/periods + page + stats Core query = <= 6 query SQL costanti O(1)
            assert counter.count <= 6, f"Troppe query SQL: {counter.count}"
            body = resp.json()
            assert body["total_count"] == len(legacy_items)
            assert body["stats"] == expected_stats
            walked.extend(body["items"])
            pages += 1
            if not body["has_more"]:
                assert body["next_cursor"] is None
                break
            assert body["next_cursor"]
            cursor = body["next_cursor"]
            assert pages <= 20

        assert pages >= 6
        assert [i["id"] for i in walked] == [i["id"] for i in legacy_items]
        assert walked == legacy_items

        # 4) Cursore corrotto / non valido -> riparte pulito da pagina 1 (mai 400/500)
        bad_resp = client.get(
            f"/habit-log/page?habit_id={habit_id}&limit=30&cursor=%%%non_valido%%%",
            headers=h_owner,
        )
        assert bad_resp.status_code == 200
        bad_body = bad_resp.json()
        assert len(bad_body["items"]) == 30
        assert [i["id"] for i in bad_body["items"]] == [i["id"] for i in legacy_items[:30]]
        assert bad_body["stats"] == expected_stats
    finally:
        engine.dispose()


def test_pg17_all_users_habit_parity_full_history_on_test_smart() -> None:
    """
    Confronta numeri vecchi (storico integrale da GET /habit-log) e nuovi
    (GET /habit-log/page, GET /sync/month-review, GET /sync/year) per TUTTI
    gli utenti reali di `test-smart`: devono essere 100% identici.
    """
    require_pg17_test_smart()
    client = TestClient(app)
    today_rome = datetime.now(ROME_TZ).date()

    with core_db.SessionLocal() as db:
        assert_test_smart_only(db)
        users = [
            (int(u.id), str(u.username))
            for u in db.scalars(select(User).where(User.deleted_at.is_(None)).order_by(User.id.asc())).all()
        ]
        habits_by_user: dict[int, list[int]] = {}
        for h in db.scalars(select(Habit).order_by(Habit.id.asc())).all():
            habits_by_user.setdefault(int(h.user_id), []).append(int(h.id))

    assert len(users) >= 6
    checked_habits = 0

    for uid, uname in users:
        headers = {"Authorization": f"Bearer {create_access_token({'sub': uname, 'scope': 'app'})}"}
        for hid in habits_by_user.get(uid, []):
            checked_habits += 1
            full_logs = client.get(f"/habit-log?habit_id={hid}", headers=headers).json()
            periods = client.get(f"/habits/{hid}/periods", headers=headers).json()
            ref_stats = _compute_reference_stats(periods, full_logs, today_rome)

            # A) Paginazione a cursore limit=5 e limit=30: lista + total_count + stats identici
            for page_limit in (5, 30):
                walked: list[dict[str, Any]] = []
                cursor: str | None = None
                while True:
                    url = f"/habit-log/page?habit_id={hid}&limit={page_limit}"
                    if cursor:
                        url += f"&cursor={cursor}"
                    r = client.get(url, headers=headers)
                    assert r.status_code == 200
                    body = r.json()
                    assert body["total_count"] == len(full_logs)
                    assert body["stats"] == ref_stats
                    walked.extend(body["items"])
                    if not body["has_more"]:
                        break
                    cursor = body["next_cursor"]
                assert walked == full_logs

            # B) Recap Annuale (/sync/year?year=2026): stessi completati e streak dell'intero 2026
            year_payload = client.get("/sync/year?year=2026", headers=headers).json()
            year_habit = next(h for h in year_payload["habits"] if int(h["id"]) == hid)
            ref_days_2026, ref_streak_2026 = _compute_year_longest_streak(full_logs, 2026)
            got_days_2026, got_streak_2026 = _compute_year_longest_streak(year_habit["logs"], 2026)
            assert got_days_2026 == ref_days_2026
            assert got_streak_2026 == ref_streak_2026

            # C) Recap Mensile (/sync/month-review): identico ai log filtrati per mese
            months_with_logs = sorted(
                {
                    (int(l["data_riferimento"][:4]), int(l["data_riferimento"][5:7]))
                    for l in full_logs
                }
            )
            for yr, mo in months_with_logs:
                mr = client.get(f"/sync/month-review?year={yr}&month={mo}", headers=headers).json()
                mr_habit = next(h for h in mr["habits"] if int(h["id"]) == hid)
                expected_month_logs = sorted(
                    [
                        l
                        for l in full_logs
                        if int(l["data_riferimento"][:4]) == yr and int(l["data_riferimento"][5:7]) == mo
                    ],
                    key=lambda x: (x["data_riferimento"], x["id"]),
                )
                got_month_logs = sorted(
                    mr_habit["logs"],
                    key=lambda x: (x["data_riferimento"], x["id"]),
                )
                assert got_month_logs == expected_month_logs

            # Verifica esplicita sui due utenti reali di test-smart con log storici (sett/ott 2026)
            if uname == "fap_distro" and hid == 2:
                assert ref_stats["total_logs"] == 22
                assert ref_stats["longest_streak"] == 13
                assert got_days_2026 == 22
                assert got_streak_2026 == 13
            if uname == "dana.darc" and hid == 1:
                assert ref_stats["total_logs"] == 1
                assert ref_stats["longest_streak"] == 1
                assert got_days_2026 == 1
                assert got_streak_2026 == 1

    assert checked_habits >= 2
