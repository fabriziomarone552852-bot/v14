"""
Test suite completa Blocco 7B-4 (Chiusura Scheda Libro):
1. Azkaban: pulizia suffisso '. Ediz. a colori', riparazione copertina OL 404, backoff breve su rete/timeout, auto-link da saga sorella.
2. Saghe: 'In uscita' solo con data futura certa e senza edizioni pubblicate, romanzi prima delle raccolte di racconti.
3. Le mie edizioni + migrazione n2c3d4e5f6a7: 2 carte + 1 eBook + copie + doppio tocco + delete edizione + merge/revert Admin + guardia downgrade + backup/restore.
4. Nuova recensione: oggi, altra data, senza data, edizione in prestito non posseduta, rilettura con altra edizione, solo anno preservato, data inizio da 1a sessione e modifica su lettura passata -> statistiche/media/calendario/obiettivi coerenti.
"""
from __future__ import annotations

import asyncio
import importlib.util
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.core import backup_manager
from backend.core.database import Base
from backend.domains.admin.books_admin_merge_service import merge_book_works
from backend.domains.admin.books_admin_revert_service import revert_merge_ledger_entry
from backend.domains.trackers import book_enrichment_service as enrich_svc
from backend.domains.trackers import book_ownership_service as own_svc
from backend.domains.trackers import book_saga_auto_link_service as autolink_svc
from backend.domains.trackers.book_cover_utils import (
    build_openlibrary_cover_url,
    is_unverified_openlibrary_olid_url,
    resolve_book_cover,
    sanitize_persisted_cover_url,
)
from backend.domains.trackers.book_enrichment_types import (
    EnrichmentCandidate,
    clean_title_for_external_lookup,
)
from backend.domains.trackers.book_logs_write_service import (
    complete_book_read_sync,
    update_book_log_sync,
)
from backend.domains.trackers.book_models import (
    BookEdition,
    BookSaga,
    BookWork,
    BookWorkSaga,
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
    UserMediaOwnership,
)
from backend.domains.trackers.book_progress_schemas import (
    BookLogUpdateRequest,
    BookReadCompleteRequest,
)
from backend.domains.trackers.book_saga_full_service import _build_full_saga_from_wikidata
from backend.domains.trackers.book_social_schemas import BookOwnershipUpsertRequest
from backend.domains.trackers.book_stats_service import get_book_full_stats_sync
from backend.domains.users.models import User


def _make_sqlite_db(tmp_path: Path):
    db_path = tmp_path / "b7b4.sqlite3"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return engine, SessionLocal


def _seed_user(db, username: str) -> User:
    u = User(username=username, email=f"{username}@vita-test.org", password_hash="x", is_superuser=True)
    db.add(u)
    db.flush()
    return u


