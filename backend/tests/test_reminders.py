"""Unit test per calcolo promemoria, ricorrenze rrule e deduplicazione scheduler."""
from __future__ import annotations

import unittest
from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.events.models import Event
from backend.domains.notifications.models import Interaction
from backend.domains.notifications.reminder_scheduler import run_reminder_check_once
from backend.domains.notifications.reminder_types import (
    ReminderRule,
    compute_event_reminder_utc,
    compute_task_reminder_utc,
    normalize_reminders,
)
from backend.domains.tasks.models import Task
from backend.domains.users.models import User


class ReminderSchedulerTests(unittest.TestCase):
    def setUp(self) -> None:
        import_all_models()
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=self.engine)
        SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.db = SessionTesting()

        self.user = User(
            username="fabrizio",
            email="fab@example.com",
            password_hash="hash",
        )
        self.db.add(self.user)
        self.db.commit()
        self.db.refresh(self.user)

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_normalize_and_month_calendar_math(self) -> None:
        normalized = normalize_reminders(
            [
                {"value": 1, "unit": "months"},
                {"value": 1, "unit": "days"},
                {"value": 1, "unit": "days"},  # duplicato
                {"value": 30, "unit": "minutes"},
            ],
            allow_subday=False,
            allow_zero=False,
        )
        self.assertEqual(
            normalized,
            [
                {"value": 1, "unit": "days"},
                {"value": 1, "unit": "months"},
            ],
        )

        # 31 marzo -> 1 mese prima = 28 febbraio alle 09:00 Europe/Rome (UTC+1 -> 08:00Z)
        due = datetime(2026, 3, 31, 0, 0, tzinfo=timezone.utc)
        trigger = compute_task_reminder_utc(due, ReminderRule(value=1, unit="months"))
        self.assertEqual(trigger, datetime(2026, 2, 28, 8, 0, tzinfo=timezone.utc))

    def test_task_reminder_dispatch_and_idempotency(self) -> None:
        task = Task(
            user_id=self.user.id,
            titolo="Pagare assicurazione",
            data_start=datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc),
            data_scadenza=datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc),
            fatto=False,
            reminders=[{"value": 1, "unit": "days"}, {"value": 3, "unit": "days"}],
        )
        self.db.add(task)
        self.db.commit()

        # 9 dicembre 2026 ore 09:02 Europe/Rome (08:02 UTC): deve scattare "1 giorno prima"
        now_utc = datetime(2026, 12, 9, 8, 2, tzinfo=timezone.utc)
        first = run_reminder_check_once(self.db, now_utc=now_utc)
        self.assertEqual(first["tasks"], 1)

        # Ripetizione nello stesso minuto/finestra: nessuna seconda notifica
        second = run_reminder_check_once(self.db, now_utc=now_utc)
        self.assertEqual(second["tasks"], 0)

        interactions = self.db.query(Interaction).filter(Interaction.interaction_type == "TASK_REMINDER").all()
        self.assertEqual(len(interactions), 1)
        self.assertIn("Pagare assicurazione", interactions[0].content)

    def test_completed_task_is_never_notified(self) -> None:
        task = Task(
            user_id=self.user.id,
            titolo="Task già svolto",
            data_start=datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc),
            data_scadenza=datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc),
            fatto=True,
            reminders=[{"value": 1, "unit": "days"}],
        )
        self.db.add(task)
        self.db.commit()

        res = run_reminder_check_once(self.db, now_utc=datetime(2026, 12, 9, 8, 2, tzinfo=timezone.utc))
        self.assertEqual(res["tasks"], 0)

    def test_recurring_event_multiple_reminders(self) -> None:
        # Evento settimanale ogni lunedì alle 15:00 wall-clock Rome
        ev = Event(
            user_id=self.user.id,
            titolo="Palestra",
            data_inizio=datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc),
            tutto_il_giorno=False,
            rrule="FREQ=WEEKLY;INTERVAL=1",
            reminders=[{"value": 30, "unit": "minutes"}, {"value": 1, "unit": "hours"}],
        )
        self.db.add(ev)
        self.db.commit()

        # Lunedì 14 dicembre alle 14:01 Europe/Rome (= 13:01 UTC): scatta "1 ora prima"
        res_1h = run_reminder_check_once(self.db, now_utc=datetime(2026, 12, 14, 13, 1, tzinfo=timezone.utc))
        self.assertEqual(res_1h["events"], 1)

        # Lunedì 14 dicembre alle 14:31 Europe/Rome (= 13:31 UTC): scatta "30 minuti prima"
        res_30m = run_reminder_check_once(self.db, now_utc=datetime(2026, 12, 14, 13, 31, tzinfo=timezone.utc))
        self.assertEqual(res_30m["events"], 1)

        # Verifica calcolo esatto orario locale Rome per evento con orario
        trigger_utc = compute_event_reminder_utc(
            datetime(2026, 12, 14, 15, 0),
            ReminderRule(value=30, unit="minutes"),
            tutto_il_giorno=False,
        )
        self.assertEqual(trigger_utc, datetime(2026, 12, 14, 13, 30, tzinfo=timezone.utc))


if __name__ == "__main__":
    unittest.main()
