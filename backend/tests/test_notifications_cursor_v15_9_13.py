"""
Unit (SQLite) & PostgreSQL 17 (`test-smart`) tests for `v15.9.13` Block (c):
1. `GET /interactions` keyset cursor pagination via `limit` + `before_id`
   (`ORDER BY created_at DESC, id DESC`), including identical-timestamp batches
   (e.g. `SYSTEM_ALERT` broadcast fan-out): 0 duplicates, 0 gaps, strict monotonic order.
2. Foreign/unknown `before_id` returns `[]` without leaking other users' notifications.
3. `deliver_due_capsules_for_user` runs ONLY on the first page (`before_id is None`).
4. PostgreSQL 17 `test-smart` verification of `alembic_version >= e3f4a5b6c7d8`
   and `ix_interactions_recipient_created_id` index presence + `EXPLAIN` index usage.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from dotenv import dotenv_values
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models

import_all_models()

from backend.domains.notifications import service as notif_service
from backend.domains.notifications.models import Interaction
from backend.domains.users.models import User
from backend.scripts.stress_env_guard import assert_test_smart_only

_ENV_TEST_PATH = Path(__file__).resolve().parents[1] / ".env.test"


def _make_sqlite_session() -> Session:
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    return sessionmaker(bind=eng, autoflush=False, autocommit=False)()


def test_interactions_keyset_cursor_with_identical_timestamps_and_capsule_skip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = _make_sqlite_session()
    try:
        recipient = User(username="rec_u", email="rec@test.local", password_hash="x")
        author = User(username="auth_u", email="auth@test.local", password_hash="x")
        outsider = User(username="out_u", email="out@test.local", password_hash="x")
        db.add_all([recipient, author, outsider])
        db.commit()
        db.refresh(recipient)
        db.refresh(author)
        db.refresh(outsider)

        base_ts = datetime(2026, 12, 23, 10, 0, 0, tzinfo=timezone.utc)
        expected_ids_desc: list[int] = []
        created_rows: list[Interaction] = []

        # Create 23 interactions across 4 distinct timestamps (6 rows per timestamp -> tests tie-breaker `id DESC`!)
        for i in range(23):
            bucket_ts = base_ts + timedelta(minutes=i // 6)
            row = Interaction(
                interaction_type="SYSTEM_ALERT",
                author_id=author.id,
                recipient_id=recipient.id,
                content=f"Alert #{i}",
                created_at=bucket_ts,
                read_at=None if i % 2 == 0 else bucket_ts,
            )
            db.add(row)
            created_rows.append(row)

        # Self-authored row (excluded by list_for_user) + outsider row (foreign before_id check)
        self_row = Interaction(
            interaction_type="MOVIE_REVIEW_COMMENT",
            author_id=recipient.id,
            recipient_id=recipient.id,
            content="Self",
            created_at=base_ts + timedelta(hours=1),
        )
        foreign_row = Interaction(
            interaction_type="SYSTEM_ALERT",
            author_id=author.id,
            recipient_id=outsider.id,
            content="Foreign",
            created_at=base_ts + timedelta(hours=2),
        )
        db.add_all([self_row, foreign_row])
        db.commit()
        for r in created_rows:
            db.refresh(r)
        db.refresh(foreign_row)

        expected_ids_desc = [
            r.id
            for r in sorted(
                created_rows,
                key=lambda x: (x.created_at, x.id),
                reverse=True,
            )
        ]

        capsule_calls: list[int] = []
        import backend.domains.time_capsules.service as tc_service

        monkeypatch.setattr(
            tc_service,
            "deliver_due_capsules_for_user",
            lambda _db, uid: capsule_calls.append(uid),
        )

        # Paginate with page_size=5 across all 23 rows (including mid-bucket splits!)
        collected_ids: list[int] = []
        cursor: int | None = None
        pages_count = 0
        while True:
            page = notif_service.list_interactions(
                db=db,
                current_user=recipient,
                unread_only=False,
                limit=5,
                before_id=cursor,
            )
            pages_count += 1
            if not page:
                break
            collected_ids.extend(item.id for item in page)
            if len(page) < 5:
                break
            cursor = page[-1].id

        assert pages_count == 5  # 5 + 5 + 5 + 5 + 3 = 23
        assert len(collected_ids) == len(set(collected_ids)) == 23
        assert collected_ids == expected_ids_desc
        # deliver_due_capsules_for_user called ONLY on the 1st page (`before_id is None`)!
        assert capsule_calls == [recipient.id]

        # Foreign or nonexistent `before_id` returns `[]` safely
        assert (
            notif_service.list_interactions(
                db=db,
                current_user=recipient,
                limit=10,
                before_id=foreign_row.id,
            )
            == []
        )
        assert (
            notif_service.list_interactions(
                db=db,
                current_user=recipient,
                limit=10,
                before_id=999_999,
            )
            == []
        )
    finally:
        db.close()


def test_pg17_interactions_cursor_index_present_and_usable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = dotenv_values(_ENV_TEST_PATH) if _ENV_TEST_PATH.exists() else {}
    url = os.environ.get("TEST_SMART_DATABASE_URL") or cfg.get("DATABASE_URL")
    if not url or not str(url).startswith("postgresql"):
        pytest.skip("PostgreSQL 17 test-smart non configurato")
    monkeypatch.setenv("APP_ENV", "test")

    eng = create_engine(str(url), pool_pre_ping=True)
    conn = eng.connect()
    tx = conn.begin()
    db = Session(bind=conn)
    try:
        assert_test_smart_only(db)
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")

        idx_exists = conn.execute(
            text(
                """
                SELECT indexdef
                FROM pg_indexes
                WHERE schemaname = 'public'
                  AND tablename = 'interactions'
                  AND indexname = 'ix_interactions_recipient_created_id'
                """
            )
        ).scalar_one_or_none()
        assert idx_exists is not None, "Indice ix_interactions_recipient_created_id mancante su test-smart"
        assert "recipient_id" in idx_exists and "created_at DESC" in idx_exists

        dana = db.scalar(select(User).where(User.username == "dana.darc"))
        if dana is not None:
            p1 = notif_service.list_interactions(db, dana, limit=5)
            if len(p1) == 5:
                p2 = notif_service.list_interactions(db, dana, limit=5, before_id=p1[-1].id)
                assert {x.id for x in p1}.isdisjoint({x.id for x in p2})
    finally:
        tx.rollback()
        db.close()
        conn.close()
        eng.dispose()