def _load_mig_n2():
    p = Path("alembic/versions/n2c3d4e5f6a7_v15_10_0_book_ownership_per_edition.py")
    spec = importlib.util.spec_from_file_location("mig_n2", p)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def test_point1_azkaban_cover_repair_retryable_backoff_and_sibling_saga(tmp_path, monkeypatch):
    _, SessionLocal = _make_sqlite_db(tmp_path)
    assert clean_title_for_external_lookup("Harry Potter e il prigioniero di Azkaban. Ediz. a colori") == (
        "Harry Potter e il prigioniero di Azkaban"
    )
    # Mai generare /b/olid/ senza cover_id confermato
    assert build_openlibrary_cover_url(None, "OL39219089M") is None
    assert build_openlibrary_cover_url(12345, "OL39219089M") == "https://covers.openlibrary.org/b/id/12345-L.jpg?default=false"
    assert sanitize_persisted_cover_url(
        "https://covers.openlibrary.org/b/olid/OL39219089M-L.jpg?default=false",
        "open_library",
        openlibrary_edition_key="OL39219089M",
    ) == (None, None)

    with SessionLocal() as db:
        u = _seed_user(db, "b7b4_azk")
        # Simula esattamente lo stato di Azkaban su test-smart: titolo sporco + URL OL /b/olid/ 404
        w3 = BookWork(
            canonical_title="Harry Potter e il prigioniero di Azkaban. Ediz. a colori",
            original_title="Harry Potter and the Prisoner of Azkaban",
            normalized_title="harry potter e il prigioniero di azkaban ediz a colori",
            authors=["J. K. Rowling"],
            authors_text="J. K. Rowling",
            primary_author_norm="j k rowling",
            default_cover_url="https://covers.openlibrary.org/b/olid/OL39219089M-L.jpg?default=false",
            cover_source="open_library",
            created_by_user_id=u.id,
        )
        db.add(w3)
        db.flush()
        ed3 = BookEdition(
            work_id=w3.id,
            title=w3.canonical_title,
            authors=["J. K. Rowling"],
            language="it",
            format="paper",
            page_count=326,
            isbn_13="9788869186127",
            cover_url="https://covers.openlibrary.org/b/olid/OL39219089M-L.jpg?default=false",
            cover_source="open_library",
            source="google_books",
            google_books_id="5LrZtAEACAAJ",
            openlibrary_edition_key="OL39219089M",
            is_default_italian=True,
            created_by_user_id=u.id,
        )
        db.add(ed3)
        db.flush()

        # Simula fallimento di rete durante il primo tentativo -> backoff breve, NON 30gg
        async def _fail_fetch(*args, **kwargs):
            return [], True

        monkeypatch.setattr(enrich_svc, "fetch_enrichment_candidates_with_status", _fail_fetch)
        asyncio.run(enrich_svc.enrich_book_work_if_needed(w3.id, force=False, db=db, use_persistent_db=True))
        meta = enrich_svc._read_enrichment_meta_sync(db, w3.id)
        assert meta is not None and meta["status"] == "failed_retryable"
        # Simula che il backoff breve di 120s sia passato
        meta["enriched_at_epoch"] = float(meta["enriched_at_epoch"]) - 200.0
        enrich_svc._apply_enrichment_plan_sync(db, work_id=w3.id, plan=enrich_svc.EnrichmentPlan(), meta_status="failed_retryable")
        # Forziamo timestamp passato nel meta per verificare riprova senza 30gg
        from backend.core.external_cache import write_db_cache_entry_sync, now_utc
        write_db_cache_entry_sync(
            db, enrich_svc.ENRICHMENT_META_NAMESPACE, enrich_svc._enrichment_raw_key(w3.id),
            {"schema_v": 2, "status": "failed_retryable", "enriched_at_epoch": now_utc().timestamp() - 300.0, "sources_used": [], "field_sources": {}},
        )

        # Secondo tentativo: Apple Books IT risponde con copertina e trama valide -> autoriparazione!
        apple_cov = "https://is1-ssl.mzstatic.com/image/thumb/Publication211/v4/aa/bb/cc/600x600bb.jpg"
        async def _ok_fetch(*args, **kwargs):
            return [
                EnrichmentCandidate(
                    source="apple_books",
                    title="Harry Potter e il prigioniero di Azkaban",
                    authors=("J. K. Rowling",),
                    language="it",
                    overview="Il terzo anno di Harry Potter a Hogwarts inizia con la fuga di Sirius Black da Azkaban.",
                    cover_url=apple_cov,
                    first_published_year=1999,
                )
            ], False

        monkeypatch.setattr(enrich_svc, "fetch_enrichment_candidates_with_status", _ok_fetch)
        asyncio.run(enrich_svc.enrich_book_work_if_needed(w3.id, force=False, db=db, use_persistent_db=True))
        db.refresh(w3)
        db.refresh(ed3)
        assert w3.default_cover_url == apple_cov
        assert w3.cover_source == "apple_books"
        assert w3.overview and "Sirius Black" in w3.overview
        assert not is_unverified_openlibrary_olid_url(ed3.cover_url)

        # Verifica auto-link da saga sorella già riconosciuta in Vita (#1 già in Harry Potter)
        w1 = BookWork(
            canonical_title="Harry Potter e la pietra filosofale",
            normalized_title="harry potter e la pietra filosofale",
            authors=["J. K. Rowling"],
            authors_text="J. K. Rowling",
            primary_author_norm="j k rowling",
            created_by_user_id=u.id,
        )
        saga = BookSaga(name="Harry Potter", normalized_name="harry potter", source="wikidata")
        db.add_all([w1, saga])
        db.flush()
        db.add(BookWorkSaga(saga_id=saga.id, work_id=w1.id, position=Decimal("1")))
        db.commit()

        async def _mock_wd_payload(*, title, original_title, authors, db=None, use_persistent_db=True):
            if "pietra filosofale" in title.lower():
                return {"found": True, "certain": True, "order_consistent": True, "saga_qid": "Q8337", "saga_name": "Harry Potter"}
            return {"found": False}

        async def _mock_wd_vols(saga_qid, *, db=None, use_persistent_db=True):
            return [
                {"qid": "Q47598", "it_label": "Harry Potter e il prigioniero di Azkaban", "en_label": "Harry Potter and the Prisoner of Azkaban", "ord": 3.0, "order_consistent": True}
            ], False

        monkeypatch.setattr(autolink_svc, "fetch_or_cached_wikidata_saga_payload", _mock_wd_payload)
        import backend.domains.trackers.book_saga_full_helpers as sfh
        monkeypatch.setattr(sfh, "fetch_wikidata_saga_volumes_raw", _mock_wd_vols)

        linked_sid = asyncio.run(autolink_svc.auto_link_book_saga_if_needed(w3.id, force=True, db=db, use_persistent_db=True))
        assert linked_sid == saga.id
        link_row = db.execute(select(BookWorkSaga).where(BookWorkSaga.work_id == w3.id)).scalar_one()
        assert link_row.saga_id == saga.id and link_row.position == Decimal("3")


