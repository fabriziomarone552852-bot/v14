"""
Repository for Trackers domain.
"""
from typing import List, Optional, Tuple, Sequence
from datetime import datetime, timezone
from sqlalchemy import select, delete, and_, update, exists
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload, selectinload

from backend.domains.trackers.models import TMDBSeries, TMDBEpisode, UserSeriesTracking, UserEpisodeLog, TVQuote, UserSeriesLog


def get_user_series_tracking(db: Session, tmdb_id: int, user_id: int) -> Optional[UserSeriesTracking]:
    stmt = (
        select(UserSeriesTracking)
        .where(UserSeriesTracking.series_tmdb_id == tmdb_id, UserSeriesTracking.user_id == user_id)
        .options(selectinload(UserSeriesTracking.tmdb_series))
    )
    return db.execute(stmt).scalar_one_or_none()


def list_user_series(db: Session, user_id: int) -> Sequence[UserSeriesTracking]:
    stmt = (
        select(UserSeriesTracking)
        .where(UserSeriesTracking.user_id == user_id)
        .options(selectinload(UserSeriesTracking.tmdb_series))
    )
    return db.execute(stmt).scalars().all()


def add_user_series_tracking(db: Session, tracking: UserSeriesTracking) -> UserSeriesTracking:
    db.add(tracking)
    db.commit()
    db.refresh(tracking)
    return tracking


def update_user_series_tracking(db: Session, tracking: UserSeriesTracking) -> UserSeriesTracking:
    db.commit()
    db.refresh(tracking)
    return tracking


def delete_user_series_tracking(db: Session, tracking: UserSeriesTracking) -> None:
    db.delete(tracking)
    db.commit()


def get_tmdb_series(db: Session, tmdb_id: int) -> Optional[TMDBSeries]:
    stmt = select(TMDBSeries).where(TMDBSeries.tmdb_id == tmdb_id)
    return db.execute(stmt).scalar_one_or_none()


def upsert_tmdb_series(db: Session, series: TMDBSeries) -> TMDBSeries:
    merged = db.merge(series)
    db.commit()
    db.refresh(merged)
    return merged


def upsert_tmdb_episodes(db: Session, episodes: List[TMDBEpisode]) -> None:
    if not episodes:
        return

    # Deduplicate incoming episodes by (series_tmdb_id, season_number, episode_number)
    deduped: dict[Tuple[int, int, int], TMDBEpisode] = {}
    for ep in episodes:
        deduped[(ep.series_tmdb_id, ep.season_number, ep.episode_number)] = ep

    series_ids = sorted({sid for (sid, _sn, _en) in deduped})
    existing_rows = (
        db.execute(select(TMDBEpisode).where(TMDBEpisode.series_tmdb_id.in_(series_ids)))
        .scalars()
        .all()
    )
    existing_by_key: dict[Tuple[int, int, int], TMDBEpisode] = {
        (row.series_tmdb_id, row.season_number, row.episode_number): row
        for row in existing_rows
    }

    for key, ep in deduped.items():
        existing = existing_by_key.get(key)
        if existing is not None:
            existing.title = ep.title
            existing.overview = ep.overview
            existing.air_date = ep.air_date
            existing.still_path = ep.still_path
            existing.vote_average = ep.vote_average
            if ep.runtime is not None:
                existing.runtime = ep.runtime
        else:
            db.add(ep)
    db.commit()


