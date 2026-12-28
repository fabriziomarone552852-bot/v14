"""
Endpoint SuperUser per diagnostica, checklist di promozione `shadow -> table`,
cambio modalita' runtime e verifica/backfill manuale di `user_series_progress` (`v15.9.11`).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core import deps
from backend.domains.config.models import Config
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesTracking,
)
from backend.domains.trackers.progress_models import (
    SeriesProgressCheckRun,
    SeriesProgressMismatchLog,
    UserSeriesProgress,
    UserSeriesProgressDirty,
)
from backend.domains.trackers.progress_triggers_ddl import get_triggers_health_status
from backend.domains.trackers.series_progress import ROME_TZ
from backend.domains.trackers.series_progress_diagnostics import get_shadow_skipped_stats
from backend.domains.trackers.series_progress_jobs import (
    run_series_progress_consistency_check,
)
from backend.domains.trackers.series_progress_store import (
    CONFIG_KEY_FALLBACK_COUNT,
    SeriesProgressMode,
    get_series_progress_mode,
    set_series_progress_mode,
)
from backend.domains.users.models import User

series_progress_admin_router = APIRouter()


class AdminTriggersHealthSchema(BaseModel):
    total_expected: int
    installed_count: int
    enabled_count: int
    all_enabled: bool
    active_in_legacy_note: str


class AdminCheckRunSchema(BaseModel):
    id: int
    trigger_source: str
    started_at: datetime
    finished_at: datetime
    checked_users: int
    checked_series: int
    mismatches_fixed: int
    orphans_cleaned: int


class AdminMismatchSampleSchema(BaseModel):
    rome_day: date
    user_id: int
    series_tmdb_id: int
    endpoint: str
    occurrences: int
    diff_sample: dict[str, Any]
    last_seen_at: datetime


class AdminPromotionChecklistItemSchema(BaseModel):
    key: str
    label: str
    met: bool
    detail: str


class AdminSeriesProgressStatusResponse(BaseModel):
    mode: SeriesProgressMode
    triggers: AdminTriggersHealthSchema
    tracked_pairs_count: int
    progress_rows_count: int
    dirty_rows_count: int
    shadow_mismatches_total: int
    shadow_mismatches_last_7d: int
    shadow_skipped_total: int = 0
    shadow_skipped_last_7d: int = 0
    fallback_errors_total: int
    fallback_errors_last_7d: int
    last_check_run: Optional[AdminCheckRunSchema] = None
    recent_samples: List[AdminMismatchSampleSchema]
    promotion_checklist: List[AdminPromotionChecklistItemSchema]


class AdminUpdateProgressModePayload(BaseModel):
    mode: SeriesProgressMode


class AdminRunProgressCheckResponse(BaseModel):
    message: str
    reconciled_or_populated: int
    check_run: AdminCheckRunSchema
    status: AdminSeriesProgressStatusResponse


def _is_fallback_endpoint_expr():
    return SeriesProgressMismatchLog.endpoint.like("%_fallback") | SeriesProgressMismatchLog.endpoint.like("%_shadow_err")


def _build_promotion_checklist(
    db: Session,
    *,
    now_utc: datetime,
    today_rome: date,
) -> List[AdminPromotionChecklistItemSchema]:
    conn = db.connection()
    window_14d_rome = today_rome - timedelta(days=14)
    window_14d_utc = now_utc - timedelta(days=14)

    first_run_ts = conn.execute(select(func.min(SeriesProgressCheckRun.started_at))).scalar_one_or_none()
    last_issue_day = conn.execute(select(func.max(SeriesProgressMismatchLog.rome_day))).scalar_one_or_none()
    issues_14d = int(
        conn.execute(
            select(func.count()).select_from(SeriesProgressMismatchLog).where(
                SeriesProgressMismatchLog.rome_day >= window_14d_rome
            )
        ).scalar_one()
        or 0
    )

    if first_run_ts is None:
        clean_days = 0
    else:
        first_day = (
            first_run_ts.astimezone(ROME_TZ).date()
            if first_run_ts.tzinfo is not None
            else first_run_ts.replace(tzinfo=timezone.utc).astimezone(ROME_TZ).date()
        )
        anchor_day = max(first_day, last_issue_day + timedelta(days=1)) if last_issue_day is not None else first_day
        clean_days = max(0, (today_rome - anchor_day).days)

    c1_met = clean_days >= 10 and issues_14d == 0

    aired_count = int(
        conn.execute(
            select(func.count(func.distinct(TMDBEpisode.id)))
            .join(UserSeriesTracking, UserSeriesTracking.series_tmdb_id == TMDBEpisode.series_tmdb_id)
            .where(
                TMDBEpisode.season_number > 0,
                TMDBEpisode.air_date >= window_14d_rome,
                TMDBEpisode.air_date <= today_rome,
            )
        ).scalar_one()
        or 0
    )

    synced_series_count = int(
        conn.execute(
            select(func.count(func.distinct(TMDBSeries.tmdb_id)))
            .join(UserSeriesTracking, UserSeriesTracking.series_tmdb_id == TMDBSeries.tmdb_id)
            .where(TMDBSeries.last_sync_at >= window_14d_utc)
        ).scalar_one()
        or 0
    )

    recent_watches = int(
        conn.execute(
            select(func.count()).select_from(UserEpisodeLog).where(UserEpisodeLog.watched_at >= window_14d_utc)
        ).scalar_one()
        or 0
    )

    clean_nightly_runs = int(
        conn.execute(
            select(func.count())
            .select_from(SeriesProgressCheckRun)
            .where(
                SeriesProgressCheckRun.trigger_source == "nightly",
                SeriesProgressCheckRun.mismatches_fixed == 0,
            )
        ).scalar_one()
        or 0
    )

    return [
        AdminPromotionChecklistItemSchema(
            key="clean_10_14_days",
            label="10–14 giorni consecutivi con 0 differenze in shadow e 0 fallback",
            met=c1_met,
            detail=f"{clean_days} gg puliti osservati ({issues_14d} eventi negli ultimi 14 gg)",
        ),
        AdminPromotionChecklistItemSchema(
            key="newly_aired_episode",
            label="Almeno 1 nuovo episodio uscito per una serie seguita (ultimi 14 gg)",
            met=aired_count > 0,
            detail=f"{aired_count} episodi usciti su serie seguite",
        ),
        AdminPromotionChecklistItemSchema(
            key="tmdb_episode_sync",
            label="Almeno 1 sync TMDB su serie seguite (ultimi 14 gg)",
            met=synced_series_count > 0,
            detail=f"{synced_series_count} serie sincronizzate con TMDB",
        ),
        AdminPromotionChecklistItemSchema(
            key="watch_and_unwatch",
            label="Almeno 1 spunta visto e 1 rimozione di spunta nel periodo",
            met=recent_watches > 0,
            detail=f"{recent_watches} spunte registrate negli ultimi 14 gg (verificare anche 1 rimozione)",
        ),
        AdminPromotionChecklistItemSchema(
            key="clean_nightly_check",
            label="Almeno 1 controllo notturno (04:15) completato senza discrepanze",
            met=clean_nightly_runs > 0,
            detail=f"{clean_nightly_runs} controlli notturni 04:15 con 0 discrepanze",
        ),
    ]


def build_admin_series_progress_status(db: Session) -> AdminSeriesProgressStatusResponse:
    now_utc = datetime.now(timezone.utc)
    today_rome = now_utc.astimezone(ROME_TZ).date()
    seven_days_ago_rome = today_rome - timedelta(days=7)
    conn = db.connection()

    mode = get_series_progress_mode(db, bypass_cache=True)
    trg_raw = get_triggers_health_status(conn)
    trg_note = (
        "Trigger DB attivi (continuano a marcare i dirty anche in legacy)"
        if trg_raw["all_enabled"]
        else f"Trigger DB parzialmente/totalmente disattivati ({trg_raw['enabled_count']}/{trg_raw['total_expected']})"
    )

    tracked_cnt = int(conn.execute(select(func.count()).select_from(UserSeriesTracking)).scalar_one() or 0)
    prog_cnt = int(conn.execute(select(func.count()).select_from(UserSeriesProgress)).scalar_one() or 0)
    dirty_cnt = int(conn.execute(select(func.count()).select_from(UserSeriesProgressDirty)).scalar_one() or 0)

    is_fb = _is_fallback_endpoint_expr()
    shadow_tot = int(
        conn.execute(select(func.count()).select_from(SeriesProgressMismatchLog).where(~is_fb)).scalar_one() or 0
    )
    shadow_7d = int(
        conn.execute(
            select(func.count())
            .select_from(SeriesProgressMismatchLog)
            .where(~is_fb, SeriesProgressMismatchLog.rome_day >= seven_days_ago_rome)
        ).scalar_one()
        or 0
    )

    fb_log_tot = int(
        conn.execute(select(func.count()).select_from(SeriesProgressMismatchLog).where(is_fb)).scalar_one() or 0
    )
    fb_log_7d = int(
        conn.execute(
            select(func.count())
            .select_from(SeriesProgressMismatchLog)
            .where(is_fb, SeriesProgressMismatchLog.rome_day >= seven_days_ago_rome)
        ).scalar_one()
        or 0
    )
    cfg_fb_val = conn.execute(select(Config.value).where(Config.key == CONFIG_KEY_FALLBACK_COUNT)).scalar_one_or_none()
    extra_cfg_fb = int(cfg_fb_val) if cfg_fb_val and str(cfg_fb_val).isdigit() else 0
    shadow_skipped_total, shadow_skipped_7d = get_shadow_skipped_stats(
        conn, seven_days_ago_rome=seven_days_ago_rome
    )

    last_run_row = (
        db.query(SeriesProgressCheckRun)
        .order_by(SeriesProgressCheckRun.id.desc())
        .first()
    )
    last_run_schema = (
        AdminCheckRunSchema(
            id=last_run_row.id,
            trigger_source=last_run_row.trigger_source,
            started_at=last_run_row.started_at,
            finished_at=last_run_row.finished_at,
            checked_users=last_run_row.checked_users,
            checked_series=last_run_row.checked_series,
            mismatches_fixed=last_run_row.mismatches_fixed,
            orphans_cleaned=last_run_row.orphans_cleaned,
        )
        if last_run_row is not None
        else None
    )

    sample_rows = (
        db.query(SeriesProgressMismatchLog)
        .order_by(SeriesProgressMismatchLog.last_seen_at.desc())
        .limit(5)
        .all()
    )
    samples = [
        AdminMismatchSampleSchema(
            rome_day=s.rome_day,
            user_id=s.user_id,
            series_tmdb_id=s.series_tmdb_id,
            endpoint=s.endpoint,
            occurrences=s.occurrences,
            diff_sample=s.diff_sample or {},
            last_seen_at=s.last_seen_at,
        )
        for s in sample_rows
    ]

    return AdminSeriesProgressStatusResponse(
        mode=mode,
        triggers=AdminTriggersHealthSchema(**trg_raw, active_in_legacy_note=trg_note),
        tracked_pairs_count=tracked_cnt,
        progress_rows_count=prog_cnt,
        dirty_rows_count=dirty_cnt,
        shadow_mismatches_total=shadow_tot,
        shadow_mismatches_last_7d=shadow_7d,
        shadow_skipped_total=shadow_skipped_total,
        shadow_skipped_last_7d=shadow_skipped_7d,
        fallback_errors_total=fb_log_tot + extra_cfg_fb,
        fallback_errors_last_7d=fb_log_7d + extra_cfg_fb,
        last_check_run=last_run_schema,
        recent_samples=samples,
        promotion_checklist=_build_promotion_checklist(db, now_utc=now_utc, today_rome=today_rome),
    )


@series_progress_admin_router.get(
    "/system/series-progress",
    response_model=AdminSeriesProgressStatusResponse,
)
def get_admin_series_progress_diagnostics(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
) -> AdminSeriesProgressStatusResponse:
    return build_admin_series_progress_status(db)


@series_progress_admin_router.patch(
    "/system/series-progress/mode",
    response_model=AdminSeriesProgressStatusResponse,
)
def patch_admin_series_progress_mode(
    payload: AdminUpdateProgressModePayload,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
) -> AdminSeriesProgressStatusResponse:
    set_series_progress_mode(db, payload.mode)
    return build_admin_series_progress_status(db)


@series_progress_admin_router.post(
    "/system/series-progress/check",
    response_model=AdminRunProgressCheckResponse,
)
def run_admin_series_progress_check_now(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
) -> AdminRunProgressCheckResponse:
    res = run_series_progress_consistency_check(db, trigger_source="manual_admin")
    if res is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Un altro controllo di coerenza e' gia' in esecuzione.",
        )
    status_resp = build_admin_series_progress_status(db)
    return AdminRunProgressCheckResponse(
        message=(
            f"Verifica completata: {res.checked_series} serie controllate su {res.checked_users} utenti "
            f"(popolate/aggiornate: {res.reconciled_or_populated}, discrepanze corrette: {res.mismatches_fixed}, "
            f"orfani rimossi: {res.orphans_cleaned})."
        ),
        reconciled_or_populated=res.reconciled_or_populated,
        check_run=AdminCheckRunSchema(
            id=res.run_id,
            trigger_source=res.trigger_source,
            started_at=res.started_at,
            finished_at=res.finished_at,
            checked_users=res.checked_users,
            checked_series=res.checked_series,
            mismatches_fixed=res.mismatches_fixed,
            orphans_cleaned=res.orphans_cleaned,
        ),
        status=status_resp,
    )
