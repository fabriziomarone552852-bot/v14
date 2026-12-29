"""
Query SQL `O(1)` unificate per la Sezione Amici (Blocco 4D — Film, Serie TV, Puntate e Libri).

- Unico adattatore per i 4 domini (zero copia-incolla).
- Aggregazioni Livello 1 (`AVG`, `COUNT`, `MAX` escludendo i log privati) eseguite in SQL.
- Numero di query costante `O(1)` tra 1 e 25 amici e tra 1 e 50 visioni/letture.
- Zero `OFFSET` e zero `AT TIME ZONE` in SQL; nessuna modifica a `user_series_progress*`.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy import BigInteger, and_, case, cast, desc, exists, func, literal, or_, select
from sqlalchemy.orm import Session

from backend.domains.social.models import Friendship
from backend.domains.trackers.book_models import UserBookLog, UserBookTracking
from backend.domains.trackers.book_sessions_cursor_service import resolve_canonical_work_sync
from backend.domains.trackers.comments_loader import load_review_comments_map
from backend.domains.trackers.friends_section_cursor import (
    CursorSortVal,
    decode_detail_cursor,
    encode_detail_cursor,
)
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserMovieLog,
    UserMovieTracking,
    UserSeriesLog,
    UserSeriesTracking,
    UserTVPlatform,
)
from backend.domains.trackers.review_tag_service import (
    get_tags_map_for_book_logs,
    get_tags_map_for_movie_logs,
    get_tags_map_for_series_logs,
)
from backend.domains.trackers.series_progress_calc import is_episode_available_to_watch
from backend.domains.users.models import User

ROME_TZ = ZoneInfo("Europe/Rome")


@dataclass(frozen=True)
class FriendLogAggregateRow:
    logs_count: int
    ratings_count: int
    avg_rating_10: Optional[float]
    max_visible_dt: Optional[datetime]
    max_visible_rome_date: Optional[date]


@dataclass(frozen=True)
class RawTrackedFriend:
    user_id: int
    username: str
    avatar_url: Optional[str]
    status: str


@dataclass(frozen=True)
class _MediaAdapter:
    log_model: Any
    target_col: Any
    comment_type: str
    has_platform: bool
    is_book: bool
    tags_loader: Optional[Callable[[Session, List[int]], Dict[int, List[dict]]]]
    sort_col_fn: Callable[[], Any]
    visible_dt_expr_fn: Callable[[], Any]


def _get_adapter(media_type: str) -> _MediaAdapter:
    if media_type == "movie":
        expr = lambda: func.coalesce(UserMovieLog.watched_at, UserMovieLog.created_at)
        return _MediaAdapter(
            UserMovieLog, UserMovieLog.movie_tmdb_id, "MOVIE_REVIEW_COMMENT",
            True, False, get_tags_map_for_movie_logs, expr, expr,
        )
    if media_type == "series":
        expr = lambda: func.coalesce(UserSeriesLog.watched_at, UserSeriesLog.updated_at, UserSeriesLog.created_at)
        return _MediaAdapter(
            UserSeriesLog, UserSeriesLog.series_tmdb_id, "SERIES_REVIEW_COMMENT",
            False, False, get_tags_map_for_series_logs, expr, expr,
        )
    if media_type == "episode":
        expr = lambda: UserEpisodeLog.watched_at
        return _MediaAdapter(
            UserEpisodeLog, UserEpisodeLog.episode_id, "EPISODE_REVIEW_COMMENT",
            True, False, None, expr, expr,
        )
    return _MediaAdapter(
        UserBookLog, UserBookLog.work_id, "BOOK_REVIEW_COMMENT",
        False, True, get_tags_map_for_book_logs,
        lambda: UserBookLog.finished_rome_date,
        lambda: literal(None),
    )


def resolve_target_sync(
    db: Session, media_type: str, target_id: int
) -> Tuple[Optional[int], Optional[int], Optional[int]]:
    """Ritorna `(canonical_target_id, redirected_from_target_id, episode_series_tmdb_id)`."""
    if media_type == "book":
        work, redirected_from = resolve_canonical_work_sync(db, target_id)
        return int(work.id), redirected_from, None
    if media_type == "episode":
        ep = db.get(TMDBEpisode, target_id)
        return (int(ep.id), None, int(ep.series_tmdb_id)) if ep is not None else (None, None, None)
    return int(target_id), None, None


def get_accepted_friend_ids_sync(db: Session, current_user_id: int) -> List[int]:
    rows = db.execute(
        select(Friendship.requester_id, Friendship.addressee_id).where(
            or_(Friendship.requester_id == current_user_id, Friendship.addressee_id == current_user_id),
            Friendship.status == "accepted",
        )
    ).all()
    return sorted(
        {
            int(addressee_id if requester_id == current_user_id else requester_id)
            for requester_id, addressee_id in rows
            if (addressee_id if requester_id == current_user_id else requester_id) != current_user_id
        }
    )


def is_accepted_active_friend_sync(
    db: Session, current_user_id: int, friend_id: int
) -> Optional[User]:
    """Verifica amicizia `accepted` + account attivo (`deleted_at IS NULL`) in 1 query."""
    if friend_id == current_user_id:
        return None
    return db.execute(
        select(User)
        .join(
            Friendship,
            or_(
                and_(Friendship.requester_id == current_user_id, Friendship.addressee_id == User.id),
                and_(Friendship.addressee_id == current_user_id, Friendship.requester_id == User.id),
            ),
        )
        .where(User.id == friend_id, User.deleted_at.is_(None), Friendship.status == "accepted")
        .limit(1)
    ).scalar_one_or_none()


def load_tracked_friends_sync(
    db: Session,
    *,
    media_type: str,
    target_id: int,
    friend_ids: Sequence[int],
    limit: int,
    episode_series_tmdb_id: Optional[int] = None,
) -> List[RawTrackedFriend]:
    """Carica in 1 query gli amici attivi che hanno il titolo in libreria (o hanno visto la puntata)."""
    if not friend_ids:
        return []
    safe_limit = max(1, min(int(limit), 200))

    if media_type == "episode":
        if episode_series_tmdb_id is None:
            return []
        has_ep_log = exists(
            select(UserEpisodeLog.id).where(
                UserEpisodeLog.episode_id == target_id,
                UserEpisodeLog.user_id == UserSeriesTracking.user_id,
            )
        )
        stmt = (
            select(User.id, User.username, User.profile_picture_url, literal("watched"))
            .select_from(UserSeriesTracking)
            .join(User, User.id == UserSeriesTracking.user_id)
            .where(
                UserSeriesTracking.series_tmdb_id == episode_series_tmdb_id,
                UserSeriesTracking.user_id.in_(friend_ids),
                User.deleted_at.is_(None),
                has_ep_log,
            )
        )
    else:
        tracking_cfg = {
            "movie": (UserMovieTracking, UserMovieTracking.movie_tmdb_id),
            "series": (UserSeriesTracking, UserSeriesTracking.series_tmdb_id),
            "book": (UserBookTracking, UserBookTracking.work_id),
        }[media_type]
        t_model, t_col = tracking_cfg
        stmt = (
            select(User.id, User.username, User.profile_picture_url, t_model.status)
            .select_from(t_model)
            .join(User, User.id == t_model.user_id)
            .where(
                t_col == target_id,
                t_model.user_id.in_(friend_ids),
                User.deleted_at.is_(None),
            )
        )

    rows = db.execute(stmt.order_by(User.username.asc(), User.id.asc()).limit(safe_limit)).all()
    return [RawTrackedFriend(int(uid), str(uname), av, str(st)) for uid, uname, av, st in rows]


def load_log_aggregates_sql_sync(
    db: Session,
    *,
    media_type: str,
    target_id: int,
    user_ids: Sequence[int],
) -> Dict[int, FriendLogAggregateRow]:
    """Aggregazione SQL `GROUP BY user_id` (`1` query): esclude i log privati dalla data visibile."""
    if not user_ids:
        return {}
    adapter = _get_adapter(media_type)
    log_model = adapter.log_model
    is_visible = func.lower(func.coalesce(log_model.review_visibility, "friends_only")) != "private"
    has_rating = and_(log_model.rating.is_not(None), log_model.rating > 0)

    visible_dt_expr = case((is_visible, adapter.visible_dt_expr_fn()), else_=None)
    if adapter.is_book:
        is_day_prec = func.lower(func.coalesce(UserBookLog.finished_date_precision, "day")) == "day"
        visible_rome_expr = case((and_(is_visible, is_day_prec), UserBookLog.finished_rome_date), else_=None)
    else:
        visible_rome_expr = literal(None)

    stmt = (
        select(
            log_model.user_id,
            func.count(log_model.id),
            func.count(case((has_rating, 1), else_=None)),
            func.avg(case((has_rating, log_model.rating), else_=None)),
            func.max(visible_dt_expr),
            func.max(visible_rome_expr),
        )
        .where(adapter.target_col == target_id, log_model.user_id.in_(user_ids))
        .group_by(log_model.user_id)
    )
    out: Dict[int, FriendLogAggregateRow] = {}
    for uid, logs_cnt, ratings_cnt, avg_r, max_dt, max_rome_d in db.execute(stmt).all():
        out[int(uid)] = FriendLogAggregateRow(
            logs_count=int(logs_cnt or 0),
            ratings_count=int(ratings_cnt or 0),
            avg_rating_10=float(avg_r) if avg_r is not None else None,
            max_visible_dt=max_dt,
            max_visible_rome_date=max_rome_d if isinstance(max_rome_d, date) else None,
        )
    return out


def load_series_complete_watches_sql_sync(
    db: Session, *, series_tmdb_id: int, user_ids: Sequence[int]
) -> Dict[int, int]:
    """Visioni complete reali della serie: `MIN(watch_count)` su episodi regolari disponibili (`2` query)."""
    if not user_ids:
        return {}
    series = db.get(TMDBSeries, series_tmdb_id)
    today_rome = datetime.now(ROME_TZ).date()
    ep_rows = db.execute(
        select(TMDBEpisode.id, TMDBEpisode.air_date).where(
            TMDBEpisode.series_tmdb_id == series_tmdb_id,
            TMDBEpisode.season_number > 0,
        )
    ).all()
    available_ep_ids = [
        int(ep_id)
        for ep_id, air_dt in ep_rows
        if is_episode_available_to_watch(
            air_dt, series.first_air_date if series else None, series.tmdb_status if series else None, today_rome
        )
    ]
    if not available_ep_ids:
        return {int(uid): 0 for uid in user_ids}

    counts_by_user: Dict[int, Dict[int, int]] = defaultdict(dict)
    agg_rows = db.execute(
        select(UserEpisodeLog.user_id, UserEpisodeLog.episode_id, func.count(UserEpisodeLog.id))
        .where(UserEpisodeLog.user_id.in_(user_ids), UserEpisodeLog.episode_id.in_(available_ep_ids))
        .group_by(UserEpisodeLog.user_id, UserEpisodeLog.episode_id)
    ).all()
    for uid, ep_id, cnt in agg_rows:
        counts_by_user[int(uid)][int(ep_id)] = int(cnt or 0)

    total_req = len(available_ep_ids)
    return {
        int(uid): (min(counts_by_user[int(uid)].values()) if len(counts_by_user.get(int(uid), {})) == total_req else 0)
        for uid in user_ids
    }


def load_friend_logs_cursor_page_sync(
    db: Session,
    *,
    media_type: str,
    target_id: int,
    friend_id: int,
    cursor: Optional[str],
    limit: int,
    focus_log_id: Optional[int] = None,
) -> Tuple[
    List[Tuple[Any, Optional[str], Optional[CursorSortVal]]],
    Optional[Tuple[Any, Optional[str], Optional[CursorSortVal]]],
    Optional[str],
    bool,
    bool,
    Dict[int, List[dict]],
    Dict[int, List[dict]],
]:
    """Pagina keyset `0 OFFSET` + batch tag/commenti solo sui log NON privati (`O(1)` query)."""
    adapter = _get_adapter(media_type)
    log_model = adapter.log_model
    safe_limit = max(1, min(int(limit), 50))
    decoded, cursor_reset = decode_detail_cursor(
        cursor, media_type=media_type, target_id=target_id, friend_id=friend_id
    )

    sort_col = adapter.sort_col_fn()
    is_priv_expr = func.lower(func.coalesce(log_model.review_visibility, "friends_only")) == "private"
    # 0 = visibile con data (sort_col DESC, id DESC)
    # 1 = visibile senza data (id DESC)
    # 2 = privata, SEMPRE in fondo senza data e con permutazione deterministica non cronologica
    bucket_expr = case(
        (is_priv_expr, 2),
        (sort_col.is_not(None), 0),
        else_=1,
    )
    priv_rank_expr = ((cast(log_model.id, BigInteger) * 2654435761 + 1013904223) % 2147483647)
    vis_sort_col = case((bucket_expr == 0, sort_col), else_=None)

    def _base_select():
        if adapter.has_platform:
            return select(
                log_model, UserTVPlatform.name, vis_sort_col, bucket_expr, priv_rank_expr
            ).outerjoin(UserTVPlatform, UserTVPlatform.id == log_model.viewing_platform_id)
        return select(log_model, literal(None), vis_sort_col, bucket_expr, priv_rank_expr)

    stmt = _base_select().where(adapter.target_col == target_id, log_model.user_id == friend_id)
    if decoded is not None:
        c_bucket, c_val, c_rank, c_id = decoded
        if c_bucket == 0 and c_val is not None:
            bind = db.get_bind()
            cmp_val: Any = c_val
            if isinstance(c_val, datetime) and bind is not None and bind.dialect.name == "sqlite":
                cmp_val = c_val.replace(tzinfo=None)
            stmt = stmt.where(
                or_(
                    bucket_expr > 0,
                    and_(bucket_expr == 0, sort_col < cmp_val),
                    and_(bucket_expr == 0, sort_col == cmp_val, log_model.id < c_id),
                )
            )
        elif c_bucket == 1:
            stmt = stmt.where(
                or_(
                    bucket_expr > 1,
                    and_(bucket_expr == 1, log_model.id < c_id),
                )
            )
        elif c_bucket == 2 and c_rank is not None:
            stmt = stmt.where(
                and_(
                    bucket_expr == 2,
                    or_(
                        priv_rank_expr > c_rank,
                        and_(priv_rank_expr == c_rank, log_model.id > c_id),
                    ),
                )
            )

    order_clauses = (
        bucket_expr.asc(),
        desc(vis_sort_col),
        case((bucket_expr == 2, priv_rank_expr), else_=0).asc(),
        case((bucket_expr == 2, log_model.id), else_=-log_model.id).asc(),
    )
    raw_rows = list(db.execute(stmt.order_by(*order_clauses).limit(safe_limit + 1)).all())
    has_more = len(raw_rows) > safe_limit
    page_full = raw_rows[:safe_limit]
    page_rows = [(r[0], r[1], r[2]) for r in page_full]

    next_cursor: Optional[str] = None
    if has_more and page_full:
        last_log, _, last_sort_val, last_bucket, last_rank = page_full[-1]
        next_cursor = encode_detail_cursor(
            media_type=media_type,
            target_id=target_id,
            friend_id=friend_id,
            bucket=int(last_bucket),
            sort_val=last_sort_val if int(last_bucket) == 0 else None,
            priv_rank=int(last_rank) if int(last_bucket) == 2 else None,
            log_id=int(last_log.id),
        )

    focused_row: Optional[Tuple[Any, Optional[str], Optional[CursorSortVal]]] = None
    if focus_log_id is not None:
        focused_row = next((r for r in page_rows if int(r[0].id) == int(focus_log_id)), None)
        if focused_row is None:
            f_res = db.execute(
                _base_select()
                .where(log_model.id == focus_log_id, adapter.target_col == target_id, log_model.user_id == friend_id)
                .limit(1)
            ).first()
            if f_res is not None:
                focused_row = (f_res[0], f_res[1], f_res[2])

    meta_rows = list(page_rows)
    if focused_row is not None and all(int(r[0].id) != int(focused_row[0].id) for r in meta_rows):
        meta_rows.append(focused_row)

    visible_ids = [
        int(lg.id)
        for lg, _, _ in meta_rows
        if (lg.review_visibility or "friends_only").strip().lower() != "private"
    ]
    tags_map = adapter.tags_loader(db, visible_ids) if (adapter.tags_loader and visible_ids) else {}
    comments_map = (
        load_review_comments_map(db, adapter.comment_type, visible_ids, stringify_ids_and_dates=True)
        if visible_ids
        else {}
    )
    return page_rows, focused_row, next_cursor, has_more, cursor_reset, tags_map, comments_map
