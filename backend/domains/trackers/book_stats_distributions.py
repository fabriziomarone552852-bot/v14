"""
Costruttori puri (senza query DB) per distribuzioni, Ultimi 7 Giorni, Andamento Mensile,
Generi (`In lista` / `Completati`), Voti e Rilettura (`Comfort Zone` + `Il Test del Tempo`).
Estratto da `book_stats_builders.py` per mantenere ogni file snello (< 300 righe).
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta
from functools import lru_cache
from typing import Dict, List, Optional, Sequence, Tuple

from backend.domains.trackers.book_genre_taxonomy import parse_book_genres
from backend.domains.trackers.book_stats_queries import (
    BookLogStatsRow,
    BookSessionBucketRow,
    TrackedBookStatsRow,
)
from backend.domains.trackers.book_stats_schemas import (
    BookDistributionItem,
    BookGenreRatingItem,
    BookGuiltyPleasureItem,
    BookHabitDayItem,
    BookHighlightItem,
    BookMonthlyTrendItem,
    BookRatingDistributionItem,
    BookRatingsStatsResponse,
    BookRereadItem,
    BookRereadStatsResponse,
    BookTimeTrendItem,
)
from backend.domains.trackers.rating_utils import (
    build_half_star_distribution,
    compute_average_star_rating,
    db_rating_to_stars,
)
from backend.domains.trackers.stats_period_utils import WEEKDAYS_ITA, compute_effective_period_days

MONTH_NAMES_ITA: Tuple[str, ...] = (
    "Gen", "Feb", "Mar", "Apr", "Mag", "Giu",
    "Lug", "Ago", "Set", "Ott", "Nov", "Dic",
)


@lru_cache(maxsize=1024)
def cached_genre_labels(raw_genres: Optional[str]) -> Tuple[str, ...]:
    if not raw_genres:
        return ()
    return tuple(parse_book_genres(raw_genres).display_labels(include_generic_fallback=True))


def to_distribution_list(
    counter: Counter[str], labels: Optional[Dict[str, str]] = None
) -> List[BookDistributionItem]:
    total = sum(counter.values())
    if total <= 0:
        return []
    return [
        BookDistributionItem(
            key=k,
            label=(labels.get(k, k) if labels else k),
            count=c,
            percentage=round((c / total) * 100.0, 1),
        )
        for k, c in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0].lower()))
    ]


def build_recent_7_days_and_time_trend(
    *,
    daily_pages_all: Dict[date, float],
    all_sessions: Sequence[BookSessionBucketRow],
    all_logs: Sequence[BookLogStatsRow],
    monthly_trend: Sequence[BookMonthlyTrendItem],
    period_active: bool,
    f_start: Optional[date],
    f_end: Optional[date],
    today_rome: date,
    daily_audio_sessions: Optional[Dict[date, float]] = None,
) -> Tuple[List[BookHabitDayItem], Dict[str, List[BookTimeTrendItem]]]:
    """Costruisce `recent_7_days` (o `Media per Giorno` se periodo attivo) e `time_trend` annuale."""
    if daily_audio_sessions is not None:
        daily_audio: Dict[date, float] = defaultdict(float, daily_audio_sessions)
    else:
        daily_audio = defaultdict(float)
        for s in all_sessions:
            if s.audio_minutes > 0:
                daily_audio[s.session_rome_date] += float(s.audio_minutes)
    for lg in all_logs:
        if lg.finished_date_precision == "day" and lg.finished_rome_date is not None and lg.residual_audio_minutes > 0:
            daily_audio[lg.finished_rome_date] += float(lg.residual_audio_minutes)

    if period_active:
        active_dates = [
            d for d in (set(daily_pages_all) | set(daily_audio))
            if (f_start is None or d >= f_start) and (f_end is None or d <= f_end)
        ]
        _, _, _, weekday_occ = compute_effective_period_days(
            start_date=f_start, end_date=f_end, log_dates=active_dates, today=today_rome
        )
        wd_pages = [0.0] * 7
        wd_audio = [0.0] * 7
        for d in active_dates:
            wd = d.weekday()
            wd_pages[wd] += daily_pages_all.get(d, 0.0)
            wd_audio[wd] += daily_audio.get(d, 0.0)
        recent_7 = [
            BookHabitDayItem(
                label=WEEKDAYS_ITA[wd],
                pages=round(wd_pages[wd] / max(1, weekday_occ[wd]), 1),
                audio_minutes=round(wd_audio[wd] / max(1, weekday_occ[wd]), 1),
            )
            for wd in range(7)
        ]
    else:
        recent_7 = []
        for offset in range(7):
            d = today_rome - timedelta(days=offset)
            label = "Oggi" if offset == 0 else ("Ieri" if offset == 1 else WEEKDAYS_ITA[d.weekday()])
            recent_7.append(
                BookHabitDayItem(
                    label=label,
                    pages=round(daily_pages_all.get(d, 0.0), 1),
                    audio_minutes=round(daily_audio.get(d, 0.0), 1),
                )
            )

    by_year: Dict[str, List[BookTimeTrendItem]] = {}

    def _ensure_year(yr: str) -> List[BookTimeTrendItem]:
        if yr not in by_year:
            by_year[yr] = [BookTimeTrendItem(period=m) for m in MONTH_NAMES_ITA]
        return by_year[yr]

    _ensure_year(str(today_rome.year))
    for row in monthly_trend:
        parts = row.period.split("-")
        if len(parts) != 2:
            continue
        yr, mm = parts[0], int(parts[1]) - 1
        if 0 <= mm <= 11:
            arr = _ensure_year(yr)
            arr[mm] = BookTimeTrendItem(
                period=MONTH_NAMES_ITA[mm],
                pages=row.pages,
                books=row.books,
                audio_minutes=row.audio_minutes,
            )

    return recent_7, by_year


def build_genres_and_ratings_rereads(
    *,
    tracked: Sequence[TrackedBookStatsRow],
    tracked_by_work: Dict[int, TrackedBookStatsRow],
    f_logs: Sequence[BookLogStatsRow],
    f_sessions: Sequence[BookSessionBucketRow],
    period_active: bool,
    new_reads_count: int,
    rereads_count: int,
) -> Tuple[
    List[BookDistributionItem],
    List[BookDistributionItem],
    BookRatingsStatsResponse,
    BookRereadStatsResponse,
]:
    """Costruisce generi (`In lista` / `Completati`), voti e rilettura (`Comfort Zone` + `Test del Tempo`)."""
    if period_active:
        active_wids = {lg.work_id for lg in f_logs} | {s.work_id for s in f_sessions}
        list_rows = [tracked_by_work[wid] for wid in active_wids if wid in tracked_by_work]
        completed_rows: Sequence[TrackedBookStatsRow] = ()
    else:
        list_rows = list(tracked)
        completed_rows = [t for t in tracked if t.status == "read"]

    def _count_genres(rows: Sequence[TrackedBookStatsRow]) -> List[BookDistributionItem]:
        c: Counter[str] = Counter()
        for t in rows:
            for glabel in cached_genre_labels(t.genres):
                c[glabel] += 1
        return to_distribution_list(c)

    genres_dist = _count_genres(list_rows)
    genres_completed_dist = _count_genres(completed_rows)

    genre_r: Dict[str, List[float]] = defaultdict(list)
    rated_raw: List[float] = []
    work_stars: Dict[int, List[float]] = defaultdict(list)
    work_raw: Dict[int, List[float]] = defaultdict(list)
    work_reads: Dict[int, int] = defaultdict(int)

    for lg in f_logs:
        meta = tracked_by_work.get(lg.work_id)
        if meta is None:
            continue
        work_reads[lg.work_id] += 1
        stars = db_rating_to_stars(lg.rating)
        if stars is not None and lg.rating is not None:
            raw_val = float(lg.rating)
            rated_raw.append(raw_val)
            work_stars[lg.work_id].append(stars)
            work_raw[lg.work_id].append(raw_val)
            for glabel in cached_genre_labels(meta.genres):
                genre_r[glabel].append(stars)

    top_rated_pairs = sorted(
        (
            (wid, round(sum(vals) / len(vals), 2))
            for wid, vals in work_stars.items()
            if wid in tracked_by_work and vals
        ),
        key=lambda item: (-item[1], tracked_by_work[item[0]].title.lower()),
    )[:10]
    top_rated = [
        BookHighlightItem(
            work_id=wid,
            title=tracked_by_work[wid].title,
            authors=tracked_by_work[wid].authors,
            cover_url=tracked_by_work[wid].cover_url,
            rating=round(avg_s * 2.0, 2),
            stars=avg_s,
        )
        for wid, avg_s in top_rated_pairs
    ]
    most_reread = sorted(
        [
            BookRereadItem(
                work_id=wid,
                title=tracked_by_work[wid].title,
                reads_count=cnt,
                rereads_count=cnt - 1,
                average_stars=compute_average_star_rating(work_raw.get(wid, [])),
            )
            for wid, cnt in work_reads.items()
            if cnt > 1 and wid in tracked_by_work
        ],
        key=lambda r: (-r.reads_count, r.title.lower()),
    )
    guilty_pleasures = sorted(
        [
            BookGuiltyPleasureItem(
                work_id=item.work_id,
                title=item.title,
                reads_count=item.reads_count,
                average_stars=item.average_stars,
            )
            for item in most_reread
            if item.average_stars is not None
        ],
        key=lambda g: (g.average_stars, -g.reads_count, g.title.lower()),
    )[:5]

    ratings_resp = BookRatingsStatsResponse(
        average=compute_average_star_rating(rated_raw),
        rated_count=len(rated_raw),
        unrated_count=max(0, len(f_logs) - len(rated_raw)),
        distribution=[
            BookRatingDistributionItem(rating=float(d["rating"]), count=int(d["count"]))
            for d in build_half_star_distribution(rated_raw)
        ],
        by_genre=[
            BookGenreRatingItem(genre=g, average_rating=round(sum(v) / len(v), 2), count=len(v))
            for g, v in sorted(genre_r.items(), key=lambda kv: (-sum(kv[1]) / len(kv[1]), kv[0].lower()))
            if v
        ],
        top_rated_books=top_rated[:10],
    )
    reread_resp = BookRereadStatsResponse(
        total_new_reads=new_reads_count,
        total_rereads=rereads_count,
        most_reread=most_reread[:10],
        guilty_pleasures=guilty_pleasures,
    )
    return genres_dist, genres_completed_dist, ratings_resp, reread_resp
