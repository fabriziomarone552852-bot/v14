"""Logica di servizio per Broadcast di sistema e gestione token Push FCM."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.domains.notifications import push_service
from backend.domains.notifications import repository as repo
from backend.domains.notifications import schemas
from backend.domains.notifications.hydration import hydrate_broadcasts_batch
from backend.domains.notifications.models import DevicePushToken, Interaction, SystemBroadcast
from backend.domains.users.models import User


def _hydrate_broadcast(db: Session, b: SystemBroadcast) -> schemas.SystemBroadcastResponse:
    return hydrate_broadcasts_batch(db, [b])[0]


def get_active_broadcast(db: Session) -> Optional[schemas.SystemBroadcastResponse]:
    """Restituisce l'avviso di sistema attualmente attivo."""
    broadcast = repo.get_active_broadcast(db)
    if not broadcast:
        return None
    return _hydrate_broadcast(db, broadcast)


def list_broadcasts(db: Session, limit: int = 50) -> List[schemas.SystemBroadcastResponse]:
    """Restituisce lo storico degli avvisi broadcast per il pannello admin."""
    items = repo.list_broadcasts(db, limit=limit)
    return hydrate_broadcasts_batch(db, items)


def create_broadcast(
    db: Session,
    admin_user: User,
    payload: schemas.SystemBroadcastCreate,
) -> schemas.SystemBroadcastResponse:
    """Crea e attiva un avviso di sistema broadcast, disattivando eventuali precedenti."""
    now_utc = datetime.now(timezone.utc)

    db.query(SystemBroadcast).filter(SystemBroadcast.is_active == True).update({"is_active": False})

    broadcast = SystemBroadcast(
        title=payload.title,
        message=payload.message,
        level=payload.level.upper(),
        show_popup=payload.show_popup,
        is_active=True,
        created_at=now_utc,
        expires_at=payload.expires_at,
        created_by_id=admin_user.id,
    )
    db.add(broadcast)
    db.flush()

    active_user_ids: List[int] = []
    if payload.send_inbox or payload.show_popup:
        active_users = db.query(User).filter(User.deleted_at.is_(None)).all()
        active_user_ids = [u.id for u in active_users]
        if payload.send_inbox:
            for u in active_users:
                notif = Interaction(
                    interaction_type="SYSTEM_ALERT",
                    author_id=admin_user.id,
                    recipient_id=u.id,
                    reference_id=broadcast.id,
                    content=f"[{payload.title}] {payload.message}",
                    created_at=now_utc,
                    read_at=None,
                )
                db.add(notif)

    db.commit()
    db.refresh(broadcast)

    if active_user_ids:
        try:
            push_service.notify_users_async(
                db,
                active_user_ids,
                title=f"📢 {payload.title}",
                body=payload.message[:200],
                channel_id=push_service.CHANNEL_ALERTS,
                data={
                    "interaction_type": "SYSTEM_ALERT",
                    "broadcast_id": str(broadcast.id),
                    "open_notifications_sheet": "true",
                    "notifications_tab": "notifiche",
                },
            )
        except Exception:
            pass

    return _hydrate_broadcast(db, broadcast)


def deactivate_broadcast(db: Session, broadcast_id: int) -> schemas.SystemBroadcastResponse:
    """Disattiva un avviso broadcast (es. a termine manutenzione)."""
    broadcast = repo.get_broadcast(db, broadcast_id)
    if not broadcast:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Avviso broadcast non trovato.")
    broadcast.is_active = False
    db.commit()
    db.refresh(broadcast)
    return _hydrate_broadcast(db, broadcast)


def delete_broadcast(db: Session, broadcast_id: int) -> None:
    """Elimina definitivamente un avviso broadcast dallo storico."""
    broadcast = repo.get_broadcast(db, broadcast_id)
    if not broadcast:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Avviso broadcast non trovato.")
    db.delete(broadcast)
    db.commit()


def register_push_token(
    db: Session,
    current_user: User,
    payload: schemas.PushTokenRegisterRequest,
) -> DevicePushToken:
    """Registra o aggiorna il token push FCM del dispositivo corrente."""
    return repo.upsert_push_token(
        db=db,
        user_id=current_user.id,
        token=payload.token.strip(),
        platform=payload.platform,
        device_name=payload.device_name,
    )


def unregister_push_token(
    db: Session,
    current_user: User,
    token: str,
) -> None:
    """Disattiva un token push FCM dell'utente (es. al logout)."""
    repo.deactivate_push_token(db=db, token=token.strip(), user_id=current_user.id)


def get_push_status(db: Session, current_user: User) -> schemas.PushStatusResponse:
    """Restituisce lo stato di configurazione Firebase e i dispositivi attivi dell'utente."""
    active_devices = repo.list_user_push_tokens(db, current_user.id, active_only=True)
    return schemas.PushStatusResponse(
        firebase_configured=push_service.is_firebase_configured(),
        registered_devices_count=len(active_devices),
        devices=[schemas.PushTokenResponse.model_validate(d) for d in active_devices],
    )


def send_test_push(
    db: Session,
    current_user: User,
    payload: Optional[schemas.PushTestRequest] = None,
) -> schemas.PushTestResponse:
    """Invia una notifica push di test sincrona ai dispositivi registrati dell'utente."""
    title = (payload.title if payload and payload.title else None) or "🔔 Notifiche Vita attive!"
    body = (
        payload.body
        if payload and payload.body
        else "Perfetto! Le notifiche push Android arrivano correttamente nella barra di stato."
    )

    if payload and payload.token and payload.token.strip():
        target_tokens = [payload.token.strip()]
    else:
        target_tokens = repo.list_active_push_tokens_for_users(db, [current_user.id])

    result = push_service.send_push_to_tokens_sync(
        tokens=target_tokens,
        title=title,
        body=body,
        channel_id=push_service.CHANNEL_GENERAL,
        data={
            "interaction_type": "PUSH_TEST",
            "route": "/settings/app",
        },
    )
    return schemas.PushTestResponse(
        ok=result.sent_count > 0,
        firebase_configured=result.firebase_configured,
        sent_count=result.sent_count,
        failed_count=result.failed_count,
        detail=result.detail,
    )
