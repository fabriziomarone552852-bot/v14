"""
Suite di test obbligatori del Blocco 5: Statistiche SQL O(1), Media Giornaliera, Calendario e Obiettivi.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event as sa_event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core import deps
from backend.core.database import Base
from backend.core.models import import_all_models
from backend.domains.admin.books_admin_merge_service import merge_book_works
from backend.domains.admin.books_admin_revert_service import revert_merge_ledger_entry
from backend.domains.trackers.book_edition_switch_service import confirm_edition_switch_sync
from backend.domains.trackers.book_ingest_repository import upsert_user_tracking_sync
from backend.domains.trackers.book_logs_manage_service import delete_book_log_sync
from backend.domains.trackers.book_logs_write_service import complete_book_read_sync, update_book_log_sync
from backend.domains.trackers.book_models import UserBookLog, UserBookReadingSession, UserBookTracking
from backend.domains.trackers.book_progress_schemas import (
    BookEditionSwitchConfirmRequest,
    BookLogUpdateRequest,
    BookProgressUpdateRequest,
    BookReadCompleteRequest,
    BookRestartOrRereadRequest,
    BookSessionUpdateRequest,
    BookTrackingPatchRequest,
)
from backend.domains.trackers.book_progress_service import update_book_progress_sync
from backend.domains.trackers.book_remove_service import remove_book_from_library_sync
from backend.domains.trackers.book_sessions_write_service import delete_book_session_sync, update_book_session_sync
from backend.domains.trackers.book_state_service import (
    patch_book_tracking_sync,
    restart_book_after_drop_sync,
    start_reread_sync,
)
from backend.domains.trackers.book_stats_schemas import BookYearlyGoalUpdateRequest
from backend.domains.trackers.book_stats_service import (
    get_book_dashboard_stats_sync,
    get_book_full_stats_sync,
    get_book_reading_calendar_sync,
    get_book_yearly_goal_sync,
    update_book_yearly_goal_sync,
)
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.trackers.book_work_schemas import BookWorkAddRequest
from backend.domains.users.models import User
from backend.main import app

import_all_models()


@pytest.fixture
def db_session(monkeypatch: pytest.MonkeyPatch):
    import backend.core.database as core_database
    import backend.domains.system_boot.guards as boot_guards

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    SL = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    monkeypatch.setattr(core_database, "SessionLocal", SL)
    monkeypatch.setattr(boot_guards, "_cached_ready", True)
    db = SL()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _mk_user(db: Session, username: str, *, is_superuser: bool = False) -> User:
    u = User(username=username, email=f"{username}@t.local", password_hash="x", is_superuser=is_superuser)
    db.add(u)
    db.flush()
    return u


def _mk_book(
    db: Session,
    title: str,
    *,
    authors: list[str] | None = None,
    genres: str | None = "Giallo, Storico",
    fmt: str = "paper",
    pages: int | None = 300,
    minutes: int | None = None,
    lang: str = "it",
) -> tuple[BookWork, BookEdition]:
    a_list = authors or ["Autore Uno"]
    w = BookWork(
        canonical_title=title,
        normalized_title=title.lower(),
        authors=a_list,
        authors_text=", ".join(a_list),
        primary_author_norm=a_list[0].lower(),
        genres=genres,
    )
    db.add(w)
    db.flush()
    ed = BookEdition(
        work_id=w.id,
        title=title,
        format=fmt,
        source="manual",
        page_count=pages,
        audio_duration_minutes=minutes,
        language=lang,
    )
    db.add(ed)
    db.flush()
    return w, ed


def _track(db: Session, uid: int, wid: int, edid: int, fmt: str = "paper", status: str = "to_read") -> UserBookTracking:
    tr = UserBookTracking(user_id=uid, work_id=wid, edition_id=edid, preferred_format=fmt, status=status)
    db.add(tr)
    db.commit()
    return tr


def test_block5_daily_pages_average_all_mandatory_cases(db_session: Session):
    """300 pag 1..10 gen=30; 2 sovrapposti; cavallo 2 anni; sessioni+residuo; senza inizio; abbandono con/senza inizio."""
    u = _mk_user(db_session, "u_avg")
    now = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)

    # 1) 300 pagine dall'1 al 10 gennaio = 30,0 al giorno
    w1, ed1 = _mk_book(db_session, "Libro 1", pages=300)
    _track(db_session, u.id, w1.id, ed1.id)
    complete_book_read_sync(
        db_session, user_id=u.id, work_id=w1.id,
        payload=BookReadCompleteRequest(started_rome_date=date(2026, 1, 1), finished_rome_date=date(2026, 1, 10)),
        now_utc=now,
    )
    fs1 = get_book_full_stats_sync(db_session, user_id=u.id, start_date=date(2026, 1, 1), end_date=date(2026, 1, 31), now_utc=now)
    assert fs1.daily_pages_average.avg_pages_per_day == 30.0
    assert fs1.daily_pages_average.included_pages == 300.0
    assert fs1.daily_pages_average.distinct_active_days == 10

    # 2) Due libri sovrapposti: Libro 1 (1..10 gen, 300 pag) + Libro 2 (5..14 gen, 200 pag) -> 500 / 14 = 35,7
    w2, ed2 = _mk_book(db_session, "Libro 2", pages=200)
    _track(db_session, u.id, w2.id, ed2.id)
    complete_book_read_sync(
        db_session, user_id=u.id, work_id=w2.id,
        payload=BookReadCompleteRequest(started_rome_date=date(2026, 1, 5), finished_rome_date=date(2026, 1, 14)),
        now_utc=now,
    )
    fs2 = get_book_full_stats_sync(db_session, user_id=u.id, start_date=date(2026, 1, 1), end_date=date(2026, 1, 31), now_utc=now)
    assert fs2.daily_pages_average.included_pages == 500.0
    assert fs2.daily_pages_average.distinct_active_days == 14
    assert fs2.daily_pages_average.avg_pages_per_day == 35.7

    # 3) Lettura a cavallo di due anni: 100 pag dal 27 dic 2025 al 5 gen 2026 (10 giorni = 10/gg)
    u2 = _mk_user(db_session, "u_cross")
    w3, ed3 = _mk_book(db_session, "Cavallo Anno", pages=100)
    _track(db_session, u2.id, w3.id, ed3.id)
    complete_book_read_sync(
        db_session, user_id=u2.id, work_id=w3.id,
        payload=BookReadCompleteRequest(started_rome_date=date(2025, 12, 27), finished_rome_date=date(2026, 1, 5)),
        now_utc=now,
    )
    fs_2025 = get_book_full_stats_sync(db_session, user_id=u2.id, start_date=date(2025, 1, 1), end_date=date(2025, 12, 31), now_utc=now)
    fs_2026 = get_book_full_stats_sync(db_session, user_id=u2.id, start_date=date(2026, 1, 1), end_date=date(2026, 12, 31), now_utc=now)
    assert fs_2025.daily_pages_average.included_pages == 50.0 and fs_2025.daily_pages_average.distinct_active_days == 5 and fs_2025.avg_pages_per_day == 10.0
    assert fs_2026.daily_pages_average.included_pages == 50.0 and fs_2026.daily_pages_average.distinct_active_days == 5 and fs_2026.avg_pages_per_day == 10.0
    # Nei totali annuali il residuo resta alla data di fine (2026)!
    assert fs_2025.total_pages_read == 0 and fs_2026.total_pages_read == 100

    # 4) Sessioni + residuo: 50 pag il 2 gen + 50 pag il 4 gen + 200 pag residuo (inizio 1 gen, fine 10 gen)
    u3 = _mk_user(db_session, "u_sr")
    w4, ed4 = _mk_book(db_session, "Sess+Res", pages=300)
    _track(db_session, u3.id, w4.id, ed4.id)
    update_book_progress_sync(db_session, user_id=u3.id, work_id=w4.id, payload=BookProgressUpdateRequest(unit="pages", value=50, session_rome_date=date(2026, 1, 2), started_rome_date=date(2026, 1, 1)), now_utc=now)
    update_book_progress_sync(db_session, user_id=u3.id, work_id=w4.id, payload=BookProgressUpdateRequest(unit="pages", value=100, session_rome_date=date(2026, 1, 4)), now_utc=now)
    complete_book_read_sync(db_session, user_id=u3.id, work_id=w4.id, payload=BookReadCompleteRequest(started_rome_date=date(2026, 1, 1), finished_rome_date=date(2026, 1, 10)), now_utc=now)
    fs_sr_all = get_book_full_stats_sync(db_session, user_id=u3.id, start_date=date(2026, 1, 1), end_date=date(2026, 1, 10), now_utc=now)
    assert fs_sr_all.daily_pages_average.included_pages == 300.0 and fs_sr_all.avg_pages_per_day == 30.0
    # Filtro 1..5 gen: 100 pag sessioni + metà residuo (100 pag) = 200 / 5 = 40,0!
    fs_sr_half = get_book_full_stats_sync(db_session, user_id=u3.id, start_date=date(2026, 1, 1), end_date=date(2026, 1, 5), now_utc=now)
    assert fs_sr_half.daily_pages_average.included_pages == 200.0 and fs_sr_half.daily_pages_average.distinct_active_days == 5 and fs_sr_half.avg_pages_per_day == 40.0

    # 5) Senza data di inizio: residuo escluso -> avg = None (mai 0!); con sessioni contano solo le sessioni!
    u4 = _mk_user(db_session, "u_nostart")
    w5, ed5 = _mk_book(db_session, "No Start", pages=300)
    _track(db_session, u4.id, w5.id, ed5.id)
    complete_book_read_sync(db_session, user_id=u4.id, work_id=w5.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 2, 10)), now_utc=now)
    fs_ns = get_book_full_stats_sync(db_session, user_id=u4.id, now_utc=now)
    assert fs_ns.total_pages_read == 300
    assert fs_ns.avg_pages_per_day is None and fs_ns.daily_pages_average.has_sufficient_data is False
    assert fs_ns.daily_pages_average.excluded_residual_pages_no_start_date == 300

    # 6) Abbandono con inizio (entra) vs senza inizio (escluso)
    u5 = _mk_user(db_session, "u_drop_avg")
    w6, ed6 = _mk_book(db_session, "Drop Con Inizio", pages=300)
    _track(db_session, u5.id, w6.id, ed6.id)
    update_book_progress_sync(db_session, user_id=u5.id, work_id=w6.id, payload=BookProgressUpdateRequest(unit="pages", value=100, record_session=False, started_rome_date=date(2026, 3, 1)), now_utc=now)
    patch_book_tracking_sync(db_session, user_id=u5.id, work_id=w6.id, payload=BookTrackingPatchRequest(status="dropped", dropped_rome_date=date(2026, 3, 5)), now_utc=now)
    fs_d1 = get_book_full_stats_sync(db_session, user_id=u5.id, now_utc=now)
    assert fs_d1.total_books_read == 0 and fs_d1.total_pages_read == 100
    assert fs_d1.avg_pages_per_day == 20.0 and fs_d1.daily_pages_average.distinct_active_days == 5

    # Ora azzeriamo started_rome_date sull'abbandono -> residuo escluso dalla media (avg=None), pagine totali restano 100!
    tr6 = db_session.query(UserBookTracking).filter_by(user_id=u5.id, work_id=w6.id).one()
    tr6.started_rome_date = None
    db_session.commit()
    fs_d2 = get_book_full_stats_sync(db_session, user_id=u5.id, now_utc=now)
    assert fs_d2.total_pages_read == 100 and fs_d2.avg_pages_per_day is None


def test_block5_edition_switch_abandoned_precisions_formats_audio_and_ebook_no_total(db_session: Session):
    """150/300->210/420=360; 100 drop + 300=400 & 1 book; day/year/unknown; riletture; audio; carta+audio; ebook no total."""
    u = _mk_user(db_session, "u_cnt")
    now = datetime(2026, 10, 15, 14, 0, tzinfo=timezone.utc)

    # A) Cambio edizione: 150/300 -> 210/420 -> fine = 360 pagine!
    w_sw, ed300 = _mk_book(db_session, "Switch Book", pages=300, authors=["Eco", "Calvino"], genres="Mystery, Historical Fiction")
    ed420 = BookEdition(work_id=w_sw.id, title="Switch 420", format="paper", source="manual", page_count=420, language="it")
    db_session.add(ed420); db_session.flush()
    _track(db_session, u.id, w_sw.id, ed300.id)
    update_book_progress_sync(db_session, user_id=u.id, work_id=w_sw.id, payload=BookProgressUpdateRequest(unit="pages", value=150, session_rome_date=date(2026, 4, 1)), now_utc=now)
    confirm_edition_switch_sync(db_session, user_id=u.id, work_id=w_sw.id, payload=BookEditionSwitchConfirmRequest(to_edition_id=ed420.id, preferred_format="paper", new_page=210), now_utc=now)
    complete_book_read_sync(db_session, user_id=u.id, work_id=w_sw.id, payload=BookReadCompleteRequest(started_rome_date=date(2026, 4, 1), finished_rome_date=date(2026, 4, 10), rating=9.0), now_utc=now)

    # B) 100 abbandonate + ricomincio + 300 finite = 400 pagine e 1 libro letto!
    w_ab, ed_ab = _mk_book(db_session, "Drop Restart Book", pages=300)
    _track(db_session, u.id, w_ab.id, ed_ab.id)
    update_book_progress_sync(db_session, user_id=u.id, work_id=w_ab.id, payload=BookProgressUpdateRequest(unit="pages", value=100, session_rome_date=date(2026, 5, 1)), now_utc=now)
    patch_book_tracking_sync(db_session, user_id=u.id, work_id=w_ab.id, payload=BookTrackingPatchRequest(status="dropped", dropped_rome_date=date(2026, 5, 2)), now_utc=now)
    restart_book_after_drop_sync(db_session, user_id=u.id, work_id=w_ab.id, payload=BookRestartOrRereadRequest(started_rome_date=date(2026, 5, 5)), now_utc=now)
    complete_book_read_sync(db_session, user_id=u.id, work_id=w_ab.id, payload=BookReadCompleteRequest(started_rome_date=date(2026, 5, 5), finished_rome_date=date(2026, 5, 15), rating=8.0), now_utc=now)

    # C) Solo anno (2026) + Data sconosciuta + Rilettura di Switch Book
    w_yr, ed_yr = _mk_book(db_session, "Solo Anno", pages=100)
    _track(db_session, u.id, w_yr.id, ed_yr.id)
    complete_book_read_sync(db_session, user_id=u.id, work_id=w_yr.id, payload=BookReadCompleteRequest(finished_date_precision="year", finished_year=2026), now_utc=now)

    w_unk, ed_unk = _mk_book(db_session, "Data Ignota", pages=50)
    _track(db_session, u.id, w_unk.id, ed_unk.id)
    complete_book_read_sync(db_session, user_id=u.id, work_id=w_unk.id, payload=BookReadCompleteRequest(finished_date_precision="unknown"), now_utc=now)

    start_reread_sync(db_session, user_id=u.id, work_id=w_sw.id, payload=BookRestartOrRereadRequest(started_rome_date=date(2026, 6, 1)), now_utc=now)
    complete_book_read_sync(db_session, user_id=u.id, work_id=w_sw.id, payload=BookReadCompleteRequest(started_rome_date=date(2026, 6, 1), finished_rome_date=date(2026, 6, 5), rating=10.0), now_utc=now)

    # D) Audiolibro puro (libro sì, minuti sì, pagine=0, escluso da media pagine, incluso in streak)
    w_au, ed_au = _mk_book(db_session, "Solo Audio", fmt="audiobook", pages=None, minutes=240, lang="en")
    _track(db_session, u.id, w_au.id, ed_au.id, fmt="audiobook")
    update_book_progress_sync(db_session, user_id=u.id, work_id=w_au.id, payload=BookProgressUpdateRequest(unit="minutes", value=60, session_rome_date=date(2026, 10, 14)), now_utc=now)
    complete_book_read_sync(db_session, user_id=u.id, work_id=w_au.id, payload=BookReadCompleteRequest(started_rome_date=date(2026, 10, 14), finished_rome_date=date(2026, 10, 14)), now_utc=now)

    # E) Carta + Audio sullo stesso libro (120 pag carta + 90 min audio)
    w_mix, ed_mix_p = _mk_book(db_session, "Mix Carta Audio", fmt="paper", pages=240)
    ed_mix_a = BookEdition(work_id=w_mix.id, title="Mix Audio", format="audiobook", source="manual", audio_duration_minutes=180, language="it")
    db_session.add(ed_mix_a); db_session.flush()
    _track(db_session, u.id, w_mix.id, ed_mix_p.id, fmt="paper")
    update_book_progress_sync(db_session, user_id=u.id, work_id=w_mix.id, payload=BookProgressUpdateRequest(unit="pages", value=120, session_rome_date=date(2026, 10, 12)), now_utc=now)
    confirm_edition_switch_sync(db_session, user_id=u.id, work_id=w_mix.id, payload=BookEditionSwitchConfirmRequest(to_edition_id=ed_mix_a.id, preferred_format="audiobook", new_minutes=90), now_utc=now)
    update_book_progress_sync(db_session, user_id=u.id, work_id=w_mix.id, payload=BookProgressUpdateRequest(unit="minutes", value=180, session_rome_date=date(2026, 10, 13)), now_utc=now)
    complete_book_read_sync(db_session, user_id=u.id, work_id=w_mix.id, payload=BookReadCompleteRequest(started_rome_date=date(2026, 10, 12), finished_rome_date=date(2026, 10, 13)), now_utc=now)

    # F) eBook in % senza totale pagine: giorno di lettura + streak sì, pagine non inventate (=0), segnalato!
    w_eb, ed_eb = _mk_book(db_session, "eBook Senza Totale", fmt="ebook", pages=None)
    _track(db_session, u.id, w_eb.id, ed_eb.id, fmt="ebook")
    update_book_progress_sync(db_session, user_id=u.id, work_id=w_eb.id, payload=BookProgressUpdateRequest(unit="percent", value=40.0, session_rome_date=date(2026, 10, 15)), now_utc=now)

    # Verifica all-time
    fs_all = get_book_full_stats_sync(db_session, user_id=u.id, now_utc=now)
    # Libri letti all-time: w_sw (1+1 rilettura) + w_ab (1) + w_yr (1) + w_unk (1) + w_au (1) + w_mix (1) = 7!
    assert fs_all.total_books_read == 7
    assert fs_all.distinct_works_read == 6
    assert fs_all.new_reads_count == 6 and fs_all.rereads_count == 1
    assert fs_all.books_year_only_count == 1 and fs_all.books_unknown_date_count == 1 and fs_all.books_without_month_count == 2
    assert sum(m.books for m in fs_all.monthly_trend) + fs_all.books_without_month_count == fs_all.total_books_read
    assert fs_all.books_without_page_total_count == 1  # w_eb!
    # Pagine totali: 360 (switch) + 400 (drop+restart) + 100 (solo anno) + 50 (data ignota) + 420 (rilettura ed420) + 0 (audio) + 120 (mix carta) + 0 (ebook%) = 1450!
    assert fs_all.total_pages_read == 1450
    # Minuti audio: 240 (solo audio) + 90 (mix audio 90->180) = 330!
    assert fs_all.total_audio_minutes == 330
    # Streak: 12, 13, 14, 15 ott (include carta, audio e ebook% senza pagine!) = 4 giorni!
    assert fs_all.reading_streak_days == 4 and fs_all.best_streak_days == 4
    # Generi unificati ("Mystery" -> "Giallo", "Historical Fiction" -> "Romanzo storico") + multi-autore
    genre_labels = {g.label for g in fs_all.genres_distribution}
    assert "Giallo" in genre_labels and "Romanzo storico" in genre_labels
    assert sum(a.count for a in fs_all.top_authors) > fs_all.total_books_read  # Eco & Calvino contati entrambi!

    # Verifica filtro Anno 2026: somma dei mesi + senza mese (1 solo anno) == totale anno (6)! Data ignota esclusa!
    fs_2026 = get_book_full_stats_sync(db_session, user_id=u.id, start_date=date(2026, 1, 1), end_date=date(2026, 12, 31), now_utc=now)
    assert fs_2026.total_books_read == 6 and fs_2026.books_without_month_count == 1
    assert sum(m.books for m in fs_2026.monthly_trend) + fs_2026.books_without_month_count == fs_2026.total_books_read


def test_block5_rome_timezone_dst_leap_year_streak_yesterday_and_calendar_2_queries(db_session: Session):
    """31 dic 23:30 UTC -> 1 gen Roma; ora legale; anno bisestile 29 feb; streak con oggi vuoto; calendario max 2 query."""
    u = _mk_user(db_session, "u_tz")
    w, ed = _mk_book(db_session, "Libro Fuso", pages=500)
    _track(db_session, u.id, w.id, ed.id)

    # 1) Anno bisestile 29 febbraio 2024
    update_book_progress_sync(
        db_session, user_id=u.id, work_id=w.id,
        payload=BookProgressUpdateRequest(unit="pages", value=30, session_rome_date=date(2024, 2, 29)),
        now_utc=datetime(2024, 3, 1, 10, 0, tzinfo=timezone.utc),
    )
    cal_leap = get_book_reading_calendar_sync(db_session, user_id=u.id, year=2024, month=2, now_utc=datetime(2024, 3, 1, 10, 0, tzinfo=timezone.utc))
    assert cal_leap.end_date == date(2024, 2, 29)
    assert len(cal_leap.days) == 1 and cal_leap.days[0].date_str == "2024-02-29" and cal_leap.days[0].pages_read == 30

    # 2) 31 dicembre 2025 23:30 UTC == 1 gennaio 2026 00:30 Europe/Rome!
    dt_nye_utc = datetime(2025, 12, 31, 23, 30, tzinfo=timezone.utc)
    update_book_progress_sync(
        db_session, user_id=u.id, work_id=w.id,
        payload=BookProgressUpdateRequest(unit="pages", value=60, session_date=dt_nye_utc),
        now_utc=dt_nye_utc,
    )
    # Verifica che conti nel 2026 e ora 00 a Roma (e NON nel 2025!)
    d2025 = get_book_dashboard_stats_sync(db_session, user_id=u.id, year=2025, now_utc=datetime(2026, 1, 2, 10, 0, tzinfo=timezone.utc))
    d2026 = get_book_dashboard_stats_sync(db_session, user_id=u.id, year=2026, now_utc=datetime(2026, 1, 2, 10, 0, tzinfo=timezone.utc))
    assert d2025.pages_read_this_year == 0
    assert d2026.pages_read_this_year == 30

    # 3) Cambio ora legale 29 marzo 2026 01:30 UTC == 03:30 CEST Europe/Rome!
    dt_dst = datetime(2026, 3, 29, 1, 30, tzinfo=timezone.utc)
    update_book_progress_sync(
        db_session, user_id=u.id, work_id=w.id,
        payload=BookProgressUpdateRequest(unit="pages", value=90, session_date=dt_dst),
        now_utc=dt_dst,
    )
    # 4) Streak con oggi ancora vuoto (sessioni il 29 e 30 marzo, oggi = 31 marzo) -> streak=2 valida fino a fine giornata!
    update_book_progress_sync(
        db_session, user_id=u.id, work_id=w.id,
        payload=BookProgressUpdateRequest(unit="pages", value=120, session_rome_date=date(2026, 3, 30)),
        now_utc=datetime(2026, 3, 31, 20, 0, tzinfo=timezone.utc),
    )
    fs_mar = get_book_full_stats_sync(db_session, user_id=u.id, now_utc=datetime(2026, 3, 31, 20, 0, tzinfo=timezone.utc))
    assert fs_mar.reading_streak_days == 2
    assert fs_mar.habits.by_hour["03"] == 1  # ora legale 03:30 CEST!
    assert fs_mar.habits.by_hour["00"] == 1  # 00:30 CET del 1° gennaio!
    assert fs_mar.habits.sessions_with_known_hour_count == 2
    assert fs_mar.habits.sessions_without_known_hour_count == 2  # 29 feb + 30 mar senza ora!

    # 5) Calendario: ESATTAMENTE <= 2 query SQL!
    q_cnt = 0
    eng = db_session.get_bind()
    def _cnt(*_a, **_kw):
        nonlocal q_cnt
        q_cnt += 1
    sa_event.listen(eng, "before_cursor_execute", _cnt)
    try:
        cal_mar = get_book_reading_calendar_sync(db_session, user_id=u.id, year=2026, month=3, now_utc=datetime(2026, 3, 31, 20, 0, tzinfo=timezone.utc))
    finally:
        sa_event.remove(eng, "before_cursor_execute", _cnt)
    assert q_cnt <= 2, f"Calendario deve usare max 2 query, usate {q_cnt}"
    assert cal_mar.total_sessions == 2 and cal_mar.total_pages == 60


def test_block5_goals_modes_mutations_stats_delta_merge_revert_and_privacy(db_session: Session):
    """Obiettivi (libri/pagine/entrambi, mai 0/0, superamento), stats_delta, modifica/elimina, merge/revert e privacy."""
    u = _mk_user(db_session, "u_goal")
    other = _mk_user(db_session, "u_other")
    admin = _mk_user(db_session, "u_adm", is_superuser=True)
    now = datetime(2026, 7, 10, 12, 0, tzinfo=timezone.utc)

    # Nessun obiettivo impostato -> status='not_set', mai 0 su 0
    g0 = get_book_yearly_goal_sync(db_session, user_id=u.id, year=2026, now_utc=now)
    assert g0.mode == "books" and g0.books_target is None and g0.pages_target is None
    assert g0.is_configured is False and g0.status == "not_set"

    # Imposta libri=1, poi cambia a pagine=500 -> libri=1 resta conservato! Poi passa a 'both'
    g1 = update_book_yearly_goal_sync(db_session, user_id=u.id, payload=BookYearlyGoalUpdateRequest(year=2026, mode="books", books_target=1), now_utc=now)
    assert g1.books_target == 1 and g1.status == "in_progress"
    g2 = update_book_yearly_goal_sync(db_session, user_id=u.id, payload=BookYearlyGoalUpdateRequest(year=2026, mode="pages", pages_target=500), now_utc=now)
    assert g2.mode == "pages" and g2.books_target == 1 and g2.pages_target == 500
    g3 = update_book_yearly_goal_sync(db_session, user_id=u.id, payload=BookYearlyGoalUpdateRequest(year=2026, mode="both"), now_utc=now)
    assert g3.mode == "both" and g3.books_target == 1 and g3.pages_target == 500

    # Aggiungi 2 libri e leggi -> stats_delta ricalcolato dal server + superamento obiettivo consentito!
    w1, ed1 = _mk_book(db_session, "Opera A", pages=300)
    w2, ed2 = _mk_book(db_session, "Opera B", pages=350)
    _track(db_session, u.id, w1.id, ed1.id)
    _track(db_session, u.id, w2.id, ed2.id)

    m_prog = update_book_progress_sync(db_session, user_id=u.id, work_id=w1.id, payload=BookProgressUpdateRequest(unit="pages", value=100, session_rome_date=date(2026, 7, 1)), now_utc=now)
    assert m_prog.stats_delta is not None and m_prog.stats_delta["pages_read_this_year"] == 100
    sess_id = m_prog.session.id

    m_done1 = complete_book_read_sync(db_session, user_id=u.id, work_id=w1.id, payload=BookReadCompleteRequest(started_rome_date=date(2026, 7, 1), finished_rome_date=date(2026, 7, 5), rating=8.0), now_utc=now)
    assert m_done1.stats_delta is not None and m_done1.stats_delta["books_read_this_year"] == 1 and m_done1.stats_delta["pages_read_this_year"] == 300

    m_done2 = complete_book_read_sync(db_session, user_id=u.id, work_id=w2.id, payload=BookReadCompleteRequest(started_rome_date=date(2026, 7, 6), finished_rome_date=date(2026, 7, 9), rating=9.0), now_utc=now)
    assert m_done2.stats_delta["books_read_this_year"] == 2 and m_done2.stats_delta["pages_read_this_year"] == 650
    assert m_done2.stats_delta["goal"]["status"] == "exceeded"
    assert m_done2.stats_delta["goal"]["books_percentage"] == 200.0
    assert m_done2.stats_delta["goal"]["pages_percentage"] == 130.0
    assert m_done2.stats_delta["goal"]["books_exceeded_by"] == 1 and m_done2.stats_delta["goal"]["pages_exceeded_by"] == 150

    # Privacy: altro utente vede 0 ovunque!
    other_dash = get_book_dashboard_stats_sync(db_session, user_id=other.id, year=2026, now_utc=now)
    other_cal = get_book_reading_calendar_sync(db_session, user_id=other.id, year=2026, month=7, now_utc=now)
    assert other_dash.books_read_this_year == 0 and other_dash.pages_read_this_year == 0 and other_dash.goal.status == "not_set"
    assert other_cal.total_sessions == 0 and other_cal.total_books_completed == 0

    # Unione Admin A -> B: totali libri/pagine/calendario/obiettivo invariati; distinct_works_read 2 -> 1; revert -> torna 2!
    before_fs = get_book_full_stats_sync(db_session, user_id=u.id, now_utc=now)
    assert before_fs.total_books_read == 2 and before_fs.distinct_works_read == 2 and before_fs.total_pages_read == 650
    merge_res = merge_book_works(db_session, admin_user_id=admin.id, source_work_id=w1.id, target_work_id=w2.id)
    after_merge_fs = get_book_full_stats_sync(db_session, user_id=u.id, now_utc=now)
    assert after_merge_fs.total_books_read == 2 and after_merge_fs.total_pages_read == 650
    assert after_merge_fs.distinct_works_read == 1 and after_merge_fs.rereads_count == 1
    assert after_merge_fs.goal.books_current == 2 and after_merge_fs.goal.pages_current == 650

    revert_merge_ledger_entry(db_session, admin_user_id=admin.id, ledger_id=merge_res.ledger_id)
    after_revert_fs = get_book_full_stats_sync(db_session, user_id=u.id, now_utc=now)
    assert after_revert_fs.total_books_read == 2 and after_revert_fs.distinct_works_read == 2 and after_revert_fs.total_pages_read == 650

    # Modifica ed eliminazione di una sessione + eliminazione di una lettura aggiornano subito stats, calendario e obiettivo!
    m_upd_s = update_book_session_sync(db_session, user_id=u.id, session_id=sess_id, payload=BookSessionUpdateRequest(pages_read=60), now_utc=now)
    assert m_upd_s.stats_delta["pages_read_this_year"] == 650  # 60 sess + 240 residuo ricalcolato + 350 = 650
    m_del_s = delete_book_session_sync(db_session, user_id=u.id, session_id=sess_id, now_utc=now)
    assert m_del_s.stats_delta["pages_read_this_year"] == 650  # residuo ricalcolato a 300!
    m_del_l = delete_book_log_sync(db_session, user_id=u.id, log_id=m_done2.log.id, confirm=True, now_utc=now)
    assert m_del_l.stats_delta["books_read_this_year"] == 1 and m_del_l.stats_delta["pages_read_this_year"] == 300

    # Rimozione libro dalla libreria -> sparisce dalle statistiche; riaggiunto -> torna a contare!
    remove_book_from_library_sync(db_session, user_id=u.id, work_id=w1.id, confirm=True, purge_history=False)
    assert get_book_dashboard_stats_sync(db_session, user_id=u.id, year=2026, now_utc=now).books_read_this_year == 0
    upsert_user_tracking_sync(db_session, current_user_id=u.id, work=w1, edition=ed1, payload=BookWorkAddRequest(existing_work_id=w1.id, existing_edition_id=ed1.id, status="read"))
    db_session.commit()
    assert get_book_dashboard_stats_sync(db_session, user_id=u.id, year=2026, now_utc=now).books_read_this_year == 1

    # Verifica rotte HTTP statiche non intercettate da /{work_id}
    app.dependency_overrides[deps.get_db] = lambda: db_session
    app.dependency_overrides[deps.get_current_app_user] = lambda: u
    try:
        client = TestClient(app)
        assert client.get("/trackers/books/stats?year=2026").status_code == 200
        assert client.get("/trackers/books/full-stats").status_code == 200
        assert client.get("/trackers/books/reading-calendar?year=2026&month=7").status_code == 200
        assert client.get("/trackers/books/goal?year=2026").status_code == 200
        r_put = client.put("/trackers/books/goal", json={"year": 2026, "mode": "both", "books_target": 12, "pages_target": 4000})
        assert r_put.status_code == 200 and r_put.json()["books_target"] == 12 and r_put.json()["pages_target"] == 4000
    finally:
        app.dependency_overrides.clear()