def get_series_episodes_with_user_tracking(db: Session, tmdb_id: int, user_id: int) -> List[Tuple[TMDBEpisode, List[UserEpisodeLog], List["TVQuote"]]]:
    from backend.domains.trackers.models import TVQuote
    # Restituisce gli episodi globali.
    stmt_episodes = (
        select(TMDBEpisode)
        .where(TMDBEpisode.series_tmdb_id == tmdb_id)
        .order_by(TMDBEpisode.season_number.asc(), TMDBEpisode.episode_number.asc())
    )
    episodes = db.execute(stmt_episodes).scalars().all()
    
    # Restituisce tutti i log utente per gli episodi di questa serie.
    stmt_logs = (
        select(UserEpisodeLog)
        .options(joinedload(UserEpisodeLog.viewing_platform))
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .where(TMDBEpisode.series_tmdb_id == tmdb_id, UserEpisodeLog.user_id == user_id)
        .order_by(UserEpisodeLog.watched_at.desc().nullslast(), UserEpisodeLog.id.desc())
    )
    logs = db.execute(stmt_logs).scalars().all()
    
    # Restituisce tutti i quote utente per gli episodi di questa serie.
    stmt_quotes = (
        select(TVQuote)
        .join(TMDBEpisode, TMDBEpisode.id == TVQuote.episode_id)
        .where(TMDBEpisode.series_tmdb_id == tmdb_id, TVQuote.user_id == user_id)
        .order_by(TVQuote.created_at.desc())
    )
    quotes = db.execute(stmt_quotes).scalars().all()
    
    # Raggruppa i log in memoria
    from collections import defaultdict
    logs_by_episode = defaultdict(list)
    for log in logs:
        logs_by_episode[log.episode_id].append(log)
        
    quotes_by_episode = defaultdict(list)
    for quote in quotes:
        quotes_by_episode[quote.episode_id].append(quote)
        
    return [(ep, logs_by_episode.get(ep.id, []), quotes_by_episode.get(ep.id, [])) for ep in episodes]


def mark_episode_watched(db: Session, user_id: int, episode_id: int, is_historic: bool = False) -> UserEpisodeLog:
    # Aggiunge sempre un nuovo log (Rewatch)
    watched_at = None if is_historic else datetime.now(timezone.utc)
    tracking = UserEpisodeLog(user_id=user_id, episode_id=episode_id, watched_at=watched_at)
    db.add(tracking)
    db.commit()
    db.refresh(tracking)
    return tracking

def mark_all_episodes_watched(db: Session, user_id: int, tmdb_series_id: int, is_historic: bool = False) -> None:
    # Considera solo gli episodi delle stagioni regolari (esclude gli Episodi Speciali / Stagione 0)
    stmt = select(TMDBEpisode).where(
        TMDBEpisode.series_tmdb_id == tmdb_series_id,
        TMDBEpisode.season_number > 0,
    )
    episodes = db.execute(stmt).scalars().all()
    if not episodes:
        return

    episode_ids = [ep.id for ep in episodes]

    # Get existing logs for this series' regular episodes
    logs_stmt = select(UserEpisodeLog.episode_id).where(
        UserEpisodeLog.user_id == user_id,
        UserEpisodeLog.episode_id.in_(episode_ids),
    )
    existing_episode_ids = set(db.execute(logs_stmt).scalars().all())
    
    # Create logs only for unwatched regular episodes
    watched_at = None if is_historic else datetime.now(timezone.utc)
    new_logs = []
    for ep in episodes:
        if ep.id not in existing_episode_ids:
            new_logs.append(UserEpisodeLog(user_id=user_id, episode_id=ep.id, watched_at=watched_at))
            
    if new_logs:
        db.add_all(new_logs)
        db.commit()


def mark_episode_unwatched(db: Session, user_id: int, episode_id: int) -> Optional[int]:
    # Elimina solo l'ultimo log (decrementa rewatch) e restituisce l'ID rimosso
    stmt = (
        select(UserEpisodeLog)
        .where(UserEpisodeLog.user_id == user_id, UserEpisodeLog.episode_id == episode_id)
        .order_by(UserEpisodeLog.watched_at.desc().nullslast(), UserEpisodeLog.id.desc())
        .limit(1)
    )
    latest_log = db.execute(stmt).scalar_one_or_none()
    if latest_log:
        removed_id = latest_log.id
        db.delete(latest_log)
        db.commit()
        return removed_id
    return None


