"""
Test d'integrazione reali su PostgreSQL 17 (`test-smart`, utente `vita_test`) per `v15.9.16`:
Requisito 4 — Doppio tocco con richieste DAVVERO parallele su PostgreSQL 17 (mai SQLite):
- 10 `POST /trackers/movies` (`status="watched"`) simultanee sullo stesso film nuovo con TMDB lento;
- 10 `POST /trackers/books` simultanee sullo stesso libro Google Books (`UNIQUE google_books_id`) e
  10 `POST /trackers/books` simultanee sullo stesso libro Apple Books / Open Library (senza `google_books_id`);
- 10 `GET /trackers/movies/genres` simultanee a cache fredda (`1` sola chiamata TMDB, `0` IntegrityError su `config`);
- 8 richieste parallele che creano contemporaneamente lo stesso fornitore/brand, prodotto e articolo aperto in Spesa.
"""
from __future__ import annotations

import asyncio
import os
from datetime import date
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx
import pytest
from dotenv import dotenv_values
from sqlalchemy import delete, func, select

import backend.core.database as core_db
from backend.core.deps import create_access_token
from backend.core.models import import_all_models

import_all_models()

from backend.domains.config.models import Config
from backend.domains.shopping.models.catalog import (
    ShoppingProduct,
    ShoppingProductBrand,
    ShoppingSupplier,
)
from backend.domains.shopping.models.lists import ShoppingList, ShoppingListItem
from backend.domains.trackers.book_models import UserBookTracking
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.trackers.models import TMDBMovie, UserMovieLog, UserMovieTracking
from backend.domains.trackers.tmdb_resilience import clear_tmdb_static_ram_cache
from backend.domains.users.models import User
from backend.main import app
from backend.scripts.stress_env_guard import assert_test_smart_only

_ENV_TEST_PATH = Path(__file__).resolve().parents[1] / ".env.test"
_TEST_MOVIE_ID = 999_816_001
_TEST_GB_ID = "v15_9_16_pg17_gb_double_tap"
_TEST_APPLE_ISBN13 = "9789998160019"
_TEST_SHOP_PROD_NAME = "v15_9_16_pg17_prodotto_concorrente"
_TEST_SHOP_BRAND_NAME = "v15_9_16_pg17_marca_concorrente"


def require_pg17_test_smart() -> None:
    if not str(core_db.engine.url).startswith("postgresql"):
        cfg = dotenv_values(_ENV_TEST_PATH) if _ENV_TEST_PATH.exists() else {}
        url = os.environ.get("TEST_SMART_DATABASE_URL") or cfg.get("DATABASE_URL")
        if not url or not str(url).startswith("postgresql"):
            pytest.skip("PostgreSQL 17 test-smart non configurato in questo ambiente")
    with core_db.SessionLocal() as db:
        assert_test_smart_only(db)


def _cleanup_pg17_concurrency_artifacts(user_id: int) -> None:
    with core_db.SessionLocal() as db:
        assert_test_smart_only(db)
        db.execute(delete(UserMovieLog).where(UserMovieLog.movie_tmdb_id == _TEST_MOVIE_ID))
        db.execute(delete(UserMovieTracking).where(UserMovieTracking.movie_tmdb_id == _TEST_MOVIE_ID))
        db.execute(delete(TMDBMovie).where(TMDBMovie.tmdb_id == _TEST_MOVIE_ID))

        work_ids = list(
            db.execute(
                select(BookWork.id).where(
                    BookWork.canonical_title.in_(["PG17 Double Tap Google", "PG17 Double Tap Apple"])
                )
            ).scalars().all()
        )
        ed_work_ids = list(
            db.execute(
                select(BookEdition.work_id).where(
                    (BookEdition.google_books_id == _TEST_GB_ID)
                    | (BookEdition.isbn_13 == _TEST_APPLE_ISBN13)
                )
            ).scalars().all()
        )
        all_wids = sorted(set(work_ids) | set(ed_work_ids))
        if all_wids:
            db.execute(delete(UserBookTracking).where(UserBookTracking.work_id.in_(all_wids)))
            db.execute(delete(BookEdition).where(BookEdition.work_id.in_(all_wids)))
            db.execute(delete(BookWork).where(BookWork.id.in_(all_wids)))

        db.execute(
            delete(ShoppingListItem).where(
                ShoppingListItem.name_normalized.like(f"{_TEST_SHOP_PROD_NAME}%")
            )
        )
        prod_ids = list(
            db.execute(
                select(ShoppingProduct.id).where(
                    ShoppingProduct.name_normalized == _TEST_SHOP_PROD_NAME
                )
            ).scalars().all()
        )
        if prod_ids:
            db.execute(
                delete(ShoppingProductBrand).where(ShoppingProductBrand.product_id.in_(prod_ids))
            )
            db.execute(delete(ShoppingProduct).where(ShoppingProduct.id.in_(prod_ids)))
        db.execute(
            delete(ShoppingSupplier).where(
                ShoppingSupplier.name_normalized == _TEST_SHOP_BRAND_NAME
            )
        )
        db.execute(
            delete(ShoppingList).where(
                ShoppingList.owner_id == user_id,
                ShoppingList.name == "PG17 Temp Concurrency List v15.9.16",
            )
        )
        db.commit()


