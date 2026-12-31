"""Test dedicati v15.9.20:
1. SEC-001: autenticazione obbligatoria su GET /weather/forecast e GET /weather/history
   (oltre a /weather/search e /weather/reverse).
2. INFRA-010: GET /admin/maintenance/download-seeds-zip genera lo ZIP interamente in memoria,
   senza alcuna scrittura su disco, con contenuto byte-per-byte identico a POST /admin/maintenance/dump-seeds
   e accesso sempre riservato agli account ID 1 e 2 (`require_backup_admin`).
"""
from __future__ import annotations

import io
import zipfile
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Set

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core import deps, seed_exporter
from backend.core.database import Base
from backend.core.deps import create_access_token
from backend.core.models import import_all_models
from backend.core.settings import get_settings
from backend.domains.categories.models import UserCategory
from backend.domains.config.models import Config, ConfigCode
from backend.domains.shopping.models.catalog import (
    ShoppingProduct,
    ShoppingProductBrand,
    ShoppingSupplier,
)
from backend.domains.shopping.models.inventory import InventoryBatch
from backend.domains.users.models import User
from backend.domains.weather import service as weather_service
from backend.domains.weather.schemas import (
    CurrentWeather,
    DailyForecast,
    WeatherForecastResponse,
    WeatherHistoryResponse,
)
from backend.main import app

import_all_models()


def _collect_dep_names(dep: Any) -> Set[str]:
    names: Set[str] = set()
    if dep.call is not None:
        names.add(getattr(dep.call, "__name__", type(dep.call).__name__))
    for sub in dep.dependencies:
        names |= _collect_dep_names(sub)
    return names


