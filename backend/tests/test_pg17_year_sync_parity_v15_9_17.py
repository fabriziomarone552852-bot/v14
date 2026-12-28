"""
Test d'integrazione reali su PostgreSQL 17 (`test-smart`, utente `vita_test`) per `v15.9.17` Blocco C (`PERF-004`):
1. Parità `1:1` esatta tra il vecchio sistema a 6 endpoint (`/yearly-entries`, `/bingo`, `/events`, `/tasks`,
   `/daily-entries` filtrati su `PX`, `/habits`) e il nuovo endpoint unificato `GET /sync/year?year=YYYY`
   per TUTTI gli utenti attivi di `test-smart` e per tutti e 3 gli anni (`anno scorso`, `questo`, `prossimo`).
2. Isolamento cross-utente rigoroso: nessun utente riceve mai righe appartenenti ad altri utenti, verificato
   sia sui dati reali di tutti gli utenti sia iniettando record di test su tutti i 6 domini (inclusi eventi
   ricorrenti `RRULE` e `daily_entries` `PX` vs `OD`).
3. Soglia 90 giorni dei task completati calcolata alla mezzanotte italiana `Europe/Rome` (ora solare/legale inclusa,
   zero `AT TIME ZONE` in SQL) sia su `GET /tasks` sia su `GET /sync/*`.
4. Conteggio query SQL costante `O(1)` su `GET /sync/year`.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

import backend.core.database as core_db
from backend.core.deps import create_access_token
from backend.core.models import import_all_models

import_all_models()

from backend.domains.bingo.models import BingoEntry
from backend.domains.events.models import Event
from backend.domains.habits.models import Habit, HabitPeriod
from backend.domains.planning.models import DailyEntry
from backend.domains.tasks import repository as tasks_repo
from backend.domains.tasks.models import Task
from backend.domains.users.models import User
from backend.domains.yearly_entries.models import YearlyEntry
from backend.main import app
from backend.scripts.stress_env_guard import assert_test_smart_only
from backend.tests.sql_query_counter import count_sql_queries
from backend.tests.test_pg17_double_tap_v15_9_16 import require_pg17_test_smart

ROME_TZ = ZoneInfo("Europe/Rome")
_TAG = "v15_9_17_c_year_test"


def cleanup_blocco_c_artifacts() -> None:
    with core_db.SessionLocal() as db:
        assert_test_smart_only(db)
        db.execute(delete(YearlyEntry).where(YearlyEntry.yearly_field.like(f"{_TAG}%")))
        db.execute(delete(BingoEntry).where(BingoEntry.testo.like(f"{_TAG}%")))
        db.execute(delete(Event).where(Event.titolo.like(f"{_TAG}%")))
        db.execute(delete(Task).where(Task.titolo.like(f"{_TAG}%")))
        db.execute(delete(DailyEntry).where(DailyEntry.testo.like(f"{_TAG}%")))
        habit_ids = list(db.scalars(select(Habit.id).where(Habit.titolo.like(f"{_TAG}%"))).all())
        if habit_ids:
            db.execute(delete(HabitPeriod).where(HabitPeriod.habit_id.in_(habit_ids)))
            db.execute(delete(Habit).where(Habit.id.in_(habit_ids)))
        db.commit()


def _assemble_legacy_6_get_year_payload(client: TestClient, headers: dict[str, str], year: int) -> dict:
    start_str = f"{year}-01-01"
    end_str = f"{year}-12-31"

    r_entries = client.get(f"/yearly-entries?year={year}", headers=headers)
    r_bingo = client.get(f"/bingo?year={year}", headers=headers)
    r_events = client.get(f"/events?start_date={start_str}&end_date={end_str}", headers=headers)
    r_tasks = client.get("/tasks", headers=headers)
    r_daily = client.get(f"/daily-entries?start_date={start_str}&end_date={end_str}", headers=headers)
    r_habits = client.get("/habits", headers=headers)

    for resp in (r_entries, r_bingo, r_events, r_tasks, r_daily, r_habits):
        assert resp.status_code == 200, f"Legacy GET failed: {resp.status_code} {resp.text}"

    events_raw = r_events.json()
    tasks_raw = r_tasks.json()
    bingo_raw = r_bingo.json() or []
    daily_raw = r_daily.json() or []
    habits_raw = r_habits.json() or []
    # Precisazione 10 (v15.9.19): /sync/year carica TUTTI i log dell'anno solare richiesto
    # (non il vecchio lookback a 30 giorni di GET /habits), allineato a GET /habit-log?dal=..&al=..
    habits_full_year = []
    for h in habits_raw:
        r_hlogs = client.get(
            f"/habit-log?habit_id={h['id']}&dal={start_str}&al={end_str}",
            headers=headers,
        )
        assert r_hlogs.status_code == 200
        h_copy = dict(h)
        h_copy["logs"] = sorted(
            r_hlogs.json() or [],
            key=lambda l: (l["data_riferimento"], l["id"]),
        )
        habits_full_year.append(h_copy)

    bingo_sorted = sorted(
        bingo_raw,
        key=lambda b: (b["posizione"] if b.get("posizione") is not None else b["id"], b["id"]),
    )
    daily_px = [e for e in daily_raw if e.get("tipo") == "PX"]

    return {
        "year": year,
        "entries": r_entries.json() or [],
        "bingo": bingo_sorted,
        "events": events_raw if isinstance(events_raw, list) else events_raw.get("items", []),
        "tasks": tasks_raw if isinstance(tasks_raw, list) else tasks_raw.get("items", []),
        "daily_entries": daily_px,
        "habits": habits_full_year,
    }


def _normalize_year_payload_for_compare(payload: dict) -> dict:
    out = dict(payload)
    out["habits"] = [
        {
            **h,
            "logs": sorted(h.get("logs") or [], key=lambda l: (l["data_riferimento"], l["id"])),
        }
        for h in (payload.get("habits") or [])
    ]
    return out


def _assert_all_rows_owned_by_user(payload: dict, expected_user_id: int) -> None:
    for section in ("entries", "bingo", "events", "tasks", "daily_entries", "habits"):
        for row in payload.get(section, []):
            assert int(row["user_id"]) == expected_user_id, (
                f"Violazione isolamento utente in {section}: atteso user_id={expected_user_id}, trovato {row.get('user_id')}"
            )


def test_europe_rome_90_day_task_cutoff_unit_dst_and_summer_winter() -> None:
    # Caso estivo (CEST, UTC+2): 26 luglio 2026 00:30 ora italiana (25 luglio 22:30 UTC).
    # Oggi italiano = 2026-07-26 -> 90 giorni prima = 2026-04-27 00:00 CEST = 2026-04-26 22:00 UTC!
    summer_now_utc = datetime(2026, 7, 25, 22, 30, 0, tzinfo=timezone.utc)
    cutoff_summer = tasks_repo.recent_completed_task_cutoff_utc(90, now_utc=summer_now_utc)
    assert cutoff_summer == datetime(2026, 4, 26, 22, 0, 0, tzinfo=timezone.utc)

    # Caso invernale (CET, UTC+1): 26 febbraio 2026 00:20 ora italiana (25 febbraio 23:20 UTC).
    # Oggi italiano = 2026-02-26 -> 90 giorni prima = 2025-11-28 00:00 CET = 2025-11-27 23:00 UTC!
    winter_now_utc = datetime(2026, 2, 25, 23, 20, 0, tzinfo=timezone.utc)
    cutoff_winter = tasks_repo.recent_completed_task_cutoff_utc(90, now_utc=winter_now_utc)
    assert cutoff_winter == datetime(2025, 11, 27, 23, 0, 0, tzinfo=timezone.utc)

    # Attraversamento cambio ora legale di ottobre (25 ottobre 2026 -> indietro di 90gg cade in estate CEST UTC+2)
    post_oct_dst_utc = datetime(2026, 10, 26, 10, 0, 0, tzinfo=timezone.utc)
    cutoff_cross_dst = tasks_repo.recent_completed_task_cutoff_utc(90, now_utc=post_oct_dst_utc)
    assert cutoff_cross_dst == datetime(2026, 7, 27, 22, 0, 0, tzinfo=timezone.utc)


def test_pg17_all_users_three_years_exact_parity_and_isolation() -> None:
    require_pg17_test_smart()
    cleanup_blocco_c_artifacts()
    client = TestClient(app)

    current_year = datetime.now(ROME_TZ).year
    target_years = [current_year - 1, current_year, current_year + 1]

    with core_db.SessionLocal() as db:
        assert_test_smart_only(db)
        active_users = [
            (int(u.id), str(u.username))
            for u in db.scalars(select(User).where(User.deleted_at.is_(None)).order_by(User.id.asc())).all()
        ]

    assert len(active_users) >= 6

    for uid, uname in active_users:
        headers = {
            "Authorization": f"Bearer {create_access_token({'sub': uname, 'scope': 'app'})}"
        }
        for yr in target_years:
            legacy = _assemble_legacy_6_get_year_payload(client, headers, yr)
            unified_resp = client.get(f"/sync/year?year={yr}", headers=headers)
            assert unified_resp.status_code == 200, f"/sync/year fallito per {uname} ({yr}): {unified_resp.text}"
            unified = unified_resp.json()

            _assert_all_rows_owned_by_user(unified, uid)
            assert _normalize_year_payload_for_compare(unified) == _normalize_year_payload_for_compare(legacy), (
                f"Differenza di parità per {uname} sull'anno {yr}"
            )


def test_pg17_seeded_cross_user_isolation_rome_90d_cutoff_and_constant_queries() -> None:
    require_pg17_test_smart()
    cleanup_blocco_c_artifacts()
    client = TestClient(app)

    try:
        with core_db.SessionLocal() as db:
            assert_test_smart_only(db)
            dana = db.execute(select(User).where(User.username == "dana.darc")).scalar_one()
            gaia = db.execute(select(User).where(User.username == "gaia")).scalar_one()
            dana_id, gaia_id = int(dana.id), int(gaia.id)
            h_dana = {"Authorization": f"Bearer {create_access_token({'sub': dana.username, 'scope': 'app'})}"}
            h_gaia = {"Authorization": f"Bearer {create_access_token({'sub': gaia.username, 'scope': 'app'})}"}

            now_utc = datetime.now(timezone.utc)
            cutoff_utc = tasks_repo.recent_completed_task_cutoff_utc(90, now_utc=now_utc)
            just_inside_rome = cutoff_utc + (datetime(2026, 1, 1, 0, 15) - datetime(2026, 1, 1, 0, 0))
            just_outside_rome = cutoff_utc - (datetime(2026, 1, 1, 0, 15) - datetime(2026, 1, 1, 0, 0))

            t_in = Task(
                user_id=dana_id,
                titolo=f"{_TAG}_task_in_rome_90d",
                fatto=True,
                data_start=just_inside_rome,
                data_fatto=just_inside_rome,
            )
            t_out = Task(
                user_id=dana_id,
                titolo=f"{_TAG}_task_out_rome_90d",
                fatto=True,
                data_start=just_outside_rome,
                data_fatto=just_outside_rome,
            )
            y_entry = YearlyEntry(
                user_id=dana_id,
                year=2026,
                yearly_type="PR",
                yearly_field=f"{_TAG}_proposito_privato_dana",
            )
            b_entry = BingoEntry(
                user_id=dana_id,
                year=2026,
                testo=f"{_TAG}_bingo_privato_dana",
                posizione=24,
            )
            ev_rec = Event(
                user_id=dana_id,
                titolo=f"{_TAG}_evento_ricorrente_dana",
                data_inizio=datetime(2025, 5, 10, 9, 0, tzinfo=timezone.utc),
                data_fine=datetime(2025, 5, 10, 10, 0, tzinfo=timezone.utc),
                tutto_il_giorno=False,
                rrule="FREQ=YEARLY",
            )
            px_entry = DailyEntry(
                user_id=dana_id,
                data_riferimento=date(2026, 6, 15),
                tipo="PX",
                testo=f"{_TAG}_4",
                completato=True,
            )
            od_entry = DailyEntry(
                user_id=dana_id,
                data_riferimento=date(2026, 6, 15),
                tipo="OD",
                testo=f"{_TAG}_obiettivo_giornaliero_non_px",
                completato=False,
            )
            hab = Habit(user_id=dana_id, titolo=f"{_TAG}_habit_dana", tipo="P")
            db.add_all([t_in, t_out, y_entry, b_entry, ev_rec, px_entry, od_entry, hab])
            db.flush()
            db.add(HabitPeriod(habit_id=hab.id, data_inizio=date(2025, 1, 1), target=1))
            db.commit()

        # 1) Task dentro la mezzanotte italiana di -90gg incluso; task 15 min prima escluso
        dana_2026 = client.get("/sync/year?year=2026", headers=h_dana).json()
        dana_task_titles = {t["titolo"] for t in dana_2026["tasks"]}
        assert f"{_TAG}_task_in_rome_90d" in dana_task_titles
        assert f"{_TAG}_task_out_rome_90d" not in dana_task_titles

        tasks_ep_titles = {t["titolo"] for t in client.get("/tasks", headers=h_dana).json()["items"]}
        assert f"{_TAG}_task_in_rome_90d" in tasks_ep_titles
        assert f"{_TAG}_task_out_rome_90d" not in tasks_ep_titles

        # 2) Solo `PX` nei daily_entries di `/sync/year` e parità `1:1` su 2025, 2026, 2027
        assert all(d["tipo"] == "PX" for d in dana_2026["daily_entries"])
        assert any(d["testo"] == f"{_TAG}_4" for d in dana_2026["daily_entries"])
        for yr in (2025, 2026, 2027):
            assert _normalize_year_payload_for_compare(
                client.get(f"/sync/year?year={yr}", headers=h_dana).json()
            ) == _normalize_year_payload_for_compare(
                _assemble_legacy_6_get_year_payload(client, h_dana, yr)
            )

        # 3) Isolamento assoluto: `gaia` non vede NESSUN dato di `dana.darc`
        for yr in (2025, 2026, 2027):
            gaia_payload = client.get(f"/sync/year?year={yr}", headers=h_gaia).json()
            _assert_all_rows_owned_by_user(gaia_payload, gaia_id)
            assert _TAG not in str(gaia_payload)

        # 4) Query SQL a numero costante O(1) (<= 13 query incluso auth)
        with count_sql_queries(core_db.engine) as counter:
            r_counted = client.get("/sync/year?year=2026", headers=h_dana)
        assert r_counted.status_code == 200
        assert counter.count <= 13, f"Troppe query SQL per /sync/year: {counter.count}"
    finally:
        cleanup_blocco_c_artifacts()