def test_point2_saga_unreleased_and_montalbano_story_collections_order():
    raw_vols = [
        {"qid": "Q1", "it_label": "La forma dell'acqua", "en_label": None, "ord": 1.0, "pub_year": 1994, "pub_date": "1994-01-01", "author": "Andrea Camilleri", "is_story_collection": False},
        {"qid": "Q2", "it_label": "Un mese con Montalbano", "en_label": None, "ord": None, "pub_year": 1998, "pub_date": "1998-01-01", "author": "Andrea Camilleri", "is_story_collection": True},
        {"qid": "Q3", "it_label": "Il cuoco dell'Alcyon", "en_label": None, "ord": 28.0, "pub_year": None, "pub_date": None, "author": "Andrea Camilleri", "is_story_collection": False},
        {"qid": "Q4", "it_label": "Libro Futuro Certo", "en_label": None, "ord": 29.0, "pub_year": 2035, "pub_date": "2035-06-01", "author": "Andrea Camilleri", "is_story_collection": False},
    ]
    saga_item = _build_full_saga_from_wikidata(
        saga_id=None,
        saga_qid="Q131728033",
        saga_name="La serie di Montalbano",
        source_url="https://www.wikidata.org/wiki/Q131728033",
        raw_volumes=raw_vols,
        order_consistent=False,
        enrich_candidates=[],
        db_volumes=[],
        user_books=[],
        current_work_id=None,
        current_title="La forma dell'acqua",
        author_hint="Andrea Camilleri",
    )
    titles = [v.title for v in saga_item.volumes]
    # Romanzi prima, raccolta di racconti dopo!
    assert titles.index("Il cuoco dell'Alcyon") < titles.index("Un mese con Montalbano")
    by_t = {v.title: v for v in saga_item.volumes}
    # Data mancante -> MAI In uscita; data futura certa -> In uscita
    assert by_t["Il cuoco dell'Alcyon"].is_unreleased is False
    assert by_t["Libro Futuro Certo"].is_unreleased is True


