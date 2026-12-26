"""
Watchdog anti-silenzio per i backup automatici (`INFRA-011` / `v15.9.17.1`):
- Eseguito 1 volta al giorno nella finestra `09:00 - 09:09 Europe/Rome` dentro il loop
  di `reminder_scheduler.py` (con deduplicazione atomica su `reminder_dispatches`, 0 migrazioni DB).
- Verifica sia `/app/backups/.backup_status.json` sia il timestamp reale su disco dell'ultimo
  file gestito `backup_vita_*.dump` (o `.json.gz` in transizione) in `/app/backups/daily/`.
- Se l'ultimo backup locale riuscito, l'ultima replica NAS riuscita o l'ultima copia off-site
  Google Drive riuscita (quando abilitata) ha più di 48 ore, crea `SYSTEM_ALERT` + Push Android.
"""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.backup_manager import BACKUPS_BASE_DIR
from backend.core.settings import get_settings
from backend.domains.notifications import push_service, repository as notif_repo
from backend.domains.notifications.models import Interaction, ReminderDispatch
from backend.domains.notifications.reminder_types import ROME_TZ
from backend.domains.users.models import User

logger = logging.getLogger(__name__)

STALE_THRESHOLD_HOURS = 48
WATCHDOG_ENTITY_TYPE = "backup_watchdog"
WATCHDOG_ENTITY_ID = 0
MANAGED_DUMP_OR_JSON_RE = re.compile(r"^backup_vita_\d{8}_\d{6}\.(dump|json\.gz)$")
_last_watchdog_rome_day: date | None = None


def reset_backup_watchdog_gate_for_tests() -> None:
    global _last_watchdog_rome_day
    _last_watchdog_rome_day = None


def _is_watchdog_enabled() -> bool:
    raw = os.environ.get("BACKUP_WATCHDOG_ENABLED")
    if raw is not None and raw.strip() != "":
        return raw.strip().lower() in ("1", "true", "yes", "on")
    return get_settings().app_env == "prod"


def _parse_iso_utc(raw: Any) -> Optional[datetime]:
    if not raw or not isinstance(raw, str):
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _newest_managed_daily_mtime_utc(backups_dir: Path) -> Optional[datetime]:
    daily_dir = backups_dir / "daily"
    if not daily_dir.is_dir():
        return None
    newest_ts: Optional[float] = None
    for entry in daily_dir.iterdir():
        if entry.is_file() and MANAGED_DUMP_OR_JSON_RE.match(entry.name):
            st = entry.stat()
            if st.st_size > 0 and (newest_ts is None or st.st_mtime > newest_ts):
                newest_ts = st.st_mtime
    if newest_ts is None:
        return None
    return datetime.fromtimestamp(newest_ts, tz=timezone.utc)


