"""
Catalog builder helper for the TV Series 100k stress test (`test-smart` ONLY).
Builds 1,500 deterministic `TMDBSeries` rows and ~100,000 `TMDBEpisode` rows in
the reserved `tmdb_id` interval `[900_000_000, 900_001_500)`.
"""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Tuple

from sqlalchemy import insert
from sqlalchemy.orm import Session

from backend.scripts.stress_env_guard import LONG_ANIME_TMDB_ID, TMDB_ID_MIN

GENRE_POOL = [
    "Dramma",
    "Sci-Fi & Fantasy",
    "Crime",
    "Commedia",
    "Action & Adventure",
    "Animazione",
    "Mistero",
    "Thriller",
    "Documentario",
    "Storico",
]
NETWORK_POOL = ["Netflix", "Prime Video", "Disney+", "Apple TV+", "HBO", "FX", "AMC", "BBC"]
PROVIDER_POOL = [
    {"provider_id": 8, "provider_name": "Netflix", "logo_path": "/pbpMk2JmcoNnQwx5JGpXngfoWtp.jpg", "type": "flatrate"},
    {"provider_id": 119, "provider_name": "Amazon Prime Video", "logo_path": "/pvske1MyAoymrs5bguRfVqYiM9a.jpg", "type": "flatrate"},
    {"provider_id": 337, "provider_name": "Disney Plus", "logo_path": "/97yvRBw1GzX7fXprcF80er19ot.jpg", "type": "flatrate"},
    {"provider_id": 350, "provider_name": "Apple TV+", "logo_path": "/2E03IAZsX4ZaUqM7tXlctEPMGWS.jpg", "type": "flatrate"},
    {"provider_id": 39, "provider_name": "NOW", "logo_path": "/g0E9h3JAeIwmdvxlT73jiEuxdNj.jpg", "type": "flatrate"},
    {"provider_id": 531, "provider_name": "Paramount Plus", "logo_path": "/h5DcR0J2EESLitnhR8xLG1QymTE.jpg", "type": "flatrate"},
    {"provider_id": 2, "provider_name": "Apple TV Store", "logo_path": "/9ghgSC0MA082EL6HLCW3GalykFD.jpg", "type": "rent"},
]
PERSON_NAMES = [f"Attore Stress {i:03d}" for i in range(1, 250)] + [
    f"Creatore Stress {i:02d}" for i in range(1, 60)
]


def chunked_insert(db: Session, model: Any, rows: List[Dict[str, Any]], chunk_size: int = 2000) -> None:
    """Multi-row VALUES insert (1 network round-trip per chunk over LAN/Wi-Fi)."""
    for i in range(0, len(rows), chunk_size):
        batch = rows[i : i + chunk_size]
        if batch:
            db.execute(insert(model).values(batch))


def _build_24_credits(rng: random.Random) -> List[Dict[str, Any]]:
    chosen = rng.sample(range(len(PERSON_NAMES)), 24)
    credits: List[Dict[str, Any]] = []
    for pos, p_idx in enumerate(chosen):
        is_creator = pos >= 21
        credits.append({
            "id": 700_000 + p_idx,
            "name": PERSON_NAMES[p_idx],
            "role": "Creator" if is_creator else f"Personaggio {pos + 1}",
            "department": "Creator" if is_creator else "Acting",
            "profile_path": f"/stress_profile_{p_idx % 90:02d}.jpg",
        })
    return credits


