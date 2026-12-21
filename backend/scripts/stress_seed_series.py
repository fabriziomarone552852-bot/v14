"""
Deterministic stress-test seeder for TV Series (`test-smart` ONLY).
Seeds user `stress_series` with:
- 1,500 series in reserved `tmdb_id` [900_000_000 .. 900_001_499] (~100,000 episodes)
- 80,500 episode logs across 5 years:
  - 20,000 logs on `2025-08-15` across 300 series (interleaved + Rome midnight crossings)
  - 3 medium import days (`2,500`, `3,500`, `5,000` logs)
  - 49,000 normal daily logs (0..10/day + multi-cycle rewatches)
  - 500 historic logs with `watched_at IS NULL`
- 6 viewing platforms, 450 series reviews with 8 tags & 300 comments, 150 quotes, 1 list.

Usage:
    $env:APP_ENV="test"; python -m backend.scripts.stress_seed_series
"""
from __future__ import annotations

import os
import random
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List

os.environ.setdefault("APP_ENV", "test")

import backend.main  # noqa: F401, E402
from sqlalchemy import insert, text  # noqa: E402

from backend.core.database import SessionLocal  # noqa: E402
from backend.core.deps import get_password_hash  # noqa: E402
from backend.domains.categories.models import CategoryGenre, UserCategory  # noqa: E402
from backend.domains.notifications.models import Interaction  # noqa: E402
from backend.domains.trackers.models import (  # noqa: E402
    MediaList,
    MediaListItem,
    TMDBEpisode,
    TMDBSeries,
    TVQuote,
    TrackerReviewTag,
    UserEpisodeLog,
    UserSeriesLog,
    UserSeriesTracking,
    UserTVPlatform,
)
from backend.domains.users.models import User  # noqa: E402
from backend.scripts.stress_cleanup_series import cleanup_stress_series_data  # noqa: E402
from backend.scripts.stress_env_guard import (  # noqa: E402
    LONG_ANIME_TMDB_ID,
    MEDIUM_IMPORT_DAYS,
    STRESS_EMAIL,
    STRESS_PASSWORD,
    STRESS_SEED,
    STRESS_USERNAME,
    TMDB_ID_MIN,
    assert_test_smart_only,
    enforce_evening_window_confirmation,
)
from backend.scripts.stress_seed_catalog import (  # noqa: E402
    build_stress_catalog_rows,
    chunked_insert,
)


