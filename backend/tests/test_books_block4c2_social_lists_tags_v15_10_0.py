"""
Test completi Parte 2 (rifiniture saghe e revert post-eliminazione) e Blocco 4C-2 (solo backend):
- Saghe: 1 letto, 1.5 abbandonato, 2 da leggere -> "Abbandonato: 1.5" e "Prossimo possibile: 2"
- Unione Admin + eliminazione libro/storico/lista -> revert NON fa riapparire dati eliminati
- Matrice 4 ruoli (Proprietario, Amico, Non amico, SuperUser) x 3 visibilità (public, friends_only, private)
- Test canarino su private_notes, recensione privata e citazioni in risposte, notifiche, push simulati, export e log
- Commenti, notifiche thread, revoca amicizia, cambio visibilità, eliminazione libro/recensione, merge + split
- Liste personali miste (TV + Film + BookWork), riordino, copia, export, privacy Admin, merge + revert
- Tag comune ai 3 tipi di contenuto (Film + Serie TV + Libri), query costanti, isolamento recensioni private altrui
- Concorrenza PG17 (`test-smart`): doppio tocco su commenti recensione e su liste libri, con pulizia totale
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from decimal import Decimal
import json
import logging
import os
from typing import Any, Dict, List
from unittest.mock import patch

from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.database import Base, SessionLocal as PgSessionLocal
from backend.core.models import import_all_models
from backend.domains.admin.admin_media_privacy_service import (
    list_admin_media_lists_masked,
    list_admin_media_quotes_masked,
)
from backend.domains.admin.books_admin_merge_service import merge_book_works
from backend.domains.admin.books_admin_revert_service import revert_merge_ledger_entry
from backend.domains.categories.models import CategoryGenre, UserCategory
from backend.domains.notifications import schemas as notif_schemas
from backend.domains.notifications import service as notif_service
from backend.domains.notifications.models import Interaction
from backend.domains.social.models import Friendship
from backend.domains.trackers import media_lists_service, review_tag_service, service as tracker_service, tag_reviews_service
from backend.domains.trackers.book_detail_service import get_book_work_detail_sync
from backend.domains.trackers.friends_section_service import (
    get_friend_section_detail_sync,
    get_friends_section_summary_sync,
)
from backend.domains.trackers.book_logs_write_service import complete_book_read_sync, update_book_log_sync
from backend.domains.trackers.book_models import BookQuote, UserBookLog, UserBookReadingSession, UserBookTracking
from backend.domains.trackers.book_ownership_service import upsert_book_ownership_sync
from backend.domains.trackers.book_progress_schemas import (
    BookLogUpdateRequest,
    BookProgressUpdateRequest,
    BookReadCompleteRequest,
)
from backend.domains.trackers.book_progress_service import update_book_progress_sync
from backend.domains.trackers.book_quotes_service import create_book_quote_sync
from backend.domains.trackers.book_remove_service import remove_book_from_library_sync
from backend.domains.trackers.book_saga_service import (
    create_book_saga_sync,
    get_single_saga_summary_sync,
    link_work_to_saga_sync,
)
from backend.domains.trackers.book_social_schemas import (
    BookOwnershipUpsertRequest,
    BookQuoteCreateRequest,
    BookSagaCreateRequest,
    BookSagaLinkWorkRequest,
)
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.trackers.media_ownership_models import UserMediaOwnership
from backend.domains.trackers.models import (
    MediaList,
    MediaListItem,
    TMDBMovie,
    TMDBSeries,
    UserMovieLog,
    UserMovieTracking,
    UserSeriesLog,
    UserSeriesTracking,
)
from backend.domains.trackers.schemas import (
    MediaListCopyRequest,
    MediaListCreate,
    MediaListItemCreate,
    MediaListItemUpdate,
    MediaListReorderRequest,
)
from backend.domains.users.models import User

import_all_models()


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    SL = sessionmaker(bind=engine)
    db = SL()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _mk_user(db: Session, username: str, *, is_superuser: bool = False) -> User:
    u = User(username=username, email=f"{username}@test.it", password_hash="x", is_superuser=is_superuser)
    db.add(u)
    db.flush()
    return u


def _mk_friends(db: Session, u1: User, u2: User, status_val: str = "accepted") -> Friendship:
    f = Friendship(requester_id=u1.id, addressee_id=u2.id, status=status_val)
    db.add(f)
    db.flush()
    return f


def _mk_work(db: Session, title: str, *, pages: int = 300, cover_url: str | None = "https://img.ex/cov.jpg") -> tuple[BookWork, BookEdition]:
    w = BookWork(
        canonical_title=title,
        normalized_title=title.lower(),
        authors=["Autore Test"],
        authors_text="Autore Test",
        primary_author_norm="autore test",
        first_published_year=2024,
        default_cover_url=cover_url,
        cover_source="apple_books" if cover_url else None,
    )
    db.add(w)
    db.flush()
    ed = BookEdition(
        work_id=w.id,
        title=title,
        format="paper",
        page_count=pages,
        source="apple_books",
        cover_url=cover_url,
        cover_source="apple_books" if cover_url else None,
        is_default_italian=True,
    )
    db.add(ed)
    db.flush()
    return w, ed


def _track(db: Session, uid: int, wid: int, ed_id: int, status_val: str = "to_read", fmt: str = "paper") -> UserBookTracking:
    tr = UserBookTracking(
        user_id=uid, work_id=wid, edition_id=ed_id, preferred_format=fmt, status=status_val
    )
    db.add(tr)
    db.flush()
    return tr


def _count_queries(db: Session, fn) -> tuple[int, Any]:
    count = 0

    def _before(_conn, _cursor, _stmt, _params, _ctx, _execmany):
        nonlocal count
        count += 1

    event.listen(db.bind, "before_cursor_execute", _before)
    try:
        res = fn()
    finally:
        event.remove(db.bind, "before_cursor_execute", _before)
    return count, res


# ============================================================================
# PARTE 2: RIFINITURE (SAGHE + REVERT POST-ELIMINAZIONE)
# ============================================================================

def test_part2_saga_abandoned_shows_both_abandoned_and_next_readable(db_session: Session):
    """Con 1 letto, 1.5 abbandonato e 2 da leggere -> 'Abbandonato: 1.5' e 'Prossimo possibile: 2'."""
    u = _mk_user(db_session, "saga_ref_u")
    w1, e1 = _mk_work(db_session, "Vol 1")
    w15, e15 = _mk_work(db_session, "Vol 1.5")
    w2, e2 = _mk_work(db_session, "Vol 2")
    _track(db_session, u.id, w1.id, e1.id, "read")
    _track(db_session, u.id, w15.id, e15.id, "dropped")
    _track(db_session, u.id, w2.id, e2.id, "to_read")
    db_session.commit()

    sg = create_book_saga_sync(db_session, user_id=u.id, payload=BookSagaCreateRequest(name="Saga Rifinitura")).saga
    assert sg is not None
    link_work_to_saga_sync(db_session, user_id=u.id, is_admin=False, saga_id=sg.saga_id, payload=BookSagaLinkWorkRequest(work_id=w1.id, position=Decimal("1")))
    link_work_to_saga_sync(db_session, user_id=u.id, is_admin=False, saga_id=sg.saga_id, payload=BookSagaLinkWorkRequest(work_id=w15.id, position=Decimal("1.5")))
    link_work_to_saga_sync(db_session, user_id=u.id, is_admin=False, saga_id=sg.saga_id, payload=BookSagaLinkWorkRequest(work_id=w2.id, position=Decimal("2")))

    detail = get_single_saga_summary_sync(db_session, user_id=u.id, saga_id=sg.saga_id)
    assert detail.next_volume is not None
    assert detail.next_volume.work_id == w15.id
    assert detail.next_volume.is_abandoned is True
    assert detail.next_volume.display_label == "Abbandonato: 1.5"
    assert detail.next_readable_volume is not None
    assert detail.next_readable_volume.work_id == w2.id
    assert detail.next_readable_volume.is_abandoned is False
    assert detail.next_readable_volume.display_label == "Prossimo possibile: 2"


def test_part2_merge_then_remove_or_purge_then_revert_never_resurrects_deleted_data(db_session: Session):
    """Se l'utente rimuove il libro/storico/lista DOPO un'unione Admin, il revert non fa riapparire nulla."""
    adm = _mk_user(db_session, "adm_rev_del", is_superuser=True)
    u_rem = _mk_user(db_session, "u_rem_only")
    u_prg = _mk_user(db_session, "u_purge_all")
    w1, e1 = _mk_work(db_session, "Libro Orig")
    w2, e2 = _mk_work(db_session, "Libro Dest")
    now = datetime(2026, 10, 10, 12, 0, tzinfo=timezone.utc)

    for u in (u_rem, u_prg):
        _track(db_session, u.id, w1.id, e1.id, "reading")
        _track(db_session, u.id, w2.id, e2.id, "to_read")
    db_session.commit()

    # Dati ricchi per u_prg su entrambe le Opere (log, sessioni, possesso, citazione, lista)
    update_book_progress_sync(db_session, user_id=u_prg.id, work_id=w1.id, payload=BookProgressUpdateRequest(unit="pages", value=40, session_rome_date=date(2026, 10, 1)), now_utc=now)
    complete_book_read_sync(db_session, user_id=u_prg.id, work_id=w1.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 2)), now_utc=now)
    upsert_book_ownership_sync(db_session, user_id=u_prg.id, work_id=w1.id, payload=BookOwnershipUpsertRequest(owned_format="paper", copies_count=1))
    upsert_book_ownership_sync(db_session, user_id=u_prg.id, work_id=w2.id, payload=BookOwnershipUpsertRequest(owned_format="paper", copies_count=1))
    create_book_quote_sync(db_session, user_id=u_prg.id, work_id=w1.id, payload=BookQuoteCreateRequest(quote_text="Da eliminare"))
    ml = MediaList(user_id=u_prg.id, name="Lista Merge Del")
    db_session.add(ml); db_session.flush()
    db_session.add(MediaListItem(list_id=ml.id, media_type="book", book_work_id=w1.id, sort_order=0))
    db_session.add(MediaListItem(list_id=ml.id, media_type="book", book_work_id=w2.id, sort_order=1))
    db_session.commit()

    # Admin unisce w1 -> w2
    merged = merge_book_works(db_session, admin_user_id=adm.id, source_work_id=w1.id, target_work_id=w2.id)

    # DOPO l'unione: u_rem rimuove il libro (senza purge); u_prg purga tutto lo storico + rimuove dalla lista!
    remove_book_from_library_sync(db_session, user_id=u_rem.id, work_id=w2.id, confirm=True, purge_history=False)
    remove_book_from_library_sync(db_session, user_id=u_prg.id, work_id=w2.id, confirm=True, purge_history=True, confirm_purge_history=True)
    li_after = db_session.execute(select(MediaListItem).where(MediaListItem.list_id == ml.id, MediaListItem.book_work_id == w2.id)).scalar_one()
    db_session.delete(li_after)
    db_session.commit()

    # Admin annulla l'unione: NULLA di ciò che è stato eliminato deve riapparire!
    revert_merge_ledger_entry(db_session, admin_user_id=adm.id, ledger_id=merged.ledger_id)

    assert db_session.execute(select(UserBookTracking).where(UserBookTracking.user_id == u_rem.id)).scalars().all() == []
    assert db_session.execute(select(UserBookTracking).where(UserBookTracking.user_id == u_prg.id)).scalars().all() == []
    assert db_session.execute(select(UserBookLog).where(UserBookLog.user_id == u_prg.id)).scalars().all() == []
    assert db_session.execute(select(UserBookReadingSession).where(UserBookReadingSession.user_id == u_prg.id)).scalars().all() == []
    assert db_session.execute(select(BookQuote).where(BookQuote.user_id == u_prg.id)).scalars().all() == []
    assert db_session.execute(select(UserMediaOwnership).where(UserMediaOwnership.user_id == u_prg.id)).scalars().all() == []
    assert db_session.execute(select(MediaListItem).where(MediaListItem.list_id == ml.id)).scalars().all() == []


# ============================================================================
# BLOCCO 4C-2 A & B: 4 RUOLI x 3 VISIBILITÀ, CANARINO, COMMENTI & NOTIFICHE
# ============================================================================

def test_block4c2_four_roles_three_visibilities_canary_and_removed_book(db_session: Session, caplog: pytest.LogCaptureFixture):
    """Matrice 4 ruoli x 3 visibilità, test canarino (zero leak), edizioni diverse, unione e libro rimosso."""
    caplog.set_level(logging.DEBUG)
    owner = _mk_user(db_session, "owner_u")
    friend = _mk_user(db_session, "friend_u")
    stranger = _mk_user(db_session, "stranger_u")
    admin_nf = _mk_user(db_session, "admin_nonfriend", is_superuser=True)
    _mk_friends(db_session, owner, friend, "accepted")

    w_pub, e_pub = _mk_work(db_session, "Libro Pubblico")
    w_frd, e_frd = _mk_work(db_session, "Libro Solo Amici")
    w_prv, e_prv = _mk_work(db_session, "Libro Privato")
    # Seconda edizione diversa sull'Opera pubblica per provare cross-edition
    e_pub_en = BookEdition(work_id=w_pub.id, title="Public Book EN", format="ebook", page_count=280, source="manual")
    db_session.add(e_pub_en); db_session.flush()

    tag_pub = UserCategory(user_id=owner.id, category_name="TagPub", genre=CategoryGenre.MEDIA_TAG)
    tag_prv = UserCategory(user_id=owner.id, category_name="TagPrv", genre=CategoryGenre.MEDIA_TAG)
    db_session.add_all([tag_pub, tag_prv]); db_session.flush()

    canary_priv_rev = "CANARY_PRIV_REVIEW_991_SECRET"
    canary_priv_notes = "CANARY_PRIV_NOTES_882_SECRET"
    canary_quote = "CANARY_QUOTE_773_SECRET"
    now = datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc)

    for w, ed, vis, notes_txt, tags in [
        (w_pub, e_pub, "public", "Recensione pubblica ok", [tag_pub.id]),
        (w_frd, e_frd, "friends_only", "Recensione amici ok", [tag_pub.id]),
        (w_prv, e_prv, "private", canary_priv_rev, [tag_prv.id]),
    ]:
        _track(db_session, owner.id, w.id, ed.id, "to_read", fmt="ebook")
        db_session.commit()
        complete_book_read_sync(
            db_session, user_id=owner.id, work_id=w.id,
            payload=BookReadCompleteRequest(
                finished_rome_date=date(2026, 10, 10),
                rating=8.5,
                notes=notes_txt,
                private_notes=canary_priv_notes,
                review_visibility=vis,  # type: ignore[arg-type]
                tag_ids=tags,
            ),
            now_utc=now,
        )
    # Rilettura su w_pub -> reads_count == 2
    complete_book_read_sync(
        db_session, user_id=owner.id, work_id=w_pub.id,
        payload=BookReadCompleteRequest(
            finished_rome_date=date(2026, 10, 12),
            rating=9.0,
            notes="Seconda lettura ancora migliore",
            private_notes=canary_priv_notes,
            review_visibility="public",
            as_reread=True,
            tag_ids=[tag_pub.id],
        ),
        now_utc=now,
    )
    # Citazione personale con canarino
    create_book_quote_sync(db_session, user_id=owner.id, work_id=w_prv.id, payload=BookQuoteCreateRequest(quote_text=canary_quote))
    # L'amico legge un'altra edizione (e_pub_en) della stessa Opera
    _track(db_session, friend.id, w_pub.id, e_pub_en.id, "reading", fmt="ebook")
    db_session.commit()

    # Commento di owner sulla sua recensione privata (NON deve mai comparire ad altri!)
    prv_log = db_session.execute(select(UserBookLog).where(UserBookLog.user_id == owner.id, UserBookLog.work_id == w_prv.id)).scalar_one()
    pub_log = db_session.execute(select(UserBookLog).where(UserBookLog.user_id == owner.id, UserBookLog.work_id == w_pub.id).order_by(UserBookLog.id.desc())).scalars().first()
    assert pub_log is not None

    pushed_payloads: List[Dict[str, Any]] = []

    def _capture_push(_db, user_ids, *, title, body, channel_id, data):
        pushed_payloads.append({"user_ids": list(user_ids), "title": title, "body": body, "data": dict(data)})

    with patch("backend.domains.notifications.push_service.notify_users_async", side_effect=_capture_push):
        notif_service.create_interaction(
            db_session, owner,
            notif_schemas.InteractionCreate(interaction_type="BOOK_REVIEW_COMMENT", reference_id=prv_log.id, content="Nota personale sul privato"),
        )
        # Amico commenta su pubblica -> OK e notifica owner
        notif_service.create_interaction(
            db_session, friend,
            notif_schemas.InteractionCreate(interaction_type="BOOK_REVIEW_COMMENT", reference_id=pub_log.id, content="Bellissima recensione!"),
        )
        # Amico tenta di commentare su privata -> 403
        with pytest.raises(HTTPException) as exc_prv:
            notif_service.create_interaction(
                db_session, friend,
                notif_schemas.InteractionCreate(interaction_type="BOOK_REVIEW_COMMENT", reference_id=prv_log.id, content="Intruso"),
            )
        assert exc_prv.value.status_code == 403
        # Non amico tenta di commentare su pubblica -> 403
        with pytest.raises(HTTPException) as exc_str:
            notif_service.create_interaction(
                db_session, stranger,
                notif_schemas.InteractionCreate(interaction_type="BOOK_REVIEW_COMMENT", reference_id=pub_log.id, content="Non amico"),
            )
        assert exc_str.value.status_code == 403

    # Verifica Proprietario vede private_notes solo nella PROPRIA scheda dettaglio
    own_det = get_book_work_detail_sync(db_session, user_id=owner.id, work_id=w_prv.id)
    assert own_det.logs[0].private_notes == canary_priv_notes
    assert own_det.logs[0].notes == canary_priv_rev

    # Verifica Amico su public, friends_only, private (tramite nuova Sezione Amici Unificata 4D)
    fr_pub_sum = get_friends_section_summary_sync(db_session, current_user_id=friend.id, media_type="book", target_id=w_pub.id)
    assert fr_pub_sum.friends_count == 1
    assert fr_pub_sum.friends[0].activity_count == 2 and fr_pub_sum.friends[0].ratings_count == 2
    fr_pub_det = get_friend_section_detail_sync(db_session, current_user_id=friend.id, media_type="book", target_id=w_pub.id, friend_id=owner.id)
    assert len(fr_pub_det.items) == 2
    latest_pub = fr_pub_det.items[0]
    assert latest_pub.rating == 9.0 and latest_pub.format == "ebook"
    assert latest_pub.notes == "Seconda lettura ancora migliore"
    assert latest_pub.comments_count == 1 and len(latest_pub.tags) == 1

    fr_frd_det = get_friend_section_detail_sync(db_session, current_user_id=friend.id, media_type="book", target_id=w_frd.id, friend_id=owner.id)
    assert len(fr_frd_det.items) == 1 and fr_frd_det.items[0].notes == "Recensione amici ok" and len(fr_frd_det.items[0].tags) == 1

    fr_prv_sum = get_friends_section_summary_sync(db_session, current_user_id=friend.id, media_type="book", target_id=w_prv.id)
    assert fr_prv_sum.friends_count == 1 and fr_prv_sum.friends[0].status == "read" and fr_prv_sum.friends[0].average_rating == 8.5
    assert fr_prv_sum.friends[0].last_visible_activity_date is None
    fr_prv_det = get_friend_section_detail_sync(db_session, current_user_id=friend.id, media_type="book", target_id=w_prv.id, friend_id=owner.id)
    assert len(fr_prv_det.items) == 1
    prv_entry = fr_prv_det.items[0]
    assert prv_entry.is_private is True and prv_entry.rating == 8.5
    assert prv_entry.notes is None and prv_entry.display_note == "Recensione privata"
    assert prv_entry.activity_date is None and prv_entry.tags == [] and prv_entry.comments == [] and prv_entry.comments_count == 0

    # Verifica Non amico e SuperUser non amico -> lista vuota al Livello 1 e 403 al Livello 2!
    for u_out in (stranger, admin_nf):
        for w in (w_pub, w_frd, w_prv):
            assert get_friends_section_summary_sync(db_session, current_user_id=u_out.id, media_type="book", target_id=w.id).friends == []
            with pytest.raises(HTTPException) as exc_nf:
                get_friend_section_detail_sync(db_session, current_user_id=u_out.id, media_type="book", target_id=w.id, friend_id=owner.id)
            assert exc_nf.value.status_code == 403

    # Verifica Admin citazioni: testo altrui mascherato "***"
    adm_quotes = [q for q in list_admin_media_quotes_masked(db_session, viewer_user_id=admin_nf.id) if q["media_type"] == "book"]
    assert len(adm_quotes) == 1 and adm_quotes[0]["quote_text"] == "***"

    # TEST CANARINO GLOBALE su tutte le risposte altrui, notifiche, push simulati e log!
    dump_blob = json.dumps(
        {
            "fr_pub": fr_pub_det.model_dump(mode="json"),
            "fr_frd": fr_frd_det.model_dump(mode="json"),
            "fr_prv_sum": fr_prv_sum.model_dump(mode="json"),
            "fr_prv_det": fr_prv_det.model_dump(mode="json"),
            "friend_notifs": [n.model_dump(mode="json") for n in notif_service.list_interactions(db_session, friend)],
            "owner_notifs": [n.model_dump(mode="json") for n in notif_service.list_interactions(db_session, owner)],
            "stranger_notifs": [n.model_dump(mode="json") for n in notif_service.list_interactions(db_session, stranger)],
            "admin_quotes": [{k: str(v) for k, v in q.items()} for q in adm_quotes],
            "pushes": pushed_payloads,
            "logs": caplog.text,
        },
        ensure_ascii=False,
    )
    for canary in (canary_priv_rev, canary_priv_notes, canary_quote):
        assert canary not in dump_blob, f"Canarino trapelato: {canary}"

    # Libro rimosso dalla libreria dall'amico -> scompare subito dalla sezione amici (come Film/Serie TV)
    remove_book_from_library_sync(db_session, user_id=owner.id, work_id=w_pub.id, confirm=True, purge_history=False)
    assert get_friends_section_summary_sync(db_session, current_user_id=friend.id, media_type="book", target_id=w_pub.id).friends == []


def test_block4c2_friends_reviews_constant_query_count_1_vs_25(db_session: Session):
    """Numero di query costante sulla sezione amici unificata Libri tra 1 e 25 amici."""
    viewer = _mk_user(db_session, "viewer_q")
    w, ed = _mk_work(db_session, "Libro Query O1")
    now = datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc)

    f1 = _mk_user(db_session, "fr_q_0")
    _mk_friends(db_session, viewer, f1, "accepted")
    _track(db_session, f1.id, w.id, ed.id, "to_read")
    db_session.commit()
    complete_book_read_sync(db_session, user_id=f1.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 1), rating=8.0, notes="Ok 0"), now_utc=now)

    q1, res1 = _count_queries(db_session, lambda: get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="book", target_id=w.id))
    assert res1.friends_count == 1

    for i in range(1, 25):
        fi = _mk_user(db_session, f"fr_q_{i}")
        _mk_friends(db_session, viewer, fi, "accepted")
        _track(db_session, fi.id, w.id, ed.id, "to_read")
        db_session.commit()
        complete_book_read_sync(db_session, user_id=fi.id, work_id=w.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 1), rating=7.5, notes=f"Ok {i}"), now_utc=now)

    q25, res25 = _count_queries(db_session, lambda: get_friends_section_summary_sync(db_session, current_user_id=viewer.id, media_type="book", target_id=w.id))
    assert res25.friends_count == 25
    assert q1 == q25, f"Query non costanti: 1 amico={q1}, 25 amici={q25}"


def test_block4c2_comments_thread_revocation_deletion_and_merge_redirect(db_session: Session):
    """Notifiche thread, permessi eliminazione, revoca amicizia/privato, eliminazione libro e unione/separazione."""
    owner = _mk_user(db_session, "th_owner")
    b = _mk_user(db_session, "th_b")
    c = _mk_user(db_session, "th_c")
    adm = _mk_user(db_session, "th_adm", is_superuser=True)
    f_ob = _mk_friends(db_session, owner, b, "accepted")
    _mk_friends(db_session, owner, c, "accepted")
    _mk_friends(db_session, b, c, "accepted")

    w1, e1 = _mk_work(db_session, "Opera Uno", cover_url="https://img.ex/w1.jpg")
    w2, e2 = _mk_work(db_session, "Opera Due Canonica", cover_url="https://img.ex/w2.jpg")
    _track(db_session, owner.id, w1.id, e1.id, "to_read")
    db_session.commit()
    now = datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc)
    log = complete_book_read_sync(db_session, user_id=owner.id, work_id=w1.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 1), rating=9.0, notes="Bella", review_visibility="friends_only"), now_utc=now).log
    assert log is not None

    pushes: List[Dict[str, Any]] = []
    with patch("backend.domains.notifications.push_service.notify_users_async", side_effect=lambda _d, uids, **kw: pushes.append({"uids": list(uids), **kw})):
        # B commenta -> notifica owner; doppio tocco identico -> nessuna notifica doppia!
        c_b1 = notif_service.create_interaction(db_session, b, notif_schemas.InteractionCreate(interaction_type="BOOK_REVIEW_COMMENT", reference_id=log.id, content="Grande libro"))
        c_b_dup = notif_service.create_interaction(db_session, b, notif_schemas.InteractionCreate(interaction_type="BOOK_REVIEW_COMMENT", reference_id=log.id, content="Grande libro"))
        assert c_b1.id == c_b_dup.id
        assert len(pushes) == 1 and pushes[0]["uids"] == [owner.id]
        assert f"work_id={w1.id}" in pushes[0]["data"]["route"]

        # C risponde -> owner riceve commento + B riceve BOOK_REVIEW_COMMENT_THREAD!
        c_c = notif_service.create_interaction(db_session, c, notif_schemas.InteractionCreate(interaction_type="BOOK_REVIEW_COMMENT", reference_id=log.id, content="Concordo!"))
        b_notifs = notif_service.list_interactions(db_session, b)
        assert len(b_notifs) == 1
        tn = b_notifs[0]
        assert tn.interaction_type == "BOOK_REVIEW_COMMENT_THREAD"
        assert tn.context_title == "Opera Uno" and tn.book_work_id == w1.id and tn.context_cover_url == "https://img.ex/w1.jpg"

        # Owner commenta su se stesso -> mai notifica a se stesso
        before_owner_cnt = len(notif_service.list_interactions(db_session, owner))
        notif_service.create_interaction(db_session, owner, notif_schemas.InteractionCreate(interaction_type="BOOK_REVIEW_COMMENT", reference_id=log.id, content="Grazie a tutti!"))
        assert len(notif_service.list_interactions(db_session, owner)) == before_owner_cnt

    # 1) Unione Admin w1 -> w2: notifica segue Opera canonica w2 (titolo + copertina + ID)
    merged = merge_book_works(db_session, admin_user_id=adm.id, source_work_id=w1.id, target_work_id=w2.id)
    tn_merged = notif_service.read_interaction(db_session, b, tn.id)
    assert tn_merged.book_work_id == w2.id and tn_merged.context_title == "Opera Due Canonica"
    assert tn_merged.context_cover_url == "https://img.ex/w2.jpg"
    # Revert -> torna a w1
    revert_merge_ledger_entry(db_session, admin_user_id=adm.id, ledger_id=merged.ledger_id)
    tn_rev = notif_service.read_interaction(db_session, b, tn.id)
    assert tn_rev.book_work_id == w1.id and tn_rev.context_title == "Opera Uno"

    # 2) Recensione diventa privata -> notifica resta permanente ma nasconde contesto e dà motivo chiaro
    update_book_log_sync(db_session, user_id=owner.id, log_id=log.id, payload=BookLogUpdateRequest(review_visibility="private"), now_utc=now)
    tn_priv = notif_service.read_interaction(db_session, b, tn.id)
    assert tn_priv.context_title is None and tn_priv.book_work_id is None and tn_priv.context_cover_url is None
    assert tn_priv.context_unavailable_reason is not None

    # 3) Ripristina friends_only ma termina amicizia -> accesso revocato subito
    update_book_log_sync(db_session, user_id=owner.id, log_id=log.id, payload=BookLogUpdateRequest(review_visibility="friends_only"), now_utc=now)
    db_session.delete(f_ob); db_session.commit()
    tn_unfr = notif_service.read_interaction(db_session, b, tn.id)
    assert tn_unfr.context_title is None and tn_unfr.book_work_id is None
    assert tn_unfr.context_unavailable_reason is not None

    # 4) Eliminazione commento: non amico -> 404 (anti-enumerazione); amico terzo -> 403; autore/proprietario -> OK
    with pytest.raises(HTTPException) as exc_del_nf:
        notif_service.delete_review_comment(db_session, b, c_c.id)
    assert exc_del_nf.value.status_code == 404

    _mk_friends(db_session, owner, b, "accepted"); db_session.commit()
    with pytest.raises(HTTPException) as exc_del_fr:
        notif_service.delete_review_comment(db_session, b, c_c.id)
    assert exc_del_fr.value.status_code == 403

    # 5) Eliminazione della recensione: le notifiche restano permanenti con messaggio chiaro, mai 500
    from backend.domains.trackers.book_logs_manage_service import delete_book_log_sync
    delete_book_log_sync(db_session, user_id=owner.id, log_id=log.id, confirm=True, now_utc=now)
    owner_after = notif_service.list_interactions(db_session, owner)
    b_after = notif_service.read_interaction(db_session, b, tn.id)
    assert len(owner_after) >= 1 and all(n.context_title is None for n in owner_after)
    assert all(n.context_unavailable_reason is not None for n in owner_after)
    assert b_after.context_title is None and b_after.book_work_id is None
    assert b_after.context_unavailable_reason is not None

    # 6) Autore elimina il proprio commento -> rimuove anche la notifica thread collegata (`tn`), non quelle altrui
    notif_service.delete_review_comment(db_session, c, c_c.id)
    remaining_b_ids = [n.id for n in notif_service.list_interactions(db_session, b)]
    assert tn.id not in remaining_b_ids and len(remaining_b_ids) == 1


# ============================================================================
# BLOCCO 4C-2 C & D: LISTE MISTE, TAG 3 MEDIA, CONCORRENZA PG17
# ============================================================================

def test_block4c2_mixed_lists_reorder_copy_export_admin_and_merge_revert(db_session: Session):
    """Lista mista TV + Film + Libro (anche non in libreria), riordino, copia, export, Admin e merge/revert."""
    owner = _mk_user(db_session, "ml_owner")
    friend = _mk_user(db_session, "ml_friend")
    stranger = _mk_user(db_session, "ml_stranger")
    adm = _mk_user(db_session, "ml_adm", is_superuser=True)
    _mk_friends(db_session, owner, friend, "accepted")

    tv = TMDBSeries(tmdb_id=501, title="Serie Mista", first_air_date=date(2022, 1, 1))
    mv = TMDBMovie(tmdb_id=601, title="Film Misto", release_date=date(2023, 5, 1))
    db_session.add_all([tv, mv]); db_session.flush()
    w1, _ = _mk_work(db_session, "Libro Misto A")
    w2, _ = _mk_work(db_session, "Libro Misto B")
    db_session.commit()

    # Lista privata + lista condivisa amici
    lst_priv = tracker_service.create_media_list(db_session, owner, MediaListCreate(name="Segreta", description="Top secret", visibility="private"))
    lst_mix = tracker_service.create_media_list(db_session, owner, MediaListCreate(name="Preferiti Misti", description="Tutti e tre", visibility="friends_only"))

    # Aggiunge TV, Film e Libro (non presente in UserBookTracking -> regola Film!) + doppio inserimento no doppioni
    i_tv = asyncio.run(tracker_service.add_item_to_media_list(db_session, owner, lst_mix.id, MediaListItemCreate(media_type="tv", series_tmdb_id=501, sort_order=0)))
    i_mv = asyncio.run(tracker_service.add_item_to_media_list(db_session, owner, lst_mix.id, MediaListItemCreate(media_type="movie", movie_tmdb_id=601, sort_order=1)))
    i_bk = asyncio.run(tracker_service.add_item_to_media_list(db_session, owner, lst_mix.id, MediaListItemCreate(media_type="book", book_work_id=w1.id, sort_order=2)))
    i_bk_dup = asyncio.run(tracker_service.add_item_to_media_list(db_session, owner, lst_mix.id, MediaListItemCreate(media_type="book", book_work_id=w1.id, sort_order=9)))
    assert i_bk.id == i_bk_dup.id and i_bk.book_work_id == w1.id and i_bk.book is not None and i_bk.book.title == "Libro Misto A"

    # Riordino singolo e bulk
    media_lists_service.update_media_list_item_order_sync(db_session, current_user=owner, list_id=lst_mix.id, item_id=i_bk.id, payload=MediaListItemUpdate(sort_order=0))
    reordered = media_lists_service.reorder_media_list_items_sync(db_session, current_user=owner, list_id=lst_mix.id, payload=MediaListReorderRequest(item_ids=[i_bk.id, i_mv.id, i_tv.id]))
    assert [x.media_type for x in reordered.items] == ["book", "movie", "tv"]

    # Copia ed esportazione: amico OK su friends_only, 404 su private; non amico 404 su tutto
    copied = media_lists_service.copy_media_list_sync(db_session, current_user=friend, list_id=lst_mix.id, payload=MediaListCopyRequest(name="Copia Amico"))
    assert len(copied.items) == 3 and {x.media_type for x in copied.items} == {"tv", "movie", "book"}
    exported = media_lists_service.export_media_list_sync(db_session, current_user=friend, list_id=lst_mix.id)
    assert len(exported.items) == 3 and exported.items[0].book_work_id == w1.id

    with pytest.raises(HTTPException) as exc_p:
        media_lists_service.export_media_list_sync(db_session, current_user=friend, list_id=lst_priv.id)
    assert exc_p.value.status_code == 404
    with pytest.raises(HTTPException) as exc_s:
        media_lists_service.copy_media_list_sync(db_session, current_user=stranger, list_id=lst_mix.id)
    assert exc_s.value.status_code == 404

    # Mascheramento Admin liste private altrui
    adm_lists = list_admin_media_lists_masked(db_session, viewer_user_id=adm.id)
    priv_row = next(r for r in adm_lists if r["id"] == lst_priv.id)
    assert priv_row["name"] == "***" and priv_row["description"] == "***"

    # Unione Admin w1 -> w2 e successivo annullamento preservano la lista mista!
    merged = merge_book_works(db_session, admin_user_id=adm.id, source_work_id=w1.id, target_work_id=w2.id)
    after_m = tracker_service.get_media_list(db_session, owner, lst_mix.id)
    bk_m = next(x for x in after_m.items if x.media_type == "book")
    assert bk_m.book_work_id == w2.id and bk_m.book is not None and bk_m.book.title == "Libro Misto B"

    revert_merge_ledger_entry(db_session, admin_user_id=adm.id, ledger_id=merged.ledger_id)
    after_r = tracker_service.get_media_list(db_session, owner, lst_mix.id)
    bk_r = next(x for x in after_r.items if x.media_type == "book")
    assert bk_r.book_work_id == w1.id and bk_r.book is not None and bk_r.book.title == "Libro Misto A"


def test_block4c2_common_tag_across_three_media_privacy_and_constant_queries(db_session: Session):
    """Tag comune a Film + Serie TV + Libri, isolamento recensioni private altrui e query costanti."""
    u1 = _mk_user(db_session, "tag_u1")
    u2 = _mk_user(db_session, "tag_u2")
    t1 = UserCategory(user_id=u1.id, category_name="Capolavori", genre=CategoryGenre.MEDIA_TAG)
    t2 = UserCategory(user_id=u2.id, category_name="Capolavori", genre=CategoryGenre.MEDIA_TAG)
    db_session.add_all([t1, t2]); db_session.flush()

    mv = TMDBMovie(tmdb_id=701, title="Film Tag", release_date=date(2024, 1, 1))
    tv = TMDBSeries(tmdb_id=702, title="Serie Tag", first_air_date=date(2024, 1, 1))
    db_session.add_all([mv, tv]); db_session.flush()
    db_session.add(UserMovieTracking(user_id=u1.id, movie_tmdb_id=701, status="watched"))
    db_session.add(UserSeriesTracking(user_id=u1.id, series_tmdb_id=702, status="completed"))
    mlog = UserMovieLog(user_id=u1.id, movie_tmdb_id=701, rating=9.0, notes="Film super")
    slog = UserSeriesLog(user_id=u1.id, series_tmdb_id=702, rating=9.5, notes="Serie super")
    db_session.add_all([mlog, slog]); db_session.flush()
    review_tag_service.sync_review_tags(db_session, u1.id, [t1.id], movie_log_id=mlog.id, commit=False)
    review_tag_service.sync_review_tags(db_session, u1.id, [t1.id], series_log_id=slog.id, commit=False)

    now = datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc)
    w1, e1 = _mk_work(db_session, "Libro Tag 1")
    _track(db_session, u1.id, w1.id, e1.id, "to_read")
    _track(db_session, u2.id, w1.id, e1.id, "to_read")
    db_session.commit()
    complete_book_read_sync(db_session, user_id=u1.id, work_id=w1.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 1), rating=8.5, notes="Libro super", tag_ids=[t1.id]), now_utc=now)
    # u2 ha una recensione PRIVATA con il proprio tag -> u1 non deve vederla né dedurla!
    complete_book_read_sync(db_session, user_id=u2.id, work_id=w1.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 1), rating=7.0, notes="CANARY_U2_TAG_PRIV", review_visibility="private", tag_ids=[t2.id]), now_utc=now)

    db_session.refresh(u1); t1_id = t1.id
    q_small, res_small = _count_queries(db_session, lambda: tag_reviews_service.get_grouped_reviews_for_tag(db_session, u1, t1_id))
    assert len(res_small.movie_groups) == 1 and len(res_small.series_groups) == 1 and len(res_small.book_groups) == 1
    assert res_small.total_reviews_count == 3
    assert "CANARY_U2_TAG_PRIV" not in res_small.model_dump_json()

    # u1 non può aprire il tag di u2 (404)
    with pytest.raises(HTTPException) as exc_tag:
        tag_reviews_service.get_grouped_reviews_for_tag(db_session, u1, t2.id)
    assert exc_tag.value.status_code == 404

    # Aggiunge altri 14 libri con lo stesso tag -> numero query DEVE restare identico!
    for idx in range(2, 16):
        wi, ei = _mk_work(db_session, f"Libro Tag {idx}")
        _track(db_session, u1.id, wi.id, ei.id, "to_read")
        db_session.commit()
        complete_book_read_sync(db_session, user_id=u1.id, work_id=wi.id, payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 1), rating=8.0, notes=f"Ok {idx}", tag_ids=[t1.id]), now_utc=now)

    db_session.refresh(u1)
    q_big, res_big = _count_queries(db_session, lambda: tag_reviews_service.get_grouped_reviews_for_tag(db_session, u1, t1_id))
    assert len(res_big.book_groups) == 15 and res_big.total_reviews_count == 17
    assert q_small == q_big, f"Query tag non costanti: 1 libro={q_small}, 15 libri={q_big}"


def test_block4c2_pg17_concurrent_double_tap_comments_and_lists():
    """
    Su PostgreSQL 17 (`test-smart`):
    - doppio tocco concorrente su commento recensione libro (6 thread -> 1 solo commento, 0 duplicati);
    - doppio tocco concorrente su aggiunta libro a lista personale (6 thread -> 1 solo elemento, 0 errori).
    Pulizia completa nel `finally` (0 righe Libri, 0 commenti/notifiche/liste di prova residui).
    """
    if os.getenv("APP_ENV") != "test":
        pytest.skip("Richiede APP_ENV=test con PostgreSQL 17 (test-smart).")

    work_id: int | None = None
    list_id: int | None = None
    log_id: int | None = None
    created_friendship_id: int | None = None
    try:
        setup_db = PgSessionLocal()
        try:
            users = list(setup_db.execute(select(User).where(User.deleted_at.is_(None)).order_by(User.id.asc()).limit(2)).scalars().all())
            assert len(users) >= 2
            u1, u2 = users[0], users[1]
            u1_id, u2_id = int(u1.id), int(u2.id)

            existing_fr = setup_db.execute(
                select(Friendship).where(
                    ((Friendship.requester_id == u1_id) & (Friendship.addressee_id == u2_id))
                    | ((Friendship.requester_id == u2_id) & (Friendship.addressee_id == u1_id))
                )
            ).scalar_one_or_none()
            if existing_fr is None:
                fr = Friendship(requester_id=u1_id, addressee_id=u2_id, status="accepted")
                setup_db.add(fr); setup_db.flush()
                created_friendship_id = int(fr.id)

            w, ed = _mk_work(setup_db, "PG17 4C2 Concurrency Book")
            work_id = int(w.id)
            _track(setup_db, u1_id, work_id, ed.id, "to_read")
            ml = MediaList(user_id=u1_id, name="PG17 Temp List 4C2")
            setup_db.add(ml); setup_db.flush()
            list_id = int(ml.id)
            setup_db.commit()

            log = complete_book_read_sync(
                setup_db, user_id=u1_id, work_id=work_id,
                payload=BookReadCompleteRequest(finished_rome_date=date(2026, 10, 1), rating=8.5, notes="Rec PG17", review_visibility="friends_only"),
                now_utc=datetime(2026, 10, 10, 12, 0, tzinfo=timezone.utc),
            ).log
            assert log is not None
            log_id = int(log.id)
        finally:
            setup_db.close()

        # 1) 6 thread concorrenti sullo stesso commento libro (nessun push reale!)
        def _post_comment(_idx: int) -> int:
            s = PgSessionLocal()
            try:
                actor = s.get(User, u2_id)
                assert actor is not None
                res = notif_service.create_interaction(
                    s, actor,
                    notif_schemas.InteractionCreate(
                        interaction_type="BOOK_REVIEW_COMMENT",
                        reference_id=log_id,
                        content="Doppio tocco commento PG17",
                    ),
                )
                return res.id
            finally:
                s.close()

        with patch("backend.domains.notifications.push_service.notify_users_async"):
            with ThreadPoolExecutor(max_workers=6) as ex:
                comment_ids = list(ex.map(_post_comment, range(6)))
        assert len(set(comment_ids)) == 1, f"Atteso 1 solo commento, trovati: {set(comment_ids)}"

        # 2) 6 thread concorrenti sull'aggiunta dello stesso libro alla lista
        def _add_to_list(_idx: int) -> int:
            s = PgSessionLocal()
            try:
                actor = s.get(User, u1_id)
                lst_obj = s.get(MediaList, list_id)
                assert actor is not None and lst_obj is not None
                res = media_lists_service.add_book_work_to_media_list_sync(
                    s, current_user=actor, lst=lst_obj, raw_work_id=work_id, sort_order=0
                )
                return res.id
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=6) as ex:
            item_ids = list(ex.map(_add_to_list, range(6)))
        assert len(set(item_ids)) == 1, f"Atteso 1 solo elemento lista, trovati: {set(item_ids)}"
    finally:
        clean = PgSessionLocal()
        try:
            if log_id is not None:
                clean.query(Interaction).filter(
                    Interaction.reference_id == log_id,
                    Interaction.interaction_type.in_(["BOOK_REVIEW_COMMENT", "BOOK_REVIEW_COMMENT_THREAD", "BOOK_REVIEW_MENTION"]),
                ).delete(synchronize_session=False)
            if list_id is not None:
                clean.query(MediaListItem).filter(MediaListItem.list_id == list_id).delete(synchronize_session=False)
                clean.query(MediaList).filter(MediaList.id == list_id).delete(synchronize_session=False)
            if work_id is not None:
                clean.query(UserBookLog).filter(UserBookLog.work_id == work_id).delete(synchronize_session=False)
                clean.query(UserBookTracking).filter(UserBookTracking.work_id == work_id).delete(synchronize_session=False)
                clean.query(BookEdition).filter(BookEdition.work_id == work_id).delete(synchronize_session=False)
                clean.query(BookWork).filter(BookWork.id == work_id).delete(synchronize_session=False)
            if created_friendship_id is not None:
                clean.query(Friendship).filter(Friendship.id == created_friendship_id).delete(synchronize_session=False)
            clean.commit()
        finally:
            clean.close()