def build_stress_catalog_rows(
    rng: random.Random,
    *,
    total_series: int,
    sync_ts_utc: datetime,
    today_d: date,
) -> Tuple[List[Tuple[int, int, int, str]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Generate `(ep_plan, series_rows, episode_rows)` for `total_series` series
    totaling ~100,000 episodes (including `900_000_001` with 1,100 regular + 15 S00).
    """
    long_counts = [1100, 980, 920, 860, 810, 760, 720, 680, 640, 600, 560, 520]
    ep_plan: List[Tuple[int, int, int, str]] = []
    running_total = 0

    for idx in range(total_series):
        tmdb_id = TMDB_ID_MIN + idx
        if idx == 1:
            reg, s00, t_status = 1100, 15, "Returning Series"
        elif 2 <= idx <= 12:
            reg = long_counts[idx - 1]
            s00 = 8
            t_status = rng.choice(["Returning Series", "Ended"])
        else:
            roll = rng.random()
            if roll < 0.72:
                reg = rng.randint(12, 60)
            elif roll < 0.92:
                reg = rng.randint(61, 130)
            else:
                reg = rng.randint(131, 210)
            s00 = rng.randint(2, 10) if idx % 7 == 0 else 0
            t_status = rng.choices(
                ["Ended", "Returning Series", "Canceled"], weights=[0.55, 0.35, 0.10]
            )[0]
        ep_plan.append((tmdb_id, reg, s00, t_status))
        running_total += reg + s00

    diff = 100_000 - running_total
    step_idx = 20
    while diff != 0 and step_idx < total_series:
        tid, reg, s00, tst = ep_plan[step_idx]
        adj = max(-25, min(40, diff))
        if reg + adj >= 10:
            ep_plan[step_idx] = (tid, reg + adj, s00, tst)
            diff -= adj
        step_idx += 1

    series_rows: List[Dict[str, Any]] = []
    episode_rows: List[Dict[str, Any]] = []
    base_overview = (
        "Serie sintetica di stress test progettata per misurare serializzazione JSON, "
        "query SQL aggregate, indici compositi e reattivita' mobile su librerie estreme. "
    ) * 3

    for idx, (tmdb_id, reg_count, s00_count, t_status) in enumerate(ep_plan):
        credits = _build_24_credits(rng)
        creators_str = ", ".join(c["name"] for c in credits[-2:])
        genres_str = ", ".join(rng.sample(GENRE_POOL, rng.randint(2, 3)))
        net_str = ", ".join(rng.sample(NETWORK_POOL, rng.randint(1, 2)))
        providers = rng.sample(PROVIDER_POOL, rng.randint(1, 4))
        start_year = rng.randint(2012, 2025)
        first_air = date(start_year, rng.randint(1, 12), rng.randint(1, 28))

        per_season = 50 if reg_count >= 500 else rng.randint(8, 16)
        total_seasons = max(1, (reg_count + per_season - 1) // per_season)

        series_rows.append({
            "tmdb_id": tmdb_id,
            "title": (
                "One Piece Stress 1100"
                if tmdb_id == LONG_ANIME_TMDB_ID
                else f"Stress Serie {idx:04d} ({t_status[:3]})"
            ),
            "original_title": f"Original Stress {idx:04d}",
            "overview": base_overview,
            "poster_path": f"/stress_poster_{idx % 200:03d}.jpg",
            "backdrop_path": f"/stress_backdrop_{idx % 200:03d}.jpg",
            "tmdb_status": t_status,
            "genres": genres_str,
            "networks": net_str,
            "creators": creators_str,
            "total_seasons": total_seasons,
            "total_episodes": reg_count,
            "first_air_date": first_air,
            "still_path": None,
            "last_air_date": today_d,
            "vote_average": round(rng.uniform(5.8, 9.4), 1),
            "watch_providers": providers,
            "providers_synced_at": sync_ts_utc,
            "credits_summary": credits,
            "last_sync_at": sync_ts_utc,
        })

        for sp in range(1, s00_count + 1):
            episode_rows.append({
                "series_tmdb_id": tmdb_id,
                "season_number": 0,
                "episode_number": sp,
                "title": f"Special {sp}",
                "overview": "Episodio speciale fuori conteggio canonico.",
                "air_date": first_air + timedelta(days=sp * 30),
                "still_path": f"/stress_still_s0_{sp % 30:02d}.jpg",
                "vote_average": 7.2,
                "runtime": 48,
            })

        has_future_tail = t_status == "Returning Series" and (idx % 3 == 0)
        has_tba_tail = t_status == "Returning Series" and (idx % 9 == 0)
        ep_cursor = 0
        for s_num in range(1, total_seasons + 1):
            in_this_season = min(per_season, reg_count - ep_cursor)
            if in_this_season <= 0:
                break
            for e_num in range(1, in_this_season + 1):
                ep_cursor += 1
                is_tail = ep_cursor > reg_count - 3
                if has_tba_tail and ep_cursor == reg_count:
                    air_d = None
                elif has_future_tail and is_tail:
                    air_d = today_d + timedelta(days=(ep_cursor - (reg_count - 3)) * 14)
                else:
                    days_offset = min(
                        (today_d - first_air).days - 2,
                        (s_num - 1) * 180 + (e_num - 1) * 7,
                    )
                    air_d = first_air + timedelta(days=max(0, days_offset))

                episode_rows.append({
                    "series_tmdb_id": tmdb_id,
                    "season_number": s_num,
                    "episode_number": e_num,
                    "title": f"Episodio S{s_num:02d}E{e_num:02d}",
                    "overview": "Trama sintetica dell'episodio per test di carico.",
                    "air_date": air_d,
                    "still_path": f"/stress_still_{ep_cursor % 80:02d}.jpg",
                    "vote_average": round(rng.uniform(6.0, 9.5), 1),
                    "runtime": rng.choice([24, 42, 45, 52, 58]),
                })

    return ep_plan, series_rows, episode_rows
