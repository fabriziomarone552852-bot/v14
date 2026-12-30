"""
Test Parte 1 Blocco 6 (`v15.10.0`):
1) `books_goal_mode` salvato in `users.module_preferences.books_goal_mode`, mai in `user_yearly_goals`
   (in `user_yearly_goals` restano solo `books` e `books_pages`, preservato dopo salvataggio impostazioni/Admin).
2) Guardia conflitto offline multi-dispositivo (`409 STALE_PROGRESS_CONFLICT`) senza modifiche DB:
   un aggiornamento offline obsoleto non riporta indietro la posizione né crea sessioni errate,
   e l'override esplicito (`allow_stale_override=True`) funziona solo su scelta dell'utente.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

import backend.main  # noqa: F401
from backend.core.database import Base
from backend.domains.trackers.book_models import UserBookReadingSession, UserBookTracking
from backend.domains.trackers.book_progress_schemas import BookProgressUpdateRequest
from backend.domains.trackers.book_progress_service import update_book_progress_sync
from backend.domains.trackers.book_stats_schemas import BookYearlyGoalUpdateRequest
from backend.domains.trackers.book_stats_service import (
    get_book_yearly_goal_sync,
    update_book_yearly_goal_sync,
)
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.users import service as users_service
from backend.domains.users.models import User, UserYearlyGoal
from backend.domains.users.schemas import UserSettingsUpdate


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _mk_user(db: Session, username: str) -> User:
    u = User(
        username=username,
        email=f"{username}@example.com",
        password_hash="x",
        module_preferences={"agenda": True, "trackers": True},
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def test_books_goal_mode_stored_in_module_preferences_not_yearly_goals(db_session: Session):
    u = _mk_user(db_session, "goal_pref_user")
    now = datetime(2026, 5, 10, 10, 0, tzinfo=timezone.utc)

    g1 = update_book_yearly_goal_sync(
        db_session,
        user_id=u.id,
        payload=BookYearlyGoalUpdateRequest(year=2026, mode="both", books_target=20, pages_target=6000),
        now_utc=now,
    )
    assert g1.mode == "both"
    assert g1.books_target == 20
    assert g1.pages_target == 6000

    db_session.refresh(u)
    assert (u.module_preferences or {}).get("books_goal_mode") == "both"
    assert (u.module_preferences or {}).get("agenda") is True

    goal_types = {
        row.tracker_type
        for row in db_session.execute(
            select(UserYearlyGoal).where(UserYearlyGoal.user_id == u.id)
        ).scalars().all()
    }
    assert goal_types == {"books", "books_pages"}
    assert "books_goal_mode" not in goal_types

    # Aggiornare altre preferenze utente non cancella `books_goal_mode`
    users_service.update_settings(
        db_session,
        u,
        UserSettingsUpdate(module_preferences={"shopping": False}),
    )
    db_session.refresh(u)
    assert (u.module_preferences or {}).get("books_goal_mode") == "both"
    assert (u.module_preferences or {}).get("shopping") is False

    g_read = get_book_yearly_goal_sync(db_session, user_id=u.id, year=2026, now_utc=now)
    assert g_read.mode == "both" and g_read.books_target == 20 and g_read.pages_target == 6000

    # Cambio a 'pages' non cancella il target 'books' in user_yearly_goals
    g2 = update_book_yearly_goal_sync(
        db_session,
        user_id=u.id,
        payload=BookYearlyGoalUpdateRequest(year=2026, mode="pages"),
        now_utc=now,
    )
    assert g2.mode == "pages" and g2.books_target == 20 and g2.pages_target == 6000
    db_session.refresh(u)
    assert (u.module_preferences or {}).get("books_goal_mode") == "pages"


def test_stale_offline_progress_conflict_prevents_rollback_and_allows_explicit_override(db_session: Session):
    u = _mk_user(db_session, "offline_conflict_user")
    w = BookWork(
        canonical_title="Il Nome della Rosa",
        normalized_title="il nome della rosa",
        primary_author_norm="umberto eco",
        authors=["Umberto Eco"],
    )
    db_session.add(w)
    db_session.flush()
    ed = BookEdition(work_id=w.id, title=w.canonical_title, format="paper", page_count=500, source="manual")
    db_session.add(ed)
    db_session.flush()
    t0 = datetime(2026, 6, 1, 9, 0, tzinfo=timezone.utc)
    tr = UserBookTracking(
        user_id=u.id,
        work_id=w.id,
        edition_id=ed.id,
        status="reading",
        preferred_format="paper",
        current_cycle_number=1,
        current_page=100,
        progress_percent=20.0,
        started_rome_date=date(2026, 6, 1),
        updated_at=t0,
    )
    db_session.add(tr)
    db_session.commit()

    # Il PC porta il libro a pagina 220 alle 10:00 UTC
    t_pc = t0 + timedelta(hours=1)
    pc_res = update_book_progress_sync(
        db_session,
        user_id=u.id,
        work_id=w.id,
        payload=BookProgressUpdateRequest(unit="pages", value=220, session_rome_date=date(2026, 6, 1)),
        now_utc=t_pc,
    )
    assert pc_res.summary_item is not None and pc_res.summary_item.current_page == 220
    sessions_before = db_session.query(UserBookReadingSession).filter_by(user_id=u.id, work_id=w.id).count()
    assert sessions_before == 1

    # Il telefono era offline dalle 09:00 (t0) e invia pagina 150 registrata lunedì
    with pytest.raises(HTTPException) as exc_info:
        update_book_progress_sync(
            db_session,
            user_id=u.id,
            work_id=w.id,
            payload=BookProgressUpdateRequest(
                unit="pages",
                value=150,
                session_rome_date=date(2026, 6, 1),
                client_base_updated_at=t0,
                expected_cycle_number=1,
            ),
            now_utc=t_pc + timedelta(hours=2),
        )
    assert exc_info.value.status_code == 409
    detail = exc_info.value.detail
    assert isinstance(detail, dict)
    assert detail["code"] == "STALE_PROGRESS_CONFLICT"
    assert detail["server_page"] == 220
    assert detail["client_value"] == 150

    # Posizione server invariata (220) e nessuna sessione errata creata
    db_session.refresh(tr)
    assert tr.current_page == 220
    assert db_session.query(UserBookReadingSession).filter_by(user_id=u.id, work_id=w.id).count() == 1

    # Se invece il telefono offline è PIÙ AVANTI del PC (pagina 260 > 220), passa senza conflitto
    ahead_res = update_book_progress_sync(
        db_session,
        user_id=u.id,
        work_id=w.id,
        payload=BookProgressUpdateRequest(
            unit="pages",
            value=260,
            session_rome_date=date(2026, 6, 1),
            client_base_updated_at=t0,
            expected_cycle_number=1,
        ),
        now_utc=t_pc + timedelta(hours=3),
    )
    assert ahead_res.summary_item is not None and ahead_res.summary_item.current_page == 260

    # Se l'utente conferma esplicitamente di applicare comunque il vecchio valore (`allow_stale_override=True`), passa
    override_res = update_book_progress_sync(
        db_session,
        user_id=u.id,
        work_id=w.id,
        payload=BookProgressUpdateRequest(
            unit="pages",
            value=150,
            session_rome_date=date(2026, 6, 1),
            client_base_updated_at=t0,
            expected_cycle_number=1,
            allow_stale_override=True,
        ),
        now_utc=t_pc + timedelta(hours=4),
    )
    assert override_res.summary_item is not None and override_res.summary_item.current_page == 150
    assert override_res.correction_only_applied is True