def get_upcoming_episodes(
    db: Session,
    user_id: int,
    start_date=None,
    end_date=None,
    before_date=None,
    after_date=None,
    limit: Optional[int] = None
) -> List[Tuple[TMDBEpisode, TMDBSeries, bool, Optional[str]]]:
    """Restituisce gli episodi in uscita o recenti per le serie seguite dall'utente con lo stato is_watched e la locandina personalizzata."""
    from datetime import date
    
    where_clauses = [
        UserSeriesTracking.user_id == user_id,
        UserSeriesTracking.status.in_(["watching", "to_watch", "waiting", "completed", "watched"]),
        TMDBEpisode.air_date.isnot(None),
        TMDBEpisode.season_number > 0,
    ]

    watched_subq = (
        select(UserEpisodeLog.id)
        .where(
            UserEpisodeLog.episode_id == TMDBEpisode.id,
            UserEpisodeLog.user_id == user_id
        )
        .exists()
    )

    base_select = (
        select(TMDBEpisode, TMDBSeries, watched_subq.label("is_watched"), UserSeriesTracking.custom_poster_path)
        .join(TMDBSeries, TMDBSeries.tmdb_id == TMDBEpisode.series_tmdb_id)
        .join(UserSeriesTracking, UserSeriesTracking.series_tmdb_id == TMDBSeries.tmdb_id)
    )

    # 1. Navigazione indietro nel passato (episodi usciti prima di before_date)
    if before_date:
        where_clauses.append(TMDBEpisode.air_date < before_date)
        if start_date:
            where_clauses.append(TMDBEpisode.air_date >= start_date)
        stmt = (
            base_select
            .where(*where_clauses)
            .order_by(
                TMDBEpisode.air_date.desc(),
                TMDBSeries.title.asc(),
                TMDBEpisode.season_number.desc(),
                TMDBEpisode.episode_number.desc()
            )
        )
        if limit:
            stmt = stmt.limit(limit)
        results = list(db.execute(stmt).all())
        results.reverse()
        return results

    # 2. Navigazione in avanti nel futuro (episodi usciti dopo after_date)
    if after_date:
        where_clauses.append(TMDBEpisode.air_date > after_date)
        if end_date:
            where_clauses.append(TMDBEpisode.air_date <= end_date)
        stmt = (
            base_select
            .where(*where_clauses)
            .order_by(
                TMDBEpisode.air_date.asc(),
                TMDBSeries.title.asc(),
                TMDBEpisode.season_number.asc(),
                TMDBEpisode.episode_number.asc()
            )
        )
        if limit:
            stmt = stmt.limit(limit)
        return list(db.execute(stmt).all())

    # 3. Intervallo standard di date (start_date -> end_date)
    if start_date:
        where_clauses.append(TMDBEpisode.air_date >= start_date)
    else:
        where_clauses.append(TMDBEpisode.air_date >= date.today())
        
    if end_date:
        where_clauses.append(TMDBEpisode.air_date <= end_date)

    stmt = (
        base_select
        .where(*where_clauses)
        .order_by(
            TMDBEpisode.air_date.asc(),
            TMDBSeries.title.asc(),
            TMDBEpisode.season_number.asc(),
            TMDBEpisode.episode_number.asc()
        )
    )
    
    if limit:
        stmt = stmt.limit(limit)
    elif not start_date and not end_date:
        stmt = stmt.limit(10)
        
    return list(db.execute(stmt).all())


def get_user_quotes_extended(db: Session, user_id: int) -> List[Tuple[TVQuote, TMDBEpisode, TMDBSeries]]:
    stmt = (
        select(TVQuote, TMDBEpisode, TMDBSeries)
        .join(TMDBEpisode, TMDBEpisode.id == TVQuote.episode_id)
        .join(TMDBSeries, TMDBSeries.tmdb_id == TMDBEpisode.series_tmdb_id)
        .where(TVQuote.user_id == user_id)
        .order_by(TVQuote.created_at.desc())
    )
    return list(db.execute(stmt).all())


