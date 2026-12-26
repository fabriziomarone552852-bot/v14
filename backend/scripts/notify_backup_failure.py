"""
Notifica permanente di sistema (`SYSTEM_ALERT`) + Push Android agli amministratori
quando una qualsiasi fase del sistema di backup o verifica fallisce (locale, pg_dump,
anomalia dimensione, spazio disco, NAS QNAP, cifratura age, Google Drive off-site,
test mensile di ripristino o silenzio > 48 ore).

Uso CLI (invocato da `auto_backup.sh` o `verify_backup_restore.sh`):
    docker exec vita_backend python -m backend.scripts.notify_backup_failure \
        --stage offsite --freq daily --reason "rclone copyto fallito"
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone

import backend.main  # noqa: F401 - registra tutti i modelli SQLAlchemy
from backend.core.database import SessionLocal
from backend.domains.notifications import push_service, repository as notif_repo
from backend.domains.notifications.models import Interaction
from backend.domains.users.models import User

STAGE_TITLES: dict[str, str] = {
    "local": "Backup locale non riuscito",
    "pg_dump": "Backup pg_dump non riuscito",
    "json_gz": "Backup JSON (.json.gz) non riuscito",
    "size_anomaly": "Anomalia dimensione backup (rotazione bloccata)",
    "disk_space": "Spazio disco insufficiente per il backup",
    "nas": "Replica backup su NAS QNAP non riuscita",
    "encrypt": "Cifratura backup off-site (age) non riuscita",
    "offsite": "Copia off-site Google Drive non riuscita",
    "restore_drill": "Controllo mensile di ripristino fallito",
    "stale_48h": "Nessun backup riuscito da oltre 48 ore",
}


def _build_alert_copy(stage: str, freq: str, reason: str) -> tuple[str, str]:
    clean_stage = (stage or "nas").strip().lower()
    title = STAGE_TITLES.get(clean_stage, "Errore sistema backup")
    clean_reason = " ".join((reason or "Errore imprevisto durante il backup").split())[:260]

    if clean_stage == "nas":
        body = (
            f"Il backup locale ({freq}) è salvo su Proxmox, ma la replica sul NAS QNAP è fallita "
            f"({clean_reason}). Controlla /var/log/vita_backup.log."
        )
    elif clean_stage == "offsite":
        body = (
            f"Il backup locale ({freq}) è salvo su Proxmox, ma la copia cifrata su Google Drive è fallita "
            f"({clean_reason}). Controlla /var/log/vita_backup.log."
        )
    elif clean_stage == "encrypt":
        body = (
            f"Cifratura off-site ({freq}) fallita ({clean_reason}). "
            "I backup locali e NAS sono salvi; verifica /opt/vita/backup.age.pub e age."
        )
    elif clean_stage == "size_anomaly":
        body = (
            f"Il nuovo backup ({freq}) è vuoto o troppo piccolo ({clean_reason}). "
            "I vecchi backup buoni sono stati preservati intatti. Controlla /var/log/vita_backup.log."
        )
    elif clean_stage == "restore_drill":
        body = (
            f"Il controllo automatico mensile di ripristino su PostgreSQL temporaneo è fallito "
            f"({clean_reason}). Controlla /var/log/vita_restore_drill.log."
        )
    elif clean_stage == "stale_48h":
        body = f"{clean_reason}. Controlla cron e /var/log/vita_backup.log sull'LXC Proxmox."
    else:
        body = (
            f"Backup ({freq}, fase '{clean_stage}') fallito: {clean_reason}. "
            "Controlla /var/log/vita_backup.log."
        )
    return title, body


def create_backup_failure_admin_alerts(
    db,
    *,
    freq: str = "daily",
    reason: str = "",
    stage: str = "nas",
) -> int:
    """Crea una notifica `SYSTEM_ALERT` permanente per ogni superuser attivo e invia push sincrona."""
    admins = (
        db.query(User)
        .filter(User.is_superuser == True, User.deleted_at.is_(None))  # noqa: E712
        .all()
    )
    if not admins:
        return 0

    now_utc = datetime.now(timezone.utc)
    title, body = _build_alert_copy(stage, freq, reason)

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
    parser = argparse.ArgumentParser(
        description="Invia SYSTEM_ALERT + Push Android agli admin per errori del sistema di backup."
    )
    parser.add_argument("--stage", default="nas", choices=sorted(STAGE_TITLES.keys()))
    parser.add_argument("--freq", default="daily")
    parser.add_argument("--reason", default="Operazione di backup fallita")
    args = parser.parse_args(argv)

    db = SessionLocal()
    try:
        notified = create_backup_failure_admin_alerts(
            db,
            freq=args.freq,
            reason=args.reason,
            stage=args.stage,
        )
        print(
            f"  🔔 Notifica permanente SYSTEM_ALERT ({args.stage}) registrata per "
            f"{notified} amministratore/i."
        )
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