def test_point3_multi_edition_ownership_migration_guard_merge_and_backup(tmp_path, monkeypatch):
    engine, SessionLocal = _make_sqlite_db(tmp_path)
    mig = _load_mig_n2()

    with SessionLocal() as db:
        u = _seed_user(db, "b7b4_own")
        w = BookWork(canonical_title="Il Signore degli Anelli", normalized_title="il signore degli anelli", authors=["J. R. R. Tolkien"], created_by_user_id=u.id)
        db.add(w)
        db.flush()
        ed_paper1 = BookEdition(work_id=w.id, title=w.canonical_title, publisher="Bompiani", published_year=2000, format="paper", language="it", page_count=1200, source="manual", created_by_user_id=u.id)
        ed_paper2 = BookEdition(work_id=w.id, title=w.canonical_title, publisher="Rusconi", published_year=1970, format="paper", language="it", page_count=1180, source="manual", created_by_user_id=u.id)
        ed_ebook = BookEdition(work_id=w.id, title=w.canonical_title, publisher="Bompiani", published_year=2020, format="ebook", language="it", page_count=1200, source="manual", created_by_user_id=u.id)
        db.add_all([ed_paper1, ed_paper2, ed_ebook])
        db.flush()
        tr = UserBookTracking(user_id=u.id, work_id=w.id, edition_id=ed_paper1.id, status="to_read", preferred_format="paper")
        db.add(tr)
        db.commit()

        # Aggiungere 2 edizioni di carta diverse + 1 eBook + doppio tocco sicuro
        r1 = own_svc.upsert_book_ownership_sync(db, user_id=u.id, work_id=w.id, payload=BookOwnershipUpsertRequest(owned_format="paper", copies_count=2, book_edition_id=ed_paper1.id))
        r2 = own_svc.upsert_book_ownership_sync(db, user_id=u.id, work_id=w.id, payload=BookOwnershipUpsertRequest(owned_format="paper", copies_count=1, book_edition_id=ed_paper2.id))
        r3 = own_svc.upsert_book_ownership_sync(db, user_id=u.id, work_id=w.id, payload=BookOwnershipUpsertRequest(owned_format="ebook", copies_count=1, book_edition_id=ed_ebook.id))
        # Doppio tocco sulla stessa edizione: aggiorna senza errori UNIQUE
        r4 = own_svc.upsert_book_ownership_sync(db, user_id=u.id, work_id=w.id, payload=BookOwnershipUpsertRequest(owned_format="paper", copies_count=2, book_edition_id=ed_paper1.id))
        assert len(r4.ownerships) == 3
        assert sorted(r4.owned_formats) == ["ebook", "paper"]
        assert db.execute(select(UserBookTracking).where(UserBookTracking.user_id == u.id)).scalars().all().__len__() == 1

        # Guardia downgrade n2c3d4e5f6a7: deve bloccarsi perché ci sono 2 edizioni di carta!
        with engine.begin() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                with pytest.raises(RuntimeError, match="bloccato per sicurezza"):
                    mig.downgrade()

        # Backup & ripristino .json.gz con 2 edizioni carta + 1 eBook
        monkeypatch.setattr(backup_manager, "BACKUPS_BASE_DIR", tmp_path / "backups")
        bk = backup_manager.create_full_database_backup(db, note="test_7b4", subdir="database")
        bk_file = backup_manager.find_backup_file(bk["filename"])
        assert bk_file is not None and bk_file.exists()
        # Ripristina in un secondo DB isolato e verifica che le 3 righe di possesso tornino identiche
        restore_dir = tmp_path / "restore"
        restore_dir.mkdir(parents=True, exist_ok=True)
        restore_engine, RestoreSession = _make_sqlite_db(restore_dir)
        with RestoreSession() as rdb:
            backup_manager.restore_full_database_backup(rdb, bk["filename"])
            restored_owns = rdb.execute(
                select(UserMediaOwnership).where(UserMediaOwnership.media_type == "book")
            ).scalars().all()
            assert len(restored_owns) == 3
            assert sum(1 for o in restored_owns if o.owned_format == "paper") == 2
            assert sum(o.copies_count for o in restored_owns) == 4
        restore_engine.dispose()

        # Edizione eliminata: consolida su riga generica senza errore UNIQUE
        own_svc.upsert_book_ownership_sync(db, user_id=u.id, work_id=w.id, payload=BookOwnershipUpsertRequest(owned_format="paper", copies_count=1, book_edition_id=None))
        own_svc.detach_edition_ownerships_before_delete_sync(db, ed_paper2.id)
        db.commit()
        generics = db.execute(
            select(UserMediaOwnership).where(
                UserMediaOwnership.user_id == u.id,
                UserMediaOwnership.book_work_id == w.id,
                UserMediaOwnership.owned_format == "paper",
                UserMediaOwnership.book_edition_id.is_(None),
            )
        ).scalars().all()
        assert len(generics) == 1 and generics[0].copies_count == 2

        # Unione Admin con 2 edizioni di carta distinte su 2 opere -> restano distinte, e revert ripristina
        w_dup = BookWork(canonical_title="Signore Anelli Dup", normalized_title="signore anelli dup", authors=["J. R. R. Tolkien"], created_by_user_id=u.id)
        db.add(w_dup)
        db.flush()
        ed_dup = BookEdition(work_id=w_dup.id, title="Dup", publisher="Mondadori", published_year=1990, format="paper", language="it", source="manual", created_by_user_id=u.id)
        db.add(ed_dup)
        db.flush()
        db.add(UserBookTracking(user_id=u.id, work_id=w_dup.id, edition_id=ed_dup.id, status="to_read", preferred_format="paper"))
        db.add(UserMediaOwnership(user_id=u.id, media_type="book", book_work_id=w_dup.id, book_edition_id=ed_dup.id, owned_format="paper", copies_count=1))
        db.commit()

        merge_res = merge_book_works(db, source_work_id=w_dup.id, target_work_id=w.id, admin_user_id=u.id)
        merged_owns = db.execute(select(UserMediaOwnership).where(UserMediaOwnership.user_id == u.id, UserMediaOwnership.book_work_id == w.id)).scalars().all()
        assert any(o.book_edition_id == ed_dup.id for o in merged_owns)
        assert any(o.book_edition_id == ed_paper1.id for o in merged_owns)

        revert_merge_ledger_entry(db, ledger_id=merge_res.ledger_id, admin_user_id=u.id)
        rev_own = db.execute(select(UserMediaOwnership).where(UserMediaOwnership.book_edition_id == ed_dup.id)).scalar_one()
        assert rev_own.book_work_id == w_dup.id

        # Rimozione per singolo ownership_id
        own_e = next(o for o in r4.ownerships if o.book_edition_id == ed_ebook.id)
        after_del = own_svc.delete_book_ownership_sync(db, user_id=u.id, work_id=w.id, owned_format="ebook", ownership_id=own_e.id)
        assert not any(o.id == own_e.id for o in after_del.ownerships)
        assert after_del.is_obtained is True