def get_dashboard_stats(
    db: Session,
    user_id: int,
    *,
    now_utc: Optional[datetime] = None,
) -> dict:
    """Ritorna: statistiche annuali e i 3 indicatori top bar (100% Index Scan, solo serie in libreria)."""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    from sqlalchemy import func

    rome_tz = ZoneInfo("Europe/Rome")
    ref_now = (
        now_utc.astimezone(rome_tz)
        if now_utc is not None and now_utc.tzinfo is not None
        else (
            now_utc.replace(tzinfo=timezone.utc).astimezone(rome_tz)
            if now_utc is not None
            else datetime.now(rome_tz)
        )
    )
    current_year = ref_now.year
    year_start_utc = datetime(current_year, 1, 1, 0, 0, 0, tzinfo=rome_tz).astimezone(timezone.utc)
    next_year_utc = datetime(current_year + 1, 1, 1, 0, 0, 0, tzinfo=rome_tz).astimezone(timezone.utc)

    ep_count = db.scalar(
        select(func.count(UserEpisodeLog.id))
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.user_id == UserEpisodeLog.user_id)
            & (UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id),
        )
        .where(
            UserEpisodeLog.user_id == user_id,
            UserEpisodeLog.watched_at.is_not(None),
            UserEpisodeLog.watched_at >= year_start_utc,
            UserEpisodeLog.watched_at < next_year_utc,
        )
    ) or 0

    series_comp = db.scalar(
        select(func.count(UserSeriesTracking.id)).where(
            UserSeriesTracking.user_id == user_id,
            UserSeriesTracking.status == "watched",
            UserSeriesTracking.updated_at.is_not(None),
            UserSeriesTracking.updated_at >= year_start_utc,
            UserSeriesTracking.updated_at < next_year_utc,
        )
    ) or 0

    total_series = db.scalar(
        select(func.count(UserSeriesTracking.id)).where(UserSeriesTracking.user_id == user_id)
    ) or 0

    # Ultima Aggiunta (top-1 index lookup su user_series_tracking + PK lookup su tmdb_series)
    last_added_tmdb_id = db.scalar(
        select(UserSeriesTracking.series_tmdb_id)
        .where(UserSeriesTracking.user_id == user_id)
        .order_by(UserSeriesTracking.added_at.desc(), UserSeriesTracking.id.desc())
        .limit(1)
    )
    last_added = (
        db.scalar(select(TMDBSeries.title).where(TMDBSeries.tmdb_id == last_added_tmdb_id))
        if last_added_tmdb_id is not None
        else None
    )

    # Ultimo Episodio su serie attualmente in libreria (TRACKERS-066: JOIN user_series_tracking)
    last_ep = db.execute(
        select(TMDBSeries.title, TMDBEpisode.season_number, TMDBEpisode.episode_number)
        .select_from(UserEpisodeLog)
        .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
        .join(
            UserSeriesTracking,
            (UserSeriesTracking.user_id == UserEpisodeLog.user_id)
            & (UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id),
        )
        .join(TMDBSeries, TMDBSeries.tmdb_id == TMDBEpisode.series_tmdb_id)
        .where(UserEpisodeLog.user_id == user_id, UserEpisodeLog.watched_at.is_not(None))
        .order_by(UserEpisodeLog.watched_at.desc(), UserEpisodeLog.id.desc())
        .limit(1)
    ).first()
    if last_ep is None:
        last_ep = db.execute(
            select(TMDBSeries.title, TMDBEpisode.season_number, TMDBEpisode.episode_number)
            .select_from(UserEpisodeLog)
            .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
            .join(
                UserSeriesTracking,
                (UserSeriesTracking.user_id == UserEpisodeLog.user_id)
                & (UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id),
            )
            .join(TMDBSeries, TMDBSeries.tmdb_id == TMDBEpisode.series_tmdb_id)
            .where(UserEpisodeLog.user_id == user_id)
            .order_by(UserEpisodeLog.id.desc())
            .limit(1)
        ).first()
    last_ep_str = f"{last_ep[0]} S{last_ep[1]:02}E{last_ep[2]:02}" if last_ep else None

    # Ultima Completata (top-1 index lookup + PK lookup)
    last_comp_tmdb_id = db.scalar(
        select(UserSeriesTracking.series_tmdb_id)
        .where(
            UserSeriesTracking.user_id == user_id,
            UserSeriesTracking.status == "watched",
            UserSeriesTracking.updated_at.is_not(None),
        )
        .order_by(UserSeriesTracking.updated_at.desc(), UserSeriesTracking.id.desc())
        .limit(1)
    )
    if last_comp_tmdb_id is None:
        last_comp_tmdb_id = db.scalar(
            select(UserSeriesTracking.series_tmdb_id)
            .where(UserSeriesTracking.user_id == user_id, UserSeriesTracking.status == "watched")
            .order_by(UserSeriesTracking.added_at.desc(), UserSeriesTracking.id.desc())
            .limit(1)
        )
    last_completed = (
        db.scalar(select(TMDBSeries.title).where(TMDBSeries.tmdb_id == last_comp_tmdb_id))
        if last_comp_tmdb_id is not None
        else None
    )

    return {
        "ep_count": ep_count,
        "series_comp": series_comp,
        "total_series": total_series,
        "last_added": last_added,
        "last_ep": last_ep_str,
        "last_completed": last_completed,
    }