def test_pg17_parallel_double_tap_movies_books_cache_and_shopping() -> None:
    require_pg17_test_smart()

    with core_db.SessionLocal() as db:
        user = db.execute(select(User).where(User.username == "fap_distro")).scalar_one()
        user_id = user.id
        username = user.username

    token = create_access_token({"sub": username, "scope": "app"})
    headers = {"Authorization": f"Bearer {token}"}
    _cleanup_pg17_concurrency_artifacts(user_id)

    try:
        # 1) Doppio tocco (10 richieste simultanee) su POST /trackers/movies con status="watched"
        tmdb_movie_calls = 0

        async def _fake_slow_movie_detail(tid: int) -> dict[str, Any]:
            nonlocal tmdb_movie_calls
            tmdb_movie_calls += 1
            await asyncio.sleep(0.12)
            return {
                "id": tid,
                "title": "PG17 Double Tap Movie",
                "original_title": "PG17 Double Tap Movie",
                "overview": "Test concorrenza reale PG17",
                "runtime": 122,
                "release_date": "2026-05-01",
                "genres": [{"name": "Dramma"}],
                "credits": {"cast": [], "crew": []},
                "watch/providers": {"results": {"IT": {}}},
            }

        async def _run_movie_double_tap() -> list[httpx.Response]:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                with patch(
                    "backend.domains.trackers.movie_service.fetch_tmdb_movie_detail_raw",
                    side_effect=_fake_slow_movie_detail,
                ):
                    return list(
                        await asyncio.gather(
                            *[
                                client.post(
                                    "/trackers/movies",
                                    headers=headers,
                                    json={"tmdb_id": _TEST_MOVIE_ID, "status": "watched"},
                                )
                                for _ in range(10)
                            ]
                        )
                    )

        movie_resps = asyncio.run(_run_movie_double_tap())
        assert all(r.status_code == 201 for r in movie_resps), [
            (r.status_code, r.text) for r in movie_resps
        ]
        assert tmdb_movie_calls == 1

        with core_db.SessionLocal() as db:
            m_cnt = db.scalar(
                select(func.count()).select_from(TMDBMovie).where(TMDBMovie.tmdb_id == _TEST_MOVIE_ID)
            )
            t_cnt = db.scalar(
                select(func.count())
                .select_from(UserMovieTracking)
                .where(
                    UserMovieTracking.user_id == user_id,
                    UserMovieTracking.movie_tmdb_id == _TEST_MOVIE_ID,
                )
            )
            l_cnt = db.scalar(
                select(func.count())
                .select_from(UserMovieLog)
                .where(
                    UserMovieLog.user_id == user_id,
                    UserMovieLog.movie_tmdb_id == _TEST_MOVIE_ID,
                )
            )
            assert m_cnt == 1
            assert t_cnt == 1
            assert l_cnt == 1

        # 2) Doppio tocco (10+10 richieste simultanee) su POST /trackers/books (Opera + Edizioni: Google + Apple)
        async def _run_book_double_tap() -> tuple[list[httpx.Response], list[httpx.Response]]:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                gb_resps = await asyncio.gather(
                    *[
                        client.post(
                            "/trackers/books",
                            headers=headers,
                            json={
                                "status": "to_read",
                                "external_data": {
                                    "google_books_id": _TEST_GB_ID,
                                    "source": "google_books",
                                    "title": "PG17 Double Tap Google",
                                    "authors": ["Autore Uno"],
                                },
                            },
                        )
                        for _ in range(10)
                    ]
                )
                apple_resps = await asyncio.gather(
                    *[
                        client.post(
                            "/trackers/books",
                            headers=headers,
                            json={
                                "status": "reading",
                                "external_data": {
                                    "apple_track_id": "apple-999816",
                                    "google_books_id": None,
                                    "isbn_13": _TEST_APPLE_ISBN13,
                                    "source": "apple_books",
                                    "title": "PG17 Double Tap Apple",
                                    "authors": ["Autore Due"],
                                },
                            },
                        )
                        for _ in range(10)
                    ]
                )
                return list(gb_resps), list(apple_resps)

        gb_resps, apple_resps = asyncio.run(_run_book_double_tap())
        assert all(r.status_code == 201 for r in gb_resps), [(r.status_code, r.text) for r in gb_resps]
        assert all(r.status_code == 201 for r in apple_resps), [(r.status_code, r.text) for r in apple_resps]
        assert len({r.json()["work_id"] for r in gb_resps}) == 1
        assert len({r.json()["work_id"] for r in apple_resps}) == 1

        with core_db.SessionLocal() as db:
            gb_cnt = db.scalar(
                select(func.count())
                .select_from(BookEdition)
                .where(BookEdition.google_books_id == _TEST_GB_ID)
            )
            apple_cnt = db.scalar(
                select(func.count())
                .select_from(BookEdition)
                .where(BookEdition.isbn_13 == _TEST_APPLE_ISBN13)
            )
            tr_cnt = db.scalar(
                select(func.count())
                .select_from(UserBookTracking)
                .where(
                    UserBookTracking.user_id == user_id,
                    UserBookTracking.work_id.in_(
                        [gb_resps[0].json()["work_id"], apple_resps[0].json()["work_id"]]
                    ),
                )
            )
            assert gb_cnt == 1
            assert apple_cnt == 1
            assert tr_cnt == 2

        # 3) 10 GET /trackers/movies/genres simultanee a cache fredda -> single-flight TMDB + upsert sicuro
        genres_http_calls = 0
        real_genres_client_get = httpx.AsyncClient.get

        class _FakeGenresResp:
            status_code = 200

            def json(self) -> dict[str, Any]:
                return {"genres": [{"id": 28, "name": "Azione"}]}

        async def _fake_genres_get(self: Any, url: Any, *args: Any, **kwargs: Any) -> Any:
            nonlocal genres_http_calls
            if "themoviedb.org" in str(url):
                genres_http_calls += 1
                await asyncio.sleep(0.08)
                return _FakeGenresResp()
            return await real_genres_client_get(self, url, *args, **kwargs)

        async def _run_cold_genres_burst() -> list[httpx.Response]:
            clear_tmdb_static_ram_cache()
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                with patch.object(httpx.AsyncClient, "get", new=_fake_genres_get):
                    return list(
                        await asyncio.gather(
                            *[
                                client.get("/trackers/movies/genres", headers=headers)
                                for _ in range(10)
                            ]
                        )
                    )

        with core_db.SessionLocal() as db:
            prev_cfg = db.get(Config, "tmdb_cache:movie_genres")
            prev_val = prev_cfg.value if prev_cfg else None
            if prev_cfg is not None:
                db.delete(prev_cfg)
                db.commit()

        try:
            g_resps = asyncio.run(_run_cold_genres_burst())
            assert all(r.status_code == 200 for r in g_resps)
            assert genres_http_calls == 1
        finally:
            clear_tmdb_static_ram_cache()
            with core_db.SessionLocal() as db:
                cur_cfg = db.get(Config, "tmdb_cache:movie_genres")
                if prev_val is not None:
                    if cur_cfg is None:
                        db.add(Config(key="tmdb_cache:movie_genres", value=prev_val))
                    else:
                        cur_cfg.value = prev_val
                elif cur_cfg is not None:
                    db.delete(cur_cfg)
                db.commit()

        # 4) 8 richieste parallele in Spesa sullo stesso nuovo prodotto + nuovo brand + stessa lista su PG17
        async def _run_shopping_parallel() -> list[int]:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                list_resp = await client.post(
                    "/shopping/lists",
                    headers=headers,
                    json={
                        "name": "PG17 Temp Concurrency List v15.9.16",
                        "visibility_id": 1,
                    },
                )
                assert list_resp.status_code == 201, list_resp.text
                temp_list_id = list_resp.json()["id"]

                item_resps = await asyncio.gather(
                    *[
                        client.post(
                            "/shopping/items",
                            headers=headers,
                            json={
                                "shopping_list_id": temp_list_id,
                                "product_name": _TEST_SHOP_PROD_NAME,
                                "brand_name": _TEST_SHOP_BRAND_NAME,
                                "quantity": 1,
                            },
                        )
                        for _ in range(8)
                    ]
                )
                return [r.status_code for r in item_resps]

        shop_codes = asyncio.run(_run_shopping_parallel())
        assert shop_codes.count(201) == 1, shop_codes
        assert shop_codes.count(409) == 7, shop_codes

        with core_db.SessionLocal() as db:
            sup_cnt = db.scalar(
                select(func.count())
                .select_from(ShoppingSupplier)
                .where(ShoppingSupplier.name_normalized == _TEST_SHOP_BRAND_NAME)
            )
            prod_cnt = db.scalar(
                select(func.count())
                .select_from(ShoppingProduct)
                .where(ShoppingProduct.name_normalized == _TEST_SHOP_PROD_NAME)
            )
            assert sup_cnt == 1
            assert prod_cnt == 1
    finally:
        _cleanup_pg17_concurrency_artifacts(user_id)
