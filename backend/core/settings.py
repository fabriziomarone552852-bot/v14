"""
Configurazione tipizzata e centralizzata dell'applicazione.

Unica fonte di verità per le impostazioni runtime.
Il bootstrap dell'ambiente viene eseguito da `backend.core.env`.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

import backend.core.env as _env

DEV_FALLBACK_SECRET = "dev-insecure-default-key-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        case_sensitive=False,
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_env: Literal["dev", "test", "prod"] = "dev"

    @field_validator("app_env", mode="before")
    @classmethod
    def normalize_app_env(cls, value: str | None) -> str:
        if value is None:
            return "dev"
        if isinstance(value, str):
            return value.strip().lower().strip("\"'")
        return value

    database_url: str = Field(..., min_length=1)
    db_pool_size: int = Field(16, ge=1)
    db_max_overflow: int = Field(28, ge=0)
    db_pool_recycle: int = Field(1800, ge=0)
    db_pool_timeout: int = Field(30, ge=1)

    # Limiti threadpool e sessioni DB concorrenti su singolo worker Uvicorn (TECH-011, tarati su prova 100 req PG17):
    # max sessioni controllate = 20 (get_db, di cui max 10 async legacy) + 8 (async->thread) + 6 (auth) + 2 (health) + 2 (scheduler) = 38 < 44 (pool_size + max_overflow) << 100 (PG17 max_connections)
    threadpool_max_tokens: int = Field(24, ge=4)
    max_request_db_sessions: int = Field(20, ge=4)
    max_legacy_async_db_sessions: int = Field(10, ge=1)
    max_concurrent_async_db_ops: int = Field(8, ge=2)
    max_concurrent_auth_db_lookups: int = Field(6, ge=1)

    secret_key: SecretStr = Field(
        default=SecretStr(DEV_FALLBACK_SECRET),
        min_length=16,
    )
    time_capsule_encryption_key: SecretStr | None = None
    shopping_anon_encryption_key: SecretStr | None = None
    algorithm: Literal["HS256"] = "HS256"
    access_token_expire_minutes: int = Field(60, ge=1)
    refresh_token_expire_days: int = Field(7, ge=1)

    default_max_subtask_depth: int = Field(3, ge=0)
    default_habit_log_lookback_days: int = Field(30, ge=1)
    default_completed_task_lookback_days: int = Field(90, ge=1)
    default_price_stats_lookback_days: int = Field(365, ge=1)

    upload_dir: str = Field(default="uploads", min_length=1)



    password_min_length: int = 5
    password_max_length: int = 128

    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    google_redirect_uri: str = "http://localhost:8000/api/v1/google-calendar/callback"

    tmdb_api_key: str | None = None
    tmdb_read_access_token: SecretStr | None = None
    google_books_api_key: SecretStr | None = None
    big_book_api_key: SecretStr | None = None
    wikimedia_contact: SecretStr | None = None

    firebase_credentials_path: str = "firebase-service-account.json"
    enable_api_docs: bool | None = None
    privileged_backup_admin_ids: str = Field(default="1,2")

    @field_validator("privileged_backup_admin_ids", mode="before")
    @classmethod
    def validate_privileged_backup_admin_ids(cls, value: object) -> str:
        if value is None:
            return "1,2"
        if isinstance(value, (list, tuple, set, frozenset)):
            parts = [str(v).strip() for v in value if str(v).strip()]
        else:
            parts = [p.strip() for p in str(value).strip().strip("\"'").split(",") if p.strip()]
        if not parts:
            return "1,2"
        parsed: list[int] = []
        for p in parts:
            uid = int(p)
            if uid <= 0:
                raise ValueError("PRIVILEGED_BACKUP_ADMIN_IDS deve contenere solo ID interi positivi.")
            parsed.append(uid)
        return ",".join(str(uid) for uid in dict.fromkeys(parsed))

    @property
    def privileged_backup_admin_id_set(self) -> frozenset[int]:
        raw = (self.privileged_backup_admin_ids or "1,2").strip()
        ids = {int(p.strip()) for p in raw.split(",") if p.strip()}
        return frozenset(ids) if ids else frozenset({1, 2})

    @property
    def docs_enabled(self) -> bool:
        """Abilita /docs, /redoc e /openapi.json in dev/test; li chiude di default in prod."""
        if self.enable_api_docs is not None:
            return bool(self.enable_api_docs)
        return self.app_env != "prod"

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("DATABASE_URL non può essere vuota.")
        return normalized

    @field_validator("secret_key")
    @classmethod
    def validate_secret_key(cls, value: SecretStr, info) -> SecretStr:
        app_env = info.data.get("app_env", "dev")
        secret = value.get_secret_value()

        if app_env != "dev" and secret == DEV_FALLBACK_SECRET:
            raise ValueError(
                "SECRET_KEY deve essere valorizzata esplicitamente negli ambienti non-dev."
            )

        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

__all__ = ["Settings", "get_settings", "DEV_FALLBACK_SECRET"]