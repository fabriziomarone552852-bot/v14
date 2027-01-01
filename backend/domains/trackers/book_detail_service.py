"""
Servizio di dettaglio Opera (`GET /trackers/books/{work_id}`, v15.10.0 Blocco 4A).
Risoluzione canonica e paginazione sessioni a cursore delegate (e re-esportate)
da `book_sessions_cursor_service.py`.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Dict, List, Optional

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.domains.trackers.book_author_identity import canonicalize_authors_list
from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_enrichment_rules import SOURCE_LABELS
from backend.domains.trackers.book_enrichment_service import get_cached_enrichment_sources_ram
from backend.domains.trackers.book_genre_taxonomy import normalize_genres_string
from backend.domains.trackers.book_models import (
    BookQuote,
    UserBookLog,
    UserBookTracking,
)
from backend.domains.trackers.book_read_schemas import (
    BookAbandonedAttemptItem,
    BookEditionDetailItem,
    BookLogDetailItem,
    BookOwnershipItem,
    BookQuoteDetailItem,
    BookSourceUsedItem,
    BookSummarySagaBrief,
    BookTrackingDetailState,
    BookWorkDetailResponse,
)
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_sessions_cursor_service import (
    get_book_sessions_page_sync,
    resolve_canonical_work_sync,
)
from backend.domains.trackers.book_work_models import (
    BookAbandonedAttempt,
    BookEdition,
)
from backend.domains.trackers.comments_loader import load_review_comments_map
from backend.domains.trackers.friends_section_schemas import FriendMediaCommentItem
from backend.domains.trackers.media_ownership_models import UserMediaOwnership
from backend.domains.trackers.review_tag_service import get_tags_map_for_book_logs

__all__ = [
    "get_book_sessions_page_sync",
    "get_book_work_detail_sync",
    "resolve_canonical_work_sync",
]


def _format_position(pos: Optional[Decimal], label: Optional[str]) -> Optional[str]:
    if label and label.strip():
        return label.strip()
    if pos is None:
        return None
    val = format(Decimal(pos).normalize(), "f")
    return val.rstrip("0").rstrip(".") if "." in val else val


def get_book_work_detail_sync(
    db: Session,
    *,
    user_id: int,
    work_id: int,
) -> BookWorkDetailResponse:
    """Scheda completa di un'Opera: funziona anche fuori libreria, segue redirect unioni e isola `user_id`."""
    work, redirected_from = resolve_canonical_work_sync(db, work_id)
    cid = work.id

    editions = list(
        db.execute(
            select(BookEdition)
            .where(BookEdition.work_id == cid)
            .order_by(desc(BookEdition.is_default_italian), BookEdition.id.asc())
        ).scalars().all()
    )
    editions_by_id: Dict[int, BookEdition] = {e.id: e for e in editions}

    saga_rows = db.execute(
        select(BookSaga.id, BookSaga.name, BookWorkSaga.position, BookWorkSaga.position_label)
        .join(BookWorkSaga, BookWorkSaga.saga_id == BookSaga.id)
        .where(BookWorkSaga.work_id == cid)
        .order_by(BookSaga.id.asc(), BookWorkSaga.position.asc())
    ).all()
    sagas = [
        BookSummarySagaBrief(saga_id=int(sid), saga_name=str(sname), position=_format_position(spos, slbl))
        for sid, sname, spos, slbl in saga_rows
    ]

    tracking = db.execute(
        select(UserBookTracking).where(
            UserBookTracking.user_id == user_id,
            UserBookTracking.work_id == cid,
        )
    ).scalar_one_or_none()

    logs = list(
        db.execute(
            select(UserBookLog)
            .where(UserBookLog.user_id == user_id, UserBookLog.work_id == cid)
            .order_by(desc(UserBookLog.finished_rome_date), desc(UserBookLog.id))
        ).scalars().all()
    )
    log_ids = [lg.id for lg in logs]
    tags_by_log = get_tags_map_for_book_logs(db, log_ids) if log_ids else {}
    comments_by_log = (
        load_review_comments_map(
            db, "BOOK_REVIEW_COMMENT", log_ids, stringify_ids_and_dates=True
        )
        if log_ids
        else {}
    )

    abandoned = list(
        db.execute(
            select(BookAbandonedAttempt)
            .where(BookAbandonedAttempt.user_id == user_id, BookAbandonedAttempt.work_id == cid)
            .order_by(desc(BookAbandonedAttempt.cycle_number), desc(BookAbandonedAttempt.id))
        ).scalars().all()
    )

    quotes = list(
        db.execute(
            select(BookQuote)
            .where(BookQuote.user_id == user_id, BookQuote.work_id == cid)
            .order_by(desc(BookQuote.created_at), desc(BookQuote.id))
        ).scalars().all()
    )

    ownerships = list(
        db.execute(
            select(UserMediaOwnership)
            .where(
                UserMediaOwnership.user_id == user_id,
                UserMediaOwnership.media_type == "book",
                UserMediaOwnership.book_work_id == cid,
            )
            .order_by(UserMediaOwnership.owned_format.asc(), UserMediaOwnership.id.asc())
        ).scalars().all()
    )

    sessions_page = get_book_sessions_page_sync(
        db, user_id=user_id, work_id=cid, cursor=None, limit=30, canonical_work_id=cid
    )

    chosen_ed = editions_by_id.get(tracking.edition_id) if (tracking and tracking.edition_id) else (editions[0] if editions else None)
    fb_it_ed = next(
        (
            e
            for e in editions
            if (chosen_ed is None or e.id != chosen_ed.id)
            and (e.language or "").lower().startswith("it")
            and e.cover_url
            and e.cover_source in ("apple_books", "open_library", "manual")
        ),
        None,
    ) or next(
        (
            e
            for e in editions
            if (chosen_ed is None or e.id != chosen_ed.id)
            and e.cover_url
            and e.cover_source in ("apple_books", "open_library", "manual")
        ),
        None,
    )
    work_cover, work_cover_src = resolve_book_cover(
        custom_poster_path=tracking.custom_poster_path if tracking else None,
        edition_cover_url=chosen_ed.cover_url if chosen_ed else None,
        edition_cover_source=chosen_ed.cover_source if chosen_ed else None,
        edition_openlibrary_cover_id=chosen_ed.openlibrary_cover_id if chosen_ed else None,
        edition_openlibrary_edition_key=chosen_ed.openlibrary_edition_key if chosen_ed else None,
        work_default_cover_url=work.default_cover_url,
        work_cover_source=work.cover_source,
        edition_google_books_id=chosen_ed.google_books_id if chosen_ed else None,
        fallback_italian_cover_url=fb_it_ed.cover_url if fb_it_ed else None,
        fallback_italian_cover_source=fb_it_ed.cover_source if fb_it_ed else None,
    )

    ed_items: List[BookEditionDetailItem] = []
    has_google_id = False
    for ed in editions:
        if ed.google_books_id:
            has_google_id = True
        ed_cov, ed_cov_src = resolve_book_cover(
            edition_cover_url=ed.cover_url,
            edition_cover_source=ed.cover_source,
            edition_openlibrary_cover_id=ed.openlibrary_cover_id,
            edition_openlibrary_edition_key=ed.openlibrary_edition_key,
            work_default_cover_url=work.default_cover_url,
            work_cover_source=work.cover_source,
            edition_google_books_id=ed.google_books_id,
            fallback_italian_cover_url=fb_it_ed.cover_url if (fb_it_ed and fb_it_ed.id != ed.id) else None,
            fallback_italian_cover_source=fb_it_ed.cover_source if (fb_it_ed and fb_it_ed.id != ed.id) else None,
        )
        ed_items.append(
            BookEditionDetailItem(
                id=ed.id,
                work_id=ed.work_id,
                title=ed.title,
                subtitle=ed.subtitle,
                authors=canonicalize_authors_list(str(a) for a in (ed.authors or work.authors or []) if str(a).strip()),
                publisher=ed.publisher,
                published_date=ed.published_date,
                published_year=ed.published_year,
                language=ed.language,
                format=ed.format,
                binding_detail=ed.binding_detail,
                page_count=ed.page_count,
                audio_duration_minutes=ed.audio_duration_minutes,
                isbn_10=ed.isbn_10,
                isbn_13=ed.isbn_13,
                cover_url=ed_cov,
                cover_source=ed_cov_src,
                source=ed.source,
                source_url=ed.source_url,
                apple_track_id=ed.apple_track_id,
                google_books_id=ed.google_books_id,
                openlibrary_edition_key=ed.openlibrary_edition_key,
                is_default_italian=bool(ed.is_default_italian),
            )
        )

    tracking_state: Optional[BookTrackingDetailState] = None
    if tracking is not None:
        ed_pages = chosen_ed.page_count if chosen_ed else None
        ed_mins = chosen_ed.audio_duration_minutes if chosen_ed else None
        tracking_state = BookTrackingDetailState(
            tracking_id=tracking.id,
            work_id=cid,
            edition_id=tracking.edition_id,
            status=tracking.status,
            preferred_format=tracking.preferred_format,
            is_rereading=bool(tracking.is_rereading),
            current_cycle_number=int(tracking.current_cycle_number or 1),
            progress_unit=tracking.progress_unit or "pages",
            current_page=int(tracking.current_page or 0),
            progress_percent=float(tracking.progress_percent or 0.0),
            current_minutes=int(tracking.current_minutes or 0),
            effective_total_pages=tracking.total_pages_override or ed_pages,
            effective_total_minutes=tracking.total_minutes_override or ed_mins,
            total_pages_override=tracking.total_pages_override,
            total_minutes_override=tracking.total_minutes_override,
            personal_italy_release_date=tracking.personal_italy_release_date,
            current_segment_number=int(tracking.current_segment_number or 1),
            segment_start_page=int(tracking.segment_start_page or 0),
            segment_start_minutes=int(tracking.segment_start_minutes or 0),
            prior_segments_unlogged_pages=int(tracking.prior_segments_unlogged_pages or 0),
            prior_segments_unlogged_audio_minutes=int(tracking.prior_segments_unlogged_audio_minutes or 0),
            started_at=tracking.started_at,
            started_rome_date=tracking.started_rome_date,
            dropped_rome_date=tracking.dropped_rome_date,
            dropped_unlogged_pages=int(tracking.dropped_unlogged_pages or 0),
            dropped_unlogged_audio_minutes=int(tracking.dropped_unlogged_audio_minutes or 0),
            obtained_at=tracking.obtained_at,
            custom_poster_path=tracking.custom_poster_path,
            custom_backdrop_path=tracking.custom_backdrop_path,
            added_at=tracking.added_at,
            updated_at=tracking.updated_at,
        )

    log_items = [
        BookLogDetailItem(
            id=lg.id,
            work_id=cid,
            edition_id=lg.edition_id,
            cycle_number=int(lg.cycle_number or 1),
            reading_format=lg.reading_format,
            rating=lg.rating,
            notes=lg.notes,
            review_visibility=lg.review_visibility or "friends_only",
            started_rome_date=lg.started_rome_date,
            finished_rome_date=lg.finished_rome_date,
            finished_year=lg.finished_year,
            finished_date_precision=lg.finished_date_precision or "day",
            has_reading_sessions=bool(lg.has_reading_sessions),
            residual_pages=int(lg.residual_pages or 0),
            residual_audio_minutes=int(lg.residual_audio_minutes or 0),
            created_at=lg.created_at,
            updated_at=lg.updated_at,
            tags=tags_by_log.get(lg.id, []),
            comments=[FriendMediaCommentItem(**c) for c in comments_by_log.get(lg.id, [])],
        )
        for lg in logs
    ]

    sources_map: Dict[str, BookSourceUsedItem] = {}
    for cached_src in get_cached_enrichment_sources_ram(cid) or []:
        s_code = str(cached_src.get("source") or "").strip().lower()
        if s_code and s_code != "manual":
            sources_map[s_code] = BookSourceUsedItem(
                source=s_code,
                label=str(cached_src.get("label") or SOURCE_LABELS.get(s_code, s_code)),
                url=cached_src.get("url"),
            )
    for ed in editions:
        s_code = (ed.source or "").strip().lower()
        if s_code and s_code != "manual":
            if s_code not in sources_map or (not sources_map[s_code].url and ed.source_url):
                sources_map[s_code] = BookSourceUsedItem(
                    source=s_code,
                    label=SOURCE_LABELS.get(s_code, s_code),
                    url=ed.source_url,
                )
    for extra_src in (work.overview_source, work.cover_source):
        s_code = (extra_src or "").strip().lower()
        if s_code and s_code != "manual" and s_code not in sources_map:
            sources_map[s_code] = BookSourceUsedItem(
                source=s_code,
                label=SOURCE_LABELS.get(s_code, s_code),
                url=None,
            )

    # Voto fonte solo se presente e proveniente da fonte consentita dai termini (MAI Google Books)
    allowed_rating_source: Optional[str] = None
    allowed_avg_rating: Optional[float] = None
    if work.average_rating is not None and float(work.average_rating) > 0:
        for ed in editions:
            if ed.source in ("apple_books", "open_library"):
                allowed_rating_source = SOURCE_LABELS.get(ed.source, ed.source)
                allowed_avg_rating = float(work.average_rating)
                break

    return BookWorkDetailResponse(
        work_id=cid,
        requested_work_id=work_id,
        redirected_from_work_id=redirected_from,
        canonical_title=work.canonical_title,
        subtitle=work.subtitle,
        original_title=work.original_title,
        authors=canonicalize_authors_list(str(a) for a in (work.authors or []) if str(a).strip()),
        overview=work.overview if work.overview_source != "google_books" else None,
        overview_source=work.overview_source if work.overview_source != "google_books" else None,
        google_overview_available=(not work.overview) and has_google_id,
        genres=normalize_genres_string(work.genres),
        first_published_year=work.first_published_year,
        italy_release_date=work.italy_release_date,
        cover_url=work_cover,
        cover_source=work_cover_src,
        average_rating=allowed_avg_rating,
        average_rating_source=allowed_rating_source,
        sources_used=list(sources_map.values()),
        editions=ed_items,
        sagas=sagas,
        in_user_library=tracking is not None,
        tracking=tracking_state,
        logs=log_items,
        abandoned_attempts=[BookAbandonedAttemptItem.model_validate(a) for a in abandoned],
        quotes=[BookQuoteDetailItem.model_validate(q) for q in quotes],
        ownerships=[BookOwnershipItem.model_validate(o) for o in ownerships],
        sessions_page=sessions_page,
    )
