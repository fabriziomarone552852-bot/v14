"""
Cleanup script for the TV Series 100k stress test (`test-smart` ONLY).
Removes ONLY data belonging to user `stress_series` and reserved shared catalog
rows (`tmdb_id` in [900_000_000, 900_010_000)), never touching any other user.

Usage:
    $env:APP_ENV="test"; python -m backend.scripts.stress_cleanup_series
"""
from __future__ import annotations

import os
import time

os.environ.setdefault("APP_ENV", "test")

import backend.main  # noqa: F401, E402
from sqlalchemy import delete, func, or_, select, text  # noqa: E402

from backend.core.database import SessionLocal  # noqa: E402
from backend.domains.categories.models import UserCategory  # noqa: E402
from backend.domains.notifications.models import Interaction  # noqa: E402
from backend.domains.trackers.models import (  # noqa: E402
    MediaList,
    MediaListItem,
    TMDBEpisode,
    TMDBSeries,
    TVQuote,
    TrackerReviewTag,
    UserEpisodeLog,
    UserSeasonLog,
    UserSeriesLog,
    UserSeriesTracking,
    UserTVPlatform,
)
from backend.domains.users.models import User  # noqa: E402
from backend.scripts.stress_env_guard import (  # noqa: E402
    STRESS_USERNAME,
    TMDB_ID_MAX,
    TMDB_ID_MIN,
    assert_test_smart_only,
)


def cleanup_stress_series_data(verbose: bool = True) -> dict[str, int]:
    t0 = time.perf_counter()
    db = SessionLocal()
    removed: dict[str, int] = {}
    try:
        db_name = assert_test_smart_only(db)
        if verbose:
            print(f"[Cleanup] Connected strictly to {db_name!r}. Cleaning {STRESS_USERNAME!r}...")

        user = db.execute(
            select(User).where(User.username == STRESS_USERNAME)
        ).scalar_one_or_none()

        if user is not None:
            uid = user.id
            series_log_ids_subq = select(UserSeriesLog.id).where(UserSeriesLog.user_id == uid)
            ep_log_ids_subq = select(UserEpisodeLog.id).where(UserEpisodeLog.user_id == uid)

            # Delete ONLY interactions authored/received by stress_series or referencing its own logs
            res_int = db.execute(
                delete(Interaction).where(
                    or_(
                        Interaction.author_id == uid,
                        Interaction.recipient_id == uid,
                        (Interaction.interaction_type == "SERIES_REVIEW_COMMENT")
                        & Interaction.reference_id.in_(series_log_ids_subq),
                        (Interaction.interaction_type == "EPISODE_REVIEW_COMMENT")
                        & Interaction.reference_id.in_(ep_log_ids_subq),
                    )
                )
            )
            removed["interactions"] = res_int.rowcount or 0

            removed["review_tags"] = (
                db.execute(delete(TrackerReviewTag).where(TrackerReviewTag.user_id == uid)).rowcount
                or 0
            )
            removed["categories"] = (
                db.execute(delete(UserCategory).where(UserCategory.user_id == uid)).rowcount or 0
            )

            list_ids_subq = select(MediaList.id).where(MediaList.user_id == uid)
            removed["list_items"] = (
                db.execute(
                    delete(MediaListItem).where(MediaListItem.list_id.in_(list_ids_subq))
                ).rowcount
                or 0
            )
            removed["lists"] = (
                db.execute(delete(MediaList).where(MediaList.user_id == uid)).rowcount or 0
            )
            removed["quotes"] = (
                db.execute(delete(TVQuote).where(TVQuote.user_id == uid)).rowcount or 0
            )
            removed["episode_logs"] = (
                db.execute(delete(UserEpisodeLog).where(UserEpisodeLog.user_id == uid)).rowcount
                or 0
            )
            removed["season_logs"] = (
                db.execute(delete(UserSeasonLog).where(UserSeasonLog.user_id == uid)).rowcount
                or 0
            )
            removed["series_logs"] = (
                db.execute(delete(UserSeriesLog).where(UserSeriesLog.user_id == uid)).rowcount
                or 0
            )
            removed["series_trackings"] = (
                db.execute(
                    delete(UserSeriesTracking).where(UserSeriesTracking.user_id == uid)
                ).rowcount
                or 0
            )
            removed["platforms"] = (
                db.execute(delete(UserTVPlatform).where(UserTVPlatform.user_id == uid)).rowcount
                or 0
            )
            removed["users"] = (
                db.execute(delete(User).where(User.id == uid)).rowcount or 0
            )

        # Clean shared catalog rows STRICTLY in the reserved range [900_000_000, 900_010_000)
        removed["tmdb_episodes"] = (
            db.execute(
                delete(TMDBEpisode).where(
                    TMDBEpisode.series_tmdb_id >= TMDB_ID_MIN,
                    TMDBEpisode.series_tmdb_id < TMDB_ID_MAX,
                )
            ).rowcount
            or 0
        )
        removed["tmdb_series"] = (
            db.execute(
                delete(TMDBSeries).where(
                    TMDBSeries.tmdb_id >= TMDB_ID_MIN,
                    TMDBSeries.tmdb_id < TMDB_ID_MAX,
                )
            ).rowcount
            or 0
        )

        db.commit()

        # Verify 0 residuals
        rem_user = db.scalar(select(func.count(User.id)).where(User.username == STRESS_USERNAME)) or 0
        rem_series = (
            db.scalar(
                select(func.count(TMDBSeries.tmdb_id)).where(
                    TMDBSeries.tmdb_id >= TMDB_ID_MIN,
                    TMDBSeries.tmdb_id < TMDB_ID_MAX,
                )
            )
            or 0
        )
        rem_eps = (
            db.scalar(
                select(func.count(TMDBEpisode.id)).where(
                    TMDBEpisode.series_tmdb_id >= TMDB_ID_MIN,
                    TMDBEpisode.series_tmdb_id < TMDB_ID_MAX,
                )
            )
            or 0
        )
        assert rem_user == 0 and rem_series == 0 and rem_eps == 0, (
            f"Cleanup left residual rows: user={rem_user}, series={rem_series}, eps={rem_eps}"
        )

        db.execute(text("ANALYZE tmdb_series, tmdb_episodes, user_series_tracking, tv_user_episode_logs"))
        db.commit()

        if verbose:
            elapsed = time.perf_counter() - t0
            print(f"[Cleanup] Done in {elapsed:.1f}s. Removed counts: {removed}")
        return removed
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    cleanup_stress_series_data(verbose=True)
