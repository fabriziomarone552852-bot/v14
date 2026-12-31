"""Test automatici Blocco 4B (v15.9.19):
- A) Blocco 403 cambio proprietario (user_id) e chiusura di tutte le vie equivalenti:
     categorie cross-utente, visibilità liste private, transfer-group-ownership su gruppi attivi,
     spostamento/proprietario/note di acquisti altrui in Admin Spesa.
- B) Parità bulk-delete vs delete singolo (Google Calendar, task/sottotask collegate, ricorrenze, ReminderDispatch).
- C) Mascheramento '***' lato server + anti-deduzione + 403 scritture su Abitudini/Routine,
     Countdown, Liste Media private, Citazioni TV/Film e note personali Admin Spesa.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core import deps
from backend.core.database import Base
from backend.domains.admin import data_grid_events_service
from backend.domains.admin.data_grid_privacy import MASKED_TEXT
from backend.domains.categories.models import CategoryGenre, UserCategory
from backend.domains.config.models import ConfigCode
from backend.domains.countdowns.models import Countdown
from backend.domains.events.models import Event
from backend.domains.habits.models import Habit, HabitPeriod
from backend.domains.notifications.models import ReminderDispatch
from backend.domains.shopping.models.catalog import ShoppingProduct, ShoppingSupplier
from backend.domains.shopping.models.groups import ShoppingGroup, ShoppingGroupMember
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem
from backend.domains.tasks.models import Task
from backend.domains.trackers.models import (
    MediaList,
    MovieQuote,
    TMDBEpisode,
    TMDBMovie,
    TMDBSeries,
    TVQuote,
)
from backend.domains.users.models import User
from backend.main import app


@pytest.fixture
def env_4b():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    now = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
    db = SessionLocal()
    try:
        admin = User(id=10, username="admin_fap", email="a@ex.it", password_hash="x", is_superuser=True)
        alice = User(id=20, username="alice", email="al@ex.it", password_hash="x", is_superuser=False)
        bob = User(id=30, username="bob", email="b@ex.it", password_hash="x", is_superuser=False)
        deleted_u = User(
            id=40,
            username="ex_user",
            email="ex@ex.it",
            password_hash="x",
            is_superuser=False,
            deleted_at=now,
        )
        db.add_all([admin, alice, bob, deleted_u])
        db.flush()

        # Categories
        cat_admin = UserCategory(id=101, user_id=10, category_name="admin_cat", genre=CategoryGenre.COMMON)
        cat_alice = UserCategory(id=102, user_id=20, category_name="alice_cat", genre=CategoryGenre.COMMON)
        db.add_all([cat_admin, cat_alice])

        # Events & Tasks (for ownership/category/bulk-delete tests)
        ev_alice = Event(
            id=201,
            user_id=20,
            titolo="SEGRETO_EVENTO_ALICE_4B",
            descrizione="DESC_SEGRETA_4B",
            luogo="CLINICA_4B",
            data_inizio=datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc),
            data_fine=datetime(2026, 12, 29, 11, 0, tzinfo=timezone.utc),
            rrule="FREQ=WEEKLY;COUNT=3",
            google_event_id="gcal-alice-201",
        )
        ev_admin = Event(
            id=202,
            user_id=10,
            titolo="Mio Evento Admin",
            data_inizio=datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc),
            google_event_id="gcal-admin-202",
        )
        db.add_all([ev_alice, ev_admin])
        db.flush()

        # Linked task + subtask for ev_alice, plus standalone task hierarchy
        tk_linked_root = Task(
            id=301,
            user_id=20,
            event_id=201,
            titolo="SEGRETO_LINKED_ROOT",
            data_start=now,
            data_scadenza=now,
            priorita="Alta",
            fatto=False,
        )
        db.add(tk_linked_root)
        db.flush()
        tk_linked_child = Task(
            id=302,
            user_id=20,
            parent_id=301,
            titolo="SEGRETO_LINKED_CHILD",
            data_start=now,
            data_scadenza=now,
            priorita="Media",
            fatto=False,
        )
        tk_alice = Task(
            id=303,
            user_id=20,
            titolo="SEGRETO_TASK_ALICE_4B",
            descrizione="DESC_TASK_4B",
            luogo="UFFICIO_4B",
            data_start=now,
            data_scadenza=now,
            priorita="Alta",
            fatto=False,
        )
        db.add_all([tk_linked_child, tk_alice])
        db.flush()
        tk_alice_sub = Task(
            id=304,
            user_id=20,
            parent_id=303,
            titolo="SEGRETO_SUBTASK_ALICE_4B",
            data_start=now,
            data_scadenza=now,
            priorita="Bassa",
            fatto=False,
        )
        db.add(tk_alice_sub)

        # ReminderDispatches (multiple occurrences for recurring event + tasks)
        db.add_all([
            ReminderDispatch(entity_type="event", entity_id=201, occurrence_key="2026-12-29", target_at=now),
            ReminderDispatch(entity_type="event", entity_id=201, occurrence_key="2027-01-05", target_at=now),
            ReminderDispatch(entity_type="task", entity_id=301, occurrence_key="single", target_at=now),
            ReminderDispatch(entity_type="task", entity_id=302, occurrence_key="single", target_at=now),
            ReminderDispatch(entity_type="task", entity_id=303, occurrence_key="single", target_at=now),
            ReminderDispatch(entity_type="task", entity_id=304, occurrence_key="single", target_at=now),
        ])

        # Habits (Alice ZZZ/AAA/MMM to test anti-deduction ORDER BY + Admin own)
        h_alice_z = Habit(id=401, user_id=20, titolo="ZZZ_HABIT_SEGRETA", tipo="A")
        h_alice_a = Habit(id=402, user_id=20, titolo="AAA_HABIT_SEGRETA", tipo="R")
        h_admin = Habit(id=403, user_id=10, titolo="Mia Abitudine Admin", tipo="A")
        db.add_all([h_alice_z, h_alice_a, h_admin])
        db.flush()
        db.add_all([
            HabitPeriod(habit_id=401, data_inizio=date(2026, 1, 1), target=2),
            HabitPeriod(habit_id=402, data_inizio=date(2026, 1, 1), target=1),
            HabitPeriod(habit_id=403, data_inizio=date(2026, 1, 1), target=3),
        ])

        # Countdowns
        cd_alice = Countdown(
            id=501,
            user_id=20,
            title="SEGRETO_COUNTDOWN_ALICE",
            target_date=datetime(2027, 6, 1, 0, 0, tzinfo=timezone.utc),
            status="active",
            created_at=now,
        )
        cd_admin = Countdown(
            id=502,
            user_id=10,
            title="Mio Traguardo Admin",
            target_date=datetime(2027, 7, 1, 0, 0, tzinfo=timezone.utc),
            status="active",
            created_at=now,
        )
        db.add_all([cd_alice, cd_admin])

        # Media Lists (private other, public other, private own)
        ml_alice_priv_z = MediaList(
            id=601,
            user_id=20,
            name="ZZZ_LISTA_PRIVATA_SEGRETA",
            description="DESC_LISTA_PRIVATA_SEGRETA",
            visibility="private",
            created_at=now,
        )
        ml_alice_priv_a = MediaList(
            id=602,
            user_id=20,
            name="AAA_LISTA_PRIVATA_SEGRETA",
            description=None,
            visibility="private",
            created_at=now,
        )
        ml_alice_pub = MediaList(
            id=603,
            user_id=20,
            name="Lista Pubblica Alice",
            description="Desc pubblica",
            visibility="public",
            created_at=now,
        )
        ml_admin_priv = MediaList(
            id=604,
            user_id=10,
            name="Mia Lista Privata Admin",
            description="Mia desc",
            visibility="private",
            created_at=now,
        )
        db.add_all([ml_alice_priv_z, ml_alice_priv_a, ml_alice_pub, ml_admin_priv])

        # Media Quotes (TV + Movie)
        series = TMDBSeries(tmdb_id=9001, title="Severance")
        movie = TMDBMovie(tmdb_id=9002, title="Arrival")
        db.add_all([series, movie])
        db.flush()
        ep = TMDBEpisode(id=9101, series_tmdb_id=9001, season_number=1, episode_number=1, title="Good News")
        db.add(ep)
        db.flush()
        db.add_all([
            TVQuote(id=701, user_id=20, episode_id=9101, quote_text="SEGRETO_QUOTE_TV_ALICE", created_at=now),
            MovieQuote(id=702, user_id=20, movie_tmdb_id=9002, quote_text="SEGRETO_QUOTE_FILM_ALICE", created_at=now),
            TVQuote(id=703, user_id=10, episode_id=9101, quote_text="Mia Citazione Admin", created_at=now),
        ])

        # ConfigCode for shopping group status / role
        db.add(ConfigCode(id=1, code_type="shopping_role", code_value="owner", code_name="Owner"))
        db.flush()

        # Shopping Groups (active + orphaned) & Batches (Alice private + Admin own)
        grp_active = ShoppingGroup(id=801, name="GRUPPO_SEGRETO_ALICE", owner_id=20, status_id=1)
        grp_orphan = ShoppingGroup(id=802, name="Gruppo Orfano", owner_id=40, status_id=1)
        db.add_all([grp_active, grp_orphan])
        db.flush()
        db.add_all([
            ShoppingGroupMember(group_id=801, user_id=20, role_id=1, added_by_user_id=20),
            ShoppingGroupMember(group_id=802, user_id=40, role_id=1, added_by_user_id=40),
        ])

        sup = ShoppingSupplier(
            id=810,
            name_normalized="esselunga",
            type_code=1,
            status_id=1,
            created_by_user_id=10,
            created_at=now,
            updated_at=now,
        )
        prod = ShoppingProduct(
            id=820,
            name_normalized="pasta",
            created_by_user_id=10,
            created_at=now,
            updated_at=now,
        )
        db.add_all([sup, prod])
        db.flush()

        list_alice = ShoppingList(
            id=830,
            name="Lista Privata Alice",
            owner_id=20,
            visibility_id=1,
            status_id=1,
            created_at=now,
            updated_at=now,
        )
        list_admin = ShoppingList(
            id=831,
            name="Lista Admin",
            owner_id=10,
            visibility_id=1,
            status_id=1,
            created_at=now,
            updated_at=now,
        )
        db.add_all([list_alice, list_admin])
        db.flush()

        item_alice = ShoppingListItem(
            id=840,
            shopping_list_id=830,
            product_id=820,
            name_normalized="pasta",
            quantity=Decimal("1"),
            notes="NOTA_SPESA_SEGRETA_ALICE_4B",
            is_purchased=True,
            created_by_user_id=20,
            created_at=now,
            updated_at=now,
        )
        item_admin = ShoppingListItem(
            id=841,
            shopping_list_id=831,
            product_id=820,
            name_normalized="pasta",
            quantity=Decimal("1"),
            notes="Mia Nota Admin",
            is_purchased=True,
            created_by_user_id=10,
            created_at=now,
            updated_at=now,
        )
        db.add_all([item_alice, item_admin])
        db.flush()

        db.add_all([
            InventoryBatch(
                id=850,
                product_id=820,
                list_item_id=840,
                supplier_id=810,
                purchase_date=date(2026, 12, 20),
                quantity_purchased=Decimal("1"),
                purchase_price=Decimal("2.50"),
                is_on_sale=False,
                created_by_user_id=20,
                purchased_by_user_id=20,
                created_at=date(2026, 12, 20),
                updated_at=date(2026, 12, 20),
            ),
            InventoryBatch(
                id=851,
                product_id=820,
                list_item_id=841,
                supplier_id=810,
                purchase_date=date(2026, 12, 21),
                quantity_purchased=Decimal("1"),
                purchase_price=Decimal("3.00"),
                is_on_sale=False,
                created_by_user_id=10,
                purchased_by_user_id=10,
                created_at=date(2026, 12, 21),
                updated_at=date(2026, 12, 21),
            ),
        ])
        db.commit()
    finally:
        db.close()

    actor = {"user_id": 10}

    def override_get_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    def override_user():
        s = SessionLocal()
        try:
            return s.query(User).filter(User.id == actor["user_id"]).first()
        finally:
            s.close()

    import backend.core.database as core_database
    import backend.domains.system_boot.guards as boot_guards
    from unittest.mock import patch as _patch

    app.dependency_overrides[deps.get_db] = override_get_db
    app.dependency_overrides[deps.get_current_app_user] = override_user
    app.dependency_overrides[deps.require_superuser] = override_user

    try:
        with (
            _patch.object(core_database, "SessionLocal", SessionLocal),
            _patch.object(boot_guards, "_cached_ready", True),
            TestClient(app) as client,
        ):
            yield {"client": client, "Session": SessionLocal, "actor": actor}
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_part_a_ownership_change_and_equivalent_bypasses_rejected_403(env_4b):
    client = env_4b["client"]
    Session = env_4b["Session"]

    # 1. Event & Task user_id hijack -> 403 (to self, to third user, or None)
    for bad_uid in (10, 30, None):
        r_ev = client.patch("/admin/events/201", json={"user_id": bad_uid})
        assert r_ev.status_code == 403
        assert "SEGRETO_EVENTO_ALICE_4B" not in r_ev.text

        r_tk = client.patch("/admin/tasks/303", json={"user_id": bad_uid})
        assert r_tk.status_code == 403
        assert "SEGRETO_TASK_ALICE_4B" not in r_tk.text

    # Echoing UNCHANGED owner user_id with date edit (v15.9.18 compat) -> 200, still masked
    r_same_uid = client.patch(
        "/admin/events/201",
        json={"user_id": 20, "data_fine": "2026-12-29T12:30:00Z"},
    )
    assert r_same_uid.status_code == 200
    assert r_same_uid.json()["user_id"] == 20
    assert r_same_uid.json()["titolo"] == MASKED_TEXT

    # 2. Cross-user category assignment -> 403; owner's own category -> 200
    assert client.patch("/admin/events/201", json={"user_category_id": 101}).status_code == 403
    assert client.patch("/admin/tasks/303", json={"user_category_id": 101}).status_code == 403
    assert client.patch("/admin/events/201", json={"user_category_id": 102}).status_code == 200
    assert client.patch("/admin/tasks/303", json={"user_category_id": 102}).status_code == 200

    # 3. Media list visibility bypass on private list -> 403
    for new_vis in ("public", "friends_only"):
        r_vis = client.patch("/admin/media/lists/601", json={"visibility": new_vis})
        assert r_vis.status_code == 403
        assert "ZZZ_LISTA_PRIVATA_SEGRETA" not in r_vis.text

    # 4. Transfer-group-ownership on active group -> 403 (and no group name leak); orphaned -> 200
    r_grp_active = client.post(
        "/admin/maintenance/transfer-group-ownership",
        json={"group_id": 801, "new_owner_id": 10},
    )
    assert r_grp_active.status_code == 403
    assert "GRUPPO_SEGRETO_ALICE" not in r_grp_active.text

    r_grp_orphan = client.post(
        "/admin/maintenance/transfer-group-ownership",
        json={"group_id": 802, "new_owner_id": 10},
    )
    assert r_grp_orphan.status_code == 200

    # 5. Shopping Admin batch hijack (shopping_list_id / purchased_by_user_id / notes) -> 403
    for bad_batch_patch in (
        {"shopping_list_id": 831},
        {"purchased_by_user_id": 10},
        {"notes": "***"},
        {"notes": "Sovrascritta"},
    ):
        r_b = client.patch("/shopping/inventory-batches/850?admin_view=true", json=bad_batch_patch)
        assert r_b.status_code == 403
        assert "NOTA_SPESA_SEGRETA_ALICE_4B" not in r_b.text

    # Verify DB: owners & private texts completely intact
    db = Session()
    try:
        assert db.query(Event).filter(Event.id == 201).first().user_id == 20
        assert db.query(Task).filter(Task.id == 303).first().user_id == 20
        assert db.query(MediaList).filter(MediaList.id == 601).first().visibility == "private"
        assert db.query(ShoppingGroup).filter(ShoppingGroup.id == 801).first().owner_id == 20
        assert db.query(ShoppingGroup).filter(ShoppingGroup.id == 802).first().owner_id == 10
        assert db.query(InventoryBatch).filter(InventoryBatch.id == 850).first().purchased_by_user_id == 20
        assert db.query(ShoppingListItem).filter(ShoppingListItem.id == 840).first().notes == "NOTA_SPESA_SEGRETA_ALICE_4B"
    finally:
        db.close()


def test_part_b_bulk_delete_parity_gcal_linked_tasks_recurrences_and_reminders(env_4b, monkeypatch):
    client = env_4b["client"]
    Session = env_4b["Session"]

    gcal_calls = []

    def fake_delete_gcal(db, owner_user, google_event_id):
        gcal_calls.append((owner_user.id, google_event_id))

    monkeypatch.setattr(data_grid_events_service, "delete_event_from_google", fake_delete_gcal)

    # Bulk delete recurring Alice event (with linked root+child tasks + reminders) & Admin event
    r_ev_bulk = client.post("/admin/events/bulk-delete", json={"ids": [201, 202, 9999]})
    assert r_ev_bulk.status_code == 200
    assert r_ev_bulk.json() == {"deleted_count": 2, "missing_ids": [9999]}
    assert sorted(gcal_calls) == [(10, "gcal-admin-202"), (20, "gcal-alice-201")]

    # Bulk delete task hierarchy passing child BEFORE parent + unknown ID
    r_tk_bulk = client.post("/admin/tasks/bulk-delete", json={"ids": [304, 303, 8888]})
    assert r_tk_bulk.status_code == 200
    assert r_tk_bulk.json() == {"deleted_count": 2, "missing_ids": [8888]}

    db = Session()
    try:
        assert db.query(Event).filter(Event.id.in_([201, 202])).count() == 0
        # Linked task + subtask subtree + standalone task + subtask ALL gone
        assert db.query(Task).filter(Task.id.in_([301, 302, 303, 304])).count() == 0
        # ALL ReminderDispatch rows (including recurring event instances & linked/subtask reminders) cleared!
        assert db.query(ReminderDispatch).count() == 0
    finally:
        db.close()


def test_part_c_habits_countdowns_media_and_shopping_admin_privacy(env_4b):
    client = env_4b["client"]
    Session = env_4b["Session"]
    actor = env_4b["actor"]

    # --- 1. Habits & Routines ---
    r_hab = client.get("/admin/habits")
    assert r_hab.status_code == 200
    assert "ZZZ_HABIT_SEGRETA" not in r_hab.text
    assert "AAA_HABIT_SEGRETA" not in r_hab.text
    habits = r_hab.json()
    alice_habits = [h for h in habits if h["user_id"] == 20]
    assert [h["id"] for h in alice_habits] == [401, 402]  # anti-deduction ORDER BY (not alphabetical!)
    assert all(h["titolo"] == MASKED_TEXT and h["is_text_masked"] is True for h in alice_habits)
    admin_habit = next(h for h in habits if h["id"] == 403)
    assert admin_habit["titolo"] == "Mia Abitudine Admin" and admin_habit["is_text_masked"] is False
    # Anti-deduction search
    assert [h["id"] for h in client.get("/admin/habits?q=ZZZ_HABIT").json()] == []
    # 403 on title edit, 200 on non-text edit (never persists ***)
    assert client.patch("/admin/habits/401", json={"titolo": "***"}).status_code == 403
    r_hab_ok = client.patch("/admin/habits/401", json={"target": 5, "tipo": "R"})
    assert r_hab_ok.status_code == 200
    assert r_hab_ok.json()["titolo"] == MASKED_TEXT and r_hab_ok.json()["target"] == 5

    # --- 2. Countdowns ---
    r_cd = client.get("/admin/countdowns")
    assert r_cd.status_code == 200
    assert "SEGRETO_COUNTDOWN_ALICE" not in r_cd.text
    cd_map = {c["id"]: c for c in r_cd.json()}
    assert cd_map[501]["title"] == MASKED_TEXT and cd_map[501]["is_text_masked"] is True
    assert cd_map[502]["title"] == "Mio Traguardo Admin" and cd_map[502]["is_text_masked"] is False
    assert client.get("/admin/countdowns?q=SEGRETO_COUNTDOWN").json() == []
    assert client.patch("/admin/countdowns/501", json={"title": "***"}).status_code == 403
    r_cd_ok = client.patch("/admin/countdowns/501", json={"status": "closed"})
    assert r_cd_ok.status_code == 200
    assert r_cd_ok.json()["title"] == MASKED_TEXT and r_cd_ok.json()["status"] == "closed"

    # --- 3. Media Lists (private masked, public visible, own private visible) ---
    r_ml = client.get("/admin/media/lists")
    assert r_ml.status_code == 200
    assert "ZZZ_LISTA_PRIVATA_SEGRETA" not in r_ml.text
    assert "AAA_LISTA_PRIVATA_SEGRETA" not in r_ml.text
    assert "DESC_LISTA_PRIVATA_SEGRETA" not in r_ml.text
    ml_items = r_ml.json()
    alice_priv = [m for m in ml_items if m["user_id"] == 20 and m["visibility"] == "private"]
    assert [m["id"] for m in alice_priv] == [601, 602]  # anti-deduction ORDER BY!
    assert alice_priv[0]["name"] == MASKED_TEXT and alice_priv[0]["description"] == MASKED_TEXT
    assert alice_priv[1]["name"] == MASKED_TEXT and alice_priv[1]["description"] is None
    assert all(m["is_text_masked"] is True for m in alice_priv)
    ml_pub = next(m for m in ml_items if m["id"] == 603)
    assert ml_pub["name"] == "Lista Pubblica Alice" and ml_pub["is_text_masked"] is False
    ml_own = next(m for m in ml_items if m["id"] == 604)
    assert ml_own["name"] == "Mia Lista Privata Admin" and ml_own["is_text_masked"] is False
    assert client.get("/admin/media/lists?q=ZZZ_LISTA_PRIVATA").json() == []
    assert client.patch("/admin/media/lists/601", json={"name": "***"}).status_code == 403
    assert client.patch("/admin/media/lists/601", json={"description": "x"}).status_code == 403
    assert client.patch("/admin/media/lists/603", json={"name": "Lista Pubblica Aggiornata"}).status_code == 200

    # --- 4. Media Quotes (TV + Movie) ---
    r_q = client.get("/admin/media/quotes")
    assert r_q.status_code == 200
    assert "SEGRETO_QUOTE_TV_ALICE" not in r_q.text
    assert "SEGRETO_QUOTE_FILM_ALICE" not in r_q.text
    q_map = {(q["media_type"], q["id"]): q for q in r_q.json()}
    assert q_map[("tv", 701)]["quote_text"] == MASKED_TEXT and q_map[("tv", 701)]["is_text_masked"] is True
    assert q_map[("movie", 702)]["quote_text"] == MASKED_TEXT and q_map[("movie", 702)]["is_text_masked"] is True
    assert q_map[("tv", 703)]["quote_text"] == "Mia Citazione Admin" and q_map[("tv", 703)]["is_text_masked"] is False
    assert client.get("/admin/media/quotes?q=SEGRETO_QUOTE").json() == []
    assert client.patch("/admin/media/quotes/tv/701", json={"quote_text": "***"}).status_code == 403
    assert client.patch("/admin/media/quotes/movie/702", json={"quote_text": "x"}).status_code == 403
    assert client.patch("/admin/media/quotes/tv/703", json={"quote_text": "Mia Citazione Modificata"}).status_code == 200

    # --- 5. Shopping Admin notes ---
    r_sh = client.get("/shopping/inventory-batches/paged?admin_view=true")
    assert r_sh.status_code == 200
    assert "NOTA_SPESA_SEGRETA_ALICE_4B" not in r_sh.text
    sh_map = {b["id"]: b for b in r_sh.json()["items"]}
    assert sh_map[850]["notes"] == MASKED_TEXT and sh_map[850]["is_notes_masked"] is True
    assert sh_map[851]["notes"] == "Mia Nota Admin" and sh_map[851]["is_notes_masked"] is False
    # Anti-deduction search on notes in admin_view
    r_sh_q = client.get("/shopping/inventory-batches/paged?admin_view=true&search=NOTA_SPESA_SEGRETA")
    assert r_sh_q.status_code == 200
    assert r_sh_q.json()["items"] == []
    # Price fix on other user's batch without notes -> 200, real note untouched
    r_sh_ok = client.patch("/shopping/inventory-batches/850?admin_view=true", json={"purchase_price": "2.99"})
    assert r_sh_ok.status_code == 200

    # --- 6. Outside Admin NOTHING changes for Alice (owner sees all real texts) ---
    actor["user_id"] = 20
    assert any(h["titolo"] == "ZZZ_HABIT_SEGRETA" for h in client.get("/habits").json())
    assert any(c["title"] == "SEGRETO_COUNTDOWN_ALICE" for c in client.get("/countdowns").json())
    assert any(
        b["id"] == 850 and b["notes"] == "NOTA_SPESA_SEGRETA_ALICE_4B"
        for b in client.get("/shopping/inventory-batches/paged").json()["items"]
    )

    # --- 7. Verify DB directly: ZERO '***' saved anywhere ---
    db = Session()
    try:
        assert db.query(Habit).filter(Habit.id == 401).first().titolo == "ZZZ_HABIT_SEGRETA"
        assert db.query(Countdown).filter(Countdown.id == 501).first().title == "SEGRETO_COUNTDOWN_ALICE"
        assert db.query(MediaList).filter(MediaList.id == 601).first().name == "ZZZ_LISTA_PRIVATA_SEGRETA"
        assert db.query(TVQuote).filter(TVQuote.id == 701).first().quote_text == "SEGRETO_QUOTE_TV_ALICE"
        assert db.query(MovieQuote).filter(MovieQuote.id == 702).first().quote_text == "SEGRETO_QUOTE_FILM_ALICE"
        assert db.query(ShoppingListItem).filter(ShoppingListItem.id == 840).first().notes == "NOTA_SPESA_SEGRETA_ALICE_4B"
    finally:
        db.close()
