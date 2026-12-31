"""Comprehensive tests for v15.9.19 Blocco 4 (PERF-007):
- Server-side privacy masking ('***') on ALL new & legacy Admin Events/Tasks endpoints
- Anti-deduction search & title sorting
- Hard 403 block on mutating private text of other users (never persisting '***' to DB)
  across single edit, multi-row edit, move/reassign, v15.9.18 legacy client & offline replay
- Exhaustive keyset pagination across every sortable column with ties & NULLs
- Constant O(1) SQL query budgets + zero .offset() in feedback repository
- Live PG17 test-smart verification (indexes + full dataset walk + zero text leak)
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.main  # noqa: F401 — registers all SQLAlchemy models
from backend.core import deps
from backend.core.database import Base
from backend.domains.admin.data_grid_privacy import MASKED_TEXT, can_viewer_read_owner_text
from backend.domains.admin.router import router as admin_router
from backend.domains.categories.models import UserCategory
from backend.domains.events.models import Event
from backend.domains.events.router import router as events_router
from backend.domains.feedback.models import FeedbackReport
from backend.domains.feedback.router import router as feedback_router
from backend.domains.tasks.models import Task
from backend.domains.tasks.router import router as tasks_router
from backend.domains.users.models import User

CANARY_SECRETS = [
    "SEGRETO_VISITA_CARDIOLOGICA_991",
    "DESCRIZIONE_CONFIDENZIALE_882",
    "LUOGO_CLINICA_PRIVATA_773",
    "SEGRETO_TASK_FISCO_664",
    "NOTE_TASK_RISERVATE_555",
    "LUOGO_UFFICIO_SEGRETO_446",
    "AAA_CANARY_ALPHA_111",
    "MMM_CANARY_MIDDLE_222",
    "ZZZ_CANARY_OMEGA_333",
]


@pytest.fixture()
def isolated_env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    db = TestingSessionLocal()
    admin_u = User(
        id=10,
        username="admin_viewer",
        email="admin_viewer@example.com",
        password_hash="x",
        is_superuser=True,
    )
    owner_u = User(
        id=20,
        username="owner_alice",
        email="alice@example.com",
        password_hash="x",
        is_superuser=False,
    )
    other_u = User(
        id=30,
        username="other_bob",
        email="bob@example.com",
        password_hash="x",
        is_superuser=False,
    )
    db.add_all([admin_u, owner_u, other_u])
    db.flush()

    cat_work = UserCategory(id=101, user_id=20, category_name="lavoro", genre=3, colore="#112233")
    cat_home = UserCategory(id=102, user_id=10, category_name="casa", genre=3, colore="#445566")
    db.add_all([cat_work, cat_home])
    db.flush()

    now = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc)
    tied_dt = datetime(2026, 12, 20, 9, 0, 0, tzinfo=timezone.utc)

    # Events: mix of own, other users, ties, NULL categories, anomalies
    events = [
        Event(
            id=1,
            user_id=10,
            titolo="Mio Impegno Visibile Admin",
            descrizione="Mia descrizione visibile",
            luogo="Mio Ufficio",
            data_inizio=now,
            data_fine=now + timedelta(hours=1),
            tutto_il_giorno=False,
            user_category_id=102,
        ),
        Event(
            id=2,
            user_id=20,
            titolo="SEGRETO_VISITA_CARDIOLOGICA_991",
            descrizione="DESCRIZIONE_CONFIDENZIALE_882",
            luogo="LUOGO_CLINICA_PRIVATA_773",
            data_inizio=tied_dt,
            data_fine=tied_dt + timedelta(hours=2),
            tutto_il_giorno=False,
            user_category_id=101,
        ),
        # Deliberately non-alphabetical ID order for anti-deduction title sort test:
        Event(
            id=3,
            user_id=20,
            titolo="MMM_CANARY_MIDDLE_222",
            descrizione=None,
            luogo=None,
            data_inizio=tied_dt,
            data_fine=tied_dt + timedelta(hours=1),
            tutto_il_giorno=True,
            user_category_id=None,
        ),
        Event(
            id=4,
            user_id=20,
            titolo="ZZZ_CANARY_OMEGA_333",
            descrizione="Altra nota",
            luogo=None,
            data_inizio=tied_dt,
            data_fine=tied_dt - timedelta(hours=1),  # invalid_dates anomaly!
            tutto_il_giorno=False,
            user_category_id=None,
        ),
        Event(
            id=5,
            user_id=20,
            titolo="AAA_CANARY_ALPHA_111",
            descrizione=None,
            luogo=None,
            data_inizio=now - timedelta(days=5),
            data_fine=None,
            tutto_il_giorno=False,
            user_category_id=101,
        ),
        Event(
            id=6,
            user_id=30,
            titolo="   ",  # missing_title anomaly!
            descrizione=None,
            luogo=None,
            data_inizio=now - timedelta(days=2),
            data_fine=None,
            tutto_il_giorno=False,
            user_category_id=None,
        ),
        Event(
            id=7,
            user_id=10,
            titolo="B_Mio Secondo Impegno",
            descrizione=None,
            luogo=None,
            data_inizio=tied_dt,
            data_fine=tied_dt + timedelta(hours=3),
            tutto_il_giorno=True,
            user_category_id=None,
        ),
    ]
    db.add_all(events)

    old_due = datetime.now(timezone.utc) - timedelta(days=90)
    tasks = [
        Task(
            id=11,
            user_id=10,
            titolo="Mia Attivita Admin Visibile",
            descrizione="Mia nota task",
            luogo="Casa mia",
            data_start=now,
            data_scadenza=now + timedelta(days=1),
            priorita="Alta",
            fatto=False,
            user_category_id=102,
        ),
        Task(
            id=12,
            user_id=20,
            titolo="SEGRETO_TASK_FISCO_664",
            descrizione="NOTE_TASK_RISERVATE_555",
            luogo="LUOGO_UFFICIO_SEGRETO_446",
            data_start=tied_dt,
            data_scadenza=tied_dt,
            priorita="Alta",
            fatto=False,
            user_category_id=101,
        ),
        Task(
            id=13,
            user_id=20,
            titolo="MMM_CANARY_MIDDLE_222",
            descrizione=None,
            luogo=None,
            data_start=tied_dt,
            data_scadenza=None,  # NULL deadline
            priorita="Media",
            fatto=True,
            data_fatto=now,
            user_category_id=None,
        ),
        Task(
            id=14,
            user_id=20,
            titolo="ZZZ_CANARY_OMEGA_333",
            descrizione=None,
            luogo=None,
            data_start=tied_dt,
            data_scadenza=old_due,  # overdue_60d + invalid_dates!
            priorita="Bassa",
            fatto=False,
            user_category_id=None,
        ),
        Task(
            id=15,
            user_id=20,
            titolo="AAA_CANARY_ALPHA_111",
            descrizione=None,
            luogo=None,
            data_start=tied_dt,
            data_scadenza=tied_dt,  # tied deadline with #12
            priorita="Media",
            fatto=False,
            user_category_id=101,
        ),
        Task(
            id=16,
            user_id=30,
            titolo="  ",  # missing_title anomaly!
            descrizione=None,
            luogo=None,
            data_start=now,
            data_scadenza=None,  # NULL deadline
            priorita="Bassa",
            fatto=True,
            data_fatto=now,
            user_category_id=None,
        ),
    ]
    db.add_all(tasks)

    reports = [
        FeedbackReport(
            id=21 + i,
            user_id=20 if i % 2 == 0 else 10,
            report_type="bug" if i % 2 == 0 else "visual",
            severity="critical" if i == 0 else ("high" if i == 1 else "medium"),
            title=f"Report titolo #{i}",
            description=f"Descrizione report #{i}",
            app_version="15.9.19",
            platform="web-desktop",
            current_route="/admin",
            status="new" if i < 2 else ("in_progress" if i == 2 else "resolved"),
            created_at=tied_dt if i < 3 else tied_dt + timedelta(hours=i),
        )
        for i in range(5)
    ]
    db.add_all(reports)
    db.commit()
    db.close()

    current_actor = {"user_id": 10}

    app = FastAPI()
    app.include_router(admin_router)
    app.include_router(feedback_router)
    app.include_router(events_router)
    app.include_router(tasks_router)

    def override_get_db():
        s = TestingSessionLocal()
        try:
            yield s
        finally:
            s.close()

    def override_actor():
        s = TestingSessionLocal()
        try:
            u = s.query(User).filter(User.id == current_actor["user_id"]).first()
            s.expunge(u)
            return u
        finally:
            s.close()

    import backend.core.database as core_database
    import backend.domains.system_boot.guards as boot_guards
    from unittest.mock import patch as _patch

    app.dependency_overrides[deps.get_db] = override_get_db
    app.dependency_overrides[deps.require_superuser] = override_actor
    app.dependency_overrides[deps.get_current_app_user] = override_actor

    with (
        _patch.object(core_database, "SessionLocal", TestingSessionLocal),
        _patch.object(boot_guards, "_cached_ready", True),
    ):
        client = TestClient(app)
        yield {
            "client": client,
            "engine": engine,
            "Session": TestingSessionLocal,
            "actor": current_actor,
        }
    engine.dispose()


def _assert_no_canary_leak(text_blob: str) -> None:
    for secret in CANARY_SECRETS:
        assert secret not in text_blob, f"LEAK RILEVATO: {secret!r} presente nella risposta/log!"


def _count_queries(engine, fn):
    queries = []

    def _listener(conn, cursor, statement, parameters, context, executemany):
        queries.append(statement)

    event.listen(engine, "before_cursor_execute", _listener)
    try:
        res = fn()
    finally:
        event.remove(engine, "before_cursor_execute", _listener)
    return res, queries


# ---------------------------------------------------------------------------
# 1. PRIVACY EXHAUSTIVE TESTS (Precisazioni 16-20)
# ---------------------------------------------------------------------------


def test_privacy_all_admin_event_and_task_endpoints_mask_other_users_and_zero_log_leak(
    isolated_env, caplog
):
    client = isolated_env["client"]
    caplog.set_level(logging.DEBUG)

    # A. Legacy GET /admin/events & GET /admin/tasks
    r_ev_legacy = client.get("/admin/events")
    assert r_ev_legacy.status_code == 200
    _assert_no_canary_leak(r_ev_legacy.text)
    ev_by_id = {row["id"]: row for row in r_ev_legacy.json()}
    assert ev_by_id[1]["titolo"] == "Mio Impegno Visibile Admin"
    assert ev_by_id[1]["is_text_masked"] is False
    assert ev_by_id[2]["titolo"] == MASKED_TEXT
    assert ev_by_id[2]["descrizione"] == MASKED_TEXT
    assert ev_by_id[2]["luogo"] == MASKED_TEXT
    assert ev_by_id[2]["is_text_masked"] is True
    assert ev_by_id[6]["titolo"] == MASKED_TEXT
    assert ev_by_id[6]["has_anomaly"] is True
    assert "missing_title" in ev_by_id[6]["anomaly_types"]
    assert "invalid_dates" in ev_by_id[4]["anomaly_types"]

    r_tk_legacy = client.get("/admin/tasks")
    assert r_tk_legacy.status_code == 200
    _assert_no_canary_leak(r_tk_legacy.text)
    tk_by_id = {row["id"]: row for row in r_tk_legacy.json()}
    assert tk_by_id[11]["titolo"] == "Mia Attivita Admin Visibile"
    assert tk_by_id[11]["is_text_masked"] is False
    assert tk_by_id[12]["titolo"] == MASKED_TEXT
    assert tk_by_id[12]["descrizione"] == MASKED_TEXT
    assert tk_by_id[12]["luogo"] == MASKED_TEXT
    assert tk_by_id[12]["is_text_masked"] is True
    assert "overdue_60d" in tk_by_id[14]["anomaly_types"]
    assert "missing_title" in tk_by_id[16]["anomaly_types"]

    # B. New paginated endpoints (every sort column)
    for sb in ("data_inizio", "titolo", "username", "category_name"):
        r = client.get(f"/admin/events/page?limit=50&sort_by={sb}&sort_dir=desc")
        assert r.status_code == 200
        _assert_no_canary_leak(r.text)

    for sb in ("data_scadenza", "titolo", "priorita", "username", "fatto", "category_name"):
        r = client.get(f"/admin/tasks/page?limit=50&sort_by={sb}&sort_dir=desc")
        assert r.status_code == 200
        _assert_no_canary_leak(r.text)

    # C. PATCH responses (rejected AND accepted) must never leak
    r_rej_ev = client.patch("/admin/events/2", json={"titolo": "prova"})
    assert r_rej_ev.status_code == 403
    _assert_no_canary_leak(r_rej_ev.text)

    r_ok_ev = client.patch("/admin/events/2", json={"tutto_il_giorno": True})
    assert r_ok_ev.status_code == 200
    _assert_no_canary_leak(r_ok_ev.text)
    assert r_ok_ev.json()["titolo"] == MASKED_TEXT

    r_rej_tk = client.patch("/admin/tasks/12", json={"luogo": "nuovo"})
    assert r_rej_tk.status_code == 403
    _assert_no_canary_leak(r_rej_tk.text)

    r_ok_tk = client.patch("/admin/tasks/12", json={"priorita": "Bassa"})
    assert r_ok_tk.status_code == 200
    _assert_no_canary_leak(r_ok_tk.text)
    assert r_ok_tk.json()["titolo"] == MASKED_TEXT

    # D. Captured Python logs must never contain any canary secret
    _assert_no_canary_leak(caplog.text)


def test_privacy_anti_deduction_search_and_title_sort(isolated_env):
    client = isolated_env["client"]

    # Search for secret belonging to other user -> 0 matches, 0 counts
    for secret_q in (
        "CARDIOLOGICA",
        "CONFIDENZIALE",
        "CLINICA_PRIVATA",
        "ALPHA_111",
    ):
        r = client.get(f"/admin/events/page?q={secret_q}")
        assert r.status_code == 200
        data = r.json()
        assert data["items"] == []
        assert data["filtered_count"] == 0
        assert data["anomalies_count"] == 0

    for secret_q in ("FISCO_664", "RISERVATE_555", "UFFICIO_SEGRETO", "OMEGA_333"):
        r = client.get(f"/admin/tasks/page?q={secret_q}")
        assert r.status_code == 200
        data = r.json()
        assert data["items"] == []
        assert data["filtered_count"] == 0

    # Search for OWN event/task title -> matches own item
    r_own_ev = client.get("/admin/events/page?q=Visibile")
    assert r_own_ev.json()["filtered_count"] == 1
    assert r_own_ev.json()["items"][0]["id"] == 1

    r_own_tk = client.get("/admin/tasks/page?q=Visibile")
    assert r_own_tk.json()["filtered_count"] == 1
    assert r_own_tk.json()["items"][0]["id"] == 11

    # Search by metadata (username / category / ID) works & keeps text masked
    r_meta = client.get("/admin/events/page?q=owner_alice")
    assert r_meta.json()["filtered_count"] == 4
    assert all(it["titolo"] == MASKED_TEXT for it in r_meta.json()["items"])

    # Title sort anti-deduction: owner_alice's events #3(MMM), #4(ZZZ), #5(AAA)
    # MUST NOT appear in alphabetical order (5, 3, 4); they share key '***' so order is strictly by ID!
    r_asc = client.get("/admin/events/page?user_id=20&sort_by=titolo&sort_dir=asc")
    ids_asc = [it["id"] for it in r_asc.json()["items"]]
    assert ids_asc == [2, 3, 4, 5], f"Ordinamento titolo rivela ordine alfabetico altrui: {ids_asc}"

    r_desc = client.get("/admin/events/page?user_id=20&sort_by=titolo&sort_dir=desc")
    ids_desc = [it["id"] for it in r_desc.json()["items"]]
    assert ids_desc == [5, 4, 3, 2], f"Ordinamento titolo desc rivela ordine alfabetico altrui: {ids_desc}"

    # Same anti-deduction check on tasks #12(SEGRETO), #13(MMM), #14(ZZZ), #15(AAA)
    r_tk_asc = client.get("/admin/tasks/page?user_id=20&sort_by=titolo&sort_dir=asc")
    assert [it["id"] for it in r_tk_asc.json()["items"]] == [12, 13, 14, 15]
    r_tk_desc = client.get("/admin/tasks/page?user_id=20&sort_by=titolo&sort_dir=desc")
    assert [it["id"] for it in r_tk_desc.json()["items"]] == [15, 14, 13, 12]


def test_privacy_asterisks_never_persisted_single_multi_move_and_v15_9_18_client(isolated_env):
    client = isolated_env["client"]
    Session = isolated_env["Session"]

    # 1. Single edit trying to save '***' or custom text -> 403, atomic rollback
    for bad_payload in [
        {"titolo": "***"},
        {"titolo": "Sovrascritto"},
        {"descrizione": "***"},
        {"luogo": "***"},
        {"titolo": "***", "data_inizio": "2026-12-30T10:00:00Z"},
    ]:
        r = client.patch("/admin/events/2", json=bad_payload)
        assert r.status_code == 403
        r_t = client.patch("/admin/tasks/12", json=bad_payload)
        assert r_t.status_code == 403

    # 2. Simulated v15.9.18 client: GET /admin/events then submit full masked row back -> 403
    legacy_row = next(x for x in client.get("/admin/events").json() if x["id"] == 2)
    assert legacy_row["titolo"] == "***"
    r_v18_full = client.patch("/admin/events/2", json=legacy_row)
    assert r_v18_full.status_code == 403

    legacy_task = next(x for x in client.get("/admin/tasks").json() if x["id"] == 12)
    r_v18_tk_full = client.patch("/admin/tasks/12", json=legacy_task)
    assert r_v18_tk_full.status_code == 403

    # 3. Simulated v15.9.18 partial draft (only changed non-text fields + display field username) -> 200 OK
    r_v18_partial = client.patch(
        "/admin/events/2",
        json={"data_fine": "2026-12-21T15:00:00Z", "username": "owner_alice"},
    )
    assert r_v18_partial.status_code == 200
    assert r_v18_partial.json()["titolo"] == "***"

    # 4. Blocco 4B: ownership change (user_id) on other user's items MUST be rejected with 403
    for bad_owner_id in (10, 30):
        r_hijack_ev = client.patch(
            "/admin/events/2",
            json={"user_id": bad_owner_id, "data_inizio": "2026-12-22T08:00:00Z"},
        )
        assert r_hijack_ev.status_code == 403
        assert "SEGRETO_VISITA_CARDIOLOGICA_991" not in r_hijack_ev.text

        r_hijack_tk = client.patch(
            "/admin/tasks/12",
            json={"user_id": bad_owner_id, "data_scadenza": "2026-12-29T18:00:00Z", "fatto": True},
        )
        assert r_hijack_tk.status_code == 403
        assert "SEGRETO_TASK_FISCO_664" not in r_hijack_tk.text

    # Non-text / non-owner metadata edit still succeeds with 200 and preserves masking
    r_meta_ev = client.patch(
        "/admin/events/2",
        json={"data_inizio": "2026-12-22T08:00:00Z"},
    )
    assert r_meta_ev.status_code == 200
    assert r_meta_ev.json()["user_id"] == 20
    assert r_meta_ev.json()["titolo"] == "***"

    r_meta_tk = client.patch(
        "/admin/tasks/12",
        json={"data_scadenza": "2026-12-29T18:00:00Z", "fatto": True},
    )
    assert r_meta_tk.status_code == 200
    assert r_meta_tk.json()["user_id"] == 20
    assert r_meta_tk.json()["fatto"] is True
    assert r_meta_tk.json()["titolo"] == "***"

    # 5. Reassign with '***' in same payload -> 403, no partial write
    r_move_bad = client.patch("/admin/events/2", json={"user_id": 30, "titolo": "***"})
    assert r_move_bad.status_code == 403

    # 6. Multi-row sequence: own event text edit succeeds while other user's text edit is rejected
    r_own_edit = client.patch("/admin/events/1", json={"titolo": "Mio Impegno Aggiornato"})
    assert r_own_edit.status_code == 200
    assert r_own_edit.json()["titolo"] == "Mio Impegno Aggiornato"

    # 7. Verify DB directly: ZERO '***' stored anywhere in events or tasks, owners & real texts 100% preserved!
    db = Session()
    try:
        ev2 = db.query(Event).filter(Event.id == 2).first()
        assert ev2.titolo == "SEGRETO_VISITA_CARDIOLOGICA_991"
        assert ev2.descrizione == "DESCRIZIONE_CONFIDENZIALE_882"
        assert ev2.luogo == "LUOGO_CLINICA_PRIVATA_773"
        assert ev2.user_id == 20

        tk12 = db.query(Task).filter(Task.id == 12).first()
        assert tk12.titolo == "SEGRETO_TASK_FISCO_664"
        assert tk12.descrizione == "NOTE_TASK_RISERVATE_555"
        assert tk12.luogo == "LUOGO_UFFICIO_SEGRETO_446"
        assert tk12.user_id == 20

        all_ev_texts = [
            v
            for e in db.query(Event).all()
            for v in (e.titolo, e.descrizione, e.luogo)
            if v is not None
        ]
        all_tk_texts = [
            v
            for t in db.query(Task).all()
            for v in (t.titolo, t.descrizione, t.luogo)
            if v is not None
        ]
        assert MASKED_TEXT not in all_ev_texts
        assert MASKED_TEXT not in all_tk_texts
    finally:
        db.close()


def test_privacy_owner_personal_view_unchanged_and_shared_policy(isolated_env):
    client = isolated_env["client"]
    actor = isolated_env["actor"]

    # Policy helper: readable only by owner or explicitly shared outside Admin
    assert can_viewer_read_owner_text(10, 10) is True
    assert can_viewer_read_owner_text(10, 20) is False
    assert can_viewer_read_owner_text(10, 20, shared_with_viewer=True) is True

    # Switch to owner_alice (id=20) and verify personal endpoints show real titles
    actor["user_id"] = 20
    r_ev = client.get("/events")
    assert r_ev.status_code == 200
    ev_payload = r_ev.json()
    ev_list = ev_payload["items"] if isinstance(ev_payload, dict) else ev_payload
    ev_titles = {row["id"]: row["titolo"] for row in ev_list}
    assert ev_titles[2] == "SEGRETO_VISITA_CARDIOLOGICA_991"
    assert ev_titles[5] == "AAA_CANARY_ALPHA_111"

    r_tk = client.get("/tasks")
    assert r_tk.status_code == 200
    tk_payload = r_tk.json()
    tk_list = tk_payload["items"] if isinstance(tk_payload, dict) else tk_payload
    tk_titles = {row["id"]: row["titolo"] for row in tk_list}
    assert tk_titles[12] == "SEGRETO_TASK_FISCO_664"


# ---------------------------------------------------------------------------
# 2. KEYSET PAGINATION EXHAUSTIVE SUITE (EVERY COLUMN, TIES & NULLS)
# ---------------------------------------------------------------------------


def _walk_all_pages(client, base_url: str, page_size: int):
    collected = []
    cursor = None
    for _ in range(30):
        sep = "&" if "?" in base_url else "?"
        url = f"{base_url}{sep}limit={page_size}"
        if cursor:
            url += f"&cursor={cursor}"
        r = client.get(url)
        assert r.status_code == 200, r.text
        data = r.json()
        collected.extend(data["items"])
        if not data["has_more"]:
            assert data["next_cursor"] is None
            break
        assert data["next_cursor"]
        cursor = data["next_cursor"]
    else:
        pytest.fail("Paginazione non terminata entro 30 pagine (possibile loop cursore)")
    return collected


def test_keyset_pagination_events_every_column_ties_nulls_and_invalid_cursor(isolated_env):
    client = isolated_env["client"]
    expected_ids = {1, 2, 3, 4, 5, 6, 7}

    for sort_by in ("data_inizio", "titolo", "username", "category_name"):
        for sort_dir in ("asc", "desc"):
            for page_size in (2, 3):
                rows = _walk_all_pages(
                    client,
                    f"/admin/events/page?sort_by={sort_by}&sort_dir={sort_dir}",
                    page_size,
                )
                ids = [row["id"] for row in rows]
                assert len(ids) == len(set(ids)), f"Duplicati su events {sort_by}/{sort_dir}: {ids}"
                assert set(ids) == expected_ids, f"Mancanti su events {sort_by}/{sort_dir}: {ids}"

    # Invalid / tampered / mismatched cursor resets cleanly to page 1
    r_bad = client.get("/admin/events/page?limit=2&cursor=NOT_VALID_BASE64!!!")
    assert r_bad.status_code == 200
    assert r_bad.json()["cursor_reset"] is True
    assert len(r_bad.json()["items"]) == 2

    # Mismatched sort_by cursor resets to page 1
    first_page = client.get("/admin/events/page?limit=2&sort_by=data_inizio&sort_dir=desc").json()
    r_mismatch = client.get(
        f"/admin/events/page?limit=2&sort_by=username&sort_dir=asc&cursor={first_page['next_cursor']}"
    )
    assert r_mismatch.status_code == 200
    assert r_mismatch.json()["cursor_reset"] is True


def test_keyset_pagination_tasks_every_column_ties_nulls(isolated_env):
    client = isolated_env["client"]
    expected_ids = {11, 12, 13, 14, 15, 16}

    for sort_by in ("data_scadenza", "titolo", "priorita", "username", "fatto", "category_name"):
        for sort_dir in ("asc", "desc"):
            for page_size in (2, 3):
                rows = _walk_all_pages(
                    client,
                    f"/admin/tasks/page?sort_by={sort_by}&sort_dir={sort_dir}",
                    page_size,
                )
                ids = [row["id"] for row in rows]
                assert len(ids) == len(set(ids)), f"Duplicati su tasks {sort_by}/{sort_dir}: {ids}"
                assert set(ids) == expected_ids, f"Mancanti su tasks {sort_by}/{sort_dir}: {ids}"

    # Verify NULL deadlines always sort last on both asc & desc
    for sort_dir in ("asc", "desc"):
        rows = _walk_all_pages(
            client,
            f"/admin/tasks/page?sort_by=data_scadenza&sort_dir={sort_dir}",
            2,
        )
        null_flags = [r["data_scadenza"] is None for r in rows]
        assert null_flags == sorted(null_flags), f"NULL non in fondo su data_scadenza {sort_dir}"


def test_keyset_pagination_feedback_ties_kpis_and_zero_offset(isolated_env):
    client = isolated_env["client"]
    rows = _walk_all_pages(client, "/feedback/reports/page", 2)
    ids = [r["id"] for r in rows]
    assert len(ids) == 5
    assert set(ids) == {21, 22, 23, 24, 25}

    # Verify SQL KPIs stay exact on page 1 even with limit=1 and status filter active
    p1 = client.get("/feedback/reports/page?limit=1&status=new").json()
    assert len(p1["items"]) == 1
    assert p1["filtered_count"] == 2
    assert p1["total_count"] == 5
    assert p1["stats"] == {
        "total": 5,
        "new_count": 2,
        "in_progress_count": 1,
        "resolved_count": 2,
        "critical_count": 1,
    }

    # Invalid cursor resets cleanly
    r_bad = client.get("/feedback/reports/page?limit=2&cursor=broken")
    assert r_bad.status_code == 200
    assert r_bad.json()["cursor_reset"] is True

    # Legacy endpoint backward-compatible even if old client sends ?offset=0
    r_leg = client.get("/feedback/reports?offset=0&limit=3")
    assert r_leg.status_code == 200
    assert len(r_leg.json()) == 3

    # Static check: zero .offset( in feedback repository
    repo_src = Path("backend/domains/feedback/repository.py").read_text(encoding="utf-8")
    assert ".offset(" not in repo_src


# ---------------------------------------------------------------------------
# 3. BULK DELETE & CONSTANT O(1) SQL BUDGET
# ---------------------------------------------------------------------------


def test_bulk_delete_events_and_tasks_transactional_no_text_leak(isolated_env):
    client = isolated_env["client"]

    r_ev = client.post("/admin/events/bulk-delete", json={"ids": [3, 4, 9999]})
    assert r_ev.status_code == 200
    _assert_no_canary_leak(r_ev.text)
    assert r_ev.json() == {"deleted_count": 2, "missing_ids": [9999]}
    assert client.get("/admin/events/page?limit=50").json()["total_count"] == 5

    r_tk = client.post("/admin/tasks/bulk-delete", json={"ids": [13, 14, 8888]})
    assert r_tk.status_code == 200
    _assert_no_canary_leak(r_tk.text)
    assert r_tk.json() == {"deleted_count": 2, "missing_ids": [8888]}
    assert client.get("/admin/tasks/page?limit=50").json()["total_count"] == 4


def test_constant_o1_sql_query_budgets(isolated_env):
    client = isolated_env["client"]
    engine = isolated_env["engine"]

    r_ev, q_ev = _count_queries(engine, lambda: client.get("/admin/events/page?limit=50"))
    assert r_ev.status_code == 200
    assert len(q_ev) <= 4, f"Troppe query SQL su /admin/events/page: {len(q_ev)}"

    r_tk, q_tk = _count_queries(engine, lambda: client.get("/admin/tasks/page?limit=50"))
    assert r_tk.status_code == 200
    assert len(q_tk) <= 4, f"Troppe query SQL su /admin/tasks/page: {len(q_tk)}"

    r_fb, q_fb = _count_queries(engine, lambda: client.get("/feedback/reports/page?limit=30"))
    assert r_fb.status_code == 200
    assert len(q_fb) <= 3, f"Troppe query SQL su /feedback/reports/page: {len(q_fb)}"


# ---------------------------------------------------------------------------
# 4. LIVE PG17 TEST-SMART READ-ONLY PARITY & INDEX VERIFICATION
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    os.getenv("APP_ENV") != "test",
    reason="Live PG17 test-smart check runs only when APP_ENV=test",
)
def test_pg17_test_smart_indexes_pagination_and_zero_leak():
    from backend.core.database import SessionLocal
    from backend.domains.admin.data_grid_events_service import list_admin_events_page
    from backend.domains.admin.data_grid_tasks_service import list_admin_tasks_page

    db = SessionLocal()
    try:
        idx_rows = db.execute(
            text(
                "SELECT indexname FROM pg_indexes "
                "WHERE indexname IN ('ix_events_data_inizio_id', 'ix_feedback_reports_created_id') "
                "ORDER BY indexname"
            )
        ).scalars().all()
        assert idx_rows == ["ix_events_data_inizio_id", "ix_feedback_reports_created_id"]

        # Verify fap_distro (user_id=2) sees all 458 events across every sortable column with 0 skips/dups
        total_events_db = db.execute(text("SELECT COUNT(*) FROM events")).scalar()
        other_ev_titles = {
            row[0]
            for row in db.execute(
                text("SELECT titolo FROM events WHERE user_id <> 2 AND length(trim(titolo)) >= 8")
            ).all()
        }

        for sort_by in ("data_inizio", "titolo", "username", "category_name"):
            for sort_dir in ("desc", "asc"):
                collected = []
                cur = None
                while True:
                    page = list_admin_events_page(
                        db,
                        viewer_user_id=2,
                        limit=80,
                        cursor=cur,
                        sort_by=sort_by,
                        sort_dir=sort_dir,
                    )
                    collected.extend(page.items)
                    if not page.has_more:
                        break
                    cur = page.next_cursor
                ids = [it.id for it in collected]
                assert len(ids) == total_events_db, f"PG17 events count mismatch {sort_by}/{sort_dir}"
                assert len(ids) == len(set(ids)), f"PG17 events duplicates {sort_by}/{sort_dir}"
                for it in collected:
                    if it.user_id != 2:
                        assert it.is_text_masked is True
                        assert it.titolo == MASKED_TEXT
                        assert it.titolo not in other_ev_titles
                    else:
                        assert it.is_text_masked is False

        # Verify all tasks on PG17 across every sortable column
        total_tasks_db = db.execute(text("SELECT COUNT(*) FROM tasks")).scalar()
        for sort_by in ("data_scadenza", "titolo", "priorita", "username", "fatto", "category_name"):
            for sort_dir in ("desc", "asc"):
                collected = []
                cur = None
                while True:
                    page = list_admin_tasks_page(
                        db,
                        viewer_user_id=2,
                        limit=10,
                        cursor=cur,
                        sort_by=sort_by,
                        sort_dir=sort_dir,
                    )
                    collected.extend(page.items)
                    if not page.has_more:
                        break
                    cur = page.next_cursor
                ids = [it.id for it in collected]
                assert len(ids) == total_tasks_db, f"PG17 tasks count mismatch {sort_by}/{sort_dir}"
                assert len(ids) == len(set(ids)), f"PG17 tasks duplicates {sort_by}/{sort_dir}"
                for it in collected:
                    if it.user_id != 2:
                        assert it.is_text_masked is True
                        assert it.titolo == MASKED_TEXT
                    else:
                        assert it.is_text_masked is False
    finally:
        db.close()
