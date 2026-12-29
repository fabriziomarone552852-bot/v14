"""
On-demand loader for `GET /trackers/tags/{tag_id}/reviews` (`v15.9.13`).
Keeps review bodies (`notes`) out of catalog summaries while serving grouped
Movie and TV Series reviews for a clicked media tag in O(1) SQL queries.
"""
from __future__ import annotations

from collections import OrderedDict
from datetime import date, datetime
from typing import Dict, List, Optional

from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.domains.categories.models import CategoryGenre, UserCategory
from backend.domains.trackers import review_tag_service
from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_models import UserBookLog, UserBookTracking
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.trackers.models import (
    TMDBMovie,
    TMDBSeries,
    TrackerReviewTag,
    UserMovieLog,
    UserMovieTracking,
    UserSeriesLog,
    UserSeriesTracking,
    UserTVPlatform,
)
from backend.domains.trackers.schemas import TrackerReviewTagItem
from backend.domains.trackers.stats_period_utils import ensure_utc
from backend.domains.users.models import User


class MediaTagReviewEntryResponse(BaseModel):
    log_id: int
    rating: Optional[float] = None
    notes: str = ""
    updated_at: Optional[datetime] = None
    review_visibility: str = "friends_only"
    viewing_platform_name: Optional[str] = None
    tags: List[TrackerReviewTagItem] = Field(default_factory=list)


class MediaTagTitleGroupResponse(BaseModel):
    media_type: str  # 'movie' | 'tv' | 'book'
    tmdb_id: int = 0
    work_id: Optional[int] = None
    title: str
    year: Optional[str] = None
    poster_path: Optional[str] = None
    custom_poster_path: Optional[str] = None
    status: Optional[str] = None
    tmdb_status: Optional[str] = None
    reviews: List[MediaTagReviewEntryResponse] = Field(default_factory=list)


class MediaTagGroupedReviewsResponse(BaseModel):
    tag_id: int
    movie_groups: List[MediaTagTitleGroupResponse] = Field(default_factory=list)
    series_groups: List[MediaTagTitleGroupResponse] = Field(default_factory=list)
    book_groups: List[MediaTagTitleGroupResponse] = Field(default_factory=list)
    total_reviews_count: int = 0


def _extract_year(d: Optional[date]) -> Optional[str]:
    return d.isoformat()[:4] if d is not None else None


def _sort_key_dt(dt: Optional[datetime]) -> float:
    u = ensure_utc(dt)
    return u.timestamp() if u is not None else 0.0


