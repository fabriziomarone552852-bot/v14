"""
Impact simulator and single-transaction atomic applier for Bingers placeholder cleanup (`v15.9.12.1`).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from backend.domains.trackers.bingers_episode_matcher import TMDBCleanupPrefetchError
from backend.domains.trackers.bingers_status_recompute import (
    compute_expected_tracking_status,
    recompute_series_tracking_statuses_in_db,
)
from backend.domains.trackers.bingers_utils import ensure_utc
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    TVQuote,
    UserEpisodeLog,
    UserSeriesTracking,
)
from backend.domains.trackers.progress_triggers_ddl import (
    install_progress_dirty_triggers,
)
from backend.domains.trackers.series_progress_jobs import (
    ConsistencyCheckResult,
    run_series_progress_consistency_check,
)

if TYPE_CHECKING:
    from backend.domains.trackers.bingers_phantom_cleanup import (
        EpisodeActionPlan,
        SeriesCleanupPlan,
        UserSeriesImpact,
    )


def simulate_user_impacts_for_series(
    s_obj: TMDBSeries,
    s_eps: Sequence[TMDBEpisode],
    actions: Sequence["EpisodeActionPlan"],
    trackings: Sequence[UserSeriesTracking],
    logs_by_ep_user: Mapping[Tuple[int, int], Sequence[UserEpisodeLog]],
    users_map: Mapping[int, str],
    involved_uids: Sequence[int],
    today_rome: date,
) -> List["UserSeriesImpact"]:
    from backend.domains.trackers.bingers_phantom_cleanup import (
        UserSeriesImpact,
        _classify_log_merge_rule,
    )

    action_by_ep_id = {a.phantom_ep_id: a for a in actions}
    ep_by_id = {e.id: e for e in s_eps}
    tracking_by_uid = {t.user_id: t for t in trackings}

    reg_eps_before = [e for e in s_eps if e.season_number > 0]
    deleted_ep_ids = {
        a.phantom_ep_id
        for a in actions
        if a.action in ("REMAP_TO_REAL_TMDB", "DUPLICATE_OVERFLOW_DROP")
    }
    hydrated_meta_by_id = {
        a.phantom_ep_id: a.hydrate_meta
        for a in actions
        if a.action == "HYDRATE_IN_PLACE" and a.hydrate_meta is not None
    }

    reg_eps_after: List[TMDBEpisode] = []
    for e in reg_eps_before:
        if e.id in deleted_ep_ids:
            continue
        if e.id in hydrated_meta_by_id:
            hm = hydrated_meta_by_id[e.id]
            reg_eps_after.append(
                TMDBEpisode(
                    id=e.id,
                    series_tmdb_id=e.series_tmdb_id,
                    season_number=e.season_number,
                    episode_number=e.episode_number,
                    title=hm.title,
                    overview=hm.overview,
                    air_date=hm.air_date,
                    still_path=hm.still_path,
                    vote_average=hm.vote_average,
                    runtime=hm.runtime,
                )
            )
        else:
            reg_eps_after.append(e)

    impacts: List[UserSeriesImpact] = []
    for uid in involved_uids:
        tr = tracking_by_uid.get(uid)
        st_before = tr.status if tr is not None else "untracked"

        logs_before = sum(len(logs_by_ep_user.get((e.id, uid), ())) for e in s_eps)
        watched_reg_ids_before = {
            e.id for e in reg_eps_before if logs_by_ep_user.get((e.id, uid))
        }

        # Simulate per-episode log counts after cleanup
        sim_counts: Dict[int, int] = {
            e.id: len(logs_by_ep_user.get((e.id, uid), ()))
            for e in s_eps
            if e.id not in deleted_ep_ids
        }
        for act in actions:
            p_cnt = len(logs_by_ep_user.get((act.phantom_ep_id, uid), ()))
            if act.action == "REMAP_TO_REAL_TMDB" and act.target_ep_id is not None and p_cnt > 0:
                cur_r = sim_counts.get(act.target_ep_id, 0)
                _rule, merged_cnt = _classify_log_merge_rule(cur_r, p_cnt)
                sim_counts[act.target_ep_id] = merged_cnt

        logs_after = sum(sim_counts.values())
        watched_reg_ids_after = {
            e.id for e in reg_eps_after if sim_counts.get(e.id, 0) > 0 and e.id in ep_by_id
        }

        has_synced_after = any(
            e.air_date is not None or e.still_path is not None or e.overview is not None
            for e in reg_eps_after
        )
        st_after = (
            compute_expected_tracking_status(
                current_status=st_before,
                tmdb_status=s_obj.tmdb_status,
                total_episodes_hint=s_obj.total_episodes,
                regular_episodes=reg_eps_after,
                watched_ep_ids=watched_reg_ids_after,
                has_synced_catalog=has_synced_after,
                today_rome=today_rome,
            )
            if tr is not None
            else "untracked"
        )

        impacts.append(
            UserSeriesImpact(
                user_id=uid,
                username=users_map.get(uid, f"user_{uid}"),
                status_before=st_before,
                status_after=st_after,
                reg_watched_before=len(watched_reg_ids_before),
                reg_total_before=len(reg_eps_before),
                reg_watched_after=len(watched_reg_ids_after),
                reg_total_after=len(reg_eps_after),
                logs_before=logs_before,
                logs_after=logs_after,
            )
        )
    return impacts


def _pick_oldest_timestamp(
    dt_a: Optional[datetime], dt_b: Optional[datetime]
) -> Optional[datetime]:
    ua = ensure_utc(dt_a)
    ub = ensure_utc(dt_b)
    if ua is not None and ub is not None:
        return ua if ua <= ub else ub
    return ua if ua is not None else ub


def _merge_logs_onto_target_episode(
    db: Session,
    phantom_ep_id: int,
    target_ep_id: int,
) -> Tuple[int, int]:
    """
    Remap logs from `phantom_ep_id` to `target_ep_id` without creating duplicate watches.
    Returns `(moved_or_kept_logs, dropped_duplicate_logs)`.
    """
    phan_logs = (
        db.execute(
            select(UserEpisodeLog)
            .where(UserEpisodeLog.episode_id == phantom_ep_id)
            .order_by(UserEpisodeLog.id.asc())
        )
        .scalars()
        .all()
    )
    if not phan_logs:
        db.execute(
            update(TVQuote).where(TVQuote.episode_id == phantom_ep_id).values(episode_id=target_ep_id)
        )
        return 0, 0

    real_logs = (
        db.execute(
            select(UserEpisodeLog)
            .where(UserEpisodeLog.episode_id == target_ep_id)
            .order_by(UserEpisodeLog.id.asc())
        )
        .scalars()
        .all()
    )

    phan_by_u: Dict[int, List[UserEpisodeLog]] = defaultdict(list)
    real_by_u: Dict[int, List[UserEpisodeLog]] = defaultdict(list)
    for lg in phan_logs:
        phan_by_u[lg.user_id].append(lg)
    for lg in real_logs:
        real_by_u[lg.user_id].append(lg)

    moved_cnt = 0
    dropped_cnt = 0

    for uid, p_list in phan_by_u.items():
        r_list = real_by_u.get(uid, [])
        if not r_list:
            for pl in p_list:
                pl.episode_id = target_ep_id
                moved_cnt += 1
            continue

        # Target already watched: keep max(len(r_list), len(p_list)) logs, preserving oldest dates
        desired_total = max(len(r_list), len(p_list))
        combined_sorted = sorted(
            [*r_list, *p_list],
            key=lambda x: (
                0 if x.watched_at is not None else 1,
                ensure_utc(x.watched_at) or datetime.max.replace(tzinfo=ensure_utc(datetime.now()).tzinfo),
                x.id,
            ),
        )
        oldest_dt: Optional[datetime] = None
        for cand in combined_sorted:
            oldest_dt = _pick_oldest_timestamp(oldest_dt, cand.watched_at)

        # Anchor oldest timestamp and any missing metadata onto first existing real log
        primary_real = r_list[0]
        if oldest_dt is not None:
            primary_real.watched_at = oldest_dt
        for pl in p_list:
            if primary_real.rating is None and pl.rating is not None:
                primary_real.rating = pl.rating
            if not (primary_real.notes or "").strip() and (pl.notes or "").strip():
                primary_real.notes = pl.notes
            if primary_real.viewing_platform_id is None and pl.viewing_platform_id is not None:
                primary_real.viewing_platform_id = pl.viewing_platform_id

        extra_needed = max(0, desired_total - len(r_list))
        p_sorted = sorted(
            p_list,
            key=lambda x: (0 if x.watched_at is not None else 1, ensure_utc(x.watched_at) or oldest_dt or datetime.now(), x.id),
        )
        for idx, pl in enumerate(p_sorted):
            if idx < extra_needed:
                pl.episode_id = target_ep_id
                moved_cnt += 1
            else:
                db.delete(pl)
                dropped_cnt += 1

    db.execute(
        update(TVQuote).where(TVQuote.episode_id == phantom_ep_id).values(episode_id=target_ep_id)
    )
    db.flush()
    return moved_cnt, dropped_cnt


@dataclass(frozen=True)
class CleanupExecutionResult:
    hydrated_episodes: int
    remapped_episodes: int
    dropped_overflow_episodes: int
    kept_s00_episodes: int
    skipped_unsafe_episodes: int
    moved_logs: int
    merged_duplicate_logs_dropped: int
    status_transitions: Dict[Tuple[int, int], Tuple[str, str]]
    coherence_first_pass: Optional[ConsistencyCheckResult]
    coherence_verify_pass: Optional[ConsistencyCheckResult]


def apply_bingers_phantom_cleanup(
    db: Session,
    plans: Sequence["SeriesCleanupPlan"],
    *,
    run_coherence_check: bool = True,
) -> CleanupExecutionResult:
    """
    Execute all safe actions in `plans` inside ONE single atomic DB transaction (zero HTTP calls),
    recompute `UserSeriesTracking.status`, and optionally run two passes of `user_series_progress`
    consistency check to verify 0 residual differences.
    """
    # Pre-transaction validation: every HYDRATE_IN_PLACE action must already have complete TMDB metadata
    for s_plan in plans:
        for act in s_plan.episode_actions:
            if act.action == "HYDRATE_IN_PLACE":
                if act.hydrate_meta is None or not act.hydrate_meta.has_meaningful_metadata():
                    raise TMDBCleanupPrefetchError(
                        f"Dati TMDB mancanti o incompleti per HYDRATE_IN_PLACE su serie "
                        f"{s_plan.series_tmdb_id} S{act.src_coord[0]:02d}E{act.src_coord[1]:02d} (id={act.phantom_ep_id})"
                    )

    # Ensure clean transaction start (no leftover read state)
    db.rollback()

    hydrated = remapped = dropped_overflow = kept_s00 = skipped_unsafe = 0
    moved_logs = merged_dropped_logs = 0
    ep_ids_to_delete: List[int] = []
    touched_series_ids: Set[int] = set()

    try:
        if db.connection().dialect.name == "postgresql":
            install_progress_dirty_triggers(db.connection())

        for s_plan in plans:
            for act in s_plan.episode_actions:
                if act.action == "HYDRATE_IN_PLACE" and act.hydrate_meta is not None:
                    ep = db.get(TMDBEpisode, act.phantom_ep_id)
                    if ep is not None:
                        hm = act.hydrate_meta
                        ep.title = hm.title
                        ep.overview = hm.overview
                        ep.air_date = hm.air_date
                        ep.still_path = hm.still_path
                        ep.vote_average = hm.vote_average
                        if hm.runtime is not None:
                            ep.runtime = hm.runtime
                        hydrated += 1
                        touched_series_ids.add(s_plan.series_tmdb_id)
                elif act.action == "REMAP_TO_REAL_TMDB" and act.target_ep_id is not None:
                    mv, dr = _merge_logs_onto_target_episode(db, act.phantom_ep_id, act.target_ep_id)
                    moved_logs += mv
                    merged_dropped_logs += dr
                    ep_ids_to_delete.append(act.phantom_ep_id)
                    remapped += 1
                    touched_series_ids.add(s_plan.series_tmdb_id)
                elif act.action == "DUPLICATE_OVERFLOW_DROP":
                    ep_ids_to_delete.append(act.phantom_ep_id)
                    dropped_overflow += 1
                    touched_series_ids.add(s_plan.series_tmdb_id)
                elif act.action == "KEEP_UNMATCHED_S00":
                    kept_s00 += 1
                else:
                    skipped_unsafe += 1

        if ep_ids_to_delete:
            db.flush()
            for i in range(0, len(ep_ids_to_delete), 500):
                chunk = ep_ids_to_delete[i : i + 500]
                db.execute(delete(TMDBEpisode).where(TMDBEpisode.id.in_(chunk)))
            db.flush()

        transitions = recompute_series_tracking_statuses_in_db(
            db, touched_series_ids, apply_changes=True
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    first_pass: Optional[ConsistencyCheckResult] = None
    verify_pass: Optional[ConsistencyCheckResult] = None
    if run_coherence_check:
        first_pass = run_series_progress_consistency_check(db, trigger_source="cleanup_apply")
        verify_pass = run_series_progress_consistency_check(db, trigger_source="cleanup_verify")

    return CleanupExecutionResult(
        hydrated_episodes=hydrated,
        remapped_episodes=remapped,
        dropped_overflow_episodes=dropped_overflow,
        kept_s00_episodes=kept_s00,
        skipped_unsafe_episodes=skipped_unsafe,
        moved_logs=moved_logs,
        merged_duplicate_logs_dropped=merged_dropped_logs,
        status_transitions=transitions,
        coherence_first_pass=first_pass,
        coherence_verify_pass=verify_pass,
    )