def seed_stress_series() -> None:
    enforce_evening_window_confirmation("stress_seed_series")
    t_start = time.perf_counter()
    cleanup_stress_series_data(verbose=True)

    rng = random.Random(STRESS_SEED)
    db = SessionLocal()
    try:
        assert_test_smart_only(db)
        # Keep `last_sync_at` fresh so opening synthetic series never triggers live TMDB calls
        live_sync_utc = datetime.now(timezone.utc)
        anchor_utc = datetime(2026, 12, 16, 10, 0, 0, tzinfo=timezone.utc)
        today_d = date(2026, 12, 16)

        user = User(
            username=STRESS_USERNAME,
            email=STRESS_EMAIL,
            password_hash=get_password_hash(STRESS_PASSWORD),
            streaming_providers=["Netflix", "Amazon Prime Video", "Disney Plus"],
        )
        db.add(user)
        db.flush()
        uid = user.id

        platform_names = ["Netflix", "Prime Video", "Disney+", "Apple TV+", "NOW", "Blu-ray/NAS"]
        plat_ids = list(
            db.execute(
                insert(UserTVPlatform).returning(UserTVPlatform.id),
                [{"user_id": uid, "name": n} for n in platform_names],
            ).scalars().all()
        )
        tag_names = ["Capolavoro", "Comfort", "Mindblowing", "Lento", "Finale Top", "Binge", "Cringe", "Cult"]
        tag_cat_ids = list(
            db.execute(
                insert(UserCategory).returning(UserCategory.id),
                [
                    {
                        "user_id": uid,
                        "category_name": tn,
                        "colore": "#3B82F6",
                        "genre": int(CategoryGenre.MEDIA_TAG),
                    }
                    for tn in tag_names
                ],
            ).scalars().all()
        )

        total_series = 1500
        ep_plan, series_rows, episode_rows = build_stress_catalog_rows(
            rng, total_series=total_series, sync_ts_utc=live_sync_utc, today_d=today_d
        )
        print(f"[Seed] Inserting {len(series_rows)} TMDBSeries and {len(episode_rows)} TMDBEpisodes...")
        chunked_insert(db, TMDBSeries, series_rows, chunk_size=1500)
        chunked_insert(db, TMDBEpisode, episode_rows, chunk_size=5000)
        db.flush()

        db_eps = db.execute(
            text(
                "SELECT id, series_tmdb_id, season_number, episode_number, air_date "
                "FROM tmdb_episodes WHERE series_tmdb_id >= :min_id AND series_tmdb_id < :max_id "
                "ORDER BY series_tmdb_id, season_number, episode_number"
            ),
            {"min_id": TMDB_ID_MIN, "max_id": TMDB_ID_MIN + total_series},
        ).all()

        aired_reg_by_series: Dict[int, List[int]] = {}
        s00_by_series: Dict[int, List[int]] = {}
        for eid, stid, snum, _enum, air_d in db_eps:
            if snum == 0:
                s00_by_series.setdefault(stid, []).append(eid)
            elif air_d is not None and air_d <= today_d:
                aired_reg_by_series.setdefault(stid, []).append(eid)

        tracking_rows: List[Dict[str, Any]] = []
        episodes_to_watch: List[int] = []
        rewatch_episodes: List[int] = []

        for idx, (tmdb_id, _reg, _s00, _tst) in enumerate(ep_plan):
            aired_eps = aired_reg_by_series.get(tmdb_id, [])
            added_dt = anchor_utc - timedelta(days=rng.randint(10, 1600))

            if tmdb_id == LONG_ANIME_TMDB_ID:
                status_val, is_rew, chosen = "watching", False, aired_eps[:850]
            elif idx < 720:
                status_val, is_rew, chosen = "watched", (idx % 35 == 0), aired_eps
                if idx % 20 == 0 and len(aired_eps) >= 6:
                    rewatch_episodes.extend(aired_eps[: min(15, len(aired_eps))])
            elif idx < 1180:
                status_val, is_rew = "watching", False
                cut = max(1, int(len(aired_eps) * rng.uniform(0.25, 0.85))) if aired_eps else 0
                chosen = aired_eps[:cut]
            elif idx < 1310:
                status_val, is_rew = "dropped", False
                chosen = aired_eps[: min(len(aired_eps), rng.randint(2, 18))]
            else:
                status_val, is_rew, chosen = "to_watch", False, []

            episodes_to_watch.extend(chosen)
            tracking_rows.append({
                "user_id": uid,
                "series_tmdb_id": tmdb_id,
                "status": status_val,
                "custom_poster_path": None,
                "custom_backdrop_path": None,
                "is_rewatching": is_rew,
                "added_at": added_dt,
                "updated_at": added_dt + timedelta(days=rng.randint(0, 9) if chosen else 0),
            })

        chunked_insert(db, UserSeriesTracking, tracking_rows, chunk_size=1500)

        s00_flat = [eid for eids in s00_by_series.values() for eid in eids[:3]]
        log_ep_pool: List[int] = list(episodes_to_watch) + list(rewatch_episodes) + s00_flat[:600]
        while len(log_ep_pool) < 80_500:
            log_ep_pool.append(rng.choice(episodes_to_watch))
        log_ep_pool = log_ep_pool[:80_500]
        rng.shuffle(log_ep_pool)

        log_rows: List[Dict[str, Any]] = []
        cursor = 0

        # (a) 500 NULL watched_at (Historic Mode)
        for eid in log_ep_pool[cursor : cursor + 500]:
            log_rows.append({
                "user_id": uid,
                "episode_id": eid,
                "rating": None,
                "notes": None,
                "review_visibility": "friends_only",
                "viewing_platform_id": rng.choice(plat_ids),
                "watched_at": None,
            })
        cursor += 500

        # (b) 20,000 giant import day: 2025-08-15 Europe/Rome ([2025-08-14 22:00Z, 2025-08-15 22:00Z)) across 300 series
        giant_300_series = [ep_plan[i][0] for i in range(1, 301)]
        giant_candidates = [eid for stid in giant_300_series for eid in aired_reg_by_series.get(stid, [])]
        rng.shuffle(giant_candidates)
        giant_eps = (giant_candidates * 3)[:20_000]
        giant_base_utc = datetime(2025, 8, 14, 22, 0, 5, tzinfo=timezone.utc)
        for j, eid in enumerate(giant_eps):
            sec_offset = rng.randint(0, 86_380)
            log_rows.append({
                "user_id": uid,
                "episode_id": eid,
                "rating": float(rng.randint(5, 10)) if j % 9 == 0 else None,
                "notes": "Nota rapida import massivo" if j % 40 == 0 else None,
                "review_visibility": "friends_only",
                "viewing_platform_id": plat_ids[j % len(plat_ids)],
                "watched_at": giant_base_utc + timedelta(seconds=sec_offset, milliseconds=(j * 37) % 1000),
            })
        cursor += 20_000

        # (c) 3 medium import days (2,500 + 3,500 + 5,000 = 11,000)
        for day_iso, count in MEDIUM_IMPORT_DAYS:
            d_obj = date.fromisoformat(day_iso)
            day_noon_utc = datetime(d_obj.year, d_obj.month, d_obj.day, 12, 0, 0, tzinfo=timezone.utc)
            for j, eid in enumerate(log_ep_pool[cursor : cursor + count]):
                log_rows.append({
                    "user_id": uid,
                    "episode_id": eid,
                    "rating": float(rng.randint(6, 10)) if j % 12 == 0 else None,
                    "notes": None,
                    "review_visibility": "friends_only",
                    "viewing_platform_id": plat_ids[j % len(plat_ids)],
                    "watched_at": day_noon_utc + timedelta(seconds=rng.randint(-36_000, 32_000), milliseconds=j % 1000),
                })
            cursor += count

        # (d) Remaining 49,000 logs over 5 years (2022-01-01 .. 2026-12-15)
        span_start = datetime(2022, 1, 1, 18, 0, 0, tzinfo=timezone.utc)
        for j, eid in enumerate(log_ep_pool[cursor:]):
            log_rows.append({
                "user_id": uid,
                "episode_id": eid,
                "rating": float(rng.randint(4, 10)) if j % 7 == 0 else None,
                "notes": "Bellissimo episodio con colpo di scena finale." if j % 25 == 0 else None,
                "review_visibility": "friends_only",
                "viewing_platform_id": rng.choice(plat_ids),
                "watched_at": span_start + timedelta(
                    days=rng.randint(0, 1809),
                    hours=rng.choice([-10, -6, -1, 0, 1, 2, 3, 4]),
                    seconds=rng.randint(0, 3599),
                ),
            })

        print(f"[Seed] Inserting {len(log_rows)} UserEpisodeLogs...")
        chunked_insert(db, UserEpisodeLog, log_rows, chunk_size=5000)

        # Reviews (450), tags, comments (300), quotes (150), list (120 items)
        series_log_rows = [
            {
                "user_id": uid,
                "series_tmdb_id": TMDB_ID_MIN + (i * 3),
                "rating": float(rng.randint(5, 10)),
                "notes": f"Recensione completa della serie stress #{i}: ritmo solido e ottima regia.",
                "review_visibility": "friends_only",
                "watched_at": anchor_utc - timedelta(days=i * 2),
                "created_at": anchor_utc - timedelta(days=i * 2),
                "updated_at": anchor_utc - timedelta(days=i * 2),
            }
            for i in range(450)
        ]
        inserted_slog_ids = list(
            db.execute(insert(UserSeriesLog).returning(UserSeriesLog.id), series_log_rows).scalars().all()
        )
        tag_links = [
            {
                "user_id": uid,
                "category_id": c_id,
                "series_log_id": slog_id,
                "movie_log_id": None,
                "book_log_id": None,
                "created_at": anchor_utc,
            }
            for slog_id in inserted_slog_ids
            for c_id in rng.sample(tag_cat_ids, rng.randint(1, 2))
        ]
        chunked_insert(db, TrackerReviewTag, tag_links, chunk_size=2000)

        comment_rows = [
            {
                "interaction_type": "SERIES_REVIEW_COMMENT",
                "author_id": uid,
                "recipient_id": uid,
                "reference_id": inserted_slog_ids[i % len(inserted_slog_ids)],
                "content": f"Commento sintetico #{i} sulla recensione serie.",
                "created_at": anchor_utc - timedelta(hours=i),
                "read_at": anchor_utc,
            }
            for i in range(300)
        ]
        chunked_insert(db, Interaction, comment_rows, chunk_size=1000)

        chunked_insert(
            db,
            TVQuote,
            [
                {
                    "user_id": uid,
                    "episode_id": eid,
                    "quote_text": f"Citazione memorabile stress #{k}.",
                    "created_at": anchor_utc - timedelta(days=k),
                }
                for k, eid in enumerate(episodes_to_watch[:150])
            ],
        )

        mlist = MediaList(user_id=uid, name="Top Anime & Sci-Fi Stress", visibility="private")
        db.add(mlist)
        db.flush()
        chunked_insert(
            db,
            MediaListItem,
            [
                {
                    "list_id": mlist.id,
                    "series_tmdb_id": TMDB_ID_MIN + k,
                    "media_type": "tv",
                    "added_at": anchor_utc,
                }
                for k in range(120)
            ],
        )

        db.commit()
        print("[Seed] Running ANALYZE on PostgreSQL tables...")
        db.execute(
            text(
                "ANALYZE tmdb_series, tmdb_episodes, user_series_tracking, "
                "tv_user_episode_logs, tv_user_series_logs, tracker_review_tags, interactions"
            )
        )
        db.commit()

        elapsed = time.perf_counter() - t_start
        print(
            f"[Seed] SUCCESS in {elapsed:.1f}s! "
            f"User={STRESS_USERNAME!r} (id={uid}, password={STRESS_PASSWORD!r}) | "
            f"Series={len(series_rows)} | Episodes={len(episode_rows)} | EpisodeLogs={len(log_rows)}"
        )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_stress_series()