from backend.domains.trackers.models import MediaList, MediaListItem

def get_media_lists(db: Session, user_id: int) -> Sequence[MediaList]:
    stmt = (
        select(MediaList)
        .where(MediaList.user_id == user_id)
        .options(
            selectinload(MediaList.items).selectinload(MediaListItem.series),
            selectinload(MediaList.items).selectinload(MediaListItem.movie),
            selectinload(MediaList.items).selectinload(MediaListItem.book),
            selectinload(MediaList.items).selectinload(MediaListItem.book_work),
        )
        .order_by(MediaList.created_at.desc())
    )
    return db.execute(stmt).scalars().all()

def get_media_list(db: Session, list_id: int, user_id: int) -> Optional[MediaList]:
    stmt = (
        select(MediaList)
        .where(MediaList.id == list_id, MediaList.user_id == user_id)
        .options(
            selectinload(MediaList.items).selectinload(MediaListItem.series),
            selectinload(MediaList.items).selectinload(MediaListItem.movie),
            selectinload(MediaList.items).selectinload(MediaListItem.book),
            selectinload(MediaList.items).selectinload(MediaListItem.book_work),
        )
    )
    return db.execute(stmt).scalar_one_or_none()

def create_media_list(db: Session, media_list: MediaList) -> MediaList:
    db.add(media_list)
    db.commit()
    db.refresh(media_list)
    return media_list

def update_media_list(db: Session, media_list: MediaList) -> MediaList:
    db.commit()
    db.refresh(media_list)
    return media_list

def delete_media_list(db: Session, media_list: MediaList) -> None:
    db.delete(media_list)
    db.commit()

def add_item_to_media_list(db: Session, item: MediaListItem) -> MediaListItem:
    db.add(item)
    db.commit()
    db.refresh(item)
    return item

def delete_item_from_media_list(db: Session, item: MediaListItem) -> None:
    db.delete(item)
    db.commit()

def get_media_list_item(db: Session, item_id: int) -> Optional[MediaListItem]:
    stmt = select(MediaListItem).where(MediaListItem.id == item_id)
    return db.execute(stmt).scalar_one_or_none()

from backend.domains.social.models import Friendship
from backend.domains.notifications.models import Interaction
from backend.domains.users.models import User

