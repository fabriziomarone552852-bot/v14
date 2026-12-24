"""
Notifica permanente di sistema (`SYSTEM_ALERT`) + Push Android agli amministratori
quando `auto_backup.sh` salva il backup locale su Proxmox ma fallisce la replica sul NAS QNAP.

Uso (invocato automaticamente da `auto_backup.sh` in caso di errore NAS):
    docker exec vita_backend python -m backend.scripts.notify_backup_failure --freq daily --reason "replica SMB fallita"
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone

import backend.main  # noqa: F401 - registra tutti i modelli SQLAlchemy
from backend.core.database import SessionLocal
from backend.domains.notifications import push_service, repository as notif_repo
from backend.domains.notifications.models import Interaction
from backend.domains.users.models import User


def create_backup_failure_admin_alerts(db, *, freq: str, reason: str) -> int:
    """Crea una notifica `SYSTEM_ALERT` permanente per ogni superuser attivo e invia push sincrona."""
    admins = (
        db.query(User)
        .filter(User.is_superuser == True, User.deleted_at.is_(None))  # noqa: E712
        .all()
    )
    if not admins:
        return 0

    now_utc = datetime.now(timezone.utc)
    clean_reason = " ".join((reason or "Connessione o autenticazione NAS non riuscita").split())[:220]
    title = "Backup NAS non riuscito"
    body = (
        f"Il backup locale ({freq}) è stato salvato su Proxmox, ma la replica sul NAS QNAP è fallita "
        f"({clean_reason}). Controlla /var/log/vita_backup.log."
    )

    admin_ids: list[int] = []
    for admin in admins:
        admin_ids.append(admin.id)
        db.add(
            Interaction(
                interaction_type="SYSTEM_ALERT",
                author_id=admin.id,
                recipient_id=admin.id,
                reference_id=None,
                content=f"[{title}] {body}",
                created_at=now_utc,
                read_at=None,
            )
        )
    db.commit()

    try:
        tokens = notif_repo.list_active_push_tokens_for_users(db, admin_ids)
        if tokens and push_service.is_firebase_configured():
            push_service.send_push_to_tokens_sync(
                tokens,
                title=f"⚠️ {title}",
                body=body[:200],
                channel_id=push_service.CHANNEL_ALERTS,
                data={
                    "interaction_type": "SYSTEM_ALERT",
                    "open_notifications_sheet": "true",
                    "notifications_tab": "notifiche",
                },
            )
    except Exception:
        pass

    return len(admin_ids)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Invia SYSTEM_ALERT agli admin per fallimento replica backup NAS.")
    parser.add_argument("--freq", default="daily")
    parser.add_argument("--reason", default="Replica sul NAS QNAP fallita")
    args = parser.parse_args(argv)

    db = SessionLocal()
    try:
        notified = create_backup_failure_admin_alerts(db, freq=args.freq, reason=args.reason)
        print(f"  🔔 Notifica permanente SYSTEM_ALERT registrata per {notified} amministratore/i.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