def get_grouped_reviews_for_tag(
    db: Session,
    current_user: User,
    tag_id: int,
) -> MediaTagGroupedReviewsResponse:
    cat = db.scalar(
        select(UserCategory).where(
            UserCategory.id == tag_id,
            UserCategory.user_id == current_user.id,
            UserCategory.genre == CategoryGenre.MEDIA_TAG,
        )
    )
    if cat is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tag media non trovato.",
        )

    conn = db.connection()
    uid = current_user.id

    # 1. Movies having reviews with `tag_id` (only tracked movies, ordered as in catalog)
    movie_rows = conn.execute(
        select(
            TMDBMovie.tmdb_id,
            TMDBMovie.title,
            TMDBMovie.release_date,
            TMDBMovie.italy_release_date,
            TMDBMovie.poster_path,
            UserMovieTracking.custom_poster_path,
            UserMovieTracking.status,
            UserMovieLog.id,
            UserMovieLog.rating,
            UserMovieLog.notes,
            UserMovieLog.updated_at,
            UserMovieLog.watched_at,
            UserMovieLog.review_visibility,
            UserTVPlatform.name,
        )
        .select_from(TrackerReviewTag)
        .join(UserMovieLog, UserMovieLog.id == TrackerReviewTag.movie_log_id)
        .join(
            UserMovieTracking,
            (UserMovieTracking.user_id == UserMovieLog.user_id)
            & (UserMovieTracking.movie_tmdb_id == UserMovieLog.movie_tmdb_id),
        )
        .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieLog.movie_tmdb_id)
        .outerjoin(UserTVPlatform, UserTVPlatform.id == UserMovieLog.viewing_platform_id)
        .where(
            TrackerReviewTag.category_id == tag_id,
            UserMovieLog.user_id == uid,
        )
        .order_by(UserMovieTracking.added_at.desc(), UserMovieLog.id.desc())
    ).all()

    movie_log_ids = [int(r[7]) for r in movie_rows]
    movie_tags_map = (
        review_tag_service.get_tags_map_for_movie_logs(db, movie_log_ids)
        if movie_log_ids
        else {}
    )

    movie_groups_dict: "OrderedDict[int, MediaTagTitleGroupResponse]" = OrderedDict()
    for (
        mid_raw,
        m_title,
        rel_date,
        it_rel_date,
        m_poster,
        m_custom_poster,
        m_status,
        log_id_raw,
        l_rating,
        l_notes,
        l_updated_at,
        l_watched_at,
        l_vis,
        plat_name,
    ) in movie_rows:
        mid = int(mid_raw)
        lid = int(log_id_raw)
        grp = movie_groups_dict.get(mid)
        if grp is None:
            grp = MediaTagTitleGroupResponse(
                media_type="movie",
                tmdb_id=mid,
                title=str(m_title),
                year=_extract_year(it_rel_date or rel_date),
                poster_path=m_poster,
                custom_poster_path=m_custom_poster,
                status=m_status,
                tmdb_status=None,
                reviews=[],
            )
            movie_groups_dict[mid] = grp
        eff_dt = l_updated_at or l_watched_at
        grp.reviews.append(
            MediaTagReviewEntryResponse(
                log_id=lid,
                rating=l_rating,
                notes=l_notes or "",
                updated_at=eff_dt,
                review_visibility=str(l_vis or "friends_only"),
                viewing_platform_name=plat_name,
                tags=[TrackerReviewTagItem(**t) for t in movie_tags_map.get(lid, [])],
            )
        )

    for grp in movie_groups_dict.values():
        grp.reviews.sort(key=lambda rv: _sort_key_dt(rv.updated_at), reverse=True)

    # 2. TV Series having reviews with `tag_id`
    series_rows = conn.execute(
        select(
            TMDBSeries.tmdb_id,
            TMDBSeries.title,
            TMDBSeries.first_air_date,
            TMDBSeries.poster_path,
            TMDBSeries.tmdb_status,
            UserSeriesTracking.custom_poster_path,
            UserSeriesTracking.status,
            UserSeriesLog.id,
            UserSeriesLog.rating,
            UserSeriesLog.notes,
            UserSeriesLog.updated_at,
            UserSeriesLog.watched_at,
            UserSeriesLog.review_visibility,
        )
        .select_from(TrackerReviewTag)
        .join(UserSeriesLog, UserSeriesLog.id == TrackerReviewTag.series_log_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.user_id == UserSeriesLog.user_id)
            & (UserSeriesTracking.series_tmdb_id == UserSeriesLog.series_tmdb_id),
        )
        .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesLog.series_tmdb_id)
        .where(
            TrackerReviewTag.category_id == tag_id,
            UserSeriesLog.user_id == uid,
        )
        .order_by(UserSeriesTracking.added_at.desc(), UserSeriesLog.id.desc())
    ).all()

    series_log_ids = [int(r[7]) for r in series_rows]
    series_tags_map: Dict[int, List[dict]] = (
        review_tag_service.get_tags_map_for_series_logs(db, series_log_ids)
        if series_log_ids
        else {}
    )

    series_groups_dict: "OrderedDict[int, MediaTagTitleGroupResponse]" = OrderedDict()
    for (
        sid_raw,
        s_title,
        first_air,
        s_poster,
        s_tmdb_status,
        s_custom_poster,
        s_status,
        slog_id_raw,
        sl_rating,
        sl_notes,
        sl_updated_at,
        sl_watched_at,
        sl_vis,
    ) in series_rows:
        sid = int(sid_raw)
        slid = int(slog_id_raw)
        grp = series_groups_dict.get(sid)
        if grp is None:
            grp = MediaTagTitleGroupResponse(
                media_type="tv",
                tmdb_id=sid,
                title=str(s_title),
                year=_extract_year(first_air),
                poster_path=s_poster,
                custom_poster_path=s_custom_poster,
                status=s_status,
                tmdb_status=s_tmdb_status,
                reviews=[],
            )
            series_groups_dict[sid] = grp
        eff_dt = sl_updated_at or sl_watched_at
        grp.reviews.append(
            MediaTagReviewEntryResponse(
                log_id=slid,
                rating=sl_rating,
                notes=sl_notes or "",
                updated_at=eff_dt,
                review_visibility=str(sl_vis or "friends_only"),
                viewing_platform_name=None,
                tags=[TrackerReviewTagItem(**t) for t in series_tags_map.get(slid, [])],
            )
        )

    for grp in series_groups_dict.values():
        grp.reviews.sort(key=lambda rv: _sort_key_dt(rv.updated_at), reverse=True)

    # 3. Books having reviews with `tag_id` (only current_user's own logs on active tracked works; O(1) queries)
    book_rows = conn.execute(
        select(
            BookWork.id,
            BookWork.canonical_title,
            BookWork.first_published_year,
            BookWork.default_cover_url,
            BookWork.cover_source,
            UserBookTracking.custom_poster_path,
            UserBookTracking.edition_id,
            UserBookTracking.status,
            UserBookLog.id,
            UserBookLog.rating,
            UserBookLog.notes,
            UserBookLog.updated_at,
            UserBookLog.finished_at,
            UserBookLog.review_visibility,
        )
        .select_from(TrackerReviewTag)
        .join(UserBookLog, UserBookLog.id == TrackerReviewTag.book_log_id)
        .join(
            UserBookTracking,
            (UserBookTracking.user_id == UserBookLog.user_id)
            & (UserBookTracking.work_id == UserBookLog.work_id),
        )
        .join(BookWork, BookWork.id == UserBookLog.work_id)
        .where(
            TrackerReviewTag.category_id == tag_id,
            UserBookLog.user_id == uid,
            BookWork.merged_into_work_id.is_(None),
        )
        .order_by(UserBookTracking.added_at.desc(), UserBookLog.id.desc())
    ).all()

    book_log_ids = [int(r[8]) for r in book_rows]
    book_work_ids = sorted({int(r[0]) for r in book_rows})
    book_tags_map: Dict[int, List[dict]] = (
        review_tag_service.get_tags_map_for_book_logs(db, book_log_ids)
        if book_log_ids
        else {}
    )
    editions_by_work: Dict[int, List[BookEdition]] = {}
    if book_work_ids:
        for ed in db.execute(
            select(BookEdition)
            .where(BookEdition.work_id.in_(book_work_ids))
            .order_by(desc(BookEdition.is_default_italian), BookEdition.id.asc())
        ).scalars().all():
            editions_by_work.setdefault(ed.work_id, []).append(ed)

    book_groups_dict: "OrderedDict[int, MediaTagTitleGroupResponse]" = OrderedDict()
    for (
        wid_raw, b_title, b_year, b_def_cov, b_cov_src, b_custom_poster, b_ed_id, b_status,
        blog_id_raw, bl_rating, bl_notes, bl_updated_at, bl_finished_at, bl_vis,
    ) in book_rows:
        wid, blid = int(wid_raw), int(blog_id_raw)
        grp = book_groups_dict.get(wid)
        if grp is None:
            eds = editions_by_work.get(wid, [])
            chosen_ed = next((e for e in eds if b_ed_id and e.id == b_ed_id), eds[0] if eds else None)
            cov_url, _ = resolve_book_cover(
                custom_poster_path=b_custom_poster,
                edition_cover_url=chosen_ed.cover_url if chosen_ed else None,
                edition_cover_source=chosen_ed.cover_source if chosen_ed else None,
                edition_openlibrary_cover_id=chosen_ed.openlibrary_cover_id if chosen_ed else None,
                edition_openlibrary_edition_key=chosen_ed.openlibrary_edition_key if chosen_ed else None,
                work_default_cover_url=b_def_cov,
                work_cover_source=b_cov_src,
                edition_google_books_id=chosen_ed.google_books_id if chosen_ed else None,
            )
            grp = MediaTagTitleGroupResponse(
                media_type="book",
                tmdb_id=wid,
                work_id=wid,
                title=str(b_title),
                year=str(b_year) if b_year is not None else None,
                poster_path=cov_url,
                custom_poster_path=b_custom_poster,
                status=b_status,
                reviews=[],
            )
            book_groups_dict[wid] = grp
        grp.reviews.append(
            MediaTagReviewEntryResponse(
                log_id=blid,
                rating=bl_rating,
                notes=bl_notes or "",
                updated_at=bl_updated_at or bl_finished_at,
                review_visibility=str(bl_vis or "friends_only"),
                tags=[TrackerReviewTagItem(**t) for t in book_tags_map.get(blid, [])],
            )
        )

    for grp in book_groups_dict.values():
        grp.reviews.sort(key=lambda rv: _sort_key_dt(rv.updated_at), reverse=True)

    movie_groups = list(movie_groups_dict.values())
    series_groups = list(series_groups_dict.values())
    book_groups = list(book_groups_dict.values())
    total_reviews = (
        sum(len(g.reviews) for g in movie_groups)
        + sum(len(g.reviews) for g in series_groups)
        + sum(len(g.reviews) for g in book_groups)
    )

    return MediaTagGroupedReviewsResponse(
        tag_id=tag_id,
        movie_groups=movie_groups,
        series_groups=series_groups,
        book_groups=book_groups,
        total_reviews_count=total_reviews,
    )
