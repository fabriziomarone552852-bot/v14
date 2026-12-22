"""
Scenari condivisi (1..10) per verificare l'equivalenza 1:1 dei trigger minimali di
Dirty Marking tra SQLite 3 e PostgreSQL 17 (`user_series_progress_dirty`).
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Dict, List, Set, Tuple

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesTracking,
    UserTVPlatform,
)
from backend.domains.trackers.progress_models import UserSeriesProgressDirty
from backend.domains.trackers.progress_triggers_ddl import (
    set_progress_triggers_enabled,
)
from backend.domains.users.models import User

DirtyPair = Tuple[int, int]


def _pop_dirty_for_users(db: Session, user_ids: Set[int]) -> Set[DirtyPair]:
    db.flush()
    rows = (
        db.connection()
        .execute(
            select(
                UserSeriesProgressDirty.user_id,
                UserSeriesProgressDirty.series_tmdb_id,
            ).where(UserSeriesProgressDirty.user_id.in_(user_ids))
        )
        .all()
    )
    found = {(int(u), int(s)) for u, s in rows}
    if found:
        db.connection().execute(
            delete(UserSeriesProgressDirty).where(UserSeriesProgressDirty.user_id.in_(user_ids))
        )
    db.commit()
    return found


def run_ten_trigger_equivalence_scenarios(
    db: Session,
    *,
    tmdb_base: int = 999_900_010,
    uname_prefix: str = "__trig_eq__",
) -> Dict[str, List[DirtyPair]]:
    """
    Esegue gli stessi 10 scenari su una sessione SQLite o PostgreSQL 17 e restituisce
    le coppie `(user_idx, series_idx)` marcate dirty a ogni passo (normalizzate su indici 1..2
    cosi' l'output e' confrontabile `==` bit-per-bit tra SQLite e PostgreSQL 17).
    """
    now_utc = datetime(2026, 12, 20, 12, 0, 0, tzinfo=timezone.utc)
    s1_id, s2_id, s3_id = tmdb_base + 1, tmdb_base + 2, tmdb_base + 3

    u1 = User(username=f"{uname_prefix}_u1", email=f"{uname_prefix}_u1@test.local", password_hash="x")
    u2 = User(username=f"{uname_prefix}_u2", email=f"{uname_prefix}_u2@test.local", password_hash="x")
    u_del = User(username=f"{uname_prefix}_udel", email=f"{uname_prefix}_udel@test.local", password_hash="x")
    db.add_all([u1, u2, u_del])
    db.flush()

    s1 = TMDBSeries(tmdb_id=s1_id, title="Trig Series 1", tmdb_status="Ended", first_air_date=date(2024, 1, 1), last_sync_at=now_utc)
    s2 = TMDBSeries(tmdb_id=s2_id, title="Trig Series 2", tmdb_status="Ended", first_air_date=date(2024, 1, 1), last_sync_at=now_utc)
    s_del = TMDBSeries(tmdb_id=s3_id, title="Trig Series Del", tmdb_status="Ended", first_air_date=date(2024, 1, 1), last_sync_at=now_utc)
    db.add_all([s1, s2, s_del])
    db.flush()

    ep1 = TMDBEpisode(series_tmdb_id=s1_id, season_number=1, episode_number=1, title="S1E1", air_date=date(2024, 1, 1), runtime=45)
    ep2 = TMDBEpisode(series_tmdb_id=s2_id, season_number=1, episode_number=1, title="S2E1", air_date=date(2024, 1, 2), runtime=50)
    db.add_all([ep1, ep2])
    db.commit()

    uid_to_idx = {u1.id: 1, u2.id: 2, u_del.id: 3}
    sid_to_idx = {s1_id: 1, s2_id: 2, s3_id: 3}
    managed_uids = {u1.id, u2.id, u_del.id}

    def norm(pairs: Set[DirtyPair]) -> List[DirtyPair]:
        return sorted((uid_to_idx[u], sid_to_idx[s]) for u, s in pairs if u in uid_to_idx and s in sid_to_idx)

    _pop_dirty_for_users(db, managed_uids)
    results: Dict[str, List[DirtyPair]] = {}

    # 1. INSERT user_series_tracking
    t1 = UserSeriesTracking(user_id=u1.id, series_tmdb_id=s1_id, status="watching", is_rewatching=False, added_at=now_utc)
    t2 = UserSeriesTracking(user_id=u2.id, series_tmdb_id=s2_id, status="watching", is_rewatching=False, added_at=now_utc)
    t1_s2 = UserSeriesTracking(user_id=u1.id, series_tmdb_id=s2_id, status="to_watch", is_rewatching=False, added_at=now_utc)
    db.add_all([t1, t2, t1_s2])
    db.commit()
    results["01_tracking_insert"] = norm(_pop_dirty_for_users(db, managed_uids))

    # 2. UPDATE user_series_tracking: irrelevant vs relevant
    db.execute(update(UserSeriesTracking).where(UserSeriesTracking.id == t1.id).values(custom_poster_path="/new.jpg"))
    db.commit()
    results["02a_tracking_update_noop"] = norm(_pop_dirty_for_users(db, managed_uids))

    db.execute(update(UserSeriesTracking).where(UserSeriesTracking.id == t1.id).values(is_rewatching=True))
    db.commit()
    results["02b_tracking_update_rewatch"] = norm(_pop_dirty_for_users(db, managed_uids))

    # 3. INSERT & UPDATE (noop vs relevant) on tv_user_episode_logs
    plat = UserTVPlatform(user_id=u1.id, name="Netflix")
    db.add(plat)
    db.flush()
    log1 = UserEpisodeLog(user_id=u1.id, episode_id=ep1.id, watched_at=now_utc, viewing_platform_id=plat.id, notes="ok")
    db.add(log1)
    db.commit()
    results["03a_eplog_insert"] = norm(_pop_dirty_for_users(db, managed_uids))

    db.execute(update(UserEpisodeLog).where(UserEpisodeLog.id == log1.id).values(notes="changed note only", rating=9.0))
    db.commit()
    results["03b_eplog_update_noop"] = norm(_pop_dirty_for_users(db, managed_uids))

    # 4. Move UPDATE on tv_user_episode_logs (episode_id s1 -> s2 AND user_id u1 -> u2)
    db.execute(update(UserEpisodeLog).where(UserEpisodeLog.id == log1.id).values(episode_id=ep2.id, user_id=u2.id))
    db.commit()
    results["04_eplog_move_old_and_new"] = norm(_pop_dirty_for_users(db, managed_uids))
    # Move back to u1 + ep1 for platform scenarios
    db.execute(update(UserEpisodeLog).where(UserEpisodeLog.id == log1.id).values(episode_id=ep1.id, user_id=u1.id))
    db.commit()
    _pop_dirty_for_users(db, managed_uids)

    # 5. Unchanged TMDB sync UPDATE on tmdb_episodes -> 0 dirty rows!
    db.execute(
        update(TMDBEpisode)
        .where(TMDBEpisode.id == ep1.id)
        .values(title="Retitled by TMDB", overview="Long overview", still_path="/still.jpg")
    )
    db.commit()
    results["05_tmdb_sync_unchanged_noop"] = norm(_pop_dirty_for_users(db, managed_uids))

    # 6. Relevant UPDATE on tmdb_episodes (runtime / air_date)
    db.execute(update(TMDBEpisode).where(TMDBEpisode.id == ep2.id).values(runtime=55))
    db.commit()
    results["06_tmdb_ep_runtime_changed"] = norm(_pop_dirty_for_users(db, managed_uids))

    # 7. Move UPDATE on tmdb_episodes.series_tmdb_id (s1 -> s2, then restore)
    ep_temp = TMDBEpisode(series_tmdb_id=s1_id, season_number=1, episode_number=2, title="MoveMe", air_date=date(2024, 1, 5), runtime=40)
    db.add(ep_temp)
    db.commit()
    _pop_dirty_for_users(db, managed_uids)

    db.execute(update(TMDBEpisode).where(TMDBEpisode.id == ep_temp.id).values(series_tmdb_id=s2_id))
    db.commit()
    results["07_tmdb_ep_move_series"] = norm(_pop_dirty_for_users(db, managed_uids))

    # 8. tv_user_platforms UPDATE (noop vs rename)
    db.execute(update(UserTVPlatform).where(UserTVPlatform.id == plat.id).values(name="Netflix"))
    db.commit()
    results["08a_platform_rename_noop"] = norm(_pop_dirty_for_users(db, managed_uids))

    db.execute(update(UserTVPlatform).where(UserTVPlatform.id == plat.id).values(name="Pirati 🏴‍☠️ 4K"))
    db.commit()
    results["08b_platform_renamed"] = norm(_pop_dirty_for_users(db, managed_uids))

    # 9. tv_user_platforms DELETE -> ON DELETE SET NULL fires AFTER UPDATE on tv_user_episode_logs!
    db.execute(delete(UserTVPlatform).where(UserTVPlatform.id == plat.id))
    db.commit()
    results["09_platform_deleted_set_null"] = norm(_pop_dirty_for_users(db, managed_uids))

    # 10. Kill-switch disable/enable + DELETE CASCADE safety
    set_progress_triggers_enabled(db.connection(), enabled=False)
    db.commit()
    db.execute(update(TMDBEpisode).where(TMDBEpisode.id == ep1.id).values(runtime=60))
    db.commit()
    results["10a_killswitch_disabled_noop"] = norm(_pop_dirty_for_users(db, managed_uids))

    set_progress_triggers_enabled(db.connection(), enabled=True, mark_all_dirty_on_enable=False)
    db.commit()
    db.execute(update(TMDBEpisode).where(TMDBEpisode.id == ep1.id).values(runtime=61))
    db.commit()
    results["10b_killswitch_reenabled"] = norm(_pop_dirty_for_users(db, managed_uids))

    # Verify DELETE CASCADE on user and series causes 0 FK violations
    t_del = UserSeriesTracking(user_id=u_del.id, series_tmdb_id=s3_id, status="to_watch", is_rewatching=False, added_at=now_utc)
    db.add(t_del)
    db.commit()
    db.execute(delete(User).where(User.id == u_del.id))
    db.execute(delete(TMDBSeries).where(TMDBSeries.tmdb_id == s3_id))
    db.commit()
    _pop_dirty_for_users(db, managed_uids)

    return results
