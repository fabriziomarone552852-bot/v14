"""
Helper DB sincroni per l'inserimento Opera + Edizione + Tracking utente (v15.10.0 Blocco 2A):
- lock advisory su PostgreSQL
- creazione `BookWork` / `BookEdition` con strip ToS Google §5e e troncamento `SQL_ASCII`
- upsert `UserBookTracking` e creazione idempotente di `BookWorkMergeProposal`.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.domains.trackers.book_author_identity import canonicalize_authors_list
from backend.domains.trackers.book_cover_utils import sanitize_persisted_cover_url
from backend.domains.trackers.book_genre_taxonomy import normalize_genres_string
from backend.domains.trackers.book_models import (
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_saga_models import BookWorkMergeProposal
from backend.domains.trackers.book_text_utils import utf8_safe_truncate
from backend.domains.trackers.book_work_models import BookAbandonedAttempt, BookEdition, BookWork
from backend.domains.trackers.book_work_schemas import (
    BookWorkAddRequest,
    BookWorkExternalInput,
)


def resolve_active_work_db(db: Session, work_id: int) -> Optional[BookWork]:
    seen: set[int] = set()
    cur = db.get(BookWork, work_id)
    while cur is not None and cur.merged_into_work_id is not None and cur.id not in seen:
        seen.add(cur.id)
        nxt = db.get(BookWork, cur.merged_into_work_id)
        if nxt is None:
            break
        cur = nxt
    return cur


def acquire_pg_advisory_lock(db: Session, lock_key: str) -> None:
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"vita_book:{lock_key}"})


def ensure_merge_proposal_sync(
    db: Session,
    work_id_a: int,
    work_id_b: int,
    reason: str,
) -> bool:
    if work_id_a == work_id_b:
        return False
    left_id, right_id = (work_id_a, work_id_b) if work_id_a < work_id_b else (work_id_b, work_id_a)
    existing = db.execute(
        select(BookWorkMergeProposal).where(
            BookWorkMergeProposal.left_work_id == left_id,
            BookWorkMergeProposal.right_work_id == right_id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return False
    try:
        with db.begin_nested():
            db.add(
                BookWorkMergeProposal(
                    left_work_id=left_id,
                    right_work_id=right_id,
                    match_reason=utf8_safe_truncate(reason, 80) or "same_title_author",
                    status="pending",
                )
            )
            db.flush()
        return True
    except IntegrityError:
        return False


def find_edition_by_source_id(db: Session, ext: BookWorkExternalInput) -> Optional[BookEdition]:
    checks = [
        (BookEdition.google_books_id, ext.google_books_id),
        (BookEdition.apple_track_id, ext.apple_track_id),
        (BookEdition.openlibrary_edition_key, ext.openlibrary_edition_key),
        (BookEdition.goodreads_book_id, ext.goodreads_book_id),
        (BookEdition.storygraph_book_uid, ext.storygraph_book_uid),
    ]
    for col, val in checks:
        if val and val.strip():
            found = db.execute(select(BookEdition).where(col == val.strip())).scalar_one_or_none()
            if found is not None:
                return found
    return None


def find_same_title_author_works(
    db: Session,
    norm_title: str,
    primary_author_norm: Optional[str],
) -> List[BookWork]:
    if not norm_title or not primary_author_norm:
        return []
    return list(
        db.execute(
            select(BookWork).where(
                BookWork.merged_into_work_id.is_(None),
                BookWork.normalized_title == norm_title,
                BookWork.primary_author_norm == primary_author_norm,
            )
        ).scalars().all()
    )


def create_work_from_external(
    db: Session,
    current_user_id: int,
    ext: BookWorkExternalInput,
    norm_title: str,
    primary_author_norm: Optional[str],
) -> BookWork:
    src = (ext.source or "manual").strip().lower()
    clean_authors = [utf8_safe_truncate(a, 150) or "" for a in canonicalize_authors_list(ext.authors) if a]
    authors_text = utf8_safe_truncate(", ".join(clean_authors), 500) if clean_authors else None

    # Google Books ToS §5e: MAI salvare trama, copertina o voto medio Google nel DB
    persisted_overview: Optional[str] = None if src == "google_books" else ext.overview
    persisted_overview_source: Optional[str] = (
        None if (src == "google_books" or not persisted_overview) else utf8_safe_truncate(src, 32)
    )
    if (
        not persisted_overview
        and ext.fallback_overview
        and ext.fallback_overview.strip()
        and (ext.fallback_overview_source or "").strip().lower() not in ("", "google_books")
    ):
        persisted_overview = ext.fallback_overview.strip()
        persisted_overview_source = utf8_safe_truncate(ext.fallback_overview_source.strip().lower(), 32)

    persisted_cover, persisted_cover_src = sanitize_persisted_cover_url(
        ext.cover_url,
        src,
        openlibrary_cover_id=ext.openlibrary_cover_id,
        openlibrary_edition_key=ext.openlibrary_edition_key,
    )
    if not persisted_cover and ext.fallback_cover_url:
        fb_src = (ext.fallback_cover_source or "").strip().lower()
        if fb_src and fb_src != "google_books":
            persisted_cover, persisted_cover_src = sanitize_persisted_cover_url(
                ext.fallback_cover_url,
                fb_src,
            )
    persisted_rating = None if src == "google_books" else ext.average_rating

    work = BookWork(
        canonical_title=utf8_safe_truncate(ext.title.strip(), 300) or "Senza titolo",
        subtitle=utf8_safe_truncate(ext.subtitle.strip(), 300) if ext.subtitle and ext.subtitle.strip() else None,
        original_title=(
            utf8_safe_truncate(ext.original_title.strip(), 300)
            if ext.original_title and ext.original_title.strip()
            else None
        ),
        normalized_title=norm_title or "senza titolo",
        authors=clean_authors,
        authors_text=authors_text,
        primary_author_norm=primary_author_norm,
        overview=persisted_overview,
        overview_source=persisted_overview_source,
        genres=utf8_safe_truncate(normalize_genres_string(ext.genres), 255) if ext.genres and ext.genres.strip() else None,
        # Anno prima pubblicazione dell'Opera: solo da fonti che espongono l'anno dell'Opera (OL/manuale),
        # mai l'anno di ristampa di un'edizione Apple/Google (l'edizione conserva il proprio `published_year`).
        first_published_year=ext.published_year if src in ("open_library", "manual") else None,
        italy_release_date=ext.italy_release_date,
        default_cover_url=utf8_safe_truncate(persisted_cover, 500),
        cover_source=utf8_safe_truncate(persisted_cover_src, 32),
        average_rating=persisted_rating,
        openlibrary_work_id=utf8_safe_truncate(ext.openlibrary_work_id.strip(), 64) if ext.openlibrary_work_id else None,
        created_by_user_id=current_user_id,
    )
    db.add(work)
    db.flush()
    return work


def create_edition_from_external(
    db: Session,
    current_user_id: int,
    work_id: int,
    ext: BookWorkExternalInput,
    valid_10: Optional[str],
    valid_13: Optional[str],
) -> BookEdition:
    src = (ext.source or "manual").strip().lower()
    clean_authors = [utf8_safe_truncate(a, 150) or "" for a in canonicalize_authors_list(ext.authors) if a]
    persisted_cover, persisted_cover_src = sanitize_persisted_cover_url(
        ext.cover_url,
        src,
        openlibrary_cover_id=ext.openlibrary_cover_id,
        openlibrary_edition_key=ext.openlibrary_edition_key,
    )
    if src == "google_books" and persisted_cover_src is None and ext.cover_source in ("google_books_runtime", "google_books_no_cover"):
        persisted_cover_src = ext.cover_source
    lang = utf8_safe_truncate(ext.language.strip().lower(), 16) if ext.language and ext.language.strip() else None

    edition = BookEdition(
        work_id=work_id,
        title=utf8_safe_truncate(ext.title.strip(), 300) or "Senza titolo",
        subtitle=utf8_safe_truncate(ext.subtitle.strip(), 300) if ext.subtitle and ext.subtitle.strip() else None,
        authors=clean_authors or None,
        publisher=utf8_safe_truncate(ext.publisher.strip(), 255) if ext.publisher and ext.publisher.strip() else None,
        published_date=utf8_safe_truncate(ext.published_date.strip(), 32) if ext.published_date else None,
        published_year=ext.published_year,
        language=lang,
        format=ext.format,
        binding_detail=ext.binding_detail,
        page_count=ext.page_count,
        audio_duration_minutes=ext.audio_duration_minutes,
        isbn_10=valid_10,
        isbn_13=valid_13,
        cover_url=utf8_safe_truncate(persisted_cover, 500),
        cover_source=utf8_safe_truncate(persisted_cover_src, 32),
        openlibrary_cover_id=ext.openlibrary_cover_id if src != "google_books" else None,
        source=utf8_safe_truncate(src, 32) or "manual",
        source_url=utf8_safe_truncate(ext.source_url.strip(), 500) if ext.source_url and ext.source_url.strip() else None,
        apple_track_id=utf8_safe_truncate(ext.apple_track_id.strip(), 64) if ext.apple_track_id else None,
        google_books_id=utf8_safe_truncate(ext.google_books_id.strip(), 64) if ext.google_books_id else None,
        openlibrary_edition_key=(
            utf8_safe_truncate(ext.openlibrary_edition_key.strip(), 64) if ext.openlibrary_edition_key else None
        ),
        goodreads_book_id=utf8_safe_truncate(ext.goodreads_book_id.strip(), 64) if ext.goodreads_book_id else None,
        storygraph_book_uid=utf8_safe_truncate(ext.storygraph_book_uid.strip(), 64) if ext.storygraph_book_uid else None,
        is_default_italian=bool(lang and lang.startswith("it")),
        created_by_user_id=current_user_id,
    )
    db.add(edition)
    db.flush()
    return edition


def get_user_work_history_summary_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
) -> tuple[int, int]:
    """Restituisce `(max_existing_cycle, previous_reads_count)` su letture, sessioni e tentativi abbandonati."""
    m_log, cnt_log = db.execute(
        select(
            func.coalesce(func.max(UserBookLog.cycle_number), 0),
            func.count(UserBookLog.id),
        ).where(UserBookLog.user_id == user_id, UserBookLog.work_id == work_id)
    ).one()
    m_sess = db.execute(
        select(func.coalesce(func.max(UserBookReadingSession.cycle_number), 0)).where(
            UserBookReadingSession.user_id == user_id, UserBookReadingSession.work_id == work_id
        )
    ).scalar_one()
    m_ab = db.execute(
        select(func.coalesce(func.max(BookAbandonedAttempt.cycle_number), 0)).where(
            BookAbandonedAttempt.user_id == user_id, BookAbandonedAttempt.work_id == work_id
        )
    ).scalar_one()
    max_cycle = max(int(m_log or 0), int(m_sess or 0), int(m_ab or 0))
    return max_cycle, int(cnt_log or 0)


def upsert_user_tracking_sync(
    db: Session,
    current_user_id: int,
    work: BookWork,
    edition: Optional[BookEdition],
    payload: BookWorkAddRequest,
) -> tuple[UserBookTracking, int]:
    tracking = db.execute(
        select(UserBookTracking).where(
            UserBookTracking.user_id == current_user_id,
            UserBookTracking.work_id == work.id,
        )
    ).scalar_one_or_none()

    now_utc = datetime.now(timezone.utc)
    pref_fmt = payload.preferred_format or (edition.format if edition else "paper")
    eff_pages = payload.total_pages_override or (edition.page_count if edition else None)
    unit = "minutes" if pref_fmt == "audiobook" else ("pages" if eff_pages else "percent")
    max_prev_cycle, prev_reads_count = get_user_work_history_summary_sync(
        db, user_id=current_user_id, work_id=work.id
    )

    if tracking is None:
        # Se il libro era stato rimosso e riaggiunto, parte sempre da un ciclo nuovo > tutti i cicli esistenti
        new_cycle = (max_prev_cycle + 1) if max_prev_cycle > 0 else 1
        tracking = UserBookTracking(
            user_id=current_user_id,
            book_id=None,
            work_id=work.id,
            edition_id=edition.id if edition else None,
            status=payload.status,
            current_cycle_number=new_cycle,
            is_rereading=bool(payload.status == "reading" and prev_reads_count > 0),
            preferred_format=pref_fmt,
            progress_unit=unit,
            total_pages_override=payload.total_pages_override,
            total_minutes_override=payload.total_minutes_override,
            current_page=eff_pages if (payload.status == "read" and eff_pages) else 0,
            progress_percent=100.0 if payload.status == "read" else 0.0,
            started_at=now_utc if payload.status == "reading" else None,
            obtained_at=payload.obtained_at or (now_utc if payload.is_obtained else None),
        )
        try:
            with db.begin_nested():
                db.add(tracking)
                db.flush()
        except IntegrityError:
            tracking = db.execute(
                select(UserBookTracking).where(
                    UserBookTracking.user_id == current_user_id,
                    UserBookTracking.work_id == work.id,
                )
            ).scalar_one()
    else:
        tracking.status = payload.status
        if edition is not None:
            tracking.edition_id = edition.id
        if payload.preferred_format is not None:
            tracking.preferred_format = payload.preferred_format
        if payload.total_pages_override is not None:
            tracking.total_pages_override = payload.total_pages_override
        if payload.total_minutes_override is not None:
            tracking.total_minutes_override = payload.total_minutes_override
        if payload.status == "reading" and tracking.started_at is None:
            tracking.started_at = now_utc
        db.flush()
    return tracking, prev_reads_count
