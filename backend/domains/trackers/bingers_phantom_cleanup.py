"""
Analysis (dry-run) and atomic execution engine for cleaning Bingers placeholder episodes (`v15.9.12.1`).

Guarantees:
- Regular (`S > 0`) and Special (`S == 0`) placeholders are analyzed against live TMDB seasons & `episode_groups`.
- `HYDRATE_IN_PLACE`: updates existing row when `(season, episode)` exists on TMDB with real metadata.
- `REMAP_TO_REAL_TMDB`: moves logs to canonical TMDB episode without creating duplicate watches
  (keeps `max(R, P)` logs, preserving the oldest `watched_at` when `R >= 1` and `P == 1`).
- `DUPLICATE_OVERFLOW_DROP`: removes within-season double-episode overflows only when the user has
  watched 100% of real episodes of that season and 0 ratings/notes/quotes sit on the placeholder.
- `KEEP_UNMATCHED_S00`: prudent S00 rule — unmatched S00 placeholders are NEVER deleted.
- `UNSAFE_SKIP`: if any regular (`S > 0`) placeholder of a series lacks a safe mapping/overflow proof,
  the series' regular placeholders are left untouched and flagged.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, List, Mapping, Optional, Sequence, Set, Tuple

import httpx
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from backend.domains.trackers import service as trackers_service
from backend.domains.trackers.bingers_episode_matcher import (
    Coord,
    build_series_episode_remap_table,
    is_bingers_placeholder_episode,
)
from backend.domains.trackers.bingers_phantom_apply import (
    CleanupExecutionResult,
    apply_bingers_phantom_cleanup,
    simulate_user_impacts_for_series,
)
from backend.domains.trackers.bingers_phantom_tmdb_loader import (
    LiveTMDBEpisodeMeta,
    fetch_live_series_bundle as _fetch_live_series_bundle,
)
from backend.domains.trackers.bingers_status_recompute import (
    ROME_TZ,
)
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    TVQuote,
    UserEpisodeLog,
    UserSeriesTracking,
)
from backend.domains.users.models import User


@dataclass(frozen=True)
class EpisodeActionPlan:
    phantom_ep_id: int
    src_coord: Coord
    action: str  # HYDRATE_IN_PLACE | REMAP_TO_REAL_TMDB | DUPLICATE_OVERFLOW_DROP | KEEP_UNMATCHED_S00 | UNSAFE_SKIP
    target_ep_id: Optional[int] = None
    target_coord: Optional[Coord] = None
    target_title: Optional[str] = None
    hydrate_meta: Optional[LiveTMDBEpisodeMeta] = None
    remap_method: Optional[str] = None
    user_merge_rules: Dict[str, str] = field(default_factory=dict)  # username -> rule
    reason: Optional[str] = None


@dataclass(frozen=True)
class UserSeriesImpact:
    user_id: int
    username: str
    status_before: str
    status_after: str
    reg_watched_before: int
    reg_total_before: int
    reg_watched_after: int
    reg_total_after: int
    logs_before: int
    logs_after: int


@dataclass(frozen=True)
class SeriesCleanupPlan:
    series_tmdb_id: int
    series_title: str
    tmdb_status: Optional[str]
    series_classification: str
    unsafe_reason: Optional[str]
    episode_actions: List[EpisodeActionPlan]
    user_impacts: List[UserSeriesImpact]


def _classify_log_merge_rule(real_count: int, phan_count: int) -> Tuple[str, int]:
    """Return `(rule_name, resulting_total_logs_on_target)` following Precisazione 1."""
    if phan_count == 0:
        return "NO_LOGS", real_count
    if real_count == 0:
        return ("MOVE_TO_UNWATCHED" if phan_count == 1 else "MOVE_REWATCH_PLAYS"), phan_count
    if real_count == 1 and phan_count == 1:
        return "MERGE_KEEP_OLDEST_DATE", 1
    return "MERGE_PRESERVE_REWATCH_PLAYS", max(real_count, phan_count)


async def analyze_bingers_phantom_cleanup(
    db: Session,
    *,
    only_series_id: Optional[int] = None,
) -> List[SeriesCleanupPlan]:
    """Analyze all series with Bingers placeholder episodes in read-only mode."""
    stmt = select(TMDBEpisode).order_by(
        TMDBEpisode.series_tmdb_id, TMDBEpisode.season_number, TMDBEpisode.episode_number, TMDBEpisode.id
    )
    if only_series_id is not None:
        stmt = stmt.where(TMDBEpisode.series_tmdb_id == only_series_id)

    all_eps = db.execute(stmt).scalars().all()
    eps_by_series: Dict[int, List[TMDBEpisode]] = defaultdict(list)
    for ep in all_eps:
        eps_by_series[ep.series_tmdb_id].append(ep)

    affected_sids = sorted(
        sid for sid, eps in eps_by_series.items() if any(is_bingers_placeholder_episode(e) for e in eps)
    )
    if not affected_sids:
        return []

    if only_series_id is None:
        # Ensure we loaded ALL episodes of affected_sids (already true since no filter)
        pass

    series_map: Dict[int, TMDBSeries] = {
        s.tmdb_id: s
        for s in db.execute(select(TMDBSeries).where(TMDBSeries.tmdb_id.in_(affected_sids))).scalars().all()
    }
    users_map: Dict[int, str] = {
        u.id: u.username for u in db.execute(select(User)).scalars().all()
    }
    trackings_by_series: Dict[int, List[UserSeriesTracking]] = defaultdict(list)
    for tr in (
        db.execute(select(UserSeriesTracking).where(UserSeriesTracking.series_tmdb_id.in_(affected_sids)))
        .scalars()
        .all()
    ):
        trackings_by_series[tr.series_tmdb_id].append(tr)

    aff_ep_ids = [e.id for sid in affected_sids for e in eps_by_series[sid]]
    logs_by_ep_user: Dict[Tuple[int, int], List[UserEpisodeLog]] = defaultdict(list)
    users_with_logs_by_series: Dict[int, Set[int]] = defaultdict(set)
    ep_to_sid = {e.id: e.series_tmdb_id for sid in affected_sids for e in eps_by_series[sid]}
    for i in range(0, len(aff_ep_ids), 2000):
        chunk = aff_ep_ids[i : i + 2000]
        for lg in db.execute(select(UserEpisodeLog).where(UserEpisodeLog.episode_id.in_(chunk))).scalars().all():
            logs_by_ep_user[(lg.episode_id, lg.user_id)].append(lg)
            users_with_logs_by_series[ep_to_sid[lg.episode_id]].add(lg.user_id)

    quoted_ep_ids: Set[int] = set()
    for i in range(0, len(aff_ep_ids), 2000):
        chunk = aff_ep_ids[i : i + 2000]
        quoted_ep_ids.update(
            db.execute(select(TVQuote.episode_id).where(TVQuote.episode_id.in_(chunk)).distinct()).scalars().all()
        )

    # Detach/snapshot read objects before closing the read transaction so ZERO DB transaction
    # is held open while pre-fetching TMDB data over HTTP.
    db.expunge_all()
    db.rollback()

    headers = trackers_service.get_tmdb_headers()
    sem = asyncio.Semaphore(5)
    seasons_to_probe: Dict[int, Set[int]] = {
        sid: {e.season_number for e in eps_by_series[sid] if is_bingers_placeholder_episode(e)}
        for sid in affected_sids
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        fetched = await asyncio.gather(
            *[
                _fetch_live_series_bundle(
                    client, sem, sid, seasons_to_probe[sid], headers, strict_complete=True
                )
                for sid in affected_sids
            ]
        )
    live_by_sid = {sid: fetched[idx][0] for idx, sid in enumerate(affected_sids)}
    groups_by_sid = {sid: fetched[idx][1] for idx, sid in enumerate(affected_sids)}

    today_rome = datetime.now(ROME_TZ).date()
    plans: List[SeriesCleanupPlan] = []

    for sid in affected_sids:
        s_obj = series_map[sid]
        s_eps = eps_by_series[sid]
        live_eps = live_by_sid[sid]
        groups = groups_by_sid[sid]

        real_ep_by_coord: Dict[Coord, TMDBEpisode] = {}
        hydratable: Dict[Coord, Tuple[TMDBEpisode, LiveTMDBEpisodeMeta]] = {}
        unresolved_phantoms: List[TMDBEpisode] = []

        for ep in s_eps:
            c = (ep.season_number, ep.episode_number)
            if not is_bingers_placeholder_episode(ep):
                real_ep_by_coord[c] = ep
            else:
                meta = live_eps.get(c)
                if meta is not None and meta.has_meaningful_metadata():
                    hydratable[c] = (ep, meta)
                    real_ep_by_coord[c] = ep
                else:
                    unresolved_phantoms.append(ep)

        involved_uids = sorted(
            {t.user_id for t in trackings_by_series[sid]} | users_with_logs_by_series[sid]
        )
        phantom_ep_ids = {ep.id for ep in unresolved_phantoms}
        users_on_phantoms = {
            uid
            for uid in involved_uids
            if any(logs_by_ep_user.get((peid, uid)) for peid in phantom_ep_ids)
        }
        # Reconstruct the Bingers watched coordinate set: unresolved phantoms + real episodes watched by those users
        candidate_coords_for_remap: Set[Coord] = {
            (ep.season_number, ep.episode_number) for ep in unresolved_phantoms
        }
        for ep in s_eps:
            if ep.id not in phantom_ep_ids:
                if any(logs_by_ep_user.get((ep.id, uid)) for uid in (users_on_phantoms or involved_uids)):
                    candidate_coords_for_remap.add((ep.season_number, ep.episode_number))

        remap_res = build_series_episode_remap_table(
            set(real_ep_by_coord.keys()), candidate_coords_for_remap, groups
        )
        real_reg_by_season: Dict[int, List[TMDBEpisode]] = defaultdict(list)
        for (sn, _en), rep in real_ep_by_coord.items():
            if sn > 0:
                real_reg_by_season[sn].append(rep)

        actions: List[EpisodeActionPlan] = []
        unsafe_reasons: List[str] = []

        for c, (ep, meta) in sorted(hydratable.items()):
            actions.append(
                EpisodeActionPlan(
                    phantom_ep_id=ep.id,
                    src_coord=c,
                    action="HYDRATE_IN_PLACE",
                    target_ep_id=ep.id,
                    target_coord=c,
                    target_title=meta.title,
                    hydrate_meta=meta,
                )
            )

        for ep in unresolved_phantoms:
            c = (ep.season_number, ep.episode_number)
            target_c = remap_res.coord_to_target.get(c)
            if target_c is not None and target_c in real_ep_by_coord and target_c != c:
                target_ep = real_ep_by_coord[target_c]
                u_rules: Dict[str, str] = {}
                for uid in involved_uids:
                    p_cnt = len(logs_by_ep_user.get((ep.id, uid), ()))
                    if p_cnt > 0:
                        r_cnt = len(logs_by_ep_user.get((target_ep.id, uid), ()))
                        rule_name, _ = _classify_log_merge_rule(r_cnt, p_cnt)
                        u_rules[users_map.get(uid, f"user_{uid}")] = rule_name
                actions.append(
                    EpisodeActionPlan(
                        phantom_ep_id=ep.id,
                        src_coord=c,
                        action="REMAP_TO_REAL_TMDB",
                        target_ep_id=target_ep.id,
                        target_coord=target_c,
                        target_title=target_ep.title,
                        remap_method=remap_res.method_by_coord.get(c),
                        user_merge_rules=u_rules,
                    )
                )
            elif ep.season_number == 0:
                actions.append(
                    EpisodeActionPlan(
                        phantom_ep_id=ep.id,
                        src_coord=c,
                        action="KEEP_UNMATCHED_S00",
                        reason="Speciale S00 senza abbinamento TMDB sicuro: mantenuto intatto",
                    )
                )
            else:
                sn = ep.season_number
                s_reals = real_reg_by_season.get(sn, [])
                max_real_en = max((r.episode_number for r in s_reals), default=0)
                ep_has_quote = ep.id in quoted_ep_ids
                can_drop = bool(s_reals) and ep.episode_number > max_real_en and not ep_has_quote
                fail_why = ""
                if not s_reals:
                    fail_why = f"Stagione S{sn:02d} inesistente su TMDB per questa serie"
                elif ep.episode_number <= max_real_en:
                    fail_why = f"S{sn:02d}E{ep.episode_number:02d} <= max reale E{max_real_en:02d}"
                elif ep_has_quote:
                    fail_why = "Citazione collegata all'episodio"

                if can_drop:
                    for uid in involved_uids:
                        p_logs = logs_by_ep_user.get((ep.id, uid), [])
                        if not p_logs:
                            continue
                        if any(l.rating is not None or (l.notes and l.notes.strip()) for l in p_logs):
                            can_drop = False
                            fail_why = f"Log con voto/note per {users_map.get(uid, uid)}"
                            break
                        watched_s = sum(1 for r in s_reals if logs_by_ep_user.get((r.id, uid)))
                        if watched_s < len(s_reals):
                            can_drop = False
                            fail_why = (
                                f"{users_map.get(uid, uid)} ha visto {watched_s}/{len(s_reals)} "
                                f"episodi reali in S{sn:02d}"
                            )
                            break

                if can_drop:
                    actions.append(
                        EpisodeActionPlan(
                            phantom_ep_id=ep.id,
                            src_coord=c,
                            action="DUPLICATE_OVERFLOW_DROP",
                            reason=f"Eccedenza episodio doppio S{sn:02d} (100% reali S{sn:02d} già visti)",
                        )
                    )
                else:
                    unsafe_reasons.append(f"S{sn:02d}E{ep.episode_number:02d}: {fail_why}")
                    actions.append(
                        EpisodeActionPlan(
                            phantom_ep_id=ep.id,
                            src_coord=c,
                            action="UNSAFE_SKIP",
                            reason=fail_why,
                        )
                    )

        # Series-level safety: if ANY regular episode is UNSAFE_SKIP, freeze all regular modifications on this series
        if unsafe_reasons:
            frozen_actions: List[EpisodeActionPlan] = []
            for act in actions:
                if act.src_coord[0] > 0 and act.action != "UNSAFE_SKIP":
                    frozen_actions.append(
                        EpisodeActionPlan(
                            phantom_ep_id=act.phantom_ep_id,
                            src_coord=act.src_coord,
                            action="UNSAFE_SKIP",
                            reason="Serie congelata perché contiene episodi regolari senza mappatura sicura",
                        )
                    )
                else:
                    frozen_actions.append(act)
            actions = frozen_actions

        actions.sort(key=lambda a: (a.src_coord[0], a.src_coord[1], a.phantom_ep_id))
        act_types = {a.action for a in actions if a.src_coord[0] > 0} or {a.action for a in actions}
        if "UNSAFE_SKIP" in act_types:
            s_class = "UNSAFE_SKIP"
        elif "REMAP_TO_REAL_TMDB" in act_types:
            s_class = "REMAP_TO_REAL_TMDB"
        elif "HYDRATE_IN_PLACE" in act_types and "DUPLICATE_OVERFLOW_DROP" not in act_types:
            s_class = "HYDRATE_IN_PLACE"
        elif "DUPLICATE_OVERFLOW_DROP" in act_types:
            s_class = "DUPLICATE_OVERFLOW_DROP"
        else:
            s_class = "KEEP_UNMATCHED_S00"

        user_impacts = simulate_user_impacts_for_series(
            s_obj, s_eps, actions, trackings_by_series[sid], logs_by_ep_user, users_map, involved_uids, today_rome
        )
        plans.append(
            SeriesCleanupPlan(
                series_tmdb_id=sid,
                series_title=s_obj.title,
                tmdb_status=s_obj.tmdb_status,
                series_classification=s_class,
                unsafe_reason="; ".join(unsafe_reasons[:3]) if unsafe_reasons else None,
                episode_actions=actions,
                user_impacts=user_impacts,
            )
        )
    return plans
