"""
Gestione OAuth 2.0 per Google Calendar (URL autorizzazione, stato JWT, scambio code e refresh token).
Estratto da `google_calendar/service.py` per mantenere i moduli snelli (< 220 righe).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
import os
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlencode

from jose import JWTError, jwt
from sqlalchemy.orm import Session

from backend.core.settings import get_settings
from backend.domains.google_calendar import http_client
from backend.domains.google_calendar import repository as repo
from backend.domains.google_calendar.models import UserGoogleAuth

logger = logging.getLogger(__name__)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"

SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/userinfo.email",
]


def _get_client_credentials() -> tuple[str, str, str]:
    """Recupera client_id, client_secret e redirect_uri dalle impostazioni o dall'ambiente."""
    settings = get_settings()
    client_id = settings.google_client_id or os.environ.get("GOOGLE_CLIENT_ID")
    client_secret = (
        settings.google_client_secret.get_secret_value()
        if settings.google_client_secret
        else os.environ.get("GOOGLE_CLIENT_SECRET")
    )
    redirect_uri = settings.google_redirect_uri or os.environ.get(
        "GOOGLE_REDIRECT_URI",
        "http://localhost:8000/api/v1/google-calendar/callback",
    )

    if not client_id or not client_secret:
        backend_dir = Path(__file__).resolve().parent.parent.parent
        for env_filename in (".env.dev", ".env.prod", ".env.test", ".env"):
            env_file = backend_dir / env_filename
            if env_file.is_file():
                with open(env_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("GOOGLE_CLIENT_ID=") and not client_id:
                            client_id = line.split("=", 1)[1].strip().strip("\"'")
                        elif line.startswith("GOOGLE_CLIENT_SECRET=") and not client_secret:
                            client_secret = line.split("=", 1)[1].strip().strip("\"'")
                        elif line.startswith("GOOGLE_REDIRECT_URI=") and not redirect_uri:
                            redirect_uri = line.split("=", 1)[1].strip().strip("\"'")

    if not client_id or not client_secret:
        raise ValueError(
            "Credenziali Google OAuth mancanti. Configura GOOGLE_CLIENT_ID e GOOGLE_CLIENT_SECRET nel file .env."
        )

    return client_id, client_secret, redirect_uri


def generate_auth_url(user_id: int, custom_redirect_uri: Optional[str] = None) -> str:
    """Genera l'URL di autorizzazione OAuth 2.0 con stato JWT cifrato."""
    client_id, _, default_redirect_uri = _get_client_credentials()
    redirect_uri = custom_redirect_uri or default_redirect_uri
    settings = get_settings()

    state_payload = {
        "user_id": user_id,
        "purpose": "google_calendar_oauth",
        "redirect_uri": redirect_uri,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
    }
    state = jwt.encode(
        state_payload,
        settings.secret_key.get_secret_value(),
        algorithm=settings.algorithm,
    )

    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def verify_oauth_state(state: str) -> tuple[int, Optional[str]]:
    """Verifica e decodifica il parametro state, restituendo user_id e redirect_uri."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            state,
            settings.secret_key.get_secret_value(),
            algorithms=[settings.algorithm],
        )
        if payload.get("purpose") != "google_calendar_oauth":
            raise ValueError("Stato OAuth non valido.")
        user_id = payload.get("user_id")
        if not user_id:
            raise ValueError("User ID assente nello stato.")
        return int(user_id), payload.get("redirect_uri")
    except JWTError as exc:
        raise ValueError(f"Stato OAuth non valido o scaduto: {exc}") from exc


def handle_oauth_callback(
    db: Session,
    code: str,
    state: Optional[str] = None,
    custom_redirect_uri: Optional[str] = None,
    is_native: bool = False,
    user_id: Optional[int] = None,
) -> dict[str, Any]:
    """Scambia l'authorization code con access & refresh token e salva i dati."""
    client_id, client_secret, default_redirect_uri = _get_client_credentials()

    if is_native:
        if not user_id:
            raise ValueError("User ID obbligatorio per l'autenticazione nativa.")
        redirect_uri = ""
    else:
        if state:
            verified_user_id, state_redirect_uri = verify_oauth_state(state)
            user_id = verified_user_id
            redirect_uri = custom_redirect_uri or state_redirect_uri or default_redirect_uri
        elif user_id:
            redirect_uri = custom_redirect_uri or default_redirect_uri
        else:
            raise ValueError("Stato OAuth o User ID mancante.")

    token_req_data = {
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "authorization_code",
        "redirect_uri": "" if is_native else redirect_uri,
    }

    status_code, token_data = http_client._http_request(
        GOOGLE_TOKEN_URL,
        method="POST",
        data=token_req_data,
        is_json=False,
    )
    if status_code != 200 or not isinstance(token_data, dict):
        err_msg = (
            token_data.get("error_description")
            if isinstance(token_data, dict)
            else str(token_data)
        )
        logger.error(
            "Errore scambio token Google (%s): %s (redirect_uri=%s, is_native=%s)",
            status_code,
            token_data,
            redirect_uri,
            is_native,
        )
        raise ValueError(
            f"Impossibile scambiare il codice di autorizzazione con Google: {err_msg or 'Errore sconosciuto'}"
        )

    access_token = token_data.get("access_token")
    refresh_token = token_data.get("refresh_token")
    expires_in = token_data.get("expires_in", 3600)
    token_expiry = datetime.now(timezone.utc) + timedelta(seconds=expires_in - 60)

    status_code, userinfo = http_client._http_request(
        GOOGLE_USERINFO_URL,
        method="GET",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    google_email = (
        userinfo.get("email")
        if status_code == 200 and isinstance(userinfo, dict)
        else None
    )

    auth_record = repo.save_or_update_auth(
        db,
        user_id,
        google_email=google_email,
        access_token=access_token,
        refresh_token=refresh_token,
        token_expiry=token_expiry,
        sync_enabled=True,
    )
    return {
        "success": True,
        "user_id": user_id,
        "google_email": auth_record.google_email,
    }


def get_valid_access_token(db: Session, auth: UserGoogleAuth) -> Optional[str]:
    """Restituisce un access token valido, effettuando il refresh se scaduto."""
    now = datetime.now(timezone.utc)
    expiry = auth.token_expiry
    if expiry is not None and expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)

    if expiry and expiry > now + timedelta(seconds=60):
        return auth.access_token

    if not auth.refresh_token:
        logger.warning("Refresh token mancante per user_id=%s", auth.user_id)
        return auth.access_token

    try:
        client_id, client_secret, _ = _get_client_credentials()
    except ValueError as exc:
        logger.warning("Credenziali Google OAuth assenti durante refresh: %s", exc)
        return None if (expiry and expiry <= now) else auth.access_token

    try:
        status_code, data = http_client._http_request(
            GOOGLE_TOKEN_URL,
            method="POST",
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": auth.refresh_token,
                "grant_type": "refresh_token",
            },
            is_json=False,
        )
        if status_code == 200 and isinstance(data, dict):
            new_access_token = data.get("access_token")
            expires_in = data.get("expires_in", 3600)
            auth.access_token = new_access_token
            auth.token_expiry = datetime.now(timezone.utc) + timedelta(
                seconds=expires_in - 60
            )
            auth.updated_at = datetime.now(timezone.utc)
            db.commit()
            return new_access_token
        logger.error(
            "Errore refresh token Google per user_id=%s (%s): %s",
            auth.user_id,
            status_code,
            data,
        )
        if status_code == 0:
            return None
    except Exception as exc:
        logger.exception("Eccezione durante il refresh del token Google: %s", exc)
        return None

    return None if (expiry and expiry <= now) else auth.access_token
