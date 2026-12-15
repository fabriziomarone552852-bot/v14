"""
Unit & parity tests for the TV Series catalog split (`v15.9.9`):
- Shared JSON parity fixture (`series_progress_cases` + `giant_day_ordering_case`)
- O(1) constant query count and slim payload shape of `load_user_series_summary_batch`
- Monotonic backward pagination on giant import days (350+ interleaved logs) & normal days
- `watched_at IS NULL` handling
- Canonical episode mutation responses (`series_summary`, `diary_entry`, `history_entry`, `removed_log_id`)
- Watch calendar Rome timezone boundaries
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.core.database import Base
from backend.core.models import import_all_models

import_all_models()

from backend.domains.trackers import diary_service, series_summary_loader, service as trackers_service
from backend.domains.trackers.models import (
    TMDBEpisode,
    TMDBSeries,
    UserEpisodeLog,
    UserSeriesLog,
    UserSeriesTracking,
    UserTVPlatform,
)
from backend.domains.trackers.schemas import DiaryEpisodeLite, DiaryHistoryItem, DiarySeriesLite
from backend.domains.trackers.series_progress import (
    EpisodeProgressInput,
    SeriesMetaInput,
    compute_series_progress,
)
from backend.domains.users.models import User

FIXTURE_PATH = (
    Path(__file__).resolve().parents[2]
    / "frontend"
    / "src"
    / "hooks"
    / "mutations"
    / "__fixtures__"
    / "series_diary_parity_cases.json"
)


def _parse_iso_dt(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    return datetime.fromisoformat(raw.replace("Z", "+00:00"))


def _parse_iso_date(raw: Optional[str]) -> Optional[date]:
    if not raw:
        return None
    return date.fromisoformat(raw)


def _make_sqlite_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    return engine, Session()


def test_shared_fixture_series_progress_parity():
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    ref_now = _parse_iso_dt(fixture["reference_now_utc"])
    assert ref_now is not None

    for case in fixture["series_progress_cases"]:
        s = case["series"]
        meta = SeriesMetaInput(
            tmdb_id=s["tmdb_id"],
            tmdb_status=s["tmdb_status"],
            first_air_date=_parse_iso_date(s["first_air_date"]),
            tracking_status=s["tracking_status"],
            is_rewatching=bool(s["is_rewatching"]),
            added_at=_parse_iso_dt(s["added_at"]),
            updated_at=_parse_iso_dt(s["updated_at"]),
        )
        eps = [
            EpisodeProgressInput(
                id=e["id"],
                series_tmdb_id=s["tmdb_id"],
                season_number=e["season_number"],
                episode_number=e["episode_number"],
                air_date=_parse_iso_date(e["air_date"]),
                runtime=e["runtime"],
                watch_count=e["watch_count"],
                last_watched_at=_parse_iso_dt(e["last_watched_at"]),
            )
            for e in case["episodes"]
        ]

        res = compute_series_progress(meta, eps, now_utc=ref_now)
        exp = case["expected"]

        assert res.status == exp["status"], case["name"]
        assert res.episodes_total == exp["episodes_total"], case["name"]
        assert res.episodes_aired == exp["episodes_aired"], case["name"]
        assert res.episodes_watched == exp["episodes_watched"], case["name"]
        assert res.watched_minutes == exp["watched_minutes"], case["name"]
        assert res.next_episode_id == exp["next_episode_id"], case["name"]

        exp_lw = _parse_iso_dt(exp["last_watched_at"])
        assert res.last_watched_at == exp_lw, case["name"]

        if exp["diary"] is None:
            assert res.diary is None, case["name"]
        else:
            assert res.diary is not None, case["name"]
            assert res.diary.section == exp["diary"]["section"], case["name"]
            assert res.diary.episode_id == exp["diary"]["episode_id"], case["name"]
            assert res.diary.remaining_after == exp["diary"]["remaining_after"], case["name"]
            assert res.diary.is_new_release == exp["diary"]["is_new_release"], case["name"]


def test_shared_fixture_giant_day_ordering_parity():
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    gcase = fixture["giant_day_ordering_case"]

    items = [
        DiaryHistoryItem(
            log_id=it["log_id"],
            watched_at=_parse_iso_dt(it["watched_at"]),  # type: ignore[arg-type]
            series=DiarySeriesLite(
                id=it["series_tmdb_id"],
                tmdb_id=it["series_tmdb_id"],
                title=f"Series {it['series_tmdb_id']}",
                status="watching",
            ),
            episode=DiaryEpisodeLite(
                id=it["log_id"] * 10,
                series_tmdb_id=it["series_tmdb_id"],
                season_number=it["season_number"],
                episode_number=it["episode_number"],
                watch_count=1,
                is_watched=True,
            ),
        )
        for it in gcase["items"]
    ]

    ranked = sorted(diary_service.compute_display_ranks_for_items(items), key=lambda r: r.rank)
    ordered_ids = [r.item.log_id for r in ranked]
    assert ordered_ids == gcase["expected_ordered_log_ids"]


def test_summary_payload_shape_and_constant_queries():
    engine, db = _make_sqlite_session()
    try:
        user = User(username="signora_test", email="s@test.it", password_hash="x")
        db.add(user)
        db.flush()

        plat = UserTVPlatform(user_id=user.id, name="Netflix")
        db.add(plat)
        db.flush()

        now = datetime(2026, 12, 15, 14, 0, tzinfo=timezone.utc)
        for idx in range(1, 16):
            tmdb_id = 1000 + idx
            db.add(
                TMDBSeries(
                    tmdb_id=tmdb_id,
                    title=f"Serie {idx}",
                    overview="Trama molto lunga " * 30,
                    tmdb_status="Ended",
                    credits_summary=(
                        [
                            {
                                "id": 500 + idx,
                                "name": f"Attore {idx}",
                                "role": "Protagonista",
                                "department": "Acting",
                                "profile_path": "/abc.jpg",
                            }
                        ]
                        if idx % 2 == 0
                        else None
                    ),
                    last_sync_at=now,
                )
            )
            db.add(
                UserSeriesTracking(
                    user_id=user.id,
                    series_tmdb_id=tmdb_id,
                    status="watching",
                    added_at=now - timedelta(days=idx),
                )
            )
            ep1 = TMDBEpisode(
                id=tmdb_id * 10 + 1,
                series_tmdb_id=tmdb_id,
                season_number=1,
                episode_number=1,
                title="Ep 1",
                air_date=date(2024, 1, 1),
                runtime=50,
            )
            ep2 = TMDBEpisode(
                id=tmdb_id * 10 + 2,
                series_tmdb_id=tmdb_id,
                season_number=1,
                episode_number=2,
                title="Ep 2",
                air_date=date(2024, 1, 8),
                runtime=50,
            )
            db.add_all([ep1, ep2])
            db.flush()
            db.add(
                UserEpisodeLog(
                    user_id=user.id,
                    episode_id=ep1.id,
                    viewing_platform_id=plat.id,
                    watched_at=now - timedelta(days=1),
                )
            )

        user_id = user.id
        db.commit()
        db.expire_all()
        user_reloaded = db.get(User, user_id)
        assert user_reloaded is not None

        queries: list[str] = []

        def _count(_conn, _cursor, stmt, *_args):
            queries.append(stmt)

        event.listen(engine, "before_cursor_execute", _count)
        try:
            summaries = series_summary_loader.load_user_series_summary_batch(
                db, user_reloaded, now_utc=now
            )
        finally:
            event.remove(engine, "before_cursor_execute", _count)

        assert len(summaries) == 15
        # Constant O(1) batch query count (7 max, independent of 15 vs 500 series)
        assert len(queries) <= 7

        dumped = summaries[0].model_dump()
        assert "episodes" not in dumped
        assert "overview" not in dumped
        assert "season_logs" not in dumped
        assert dumped["episodes_total"] == 2
        assert dumped["episodes_watched"] == 1
        assert dumped["watched_minutes"] == 50
        assert dumped["episode_platforms"] == ["Netflix"]
        assert dumped["next_episode_to_watch"]["episode_number"] == 2

        even_row = next(s for s in summaries if s.tmdb_id == 1002)
        odd_row = next(s for s in summaries if s.tmdb_id == 1001)
        assert even_row.credits_summary is not None
        assert even_row.credits_summary[0].model_dump() == {"id": 502, "name": "Attore 2"}
        assert odd_row.credits_summary is None
    finally:
        db.close()


def test_giant_day_monotonic_pagination_null_watched_at_and_cursor_stability():
    _engine, db = _make_sqlite_session()
    try:
        user = User(username="binger", email="b@test.it", password_hash="x")
        db.add(user)
        db.flush()

        # 6 series for giant import day + 1 historic-only series (watched_at=None)
        for s_idx in range(1, 8):
            tmdb_id = 2000 + s_idx
            db.add(
                TMDBSeries(
                    tmdb_id=tmdb_id,
                    title=f"Import {s_idx}",
                    tmdb_status="Ended",
                    last_sync_at=datetime(2026, 12, 15, tzinfo=timezone.utc),
                )
            )
            db.add(
                UserSeriesTracking(
                    user_id=user.id,
                    series_tmdb_id=tmdb_id,
                    status="watching",
                    added_at=datetime(2026, 8, 1, tzinfo=timezone.utc),
                )
            )
            for ep_num in range(1, 80):
                db.add(
                    TMDBEpisode(
                        id=tmdb_id * 1000 + ep_num,
                        series_tmdb_id=tmdb_id,
                        season_number=1,
                        episode_number=ep_num,
                        title=f"E{ep_num}",
                        air_date=date(2023, 1, 1),
                        runtime=40,
                    )
                )
        db.flush()

        # 1) Historic-only logs on series 2007 (NULL watched_at -> excluded from history, placed in on_hold)
        for ep_num in range(1, 6):
            db.add(
                UserEpisodeLog(
                    user_id=user.id,
                    episode_id=2007 * 1000 + ep_num,
                    watched_at=None,
                )
            )

        # 2) Giant day 2026-08-07 with 350 logs and interleaved timestamps across series 2001..2006!
        # Series 2001 gets an early morning log AND a late evening log so its max_ms puts it at the bottom of Aug 7
        db.add(
            UserEpisodeLog(
                user_id=user.id,
                episode_id=2001 * 1000 + 1,
                watched_at=datetime(2026, 8, 7, 7, 0, tzinfo=timezone.utc),
            )
        )
        giant_count = 1
        for s_idx in range(2, 7):
            tmdb_id = 2000 + s_idx
            ts = datetime(2026, 8, 7, 9 + s_idx, 0, tzinfo=timezone.utc)
            for ep_num in range(1, 69):  # 5 * 68 = 340
                db.add(
                    UserEpisodeLog(
                        user_id=user.id,
                        episode_id=tmdb_id * 1000 + ep_num,
                        watched_at=ts,
                    )
                )
                giant_count += 1
        for ep_num in range(2, 11):  # +9 = 350 total on 2026-08-07
            db.add(
                UserEpisodeLog(
                    user_id=user.id,
                    episode_id=2001 * 1000 + ep_num,
                    watched_at=datetime(2026, 8, 7, 19, 30, tzinfo=timezone.utc),
                )
            )
            giant_count += 1
        assert giant_count == 350

        # 3) 40 logs across 10 normal days in October 2026 (4 per day)
        for day_offset in range(10):
            ts = datetime(2026, 10, 1 + day_offset, 18, 0, tzinfo=timezone.utc)
            for ep_num in range(11 + day_offset * 4, 15 + day_offset * 4):
                db.add(
                    UserEpisodeLog(
                        user_id=user.id,
                        episode_id=2001 * 1000 + ep_num,
                        watched_at=ts,
                    )
                )
        db.commit()

        # Historic-only series 2007 appears in `on_hold` in /diary/next
        diary_cards = diary_service.get_diary_next(
            db, user, now_utc=datetime(2026, 12, 15, 14, 0, tzinfo=timezone.utc)
        )
        card_2007 = next((c for c in diary_cards if c.series.tmdb_id == 2007), None)
        assert card_2007 is not None
        assert card_2007.section == "on_hold"
        assert card_2007.episode.episode_number == 6

        # Walk all pages of /diary/history
        all_paged_items: list[DiaryHistoryItem] = []
        cursor: Optional[str] = None
        pages_ranks: list[list[diary_service.RankTuple]] = []
        first_page = True
        mid_inserted_id: Optional[int] = None

        while True:
            page = diary_service.get_diary_history(
                db, user, cursor=cursor, limit=30 if first_page else 50
            )
            first_page = False
            assert 1 <= len(page.items) <= diary_service.MAX_PAGE_ITEMS
            all_paged_items.extend(page.items)

            # After page 2, insert a brand-new log "today" to verify cursor stability
            if len(pages_ranks) == 1 and mid_inserted_id is None:
                live_log = UserEpisodeLog(
                    user_id=user.id,
                    episode_id=2002 * 1000 + 70,
                    watched_at=datetime(2026, 12, 15, 20, 0, tzinfo=timezone.utc),
                )
                db.add(live_log)
                db.commit()
                mid_inserted_id = live_log.id

            pages_ranks.append([r.rank for r in diary_service.compute_display_ranks_for_items(page.items)])

            if page.next_cursor is None:
                break
            cursor = page.next_cursor

        # All 390 original dated logs retrieved with zero duplicates and zero NULL logs
        log_ids = [it.log_id for it in all_paged_items]
        assert mid_inserted_id not in log_ids
        assert len(log_ids) == 390
        assert len(set(log_ids)) == 390

        # Global rank computed on full 390 items must prove every page k+1 is STRICTLY above page k
        full_rank_by_id = {
            r.item.log_id: r.rank
            for r in diary_service.compute_display_ranks_for_items(all_paged_items)
        }
        start_idx = 0
        prev_min_global_rank: Optional[diary_service.RankTuple] = None
        for page_len in [len(pr) for pr in pages_ranks]:
            slice_items = all_paged_items[start_idx : start_idx + page_len]
            start_idx += page_len
            slice_ranks = [full_rank_by_id[it.log_id] for it in slice_items]
            # Within each page items are already sorted ascending
            assert slice_ranks == sorted(slice_ranks)
            if prev_min_global_rank is not None:
                assert max(slice_ranks) < prev_min_global_rank
            prev_min_global_rank = min(slice_ranks)
    finally:
        db.close()


def test_canonical_episode_mutations_and_watch_calendar_rome_boundary():
    _engine, db = _make_sqlite_session()
    try:
        user = User(username="muter", email="m@test.it", password_hash="x")
        db.add(user)
        db.flush()

        db.add(
            TMDBSeries(
                tmdb_id=3001,
                title="Miniserie",
                tmdb_status="Ended",
                last_sync_at=datetime(2026, 12, 15, tzinfo=timezone.utc),
            )
        )
        db.add(
            UserSeriesTracking(
                user_id=user.id,
                series_tmdb_id=3001,
                status="to_watch",
                added_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
            )
        )
        ep1 = TMDBEpisode(
            id=30011,
            series_tmdb_id=3001,
            season_number=1,
            episode_number=1,
            title="Parte 1",
            air_date=date(2026, 11, 1),
            runtime=60,
        )
        ep2 = TMDBEpisode(
            id=30012,
            series_tmdb_id=3001,
            season_number=1,
            episode_number=2,
            title="Parte 2",
            air_date=date(2026, 11, 8),
            runtime=60,
        )
        db.add_all([ep1, ep2])
        db.commit()

        # 1. Watch ep1 via add_episode_log at 22:30 UTC on Aug 6 (= Aug 7 00:30 in Europe/Rome!)
        r1 = trackers_service.add_episode_log(
            db,
            user,
            ep1.id,
            notes="Ottimo",
            review_visibility="friends_only",
            rating=9,
            watched_at_date=datetime(2026, 8, 6, 22, 30, tzinfo=timezone.utc),
        )
        assert r1.series_summary is not None
        assert r1.series_summary.status == "watching"
        assert r1.series_summary.episodes_watched == 1
        assert r1.series_summary.next_episode_to_watch is not None
        assert r1.series_summary.next_episode_to_watch.id == ep2.id
        assert r1.diary_entry is not None
        assert r1.diary_entry.episode.id == ep2.id
        assert r1.history_entry is not None
        log1_id = r1.history_entry.log_id

        # Watch calendar maps 2026-08-06T22:30Z to 2026-08-07 (Europe/Rome)!
        cal_aug7 = diary_service.get_series_watch_calendar(
            db, user, date(2026, 8, 7), date(2026, 8, 7)
        )
        cal_aug6 = diary_service.get_series_watch_calendar(
            db, user, date(2026, 8, 6), date(2026, 8, 6)
        )
        assert len(cal_aug7) == 1
        assert cal_aug7[0].date_str == "2026-08-07"
        assert len(cal_aug6) == 0

        # 2. Watch final episode ep2 -> series becomes "watched" and exits Diary (`diary_entry is None`)
        r2 = trackers_service.toggle_episode_watched(db, user, ep2.id, watched=True)
        assert r2.series_summary is not None
        assert r2.series_summary.status == "watched"
        assert r2.series_summary.episodes_watched == 2
        assert r2.diary_entry is None
        assert r2.history_entry is not None

        # 3. Unwatch ep2 -> returns `removed_log_id`, status returns to "watching", ep2 back in `diary_entry`
        r3 = trackers_service.toggle_episode_watched(db, user, ep2.id, watched=False)
        assert r3.removed_log_id == r2.history_entry.log_id
        assert r3.series_summary is not None
        assert r3.series_summary.status == "watching"
        assert r3.diary_entry is not None
        assert r3.diary_entry.episode.id == ep2.id

        # 4. Delete log1 -> series returns to "to_watch" / "unstarted"
        r4 = trackers_service.delete_episode_log(db, user, log1_id)
        assert r4.removed_log_id == log1_id
        assert r4.series_summary is not None
        assert r4.series_summary.status == "to_watch"
        assert r4.diary_entry is not None
        assert r4.diary_entry.section == "unstarted"
        assert r4.diary_entry.episode.id == ep1.id
    finally:
        db.close()