def evaluate_backup_freshness(
    backups_dir: Path,
    now_utc: datetime,
    *,
    threshold_hours: int = STALE_THRESHOLD_HOURS,
) -> List[str]:
    """
    Restituisce l'elenco dei problemi riscontrati (> 48h senza successo).
    Lista vuota = tutto sano.
    """
    cutoff = now_utc - timedelta(hours=threshold_hours)
    issues: List[str] = []

    status_path = backups_dir / ".backup_status.json"
    status_data: Dict[str, Any] = {}
    if status_path.is_file():
        try:
            loaded = json.loads(status_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                status_data = loaded
        except Exception as exc:
            issues.append(f"File stato backup non leggibile ({exc})")

    # 1. Controllo backup locale (timestamp status.json e/o file reale in daily/)
    local_ok_at = _parse_iso_utc(status_data.get("last_local_success_at"))
    disk_mtime = _newest_managed_daily_mtime_utc(backups_dir)
    effective_local = max([d for d in (local_ok_at, disk_mtime) if d is not None], default=None)

    if effective_local is None:
        issues.append(f"Nessun backup locale valido trovato in {backups_dir / 'daily'} (da oltre {threshold_hours} ore)")
    elif effective_local < cutoff:
        hours_ago = int((now_utc - effective_local).total_seconds() // 3600)
        issues.append(f"Ultimo backup locale riuscito risale a {hours_ago} ore fa (> {threshold_hours}h)")

    # 2. Controllo replica NAS (se status.json è presente)
    if status_data:
        nas_ok_at = _parse_iso_utc(status_data.get("last_nas_success_at"))
        if nas_ok_at is None:
            if status_data.get("last_nas_status") == "failed":
                issues.append("Replica NAS QNAP mai riuscita o in errore")
        elif nas_ok_at < cutoff:
            hours_ago = int((now_utc - nas_ok_at).total_seconds() // 3600)
            issues.append(f"Ultima replica NAS QNAP riuscita risale a {hours_ago} ore fa (> {threshold_hours}h)")

        # 3. Controllo copia off-site Google Drive (solo se abilitata)
        if bool(status_data.get("offsite_enabled")):
            offsite_ok_at = _parse_iso_utc(status_data.get("last_offsite_success_at"))
            if offsite_ok_at is None:
                issues.append("Copia off-site Google Drive abilitata ma mai riuscita")
            elif offsite_ok_at < cutoff:
                hours_ago = int((now_utc - offsite_ok_at).total_seconds() // 3600)
                issues.append(
                    f"Ultima copia off-site Google Drive riuscita risale a {hours_ago} ore fa (> {threshold_hours}h)"
                )

    return issues


def _claim_daily_watchdog_slot(db: Session, today_rome: date, now_utc: datetime) -> bool:
    try:
        with db.begin_nested():
            db.add(
                ReminderDispatch(
                    entity_type=WATCHDOG_ENTITY_TYPE,
                    entity_id=WATCHDOG_ENTITY_ID,
                    occurrence_key=today_rome.isoformat(),
                    target_at=now_utc,
                    sent_at=now_utc,
                )
            )
            db.flush()
        return True
    except IntegrityError:
        return False


def maybe_run_backup_staleness_check(
    db: Session,
    *,
    now_utc: Optional[datetime] = None,
    backups_dir: Optional[Path] = None,
    force_enabled: Optional[bool] = None,
) -> Optional[Dict[str, Any]]:
    """
    Controlla 1 volta al giorno alle `09:00 - 09:09 Europe/Rome` se mancano backup riusciti > 48h.
    Restituisce None fuori finestra / già eseguito oggi / disabilitato.
    """
    global _last_watchdog_rome_day

    enabled = _is_watchdog_enabled() if force_enabled is None else force_enabled
    if not enabled:
        return None

    cur_utc = now_utc or datetime.now(timezone.utc)
    if cur_utc.tzinfo is None:
        cur_utc = cur_utc.replace(tzinfo=timezone.utc)
    else:
        cur_utc = cur_utc.astimezone(timezone.utc)

    now_rome = cur_utc.astimezone(ROME_TZ)
    if not (now_rome.hour == 9 and 0 <= now_rome.minute < 10):
        return None

    today_rome = now_rome.date()
    if _last_watchdog_rome_day == today_rome:
        return None

    if not _claim_daily_watchdog_slot(db, today_rome, cur_utc):
        _last_watchdog_rome_day = today_rome
        return None

    target_dir = backups_dir or BACKUPS_BASE_DIR
    issues = evaluate_backup_freshness(target_dir, cur_utc)
    notified_admins = 0

    if issues:
        admins = (
            db.query(User)
            .filter(User.is_superuser == True, User.deleted_at.is_(None))  # noqa: E712
            .all()
        )
        title = "Nessun backup riuscito da oltre 48 ore"
        summary_text = "; ".join(issues)
        body = f"{summary_text}. Controlla cron e /var/log/vita_backup.log sull'LXC Proxmox."

        admin_ids: List[int] = []
        for admin in admins:
            admin_ids.append(admin.id)
            db.add(
                Interaction(
                    interaction_type="SYSTEM_ALERT",
                    author_id=admin.id,
                    recipient_id=admin.id,
                    reference_id=None,
                    content=f"[{title}] {body}",
                    created_at=cur_utc,
                    read_at=None,
                )
            )
        notified_admins = len(admin_ids)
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
        except Exception as push_exc:
            logger.warning("[BackupWatchdog] Errore push Android: %s", push_exc)
    else:
        db.commit()

    _last_watchdog_rome_day = today_rome
    return {
        "checked_day": today_rome.isoformat(),
        "issues": issues,
        "notified_admins": notified_admins,
    }
