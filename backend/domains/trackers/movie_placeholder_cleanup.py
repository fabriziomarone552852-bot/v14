"""
Option 5A atomic cleanup engine for the 3 Bingers placeholder `TMDBMovie` rows (`v15.9.13`):
- `1638523` (*Arthur and the Great Adventure*, 404 on TMDB) -> remaps tracking, logs,
  personal list items, and quotes onto real TMDB movie `42949` (*Arthur e la guerra dei due mondi*),
  then deletes `1638523`.
- `1717644` (*X-Men: Days of Future Past - Kitchen Sequence*, 404) &
  `1729698` (*X-Men: Days of Future Past - The Rogue Cut*, 404) -> verifies `0` ratings,
  `0` notes, `0` quotes, `0` list items, and confirms affected users already track
  `127585` (*X-Men - Giorni di un futuro passato*) as `watched`, then deletes both rows.
- All TMDB HTTP pre-fetches happen strictly BEFORE opening the single atomic DB transaction.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Coroutine, Dict, List, Mapping, Optional, Tuple

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from backend.domains.trackers import movie_service
from backend.domains.trackers.bingers_movie_resolver import build_tmdb_movie_from_raw
from backend.domains.trackers.letterboxd_sync import _same_calendar_day
from backend.domains.trackers.models import (
    MediaListItem,
    MovieQuote,
    TMDBMovie,
    UserMovieLog,
    UserMovieTracking,
)
from backend.domains.users.models import User

REMAP_SPEC: Dict[int, int] = {
    1638523: 42949,  # Arthur and the Great Adventure -> Arthur e la guerra dei due mondi
}
REDUNDANT_EXTRA_SPEC: Dict[int, int] = {
    1717644: 127585,  # Kitchen Sequence -> X-Men - Giorni di un futuro passato
    1729698: 127585,  # The Rogue Cut -> X-Men - Giorni di un futuro passato
}
KNOWN_PLACEHOLDER_IDS = frozenset(REMAP_SPEC.keys()) | frozenset(REDUNDANT_EXTRA_SPEC.keys())


@dataclass(frozen=True)
class MovieCleanupItemPlan:
    placeholder_tmdb_id: int
    placeholder_title: str
    action: str  # "REMAP_TO_REAL_TMDB" | "DELETE_REDUNDANT_EXTRA"
    target_tmdb_id: int
    affected_usernames: List[str]
    trackings_count: int
    logs_count: int
    rated_logs_count: int
    noted_logs_count: int
    quotes_count: int
    list_items_count: int
    target_already_in_db: bool
    safety_errors: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class MoviePlaceholderCleanupPlan:
    items: List[MovieCleanupItemPlan]
    unexpected_placeholders: List[Tuple[int, str]]

    @property
    def is_already_clean(self) -> bool:
        return len(self.items) == 0 and len(self.unexpected_placeholders) == 0

    @property
    def is_safe_to_apply(self) -> bool:
        if self.unexpected_placeholders:
            return False
        return all(len(it.safety_errors) == 0 for it in self.items)


def find_all_placeholder_movies(db: Session) -> List[Tuple[int, str]]:
    rows = db.execute(
        select(TMDBMovie.tmdb_id, TMDBMovie.title)
        .where(
            TMDBMovie.poster_path.is_(None),
            TMDBMovie.overview.is_(None),
            TMDBMovie.genres.is_(None),
            TMDBMovie.runtime.is_(None),
            TMDBMovie.vote_average.is_(None),
        )
        .order_by(TMDBMovie.tmdb_id.asc())
    ).all()
    return [(int(r[0]), str(r[1])) for r in rows]


def analyze_placeholder_movies_cleanup(db: Session) -> MoviePlaceholderCleanupPlan:
    all_placeholders = find_all_placeholder_movies(db)
    unexpected = [
        (mid, title) for mid, title in all_placeholders if mid not in KNOWN_PLACEHOLDER_IDS
    ]

    items: List[MovieCleanupItemPlan] = []
    for ph_id in sorted(KNOWN_PLACEHOLDER_IDS):
        ph_movie = db.get(TMDBMovie, ph_id)
        if ph_movie is None:
            continue

        is_remap = ph_id in REMAP_SPEC
        action = "REMAP_TO_REAL_TMDB" if is_remap else "DELETE_REDUNDANT_EXTRA"
        target_id = REMAP_SPEC[ph_id] if is_remap else REDUNDANT_EXTRA_SPEC[ph_id]
        target_in_db = db.get(TMDBMovie, target_id) is not None

        trk_rows = db.execute(
            select(UserMovieTracking.user_id, User.username)
            .join(User, User.id == UserMovieTracking.user_id)
            .where(UserMovieTracking.movie_tmdb_id == ph_id)
            .order_by(User.username.asc())
        ).all()
        user_ids = [int(r[0]) for r in trk_rows]
        usernames = [str(r[1]) for r in trk_rows]

        logs = db.execute(
            select(UserMovieLog).where(UserMovieLog.movie_tmdb_id == ph_id)
        ).scalars().all()
        rated_cnt = sum(1 for l in logs if l.rating is not None)
        noted_cnt = sum(1 for l in logs if (l.notes or "").strip())
        quotes_cnt = int(
            db.scalar(
                select(func.count(MovieQuote.id)).where(MovieQuote.movie_tmdb_id == ph_id)
            )
            or 0
        )
        list_cnt = int(
            db.scalar(
                select(func.count(MediaListItem.id)).where(
                    MediaListItem.movie_tmdb_id == ph_id
                )
            )
            or 0
        )

        errors: List[str] = []
        if action == "DELETE_REDUNDANT_EXTRA":
            if rated_cnt > 0 or noted_cnt > 0 or quotes_cnt > 0 or list_cnt > 0:
                errors.append(
                    f"Trovati dati utente non vuoti su {ph_id} "
                    f"(voti={rated_cnt}, note={noted_cnt}, citazioni={quotes_cnt}, liste={list_cnt})"
                )
            for uid, uname in zip(user_ids, usernames):
                parent_trk = db.scalar(
                    select(UserMovieTracking).where(
                        UserMovieTracking.user_id == uid,
                        UserMovieTracking.movie_tmdb_id == target_id,
                    )
                )
                if parent_trk is None or parent_trk.status != "watched":
                    errors.append(
                        f"L'utente {uname} non ha il film principale {target_id} marcato come 'watched'"
                    )

        items.append(
            MovieCleanupItemPlan(
                placeholder_tmdb_id=ph_id,
                placeholder_title=ph_movie.title,
                action=action,
                target_tmdb_id=target_id,
                affected_usernames=usernames,
                trackings_count=len(trk_rows),
                logs_count=len(logs),
                rated_logs_count=rated_cnt,
                noted_logs_count=noted_cnt,
                quotes_count=quotes_cnt,
                list_items_count=list_cnt,
                target_already_in_db=target_in_db,
                safety_errors=errors,
            )
        )

    return MoviePlaceholderCleanupPlan(
        items=items,
        unexpected_placeholders=unexpected,
    )


async def prefetch_missing_remap_targets(
    plan: MoviePlaceholderCleanupPlan,
    fetcher: Callable[[int], Coroutine[Any, Any, Dict[str, Any]]] = movie_service.fetch_tmdb_movie_detail_raw,
) -> Dict[int, Dict[str, Any]]:
    """Pre-fetch real TMDB movie payloads BEFORE opening any DB write transaction."""
    prefetched: Dict[int, Dict[str, Any]] = {}
    for item in plan.items:
        if item.action != "REMAP_TO_REAL_TMDB" or item.target_already_in_db:
            continue
        tid = item.target_tmdb_id
        if tid in prefetched:
            continue
        raw = await fetcher(tid)
        title = (raw.get("title") or raw.get("original_title") or "").strip()
        runtime = raw.get("runtime")
        if int(raw.get("id") or 0) != tid or not title or not raw.get("poster_path") or not runtime:
            raise RuntimeError(
                f"Payload TMDB incompleto per il film target {tid}: "
                f"title={title!r}, poster={raw.get('poster_path')!r}, runtime={runtime!r}"
            )
        prefetched[tid] = raw
    return prefetched


def apply_placeholder_movies_cleanup(
    db: Session,
    prefetched_raw_by_id: Mapping[int, Dict[str, Any]],
) -> Dict[str, int]:
    """
    Execute the entire Option 5A movie cleanup inside a single atomic DB transaction.
    Re-validates all safety invariants inside the transaction before committing.
    """
    live_plan = analyze_placeholder_movies_cleanup(db)
    if not live_plan.is_safe_to_apply:
        reasons = [
            f"Segnaposto imprevisto {mid} ({title})"
            for mid, title in live_plan.unexpected_placeholders
        ] + [err for it in live_plan.items for err in it.safety_errors]
        db.rollback()
        raise RuntimeError("Pulizia interrotta per sicurezza: " + "; ".join(reasons))

    remapped_movies = 0
    remapped_logs = 0
    deleted_extras = 0

    try:
        for item in live_plan.items:
            ph_id = item.placeholder_tmdb_id
            target_id = item.target_tmdb_id

            if item.action == "REMAP_TO_REAL_TMDB":
                target_movie = db.get(TMDBMovie, target_id)
                if target_movie is None:
                    raw = prefetched_raw_by_id.get(target_id)
                    if raw is None:
                        raise RuntimeError(f"Metadati TMDB pre-scaricati mancanti per {target_id}")
                    target_movie = build_tmdb_movie_from_raw(target_id, raw)
                    db.add(target_movie)
                    db.flush()

                # 1. Remap UserMovieTracking without creating duplicate (user_id, movie_tmdb_id)
                ph_trackings = db.execute(
                    select(UserMovieTracking).where(UserMovieTracking.movie_tmdb_id == ph_id)
                ).scalars().all()
                for ph_trk in ph_trackings:
                    existing_trk = db.scalar(
                        select(UserMovieTracking).where(
                            UserMovieTracking.user_id == ph_trk.user_id,
                            UserMovieTracking.movie_tmdb_id == target_id,
                        )
                    )
                    if existing_trk is None:
                        ph_trk.movie_tmdb_id = target_id
                    else:
                        if ph_trk.status == "watched" and existing_trk.status != "watched":
                            existing_trk.status = "watched"
                        db.delete(ph_trk)

                # 2. Remap UserMovieLog (deduplicating same-day logs if target already had one)
                ph_logs = db.execute(
                    select(UserMovieLog).where(UserMovieLog.movie_tmdb_id == ph_id)
                ).scalars().all()
                for ph_log in ph_logs:
                    target_logs = db.execute(
                        select(UserMovieLog).where(
                            UserMovieLog.user_id == ph_log.user_id,
                            UserMovieLog.movie_tmdb_id == target_id,
                        )
                    ).scalars().all()
                    dup_log = next(
                        (tl for tl in target_logs if _same_calendar_day(tl.watched_at, ph_log.watched_at)),
                        None,
                    )
                    if dup_log is None:
                        ph_log.movie_tmdb_id = target_id
                        remapped_logs += 1
                    else:
                        if dup_log.rating is None and ph_log.rating is not None:
                            dup_log.rating = ph_log.rating
                        if not dup_log.notes and ph_log.notes:
                            dup_log.notes = ph_log.notes
                        db.delete(ph_log)

                # 3. Remap personal list items & quotes if any, then delete placeholder TMDBMovie
                for li in db.execute(
                    select(MediaListItem).where(MediaListItem.movie_tmdb_id == ph_id)
                ).scalars().all():
                    dup_li = db.scalar(
                        select(MediaListItem.id).where(
                            MediaListItem.list_id == li.list_id,
                            MediaListItem.movie_tmdb_id == target_id,
                        )
                    )
                    if dup_li is None:
                        li.movie_tmdb_id = target_id
                    else:
                        db.delete(li)

                db.execute(
                    update(MovieQuote)
                    .where(MovieQuote.movie_tmdb_id == ph_id)
                    .values(movie_tmdb_id=target_id)
                )
                db.flush()
                db.execute(delete(TMDBMovie).where(TMDBMovie.tmdb_id == ph_id))
                remapped_movies += 1

            elif item.action == "DELETE_REDUNDANT_EXTRA":
                db.execute(delete(UserMovieLog).where(UserMovieLog.movie_tmdb_id == ph_id))
                db.execute(delete(UserMovieTracking).where(UserMovieTracking.movie_tmdb_id == ph_id))
                db.flush()
                db.execute(delete(TMDBMovie).where(TMDBMovie.tmdb_id == ph_id))
                deleted_extras += 1

        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "remapped_movies": remapped_movies,
        "remapped_logs": remapped_logs,
        "deleted_extras": deleted_extras,
    }