def test_point4_review_editions_dates_preserved_year_and_start_date_stats(tmp_path):
    _, SessionLocal = _make_sqlite_db(tmp_path)
    with SessionLocal() as db:
        u = _seed_user(db, "b7b4_rev")
        w = BookWork(canonical_title="Dune", normalized_title="dune", authors=["Frank Herbert"], created_by_user_id=u.id)
        db.add(w)
        db.flush()
        ed_lib = BookEdition(work_id=w.id, title="Dune", publisher="Fanucci", published_year=2020, format="paper", language="it", page_count=600, source="manual", created_by_user_id=u.id)
        ed_loan = BookEdition(work_id=w.id, title="Dune", publisher="Editrice Nord", published_year=1999, format="paper", language="it", page_count=540, source="manual", created_by_user_id=u.id)
        ed_eb = BookEdition(work_id=w.id, title="Dune", publisher="Fanucci", published_year=2021, format="ebook", language="it", page_count=600, source="manual", created_by_user_id=u.id)
        db.add_all([ed_lib, ed_loan, ed_eb])
        db.flush()
        tr = UserBookTracking(user_id=u.id, work_id=w.id, edition_id=ed_lib.id, status="reading", preferred_format="paper", current_cycle_number=1, started_rome_date=None)
        db.add(tr)
        db.flush()
        # Prima sessione 2026-04-01 (100 pag.) — senza started_rome_date esplicito sul tracking
        s1 = UserBookReadingSession(
            user_id=u.id, work_id=w.id, edition_id=ed_lib.id, cycle_number=1, segment_number=1,
            reading_format="paper", input_unit="pages", session_rome_date=date(2026, 4, 1),
            from_page=0, to_page=100, pages_read=100,
        )
        db.add(s1)
        db.commit()

        # 1) "L'ho letto" scegliendo edizione in prestito (non posseduta) e data 2026-04-05 -> prende 1a sessione come inizio!
        res1 = complete_book_read_sync(
            db, user_id=u.id, work_id=w.id,
            payload=BookReadCompleteRequest(
                edition_id=ed_loan.id,
                finished_date_precision="day",
                finished_rome_date=date(2026, 4, 5),
                rating=9.0,
                notes="Capolavoro",
            ),
            now_utc=datetime(2026, 5, 1, 10, 0, tzinfo=timezone.utc),
        )
        assert res1.log is not None
        assert res1.log.edition_id == ed_loan.id
        assert res1.log.started_rome_date == date(2026, 4, 1)
        assert res1.log.residual_pages == 440  # 540 - 100 senza toccare s1!
        db.refresh(s1)
        assert s1.pages_read == 100 and s1.edition_id == ed_lib.id

        # 2) Rilettura senza data (Inserimento Storico) su edizione eBook diversa
        res2 = complete_book_read_sync(
            db, user_id=u.id, work_id=w.id,
            payload=BookReadCompleteRequest(
                edition_id=ed_eb.id,
                finished_date_precision="unknown",
                as_reread=True,
                rating=10.0,
            ),
            now_utc=datetime(2026, 5, 2, 10, 0, tzinfo=timezone.utc),
        )
        assert res2.log is not None
        assert res2.log.edition_id == ed_eb.id
        assert res2.log.reading_format == "ebook"
        assert res2.log.finished_date_precision == "unknown"

        # 3) Lettura con solo anno (es. import v15.10.1): modificare voto/edizione conserva l'anno 2023!
        log_yr = UserBookLog(
            user_id=u.id, work_id=w.id, edition_id=ed_lib.id, cycle_number=3, reading_format="paper",
            finished_date_precision="year", finished_year=2023, rating=8.0, notes="Vecchia lettura",
        )
        db.add(log_yr)
        db.commit()

        upd_yr = update_book_log_sync(
            db, user_id=u.id, log_id=log_yr.id,
            payload=BookLogUpdateRequest(edition_id=ed_eb.id, rating=9.0, notes="Aggiornata"),
        )
        assert upd_yr.log is not None
        assert upd_yr.log.finished_date_precision == "year"
        assert upd_yr.log.finished_year == 2023
        assert upd_yr.log.edition_id == ed_eb.id
        assert upd_yr.log.reading_format == "ebook"

        # 4) Modifica data di inizio su lettura passata -> aggiorna media giornaliera nelle statistiche
        upd_start = update_book_log_sync(
            db, user_id=u.id, log_id=res1.log.id,
            payload=BookLogUpdateRequest(started_rome_date=date(2026, 3, 27)),
        )
        assert upd_start.log is not None and upd_start.log.started_rome_date == date(2026, 3, 27)

        full_stats = get_book_full_stats_sync(db, user_id=u.id, now_utc=datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc))
        assert full_stats.total_books_read == 3
        assert full_stats.daily_pages_average.avg_pages_per_day is not None
        assert full_stats.daily_pages_average.distinct_active_days == 10
