"""
Deterministic export & pre-apply comparison of Bingers cleanup plans (`v15.9.12.1`).

Used to verify automatically in production (`--verify-plan`) that every placeholder episode
and its planned action/target on `family-smart` match the approved `test-smart` dry-run 1:1
(allowing only new watch logs added by users on real episodes since the snapshot).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

from backend.domains.trackers.bingers_phantom_cleanup import SeriesCleanupPlan


def serialize_cleanup_plans(plans: Sequence[SeriesCleanupPlan]) -> Dict[str, object]:
    series_items: List[Dict[str, object]] = []
    for p in sorted(plans, key=lambda s: s.series_tmdb_id):
        ep_items = [
            {
                "phantom_ep_id": a.phantom_ep_id,
                "src_coord": [a.src_coord[0], a.src_coord[1]],
                "action": a.action,
                "target_ep_id": a.target_ep_id,
                "target_coord": [a.target_coord[0], a.target_coord[1]] if a.target_coord else None,
            }
            for a in sorted(p.episode_actions, key=lambda x: (x.src_coord[0], x.src_coord[1], x.phantom_ep_id))
        ]
        logs_map = {ui.username: ui.logs_before for ui in sorted(p.user_impacts, key=lambda u: u.username)}
        series_items.append(
            {
                "series_tmdb_id": p.series_tmdb_id,
                "series_title": p.series_title,
                "series_classification": p.series_classification,
                "episode_actions": ep_items,
                "user_logs_before": logs_map,
            }
        )
    return {"schema_version": 1, "series_count": len(series_items), "series": series_items}


def export_cleanup_plan_snapshot(plans: Sequence[SeriesCleanupPlan], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = serialize_cleanup_plans(plans)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def verify_plans_against_snapshot(
    live_plans: Sequence[SeriesCleanupPlan],
    snapshot_path: Path,
) -> Tuple[bool, List[str], List[str]]:
    """
    Compare `live_plans` against `snapshot_path`.
    Returns `(is_valid, fatal_diffs, allowed_new_watches_notes)`.
    """
    raw = json.loads(snapshot_path.read_text(encoding="utf-8"))
    base_series_list = raw.get("series") or []
    base_by_sid: Dict[int, Dict[str, object]] = {
        int(item["series_tmdb_id"]): item for item in base_series_list if isinstance(item, dict)
    }
    live_by_sid: Dict[int, SeriesCleanupPlan] = {p.series_tmdb_id: p for p in live_plans}

    fatal_diffs: List[str] = []
    benign_notes: List[str] = []

    missing_sids = sorted(set(base_by_sid) - set(live_by_sid))
    extra_sids = sorted(set(live_by_sid) - set(base_by_sid))
    if missing_sids:
        fatal_diffs.append(f"Serie presenti nello snapshot ma assenti nel DB corrente: {missing_sids}")
    if extra_sids:
        fatal_diffs.append(f"Nuove serie con segnaposto non presenti nello snapshot approvato: {extra_sids}")

    for sid in sorted(set(base_by_sid) & set(live_by_sid)):
        b_item = base_by_sid[sid]
        l_plan = live_by_sid[sid]
        if l_plan.series_classification != b_item.get("series_classification"):
            fatal_diffs.append(
                f"[{sid}] {l_plan.series_title}: classificazione cambiata "
                f"{b_item.get('series_classification')} -> {l_plan.series_classification}"
            )

        b_eps = b_item.get("episode_actions") or []
        l_eps = [
            {
                "phantom_ep_id": a.phantom_ep_id,
                "src_coord": [a.src_coord[0], a.src_coord[1]],
                "action": a.action,
                "target_ep_id": a.target_ep_id,
                "target_coord": [a.target_coord[0], a.target_coord[1]] if a.target_coord else None,
            }
            for a in sorted(
                l_plan.episode_actions, key=lambda x: (x.src_coord[0], x.src_coord[1], x.phantom_ep_id)
            )
        ]
        if l_eps != b_eps:
            fatal_diffs.append(
                f"[{sid}] {l_plan.series_title}: azioni episodi diverse dallo snapshot approvato "
                f"(attesi {len(b_eps)} ep., trovati {len(l_eps)} ep.)"
            )

        b_logs = b_item.get("user_logs_before")
        if isinstance(b_logs, dict):
            for ui in l_plan.user_impacts:
                prev_cnt = b_logs.get(ui.username)
                if isinstance(prev_cnt, int) and ui.logs_before > prev_cnt:
                    benign_notes.append(
                        f"[{sid}] {l_plan.series_title} ({ui.username}): "
                        f"+{ui.logs_before - prev_cnt} nuove visioni rispetto allo snapshot ({prev_cnt} -> {ui.logs_before})"
                    )
                elif isinstance(prev_cnt, int) and ui.logs_before < prev_cnt:
                    fatal_diffs.append(
                        f"[{sid}] {l_plan.series_title} ({ui.username}): "
                        f"visioni diminuite rispetto allo snapshot ({prev_cnt} -> {ui.logs_before})"
                    )

    return len(fatal_diffs) == 0, fatal_diffs, benign_notes