@pytest.fixture
def isolated_env(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    now = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
    db = SessionLocal()
    try:
        u1 = User(id=1, username="admin", email="admin@ex.it", password_hash="x", is_superuser=True)
        u2 = User(id=2, username="fap_distro", email="fap@ex.it", password_hash="x", is_superuser=True)
        u99 = User(id=99, username="other_super", email="other@ex.it", password_hash="x", is_superuser=True)
        u20 = User(id=20, username="alice", email="alice@ex.it", password_hash="x", is_superuser=False)
        db.add_all([u1, u2, u99, u20])
        db.flush()

        db.add(Config(key="test_flag", value="on", descrizione="Flag test v15.9.20"))
        db.add(
            ConfigCode(
                id=1,
                code_type="shopping_unit",
                code_value="pz",
                code_name="Pezzi",
                description="Unità",
                active=True,
                sort_order=1,
            )
        )
        db.add(
            UserCategory(
                id=1,
                user_id=2,
                category_name="Casa",
                colore="#3b82f6",
                genre=1,
            )
        )
        store = ShoppingSupplier(
            id=10,
            name_normalized="esselunga",
            type_code=1,
            status_id=1,
            created_by_user_id=2,
            created_at=now,
            updated_at=now,
        )
        brand = ShoppingSupplier(
            id=11,
            name_normalized="barilla",
            type_code=2,
            status_id=1,
            created_by_user_id=2,
            created_at=now,
            updated_at=now,
        )
        db.add_all([store, brand])
        db.flush()

        prod = ShoppingProduct(
            id=20,
            name_normalized="spaghetti",
            created_by_user_id=2,
            created_at=now,
            updated_at=now,
        )
        db.add(prod)
        db.flush()

        db.add(
            ShoppingProductBrand(
                id=30,
                product_id=20,
                brand_id=11,
                notes="Al dente",
                created_at=now,
                updated_at=now,
            )
        )
        db.add(
            InventoryBatch(
                id=40,
                product_id=20,
                supplier_id=10,
                purchase_date=date(2026, 12, 20),
                quantity_purchased=Decimal("1.500"),
                purchase_price=Decimal("2.30"),
                is_on_sale=True,
                created_by_user_id=2,
                purchased_by_user_id=2,
                created_at=date(2026, 12, 20),
                updated_at=date(2026, 12, 20),
            )
        )
        db.commit()
    finally:
        db.close()

    def override_get_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    def _load_detached_from_test_sqlite(payload: dict[str, Any]) -> User:
        s = SessionLocal()
        try:
            user = deps._get_user_from_payload(payload, s)
            s.expunge(user)
            return user
        finally:
            s.close()

    import backend.core.database as core_database
    import backend.domains.system_boot.guards as boot_guards

    # Usa la vera verifica JWT + scope + lookup utente su SQLite isolato
    monkeypatch.setattr(core_database, "SessionLocal", SessionLocal)
    monkeypatch.setattr(boot_guards, "_cached_ready", True)
    monkeypatch.setattr(deps, "_load_detached_user_from_payload", _load_detached_from_test_sqlite)
    app.dependency_overrides[deps.get_db] = override_get_db

    try:
        client = TestClient(app)
        yield {"client": client, "Session": SessionLocal}
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        engine.dispose()


def _auth_headers(username: str, scope: str = "app") -> dict[str, str]:
    token = create_access_token(data={"sub": username, "scope": scope})
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# 1. SEC-001 — Autenticazione obbligatoria su tutti gli endpoint /weather/*
# ---------------------------------------------------------------------------


def test_sec001_every_weather_route_declares_auth_dependency() -> None:
    weather_routes = [
        route
        for route in app.routes
        if isinstance(route, APIRoute) and route.path.startswith("/weather")
    ]
    paths = {r.path for r in weather_routes}
    assert {"/weather/forecast", "/weather/history", "/weather/search", "/weather/reverse"}.issubset(paths)
    for route in weather_routes:
        dep_names = _collect_dep_names(route.dependant)
        assert "get_current_app_user" in dep_names, (
            f"Endpoint {route.path} privo di autenticazione `get_current_app_user`"
        )


def test_sec001_weather_forecast_and_history_reject_unauthenticated_and_accept_bearer_token(
    isolated_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client: TestClient = isolated_env["client"]

    # Senza token -> 401
    r_fc_noauth = client.get("/weather/forecast", params={"lat": 45.4642, "lon": 9.19})
    assert r_fc_noauth.status_code == 401

    r_hist_noauth = client.get(
        "/weather/history",
        params={"lat": 45.4642, "lon": 9.19, "start_date": "2026-12-01", "end_date": "2026-12-02"},
    )
    assert r_hist_noauth.status_code == 401

    # Token non valido -> 401
    bad_headers = {"Authorization": "Bearer invalid.jwt.token"}
    assert client.get("/weather/forecast", params={"lat": 45.4642, "lon": 9.19}, headers=bad_headers).status_code == 401
    assert (
        client.get(
            "/weather/history",
            params={"lat": 45.4642, "lon": 9.19, "start_date": "2026-12-01", "end_date": "2026-12-02"},
            headers=bad_headers,
        ).status_code
        == 401
    )

    # Token valido ma con scope password_change -> 403
    pw_headers = _auth_headers("alice", scope="password_change")
    assert client.get("/weather/forecast", params={"lat": 45.4642, "lon": 9.19}, headers=pw_headers).status_code == 403
    assert (
        client.get(
            "/weather/history",
            params={"lat": 45.4642, "lon": 9.19, "start_date": "2026-12-01", "end_date": "2026-12-02"},
            headers=pw_headers,
        ).status_code
        == 403
    )

    # Con Bearer JWT valido -> 200 (simulando Open-Meteo senza rete esterna)
    sample_forecast = WeatherForecastResponse(
        latitude=45.4642,
        longitude=9.19,
        city_name="Milano",
        timezone="Europe/Rome",
        updated_at="2026-12-29T10:00:00+00:00",
        current=CurrentWeather(
            time="2026-12-29T11:00",
            temperature=10.5,
            weather_code=1,
            is_day=True,
            symbol_code="fair_day",
            humidity=65.0,
            wind_speed=8.5,
        ),
        daily=[
            DailyForecast(
                date="2026-12-29",
                weather_code=1,
                symbol_code="fair_day",
                temp_min=4.0,
                temp_max=11.0,
            )
        ],
        hourly=[],
        from_cache=False,
        stale=False,
        cached_at="2026-12-29T10:00:00+00:00",
    )
    sample_history = WeatherHistoryResponse(
        latitude=45.4642,
        longitude=9.19,
        start_date="2026-12-01",
        end_date="2026-12-02",
        daily=[
            DailyForecast(
                date="2026-12-01",
                weather_code=2,
                symbol_code="partlycloudy_day",
                temp_min=3.0,
                temp_max=9.0,
            )
        ],
        hourly=[],
        from_cache=False,
        stale=False,
        cached_at="2026-12-29T10:00:00+00:00",
    )

    async def _fake_forecast(**_kwargs: Any) -> WeatherForecastResponse:
        return sample_forecast

    async def _fake_history(**_kwargs: Any) -> WeatherHistoryResponse:
        return sample_history

    monkeypatch.setattr(weather_service, "get_weather_forecast", _fake_forecast)
    monkeypatch.setattr(weather_service, "get_weather_history", _fake_history)

    headers = _auth_headers("alice")
    r_fc_ok = client.get("/weather/forecast", params={"lat": 45.4642, "lon": 9.19}, headers=headers)
    assert r_fc_ok.status_code == 200
    assert r_fc_ok.json()["city_name"] == "Milano"

    r_hist_ok = client.get(
        "/weather/history",
        params={"lat": 45.4642, "lon": 9.19, "start_date": "2026-12-01", "end_date": "2026-12-02"},
        headers=headers,
    )
    assert r_hist_ok.status_code == 200
    assert r_hist_ok.json()["start_date"] == "2026-12-01"


# ---------------------------------------------------------------------------
# 2. INFRA-010 — download-seeds-zip interamente in memoria & parità con dump-seeds
# ---------------------------------------------------------------------------


def test_infra010_download_seeds_zip_is_in_memory_only_identical_and_restricted_to_ids_1_2(
    isolated_env: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client: TestClient = isolated_env["client"]

    seeds_dir = tmp_path / "seeds_should_not_exist"
    backups_csv_dir = tmp_path / "backups_csv_should_not_exist"
    monkeypatch.setattr(seed_exporter, "SEEDS_DIR", seeds_dir)
    monkeypatch.setattr(seed_exporter, "BACKUPS_CSV_DIR", backups_csv_dir)

    # 1. Accesso negato a non autenticati, utenti standard (id=20) e altri SuperUser (id=99)
    assert client.get("/admin/maintenance/download-seeds-zip").status_code == 401
    assert client.get("/admin/maintenance/download-seeds-zip", headers=_auth_headers("alice")).status_code == 403
    assert client.get("/admin/maintenance/download-seeds-zip", headers=_auth_headers("other_super")).status_code == 403
    assert client.post("/admin/maintenance/dump-seeds", headers=_auth_headers("other_super")).status_code == 403

    # 2. download-seeds-zip NON deve mai invocare dump_all_seeds_from_db né scrivere nulla su disco
    def _forbidden_disk_dump(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("GET /admin/maintenance/download-seeds-zip non deve mai scrivere su disco")

    with monkeypatch.context() as mp:
        mp.setattr(seed_exporter, "dump_all_seeds_from_db", _forbidden_disk_dump)

        resp_id1 = client.get("/admin/maintenance/download-seeds-zip", headers=_auth_headers("admin"))
        assert resp_id1.status_code == 200
        assert resp_id1.headers["content-type"] == "application/zip"
        assert "seeds_snapshot_" in resp_id1.headers.get("content-disposition", "")

        resp_id2 = client.get("/admin/maintenance/download-seeds-zip", headers=_auth_headers("fap_distro"))
        assert resp_id2.status_code == 200

    assert not seeds_dir.exists(), "download-seeds-zip ha creato SEEDS_DIR su disco!"
    assert not backups_csv_dir.exists(), "download-seeds-zip ha creato BACKUPS_CSV_DIR su disco!"

    # 3. POST /admin/maintenance/dump-seeds resta l'unico endpoint che scrive su disco
    resp_dump = client.post("/admin/maintenance/dump-seeds", headers=_auth_headers("fap_distro"))
    assert resp_dump.status_code == 200
    dump_data = resp_dump.json()["data"]
    snapshot_dir = Path(dump_data["snapshot_dir"])
    disk_zip_path = snapshot_dir / dump_data["zip_filename"]

    assert seeds_dir.is_dir()
    assert snapshot_dir.is_dir()
    assert disk_zip_path.is_file()

    # 4. Parità byte-per-byte tra ZIP in memoria, CSV su disco e ZIP snapshot di dump-seeds
    with (
        zipfile.ZipFile(io.BytesIO(resp_id1.content), "r") as zf_mem_1,
        zipfile.ZipFile(io.BytesIO(resp_id2.content), "r") as zf_mem_2,
        zipfile.ZipFile(disk_zip_path, "r") as zf_disk,
    ):
        expected_names = list(seed_exporter.SEED_FILENAMES)
        assert zf_mem_1.namelist() == expected_names
        assert zf_mem_2.namelist() == expected_names
        assert zf_disk.namelist() == expected_names

        for fname in expected_names:
            mem_bytes = zf_mem_1.read(fname)
            assert mem_bytes.startswith(b"\xef\xbb\xbf"), f"{fname} deve conservare la codifica UTF-8-SIG"
            assert mem_bytes == zf_mem_2.read(fname)
            assert mem_bytes == zf_disk.read(fname)
            assert mem_bytes == (seeds_dir / fname).read_bytes()
            assert mem_bytes == (snapshot_dir / fname).read_bytes()

        # Controlla presenza dei record effettivi esportati
        assert "test_flag;on;" in zf_mem_1.read("config.csv").decode("utf-8-sig")
        assert "spaghetti;barilla;" in zf_mem_1.read("shopping_products.csv").decode("utf-8-sig")
        assert "Al dente" in zf_mem_1.read("shopping_product_brands.csv").decode("utf-8-sig")
        assert "1,5;2,30" in zf_mem_1.read("inventory_batch.csv").decode("utf-8-sig")
