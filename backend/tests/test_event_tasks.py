"""Unit test per il collegamento tra Eventi e Task (root task specchio + sottotask + CASCADE)."""
from __future__ import annotations

import unittest
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import create_engine, event as sa_event
from sqlalchemy.orm import sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.events import schemas as event_schemas
from backend.domains.events import service as event_service
from backend.domains.events.models import Event
from backend.domains.notifications.models import ReminderDispatch
from backend.domains.tasks.models import PrioritaEnum, Task
from backend.domains.users.models import User


class EventLinkedTasksTests(unittest.TestCase):
    def setUp(self) -> None:
        import_all_models()
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})

        @sa_event.listens_for(self.engine, "connect")
        def _enable_sqlite_fk(dbapi_conn, _conn_record):
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        Base.metadata.create_all(bind=self.engine)
        SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db = SessionTesting()

        self.user = User(
            username="fabrizio",
            email="fab@example.com",
            password_hash="hash",
        )
        self.other_user = User(
            username="daniela",
            email="dan@example.com",
            password_hash="hash",
        )
        self.db.add_all([self.user, self.other_user])
        self.db.commit()
        self.db.refresh(self.user)
        self.db.refresh(self.other_user)

        self.event = Event(
            user_id=self.user.id,
            titolo="Festa di compleanno",
            data_inizio=datetime(2026, 12, 20, 19, 30, tzinfo=timezone.utc),
            tutto_il_giorno=False,
        )
        self.db.add(self.event)
        self.db.commit()
        self.db.refresh(self.event)

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_create_event_task_creates_single_root_and_reuses_it(self) -> None:
        res1 = event_service.create_event_task(
            self.db,
            self.user,
            self.event.id,
            event_schemas.EventTaskQuickCreate(titolo="Comprare torta"),
        )
        self.assertEqual(res1.root_task.titolo, "Festa di compleanno")
        self.assertEqual(res1.root_task.event_id, self.event.id)
        self.assertEqual(
            res1.root_task.data_scadenza.date(),
            datetime(2026, 12, 20, tzinfo=timezone.utc).date(),
        )
        self.assertEqual(res1.created_task.titolo, "Comprare torta")
        self.assertEqual(res1.created_task.parent_id, res1.root_task.id)
        self.assertIsNone(res1.created_task.event_id)

        res2 = event_service.create_event_task(
            self.db,
            self.user,
            self.event.id,
            event_schemas.EventTaskQuickCreate(
                titolo="Prendere vestito",
                priorita=PrioritaEnum.ALTA,
            ),
        )
        self.assertEqual(res2.root_task.id, res1.root_task.id)
        self.assertEqual(res2.created_task.parent_id, res1.root_task.id)
        self.assertEqual(res2.created_task.priorita, PrioritaEnum.ALTA)

        root_count = self.db.query(Task).filter(Task.event_id == self.event.id).count()
        self.assertEqual(root_count, 1)

    def test_update_event_syncs_linked_root_task_title_and_deadline(self) -> None:
        res = event_service.create_event_task(
            self.db,
            self.user,
            self.event.id,
            event_schemas.EventTaskQuickCreate(titolo="Comprare torta"),
        )
        root_id = res.root_task.id

        event_service.update_event(
            self.db,
            self.user,
            self.event.id,
            event_schemas.EventUpdate(
                titolo="Festa dei 40 anni",
                data_inizio=datetime(2026, 12, 22, 20, 0, tzinfo=timezone.utc),
            ),
        )

        refreshed_root = self.db.query(Task).filter(Task.id == root_id).one()
        self.assertEqual(refreshed_root.titolo, "Festa dei 40 anni")
        self.assertEqual(
            refreshed_root.data_scadenza.date(),
            datetime(2026, 12, 22, tzinfo=timezone.utc).date(),
        )

    def test_delete_event_cascades_tasks_and_clears_dispatches(self) -> None:
        res = event_service.create_event_task(
            self.db,
            self.user,
            self.event.id,
            event_schemas.EventTaskQuickCreate(titolo="Comprare torta"),
        )
        root_id = res.root_task.id
        child_id = res.created_task.id

        dispatch = ReminderDispatch(
            entity_type="task",
            entity_id=root_id,
            occurrence_key="2026-12-20:1:days",
            target_at=datetime(2026, 12, 19, 8, 0, tzinfo=timezone.utc),
        )
        self.db.add(dispatch)
        self.db.commit()

        event_service.delete_event(self.db, self.user, self.event.id)

        self.assertEqual(self.db.query(Task).filter(Task.id.in_([root_id, child_id])).count(), 0)
        self.assertEqual(self.db.query(ReminderDispatch).count(), 0)

    def test_other_user_cannot_add_task_to_event(self) -> None:
        with self.assertRaises(HTTPException) as ctx:
            event_service.create_event_task(
                self.db,
                self.other_user,
                self.event.id,
                event_schemas.EventTaskQuickCreate(titolo="Intrusione"),
            )
        self.assertEqual(ctx.exception.status_code, 404)
