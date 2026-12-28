from __future__ import annotations

from datetime import datetime, timedelta, timezone
import inspect
from typing import Any, AsyncGenerator

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.concurrency import (
    close_db_session_async,
    get_legacy_async_db_semaphore,
    get_request_db_semaphore,
    run_auth_db_in_thread,
)
import backend.core.database as core_db
from backend.core.settings import get_settings
from backend.domains.users.models import User

settings = get_settings()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")
password_hasher = PasswordHasher()


async def get_db(request: Request) -> AsyncGenerator[Session, None]:
    """
    Fornisce una Session SQLAlchemy per richiesta con due garanzie anti-saturazione (`TECH-011`):
    1. Le route `async def` legacy che mantengono `Depends(get_db)` durante chiamate HTTP esterne
       sono limitate da `get_legacy_async_db_semaphore()` (max 8) in `await` non-bloccante,
       lasciando sempre slot liberi per le route `def` veloci e impedendo attese su `QueuePool`
       sull'event loop.
    2. `db.close()` viene eseguito su `_db_cleanup_executor` dedicato prima di rilasciare il
       semaforo `get_request_db_semaphore()` (max 20), così le connessioni non restano mai
       intrappolate in fondo alla coda FIFO del threadpool AnyIO.
    """
    endpoint = request.scope.get("endpoint") if request is not None else None
    is_async_endpoint = endpoint is not None and inspect.iscoroutinefunction(endpoint)
    req_sem = get_request_db_semaphore()

    if is_async_endpoint:
        legacy_sem = get_legacy_async_db_semaphore()
        async with legacy_sem:
            async with req_sem:
                db = core_db.SessionLocal()
                try:
                    yield db
                finally:
                    await close_db_session_async(db)
    else:
        async with req_sem:
            db = core_db.SessionLocal()
            try:
                yield db
            finally:
                await close_db_session_async(db)


def get_password_hash(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return password_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def _create_jwt(
    data: dict[str, Any],
    token_type: str,
    expire_delta: timedelta,
) -> str:
    """Funzione privata condivisa per la creazione di token JWT."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + expire_delta
    to_encode.update({"exp": expire, "type": token_type})
    return jwt.encode(
        to_encode,
        settings.secret_key.get_secret_value(),
        algorithm=settings.algorithm,
    )


def create_access_token(data: dict[str, Any], expire_minutes: int | None = None) -> str:
    return _create_jwt(
        data,
        token_type="access",
        expire_delta=timedelta(minutes=expire_minutes or settings.access_token_expire_minutes),
    )


def create_refresh_token(data: dict[str, Any]) -> str:
    return _create_jwt(
        data,
        token_type="refresh",
        expire_delta=timedelta(days=settings.refresh_token_expire_days),
    )


_CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Credenziali non valide",
    headers={"WWW-Authenticate": "Bearer"},
)


def decode_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[settings.algorithm],
        )
    except JWTError:
        raise _CREDENTIALS_ERROR


def verify_refresh_token(token: str) -> str | None:
    payload = decode_token(token)
    if payload.get("type") != "refresh":
        return None
    subject = payload.get("sub")
    return str(subject) if subject is not None else None


def get_token_payload(token: str = Depends(oauth2_scheme)) -> dict[str, Any]:
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token di accesso non valido",
            headers={"WWW-Authenticate": "Bearer"},
        )

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise _CREDENTIALS_ERROR

    return payload


def _get_user_from_payload(payload: dict[str, Any], db: Session) -> User:
    username = str(payload["sub"]).strip().lower()

    stmt = (
        select(User)
        .where(func.lower(User.username) == username)
        .where(User.deleted_at.is_(None))
    )
    user = db.execute(stmt).scalar_one_or_none()

    if user is None:
        raise _CREDENTIALS_ERROR

    return user


def _load_detached_user_from_payload(payload: dict[str, Any]) -> User:
    """
    Carica l'utente autenticato con una sessione effimera (~1-2 ms), espellendo
    l'istanza `User` e chiudendo immediatamente la sessione così da trattenere
    ZERO connessioni DB durante l'attesa di thread o chiamate HTTP esterne.
    """
    db = core_db.SessionLocal()
    try:
        user = _get_user_from_payload(payload, db)
        db.expunge(user)
        return user
    finally:
        db.close()


async def get_current_user(
    payload: dict[str, Any] = Depends(get_token_payload),
) -> User:
    return await run_auth_db_in_thread(_load_detached_user_from_payload, payload)



def require_app_scope(payload: dict[str, Any] = Depends(get_token_payload)) -> dict[str, Any]:
    if payload.get("scope") != "app":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="PASSWORD_CHANGE_REQUIRED",
        )
    return payload


def require_password_change_scope(
    payload: dict[str, Any] = Depends(get_token_payload),
) -> dict[str, Any]:
    if payload.get("scope") != "password_change":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid scope for required password change flow",
        )
    return payload


async def get_current_app_user(
    payload: dict[str, Any] = Depends(require_app_scope),
) -> User:
    return await run_auth_db_in_thread(_load_detached_user_from_payload, payload)


async def get_current_password_change_user(
    payload: dict[str, Any] = Depends(require_password_change_scope),
) -> User:
    return await run_auth_db_in_thread(_load_detached_user_from_payload, payload)


def require_superuser(current_user: User = Depends(get_current_app_user)) -> User:
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permessi insufficienti",
        )
    return current_user


def get_privileged_backup_admin_ids() -> frozenset[int]:
    """Restituisce gli ID degli account SuperUser autorizzati a backup/export/restore (default: {1, 2})."""
    return get_settings().privileged_backup_admin_id_set


def is_privileged_backup_admin(user_id: int) -> bool:
    """Verifica rigorosamente per ID (mai per username) se l'account è un admin backup autorizzato."""
    return int(user_id) in get_privileged_backup_admin_ids()


def require_backup_admin(current_user: User = Depends(require_superuser)) -> User:
    """Dependency riutilizzabile: consente l'accesso ai soli SuperUser il cui ID è in PRIVILEGED_BACKUP_ADMIN_IDS."""
    if not is_privileged_backup_admin(current_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operazione riservata agli amministratori autorizzati ai backup.",
        )
    return current_user


__all__ = [
    "oauth2_scheme",
    "get_db",
    "get_password_hash",
    "verify_password",
    "create_access_token",
    "create_refresh_token",
    "verify_refresh_token",
    "decode_token",
    "get_token_payload",
    "get_current_user",
    "get_current_app_user",
    "get_current_password_change_user",
    "require_app_scope",
    "require_password_change_scope",
    "require_superuser",
    "get_privileged_backup_admin_ids",
    "is_privileged_backup_admin",
    "require_backup_admin",
]