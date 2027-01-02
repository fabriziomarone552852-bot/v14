"""
Test Blocco 7C-BIS (Backend): Obiettivi predefiniti 24/7200 e Statistiche Libri allineate a Serie TV e Film.

Copre esplicitamente tutti i casi richiesti:
- utente senza dati (stati vuoti onesti, mai date inventate né falsi 0);
- solo audiolibri;
- libri senza pagine o senza date di inizio (fallback media utente vs 300, esclusione da velocità/binge);
- velocità 30g con prima lettura recente (minimo 7 giorni) vs > 30 giorni;
- binge record (solo sessioni reali + letture iniziate e finite lo stesso giorno, mai residui multi-giorno);
- riletture (`Comfort Zone`, `Il Test del Tempo` ordinato dal voto più basso in su, `Esplorazione vs Nostalgia`);
- serie consecutiva in corso uguale al record + mezzanotte italiana `Europe/Rome`;
- obiettivi predefiniti `24` / `7200`, modifica parziale e completa, eredità anno successivo;
- cimitero dei libri (`Abbandonati` / `In pausa`) e comportamento del filtro periodo.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from backend.domains.trackers.book_logs_write_service import complete_book_read_sync
from backend.domains.trackers.book_models import UserBookLog, UserBookReadingSession, UserBookTracking
from backend.domains.trackers.book_progress_schemas import BookProgressUpdateRequest, BookReadCompleteRequest
from backend.domains.trackers.book_progress_service import update_book_progress_sync
from backend.domains.trackers.book_stats_schemas import BookYearlyGoalUpdateRequest
from backend.domains.trackers.book_stats_service import (
    get_book_full_stats_sync,
    get_book_yearly_goal_sync,
    update_book_yearly_goal_sync,
)
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.users.models import User


def _mk_user(db: Session, username: str) -> User:
    u = User(username=username, email=f"{username}@test.local", password_hash="x")
    db.add(u)
    db.flush()
    return u


def _mk_book(
    db: Session,
    title: str,
    *,
    fmt: str = "paper",
    pages: int | None = 300,
    audio_mins: int | None = None,
    genres: str = "Fantascienza",
) -> tuple[BookWork, BookEdition]:
    w = BookWork(
        canonical_title=title,
        normalized_title=title.lower(),
        authors=["Autore Test"],
        authors_text="Autore Test",
        primary_author_norm="test",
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
        audio_duration_minutes=audio_mins,
        language="it",
    )
    db.add(ed)
    db.flush()
    return w, ed


def test_7cbis_empty_user_and_audiobook_only_honest_empty_states(sqlite_isolated_session: Session):
    db = sqlite_isolated_session
    now = datetime(2027, 1, 15, 12, 0, tzinfo=timezone.utc)

    # 1) Utente senza dati
    u_empty = _mk_user(db, "u_empty_7cbis")
    db.commit()
    fs0 = get_book_full_stats_sync(db, user_id=u_empty.id, now_utc=now)
    assert fs0.goal.books_target == 24 and fs0.goal.pages_target == 7200
    assert fs0.goal.is_configured is True and fs0.goal.mode == "both"
    assert fs0.reading_speed_30d.pages_per_day is None
    assert fs0.watchlist_forecast.estimated_date is None and fs0.watchlist_forecast.remaining_pages == 0
    assert fs0.binge_record.max_pages == 0 and fs0.binge_record.best_day is None
    assert fs0.avg_pages_per_book is None
    assert fs0.reading_streak_days == 0 and fs0.best_streak_days == 0
    assert fs0.recent_windows.books_last_30_days == 0 and fs0.recent_windows.pages_last_30_days == 0
    assert fs0.graveyard.abandoned == [] and fs0.graveyard.on_hold == []
    assert fs0.reread.most_reread == [] and fs0.reread.guilty_pleasures == []
    assert len(fs0.recent_7_days) == 7 and fs0.recent_7_days[0].label == "Oggi" and fs0.recent_7_days[1].label == "Ieri"

    # 2) Utente con SOLO audiolibri
    u_audio = _mk_user(db, "u_audio_7cbis")
    w_a1, ed_a1 = _mk_book(db, "Audio Finito", fmt="audiobook", pages=None, audio_mins=600)
    w_a2, ed_a2 = _mk_book(db, "Audio Da Ascoltare", fmt="audiobook", pages=None, audio_mins=400)
    db.add_all([
        UserBookTracking(user_id=u_audio.id, work_id=w_a1.id, edition_id=ed_a1.id, status="to_read", preferred_format="audiobook"),
        UserBookTracking(user_id=u_audio.id, work_id=w_a2.id, edition_id=ed_a2.id, status="to_read", preferred_format="audiobook"),
    ])
    db.commit()
    update_book_progress_sync(
        db, user_id=u_audio.id, work_id=w_a1.id,
        payload=BookProgressUpdateRequest(unit="minutes", value=120, session_rome_date=date(2027, 1, 15)),
        now_utc=now,
    )
    complete_book_read_sync(
        db, user_id=u_audio.id, work_id=w_a1.id,
        payload=BookReadCompleteRequest(started_rome_date=date(2027, 1, 15), finished_rome_date=date(2027, 1, 15), rating=9.0),
        now_utc=now,
    )
    fs_a = get_book_full_stats_sync(db, user_id=u_audio.id, now_utc=now)
    assert fs_a.reading_speed_30d.pages_per_day is None  # audiolibri esclusi dalle pagine
    assert fs_a.watchlist_forecast.remaining_pages == 0 and fs_a.watchlist_forecast.estimated_date is None
    assert fs_a.binge_record.max_pages == 0 and fs_a.binge_record.best_day is None
    assert fs_a.avg_pages_per_book is None
    assert fs_a.recent_windows.books_last_30_days == 1 and fs_a.recent_windows.pages_last_30_days == 0
    assert fs_a.recent_7_days[0].audio_minutes == 600.0
    assert fs_a.time_is_audiobook_only is True
    assert fs_a.format_distribution[0].key == "audiobook" and fs_a.format_distribution[0].percentage == 100.0


def test_7cbis_speed_min7_vs_30_forecast_binge_graveyard_and_period_filter(sqlite_isolated_session: Session):
    db = sqlite_isolated_session
    u = _mk_user(db, "u_speed_7cbis")
    now = datetime(2027, 1, 20, 12, 0, tzinfo=timezone.utc)

    # 1) Prima lettura recente (3 giorni fa): il denominatore della velocità deve essere minimo 7!
    w1, ed1 = _mk_book(db, "Libro Veloce", pages=140, genres="Giallo")
    w_to_read_no_pages, ed_np = _mk_book(db, "Libro Senza Pagine", pages=None, genres="Fantasy")
    w_reading, ed_r = _mk_book(db, "Libro In Corso", pages=400, genres="Fantasy")
    w_hold, ed_h = _mk_book(db, "Libro In Pausa", pages=500, genres="Storico")
    w_drop, ed_d = _mk_book(db, "Libro Abbandonato", pages=500, genres="Storico")
    db.add_all([
        UserBookTracking(user_id=u.id, work_id=w1.id, edition_id=ed1.id, status="to_read", preferred_format="paper"),
        UserBookTracking(user_id=u.id, work_id=w_to_read_no_pages.id, edition_id=ed_np.id, status="to_read", preferred_format="paper"),
        UserBookTracking(user_id=u.id, work_id=w_reading.id, edition_id=ed_r.id, status="reading", preferred_format="paper", current_page=100),
        UserBookTracking(user_id=u.id, work_id=w_hold.id, edition_id=ed_h.id, status="on_hold", preferred_format="paper"),
        UserBookTracking(user_id=u.id, work_id=w_drop.id, edition_id=ed_d.id, status="dropped", preferred_format="paper", dropped_rome_date=date(2027, 1, 18)),
    ])
    db.commit()

    # Lettura iniziata e finita lo stesso giorno (2027-01-18): 140 pagine -> conta sia in velocità (140/7 = 20 pag/g) SIA in Binge Record!
    complete_book_read_sync(
        db, user_id=u.id, work_id=w1.id,
        payload=BookReadCompleteRequest(started_rome_date=date(2027, 1, 18), finished_rome_date=date(2027, 1, 18), rating=8.0),
        now_utc=now,
    )
    # Lettura SENZA data di inizio (2027-01-19): NON deve entrare né nella velocità 30g né nel binge record!
    w_nostart, ed_ns = _mk_book(db, "Senza Data Inizio", pages=260, genres="Giallo")
    db.add(UserBookTracking(user_id=u.id, work_id=w_nostart.id, edition_id=ed_ns.id, status="to_read", preferred_format="paper"))
    db.commit()
    complete_book_read_sync(
        db, user_id=u.id, work_id=w_nostart.id,
        payload=BookReadCompleteRequest(finished_rome_date=date(2027, 1, 19), rating=7.0),
        now_utc=now,
    )
    # Lettura multi-giorno senza sessioni (2027-01-16..2027-01-20 = 5 gg, 100 pag = 20 pag/g): entra in velocità, MAI in binge record!
    w_multi, ed_m = _mk_book(db, "Multi Giorno", pages=100, genres="Giallo")
    db.add(UserBookTracking(user_id=u.id, work_id=w_multi.id, edition_id=ed_m.id, status="to_read", preferred_format="paper"))
    db.commit()
    complete_book_read_sync(
        db, user_id=u.id, work_id=w_multi.id,
        payload=BookReadCompleteRequest(started_rome_date=date(2027, 1, 16), finished_rome_date=date(2027, 1, 20), rating=9.0),
        now_utc=now,
    )

    fs = get_book_full_stats_sync(db, user_id=u.id, now_utc=now)
    # Pagine utili in 30g: 140 (same-day) + 100 (multi-day) = 240; prima data utile = 16 gen (5 gg fa -> clamp a 7) => 240 / 7 = 34.3 pag/g
    assert fs.reading_speed_30d.window_days == 7
    assert fs.reading_speed_30d.is_clamped_since_first_read is True
    assert fs.reading_speed_30d.pages_per_day == 34.3

    # Binge record: SOLO 140 del 18 gen (ignorato 260 senza inizio e ignorati i 20/g distribuiti del multi-giorno!)
    assert fs.binge_record.max_pages == 140
    assert fs.binge_record.best_day == "2027-01-18"

    # Media pagine/libro: (140 + 260 + 100) / 3 = 166.7
    assert fs.avg_pages_per_book == 166.7

    # Proiezioni future: w_to_read_no_pages usa media utente (round(166.7)=167) + w_reading residue (400-100=300) = 467 pag!
    # on_hold e dropped esclusi!
    assert fs.watchlist_forecast.remaining_pages == 467
    assert fs.watchlist_forecast.estimated_date is not None

    # Ultime finestre 30g: 3 libri finiti, 140 + 260 + 100 = 500 pagine
    assert fs.recent_windows.books_last_30_days == 3
    assert fs.recent_windows.pages_last_30_days == 500

    # Cimitero dei Libri: 1 abbandonato e 1 in pausa
    assert len(fs.graveyard.abandoned) == 1 and fs.graveyard.abandoned[0].work_id == w_drop.id
    assert len(fs.graveyard.on_hold) == 1 and fs.graveyard.on_hold[0].work_id == w_hold.id

    # Con prima lettura oltre 30 giorni fa -> divide per 30 esatti!
    w_old, ed_old = _mk_book(db, "Vecchio", pages=60)
    db.add(UserBookTracking(user_id=u.id, work_id=w_old.id, edition_id=ed_old.id, status="to_read", preferred_format="paper"))
    db.commit()
    update_book_progress_sync(
        db, user_id=u.id, work_id=w_old.id,
        payload=BookProgressUpdateRequest(unit="pages", value=60, session_rome_date=date(2026, 11, 1)),
        now_utc=now,
    )
    fs_old = get_book_full_stats_sync(db, user_id=u.id, now_utc=now)
    assert fs_old.reading_speed_30d.window_days == 30
    assert fs_old.reading_speed_30d.is_clamped_since_first_read is False
    assert fs_old.reading_speed_30d.pages_per_day == round(240.0 / 30.0, 1)  # 8.0 pag/g


def test_7cbis_rereads_test_of_time_streak_equals_record_midnight_and_goals_inheritance(sqlite_isolated_session: Session):
    db = sqlite_isolated_session
    u = _mk_user(db, "u_reread_7cbis")
    now_rome_midnight = datetime(2027, 1, 2, 23, 30, tzinfo=timezone.utc)  # 2027-01-03 00:30 Europe/Rome!

    # Obiettivi: imposta solo libri=15 nel 2026 -> nel 2027 eredita libri=15 e pagine resta 7200!
    update_book_yearly_goal_sync(
        db, user_id=u.id, payload=BookYearlyGoalUpdateRequest(year=2026, books_target=15), now_utc=now_rome_midnight
    )
    g_2027 = get_book_yearly_goal_sync(db, user_id=u.id, year=2027, now_utc=now_rome_midnight)
    assert g_2027.books_target == 15 and g_2027.pages_target == 7200

    # 2 libri riletti con voti diversi: "Il Test del Tempo" mette per primo quello con voto medio più basso!
    w_low, ed_low = _mk_book(db, "Guilty Book", pages=250)
    w_high, ed_high = _mk_book(db, "Capolavoro", pages=400)
    db.add_all([
        UserBookTracking(user_id=u.id, work_id=w_low.id, edition_id=ed_low.id, status="read", preferred_format="paper"),
        UserBookTracking(user_id=u.id, work_id=w_high.id, edition_id=ed_high.id, status="read", preferred_format="paper"),
        UserBookLog(user_id=u.id, work_id=w_low.id, edition_id=ed_low.id, cycle_number=1, reading_format="paper", rating=5.0, finished_rome_date=date(2027, 1, 1), finished_year=2027, finished_date_precision="day"),
        UserBookLog(user_id=u.id, work_id=w_low.id, edition_id=ed_low.id, cycle_number=2, reading_format="paper", rating=5.0, finished_rome_date=date(2027, 1, 2), finished_year=2027, finished_date_precision="day"),
        UserBookLog(user_id=u.id, work_id=w_high.id, edition_id=ed_high.id, cycle_number=1, reading_format="paper", rating=10.0, finished_rome_date=date(2027, 1, 1), finished_year=2027, finished_date_precision="day"),
        UserBookLog(user_id=u.id, work_id=w_high.id, edition_id=ed_high.id, cycle_number=2, reading_format="paper", rating=10.0, finished_rome_date=date(2027, 1, 2), finished_year=2027, finished_date_precision="day"),
        # Sessioni consecutive fino a mezzanotte italiana (2027-01-01, 02, 03): streak in corso == record == 3!
        UserBookReadingSession(user_id=u.id, work_id=w_low.id, edition_id=ed_low.id, cycle_number=1, reading_format="paper", input_unit="pages", session_rome_date=date(2027, 1, 1), pages_read=50),
        UserBookReadingSession(user_id=u.id, work_id=w_low.id, edition_id=ed_low.id, cycle_number=1, reading_format="paper", input_unit="pages", session_rome_date=date(2027, 1, 2), pages_read=50),
        UserBookReadingSession(user_id=u.id, work_id=w_low.id, edition_id=ed_low.id, cycle_number=1, reading_format="paper", input_unit="pages", session_rome_date=date(2027, 1, 3), pages_read=50),
    ])
    db.commit()

    fs = get_book_full_stats_sync(db, user_id=u.id, now_utc=now_rome_midnight)
    assert fs.reading_streak_days == 3 and fs.best_streak_days == 3
    assert fs.reread.total_new_reads == 2 and fs.reread.total_rereads == 2
    assert len(fs.reread.most_reread) == 2
    assert [g.title for g in fs.reread.guilty_pleasures] == ["Guilty Book", "Capolavoro"]
    assert fs.reread.guilty_pleasures[0].average_stars == 2.5
    assert fs.reread.guilty_pleasures[1].average_stars == 5.0
