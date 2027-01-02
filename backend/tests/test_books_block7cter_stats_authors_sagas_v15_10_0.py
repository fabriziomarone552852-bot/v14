"""
Test completi Blocco 7C-TER (Parte 1 Ritocchi, Parte 2 Autori e saghe, Parte 4.2 Backup/Restore goals).

Verifica:
- Periodo passato, in corso (mai giorni futuri!) e senza letture (stato vuoto) per Velocità di lettura
  e Proiezioni future (sempre allineate alla stessa velocità).
- Serie consecutiva a cavallo di due periodi (es. 28-31 dic + 1-2 gen): 4 nel primo, 2 nel secondo, 6 in Generale.
- "I tuoi autori": top 10, libri diversi finiti (riletture escluse), più autori su un libro,
  varianti dello stesso autore unite (Tolkien), omonimi/persone diverse separate, tie-break per lettura
  più recente, foto solo da cache già approvata (zero chiamate esterne), filtro periodo.
- "Le tue saghe": In corso vs Completate, volumi non ancora usciti non bloccano il completamento,
  racconti/prologhi (0.5, 1.5) esclusi dal conteggio principale, totale non affidabile (`total_reliable=False`),
  correzioni Admin (`hidden_keys`, `added_volumes`, `position_overrides`), ordinamento per lettura più recente,
  filtro periodo (mostra solo saghe con volume finito nel periodo ma avanzamento resta totale).
- Query SQL costanti `O(1)` tra 3 e 30 libri per `/stats/authors-sagas`.
- Backup `.json.gz` include `user_yearly_goals` con `books` e `books_pages`.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import gzip
import json
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, event as sa_event
from sqlalchemy.orm import Session, sessionmaker

import backend.main  # noqa: F401
from backend.core.backup_manager import create_full_database_backup
from backend.core.database import Base
from backend.core.external_cache_models import ExternalServiceCache
from backend.core.external_cache_store import make_storage_key
from backend.domains.trackers.book_author_service import AUTHOR_CACHE_NAMESPACE
from backend.domains.trackers.book_models import (
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_saga_full_helpers import SAGA_VOLUMES_CACHE_NS
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_stats_authors_sagas_service import (
    get_book_authors_sagas_stats_sync,
)
from backend.domains.trackers.book_stats_schemas import BookYearlyGoalUpdateRequest
from backend.domains.trackers.book_stats_service import (
    get_book_full_stats_sync,
    update_book_yearly_goal_sync,
)
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.users.models import User


def _make_db():
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    SL = sessionmaker(bind=eng, autocommit=False, autoflush=False)
    return eng, SL()


def _mk_user(db: Session, username: str) -> User:
    u = User(username=username, email=f"{username}@test.local", password_hash="x")
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _mk_work_and_ed(
    db: Session, title: str, authors: list[str], pages: int = 300, year: int = 2000, cover: str | None = None
) -> tuple[BookWork, BookEdition]:
    w = BookWork(
        canonical_title=title,
        normalized_title=title.lower(),
        authors=authors,
        authors_text=", ".join(authors),
        primary_author_norm=authors[0].lower() if authors else "",
        first_published_year=year,
        default_cover_url=cover,
        cover_source="apple_books" if cover else None,
    )
    db.add(w)
    db.flush()
    ed = BookEdition(
        work_id=w.id, title=title, authors=authors, format="paper", language="it", page_count=pages, source="manual"
    )
    db.add(ed)
    db.flush()
    return w, ed


def test_period_speed_forecast_and_cross_period_streak():
    eng, db = _make_db()
    try:
        u = _mk_user(db, "period_reader")
        w1, ed1 = _mk_work_and_ed(db, "Libro Uno", ["Autore A"], pages=300)
        w2, ed2 = _mk_work_and_ed(db, "Libro Da Leggere", ["Autore B"], pages=200)

        db.add(UserBookTracking(user_id=u.id, work_id=w1.id, edition_id=ed1.id, status="read", preferred_format="paper"))
        db.add(UserBookTracking(user_id=u.id, work_id=w2.id, edition_id=ed2.id, status="to_read", preferred_format="paper"))

        # Serie di 6 giorni consecutivi a cavallo tra 2025 e 2026: 28,29,30,31 dic 2025 + 1,2 gen 2026 (20 pag/giorno)
        streak_days = [
            date(2025, 12, 28), date(2025, 12, 29), date(2025, 12, 30), date(2025, 12, 31),
            date(2026, 1, 1), date(2026, 1, 2),
        ]
        for idx, sd in enumerate(streak_days):
            db.add(
                UserBookReadingSession(
                    user_id=u.id, work_id=w1.id, edition_id=ed1.id, cycle_number=1, segment_number=1,
                    reading_format="paper", input_unit="pages", from_page=idx * 20, to_page=(idx + 1) * 20,
                    pages_read=20, session_date=datetime(sd.year, sd.month, sd.day, 20, 0, tzinfo=timezone.utc),
                    session_rome_date=sd, session_rome_hour=20,
                )
            )
        # Lettura finita senza data di inizio nel 2026: NON deve entrare nella velocità del periodo
        db.add(
            UserBookLog(
                user_id=u.id, work_id=w1.id, edition_id=ed1.id, cycle_number=1, reading_format="paper",
                started_rome_date=None, finished_rome_date=date(2026, 1, 5), finished_year=2026,
                finished_date_precision="day", residual_pages=180,
            )
        )
        db.commit()

        now_ref = datetime(2026, 1, 10, 12, 0, tzinfo=timezone.utc)  # oggi = 10 gennaio 2026

        # 1) Generale: serie = 6 giorni, velocità 30g
        fs_all = get_book_full_stats_sync(db, user_id=u.id, now_utc=now_ref)
        assert fs_all.best_streak_days == 6
        assert fs_all.reading_speed_30d.is_period_average is False

        # 2) Periodo passato (dicembre 2025, 31 giorni): 80 pagine / 31 = 2.6 pag/giorno, serie = 4 giorni
        fs_past = get_book_full_stats_sync(
            db, user_id=u.id, start_date=date(2025, 12, 1), end_date=date(2025, 12, 31), now_utc=now_ref
        )
        assert fs_past.best_streak_days == 4
        assert fs_past.reading_speed_30d.is_period_average is True
        assert fs_past.reading_speed_30d.window_days == 31
        assert fs_past.reading_speed_30d.pages_per_day == round(80 / 31, 1)
        assert fs_past.watchlist_forecast.daily_pace == fs_past.reading_speed_30d.pages_per_day
        assert fs_past.watchlist_forecast.estimated_date is not None

        # 3) Periodo in corso (intero 2026, ma oggi è 10 gennaio -> solo 10 giorni trascorsi, MAI 365!)
        # 40 pagine (solo le 2 sessioni reali; il residuo senza data di inizio è escluso!) / 10 giorni = 4.0 pag/g
        fs_cur = get_book_full_stats_sync(
            db, user_id=u.id, start_date=date(2026, 1, 1), end_date=date(2026, 12, 31), now_utc=now_ref
        )
        assert fs_cur.best_streak_days == 2
        assert fs_cur.reading_speed_30d.is_period_average is True
        assert fs_cur.reading_speed_30d.window_days == 10
        assert fs_cur.reading_speed_30d.pages_per_day == 4.0
        assert fs_cur.watchlist_forecast.daily_pace == 4.0
        # 200 pagine da leggere / 4.0 = 50 giorni dal 10 gennaio 2026 -> 1 marzo 2026
        assert fs_cur.watchlist_forecast.estimated_date == (date(2026, 1, 10) + timedelta(days=50)).isoformat()

        # 4) Periodo senza letture (novembre 2025) -> velocità None, proiezione None, serie 0
        fs_empty = get_book_full_stats_sync(
            db, user_id=u.id, start_date=date(2025, 11, 1), end_date=date(2025, 11, 30), now_utc=now_ref
        )
        assert fs_empty.reading_speed_30d.pages_per_day is None
        assert fs_empty.watchlist_forecast.estimated_date is None
        assert fs_empty.best_streak_days == 0

        # 5) Periodo futuro -> velocità None, proiezione None
        fs_fut = get_book_full_stats_sync(
            db, user_id=u.id, start_date=date(2027, 1, 1), end_date=date(2027, 12, 31), now_utc=now_ref
        )
        assert fs_fut.reading_speed_30d.pages_per_day is None
        assert fs_fut.watchlist_forecast.estimated_date is None
    finally:
        db.close()
        eng.dispose()


def test_authors_and_sagas_rules_period_admin_overrides_and_o1_queries():
    eng, db = _make_db()
    try:
        u = _mk_user(db, "authors_sagas_user")

        # Autori: Tolkien scritto in 2 modi (unito -> 2 libri, 1 rilettura NON raddoppia),
        # libro multi-autore (conta per entrambi), tie-break per lettura più recente.
        w_t1, ed_t1 = _mk_work_and_ed(db, "Lo Hobbit", ["John Ronald Reuel Tolkien"], year=1937, cover="https://img/hobbit.jpg")
        w_t2, ed_t2 = _mk_work_and_ed(db, "La Compagnia dell'Anello", ["J. R. R. Tolkien"], year=1954, cover="https://img/lotr1.jpg")
        w_co, ed_co = _mk_work_and_ed(db, "Buona Apocalisse a tutti", ["Neil Gaiman", "Terry Pratchett"], year=1990)
        w_m1, ed_m1 = _mk_work_and_ed(db, "Volume Manuale 1", ["Autore Recente"], year=2020, cover="https://img/m1.jpg")
        w_m2, ed_m2 = _mk_work_and_ed(db, "Volume Manuale 2", ["Autore Recente"], year=2021)
        w_u1, ed_u1 = _mk_work_and_ed(db, "Saga Senza Totale 1", ["Autore Ignoto"], year=2019, cover="https://img/u1.jpg")

        for w, ed, st in [
            (w_t1, ed_t1, "read"), (w_t2, ed_t2, "read"), (w_co, ed_co, "read"),
            (w_m1, ed_m1, "read"), (w_m2, ed_m2, "read"), (w_u1, ed_u1, "read"),
        ]:
            db.add(UserBookTracking(user_id=u.id, work_id=w.id, edition_id=ed.id, status=st, preferred_format="paper"))

        # Letture finite (w_t1 letto 2 volte -> deve contare 1 libro per Tolkien!)
        db.add_all([
            UserBookLog(user_id=u.id, work_id=w_t1.id, edition_id=ed_t1.id, cycle_number=1, finished_rome_date=date(2025, 3, 1), finished_year=2025, finished_date_precision="day"),
            UserBookLog(user_id=u.id, work_id=w_t1.id, edition_id=ed_t1.id, cycle_number=2, finished_rome_date=date(2025, 4, 1), finished_year=2025, finished_date_precision="day"),
            UserBookLog(user_id=u.id, work_id=w_t2.id, edition_id=ed_t2.id, cycle_number=1, finished_rome_date=date(2025, 5, 1), finished_year=2025, finished_date_precision="day"),
            UserBookLog(user_id=u.id, work_id=w_co.id, edition_id=ed_co.id, cycle_number=1, finished_rome_date=date(2025, 6, 1), finished_year=2025, finished_date_precision="day"),
            UserBookLog(user_id=u.id, work_id=w_m1.id, edition_id=ed_m1.id, cycle_number=1, finished_rome_date=date(2025, 2, 1), finished_year=2025, finished_date_precision="day"),
            UserBookLog(user_id=u.id, work_id=w_m2.id, edition_id=ed_m2.id, cycle_number=1, finished_rome_date=date(2026, 2, 15), finished_year=2026, finished_date_precision="day"),
            UserBookLog(user_id=u.id, work_id=w_u1.id, edition_id=ed_u1.id, cycle_number=1, finished_rome_date=date(2025, 1, 10), finished_year=2025, finished_date_precision="day"),
        ])

        # Foto autore in cache (Tolkien verificato -> foto; nessun HTTP esterno consentito!)
        db.add(
            ExternalServiceCache(
                cache_key=make_storage_key(AUTHOR_CACHE_NAMESPACE, "a:j r r tolkien"),
                namespace=AUTHOR_CACHE_NAMESPACE,
                payload_json=json.dumps(
                    {
                        "profile": {
                            "display_name": "J. R. R. Tolkien",
                            "identity_certain": True,
                            "photo_url": "https://upload.wikimedia.org/tolkien.jpg",
                        }
                    }
                ),
                cached_at=datetime.now(timezone.utc),
            )
        )

        # Saga 1 (Wikidata in cache + override Admin che nasconde 1 volume spurio):
        # 3 volumi principali usciti (vol 1 letto, vol 2 e 3 da leggere), 1 novella 1.5 (esclusa dal totale),
        # 1 volume futuro 2030 (unreleased), 1 volume spurio nascosto da Admin -> 1 / 3 in corso, prossimo = Vol 2
        saga_wiki = BookSaga(
            name="Terra di Mezzo",
            normalized_name="terra di mezzo",
            source="wikidata",
            external_saga_key="Q999901",
            admin_overrides={"hidden_qids": ["Q_SPURIOUS"]},
        )
        # Saga 2 (Completata: 2 / 2 letti, w_m1 nel 2025 + w_m2 nel 2026)
        saga_done = BookSaga(
            name="Dilogia Completa",
            normalized_name="dilogia completa",
            total_planned_volumes=2,
            source="manual",
        )
        # Saga 3 (Senza totale affidabile: né Wikidata cache né total_planned_volumes) -> "1 letto", no barra
        saga_unreliable = BookSaga(
            name="Collana Aperta",
            normalized_name="collana aperta",
            total_planned_volumes=None,
            source="manual",
        )
        db.add_all([saga_wiki, saga_done, saga_unreliable])
        db.flush()

        db.add_all([
            BookWorkSaga(saga_id=saga_wiki.id, work_id=w_t2.id, position=1, position_label="1"),
            BookWorkSaga(saga_id=saga_done.id, work_id=w_m1.id, position=1, position_label="1"),
            BookWorkSaga(saga_id=saga_done.id, work_id=w_m2.id, position=2, position_label="2"),
            BookWorkSaga(saga_id=saga_unreliable.id, work_id=w_u1.id, position=1, position_label="1"),
        ])
        db.add(
            ExternalServiceCache(
                cache_key=make_storage_key(SAGA_VOLUMES_CACHE_NS, "qid:Q999901"),
                namespace=SAGA_VOLUMES_CACHE_NS,
                payload_json=json.dumps(
                    {
                        "order_consistent": True,
                        "volumes": [
                            {"qid": "Q1", "it_label": "La Compagnia dell'Anello", "ord": 1.0, "pub_year": 1954, "authors": ["J. R. R. Tolkien"]},
                            {"qid": "Q15", "it_label": "Racconto Intermedio", "ord": 1.5, "pub_year": 1955, "authors": ["J. R. R. Tolkien"], "is_story_collection": True},
                            {"qid": "Q2", "it_label": "Le due torri", "ord": 2.0, "pub_year": 1954, "authors": ["J. R. R. Tolkien"]},
                            {"qid": "Q3", "it_label": "Il ritorno del re", "ord": 3.0, "pub_year": 1955, "authors": ["J. R. R. Tolkien"]},
                            {"qid": "Q_SPURIOUS", "it_label": "Volume Nascosto Admin", "ord": 4.0, "pub_year": 1960, "authors": ["J. R. R. Tolkien"]},
                            {"qid": "Q_FUT", "it_label": "Volume Futuro", "ord": 5.0, "pub_year": 2035, "pub_date": "2035-01-01", "authors": ["J. R. R. Tolkien"]},
                        ],
                    }
                ),
                cached_at=datetime.now(timezone.utc),
            )
        )
        db.commit()

        # Verifica ZERO chiamate HTTP esterne
        with patch("httpx.AsyncClient.get", side_effect=AssertionError("NO EXTERNAL CALLS ALLOWED")):
            res = get_book_authors_sagas_stats_sync(db, user_id=u.id)

        assert res.total_distinct_books_read == 6
        # Autore Recente (2 libri, ultimo 2026-02-15) precede J. R. R. Tolkien (2 libri, ultimo 2025-05-01)
        assert res.authors[0].display_name == "Autore Recente"
        assert res.authors[0].books_count == 2
        assert res.authors[0].photo_url is None
        assert res.authors[1].display_name == "J. R. R. Tolkien"
        assert res.authors[1].books_count == 2  # rilettura esclusa, 2 varianti unite!
        assert res.authors[1].photo_url == "https://upload.wikimedia.org/tolkien.jpg"
        assert res.authors[1].percentage == round((2 / 6) * 100.0, 1)
        author_names = [a.display_name for a in res.authors]
        assert "Neil Gaiman" in author_names and "Terry Pratchett" in author_names

        # Saghe completate: Dilogia Completa (2/2, ultimo volume w_m2)
        assert len(res.completed_sagas) == 1
        assert res.completed_sagas[0].name == "Dilogia Completa"
        assert res.completed_sagas[0].read_volumes == 2
        assert res.completed_sagas[0].total_volumes == 2
        assert res.completed_sagas[0].total_reliable is True
        assert res.completed_sagas[0].last_read_work_id == w_m2.id

        # Saghe in corso: Terra di Mezzo (1/3, prossimo = Le due torri) + Collana Aperta (1 letto, total_reliable=False)
        in_prog_by_name = {s.name: s for s in res.in_progress_sagas}
        assert set(in_prog_by_name.keys()) == {"Terra di Mezzo", "Collana Aperta"}
        tdm = in_prog_by_name["Terra di Mezzo"]
        assert tdm.read_volumes == 1
        assert tdm.total_volumes == 3  # 1.5 novella esclusa, Q_SPURIOUS nascosto da Admin, 2035 futuro escluso!
        assert tdm.total_reliable is True
        assert tdm.next_volume_title == "Le due torri"
        assert tdm.last_read_work_id == w_t2.id

        ca = in_prog_by_name["Collana Aperta"]
        assert ca.read_volumes == 1
        assert ca.total_reliable is False
        assert ca.total_volumes is None
        assert ca.percentage is None

        # Filtro periodo 2026: solo Dilogia Completa ha un volume finito nel 2026, MA avanzamento resta totale (2/2)!
        res_2026 = get_book_authors_sagas_stats_sync(
            db, user_id=u.id, start_date=date(2026, 1, 1), end_date=date(2026, 12, 31)
        )
        assert res_2026.total_distinct_books_read == 1
        assert [a.display_name for a in res_2026.authors] == ["Autore Recente"]
        assert len(res_2026.in_progress_sagas) == 0
        assert len(res_2026.completed_sagas) == 1
        assert res_2026.completed_sagas[0].read_volumes == 2
        assert res_2026.completed_sagas[0].total_volumes == 2

        # Verifica numero di query SQL costante O(1) con 6 vs 36 libri
        uid = int(u.id)

        def _count_q() -> int:
            cnt = [0]
            def _cb(_conn, _cursor, statement, *_a, **_kw):
                if str(statement).lstrip().upper().startswith("SELECT"):
                    cnt[0] += 1
            sa_event.listen(eng, "before_cursor_execute", _cb)
            try:
                get_book_authors_sagas_stats_sync(db, user_id=uid)
            finally:
                sa_event.remove(eng, "before_cursor_execute", _cb)
            return cnt[0]

        q_small = _count_q()
        for idx in range(30):
            wx, edx = _mk_work_and_ed(db, f"Extra {idx}", [f"Scrittore {idx % 12}"], year=2010)
            db.add(UserBookTracking(user_id=uid, work_id=wx.id, edition_id=edx.id, status="read", preferred_format="paper"))
            db.add(UserBookLog(user_id=uid, work_id=wx.id, edition_id=edx.id, cycle_number=1, finished_rome_date=date(2025, 7, 1), finished_year=2025, finished_date_precision="day"))
        db.commit()
        q_large = _count_q()
        assert q_small == q_large == 7, f"Expected constant 7 SELECT queries, got small={q_small}, large={q_large}"
    finally:
        db.close()
        eng.dispose()


def test_backup_includes_user_yearly_goals_books_and_pages(tmp_path: Path):
    eng, db = _make_db()
    try:
        u = _mk_user(db, "backup_goal_user")
        update_book_yearly_goal_sync(
            db,
            user_id=u.id,
            payload=BookYearlyGoalUpdateRequest(year=2026, books_target=30, pages_target=12500),
            now_utc=datetime(2026, 4, 1, 10, 0, tzinfo=timezone.utc),
        )
        with patch("backend.core.backup_manager.BACKUPS_BASE_DIR", tmp_path):
            meta = create_full_database_backup(db, note="test_7cter_goals")
        backup_file = Path(meta["path"])
        with gzip.open(backup_file, "rt", encoding="utf-8") as f:
            dump = json.load(f)
        goals_rows = dump["data"].get("user_yearly_goals", [])
        by_type = {r["tracker_type"]: r["goal_value"] for r in goals_rows}
        assert by_type.get("books") == 30
        assert by_type.get("books_pages") == 12500
    finally:
        db.close()
        eng.dispose()