def get_friends_series_logs(db: Session, current_user_id: int, tmdb_id: int) -> List[dict]:
    from sqlalchemy import or_
    friendships = db.query(Friendship).filter(
        or_(
            Friendship.requester_id == current_user_id,
            Friendship.addressee_id == current_user_id
        ),
        Friendship.status == 'accepted'
    ).all()
    
    friend_ids = [
        f.addressee_id if f.requester_id == current_user_id else f.requester_id
        for f in friendships
    ]
    
    if not friend_ids:
        return []
    
    stmt = (
        select(UserSeriesTracking, User, UserSeriesLog)
        .join(User, User.id == UserSeriesTracking.user_id)
        .outerjoin(UserSeriesLog, (UserSeriesLog.user_id == UserSeriesTracking.user_id) & (UserSeriesLog.series_tmdb_id == UserSeriesTracking.series_tmdb_id))
        .where(
            UserSeriesTracking.series_tmdb_id == tmdb_id,
            UserSeriesTracking.user_id.in_(friend_ids)
        )
    )
    results = db.execute(stmt).all()

    from backend.domains.trackers.comments_loader import load_review_comments_map
    from backend.domains.trackers.review_tag_service import get_tags_map_for_series_logs
    visible_log_ids = [
        log.id for _, _, log in results if log is not None and log.review_visibility != "private"
    ]
    tags_map = get_tags_map_for_series_logs(db, visible_log_ids)
    comments_map = load_review_comments_map(
        db,
        "SERIES_REVIEW_COMMENT",
        visible_log_ids,
        stringify_ids_and_dates=True,
    )

    logs_data = []
    for tracking, user, log in results:
        updated_date_str = ""
        if log and log.updated_at:
            updated_date_str = log.updated_at.isoformat()
        elif tracking.updated_at:
            updated_date_str = tracking.updated_at.isoformat()
        elif tracking.added_at:
            updated_date_str = tracking.added_at.isoformat()

        is_visible = bool(log and log.review_visibility != "private")
        logs_data.append({
            "id": log.id if log else -tracking.id,
            "friend_id": user.id,
            "friend_name": user.username,
            "friend_avatar": user.profile_picture_url,
            "status": tracking.status,
            "rating": log.rating if log else None,
            "notes": log.notes if is_visible else None,
            "review_visibility": log.review_visibility if log else "friends_only",
            "updated_at": updated_date_str,
            "comments": comments_map.get(log.id, []) if is_visible else [],
            "tags": tags_map.get(log.id, []) if is_visible else [],
        })
        
    return logs_data

def get_friends_episode_logs(db: Session, current_user_id: int, episode_id: int) -> List[dict]:
    from backend.domains.trackers.comments_loader import load_review_comments_map

    friend_ids_q1 = select(Friendship.addressee_id).where(
        Friendship.requester_id == current_user_id, Friendship.status == 'accepted'
    )
    friend_ids_q2 = select(Friendship.requester_id).where(
        Friendship.addressee_id == current_user_id, Friendship.status == 'accepted'
    )
    
    stmt = (
        select(UserEpisodeLog, User)
        .join(User, User.id == UserEpisodeLog.user_id)
        .where(
            UserEpisodeLog.episode_id == episode_id,
            UserEpisodeLog.user_id.in_(friend_ids_q1.union(friend_ids_q2))
        )
    )
    results = db.execute(stmt).all()

    visible_log_ids = [
        tracking.id for tracking, _ in results if tracking.review_visibility != "private"
    ]
    comments_map = load_review_comments_map(
        db,
        "EPISODE_REVIEW_COMMENT",
        visible_log_ids,
        stringify_ids_and_dates=False,
    )

    logs_data = []
    for tracking, user in results:
        is_visible = tracking.review_visibility != "private"
        logs_data.append({
            "id": tracking.id,
            "friend_id": user.id,
            "friend_name": user.username,
            "friend_avatar": user.profile_picture_url,
            "rating": tracking.rating,
            "notes": tracking.notes if is_visible else None,
            "review_visibility": tracking.review_visibility,
            "watched_at": tracking.watched_at,
            "comments": comments_map.get(tracking.id, []) if is_visible else [],
        })
        
    return logs_data




