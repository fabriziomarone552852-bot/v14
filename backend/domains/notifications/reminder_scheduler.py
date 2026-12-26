"""Scheduler periodico per l'invio di promemoria Task/Eventi e sblocco Time Capsules."""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

from dateutil.relativedelta import relativedelta
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.database import SessionLocal
from backend.domains.events.models import Event
from backend.domains.events.recurrence import expand_events_for_range
from backend.domains.notifications import push_service, service as notif_service
from backend.domains.notifications.models import Interaction, ReminderDispatch
from backend.domains.notifications.reminder_types import (
    ROME_TZ,
    ReminderRule,
    compute_event_reminder_utc,
    compute_task_reminder_utc,
    format_reminder_label,
    parse_reminder_rules,
)
from backend.domains.tasks.models import Task
from backend.domains.time_capsules.models import TimeCapsule
from backend.domains.time_capsules.service import deliver_due_capsules_for_user
from backend.core.backup_watchdog import maybe_run_backup_staleness_check
from backend.domains.trackers.series_progress_jobs import (
    maybe_run_nightly_series_progress_check,
)

logger = logging.getLogger(__name__)

SCHEDULER_INTERVAL_SECONDS = 60
CATCHUP_WINDOW_MINUTES = 10


def _claim_dispatch(
    db: Session,
    *,
    entity_type: str,
    entity_id: int,
    occurrence_key: str,
    target_at: datetime,
    now_utc: datetime,
) -> bool:
    """Registra in modo atomico l'invio per evitare notifiche duplicate."""
    try:
        with db.begin_nested():
            dispatch = ReminderDispatch(
                entity_type=entity_type,
                entity_id=entity_id,
                occurrence_key=occurrence_key,
                target_at=target_at,
                sent_at=now_utc,
            )
            db.add(dispatch)
            db.flush()
        return True
    except IntegrityError:
        return False


def _max_lookahead_date(now_rome: datetime, rules: List[ReminderRule]) -> date:
    """Calcola l'estremo destro di ricerca occorrenze in base al preavviso massimo."""
    max_dt = now_rome
    for rule in rules:
        if rule.value == 0:
            continue
        if rule.unit == "minutes":
            candidate = now_rome + relativedelta(minutes=rule.value)
        elif rule.unit == "hours":
            candidate = now_rome + relativedelta(hours=rule.value)
        elif rule.unit == "days":
            candidate = now_rome + relativedelta(days=rule.value)
        elif rule.unit == "weeks":
            candidate = now_rome + relativedelta(weeks=rule.value)
        elif rule.unit == "months":
            candidate = now_rome + relativedelta(months=rule.value)
        else:
            candidate = now_rome
        if candidate > max_dt:
            max_dt = candidate
    return (max_dt + timedelta(days=2)).date()


def _process_task_reminders(
    db: Session,
    now_utc: datetime,
    window_start_utc: datetime,
) -> List[Interaction]:
    tasks = (
        db.query(Task)
        .filter(
            Task.fatto == False,
            Task.data_scadenza.isnot(None),
            Task.reminders.isnot(None),
        )
        .all()
    )

    created: List[Interaction] = []
    for task in tasks:
        if task.data_scadenza is None:
            continue
        rules = parse_reminder_rules(task.reminders)
        if not rules:
            continue

        due_date_rome = (
            task.data_scadenza.astimezone(ROME_TZ).date()
            if task.data_scadenza.tzinfo is not None
            else task.data_scadenza.date()
        )
        due_label = due_date_rome.strftime("%d/%m/%Y")

        for rule in rules:
            if rule.value <= 0 or rule.unit in ("minutes", "hours"):
                continue

            trigger_utc = compute_task_reminder_utc(task.data_scadenza, rule)
            if not (window_start_utc <= trigger_utc <= now_utc):
                continue

            occ_key = f"{due_date_rome.isoformat()}_{rule.code()}_{int(trigger_utc.timestamp() // 60)}"
            if not _claim_dispatch(
                db,
                entity_type="task",
                entity_id=task.id,
                occurrence_key=occ_key,
                target_at=trigger_utc,
                now_utc=now_utc,
            ):
                continue

            interaction = Interaction(
                interaction_type="TASK_REMINDER",
                author_id=None,
                recipient_id=task.user_id,
                reference_id=task.id,
                content=f"«{task.titolo}» — scadenza il {due_label} ({format_reminder_label(rule)})",
                created_at=now_utc,
                read_at=None,
            )
            db.add(interaction)
            created.append(interaction)

    return created


def _process_event_reminders(
    db: Session,
    now_utc: datetime,
    window_start_utc: datetime,
) -> List[Interaction]:
    events = db.query(Event).filter(Event.reminders.isnot(None)).all()
    if not events:
        return []

    now_rome = now_utc.astimezone(ROME_TZ)
    scan_start_date = (now_rome - timedelta(days=1)).date()
    created: List[Interaction] = []

    for ev in events:
        rules = parse_reminder_rules(ev.reminders)
        if not rules:
            continue

        scan_end_date = _max_lookahead_date(now_rome, rules)
        occurrences = expand_events_for_range([ev], scan_start_date, scan_end_date)

        for occ in occurrences:
            occ_wall = occ.data_inizio.replace(tzinfo=None)
            occ_date_label = occ_wall.strftime("%d/%m/%Y")
            occ_time_label = occ_wall.strftime("%H:%M")

            for rule in rules:
                if ev.tutto_il_giorno and rule.value > 0 and rule.unit in ("minutes", "hours"):
                    continue

                trigger_utc = compute_event_reminder_utc(
                    occ_wall,
                    rule,
                    tutto_il_giorno=bool(ev.tutto_il_giorno),
                )
                if not (window_start_utc <= trigger_utc <= now_utc):
                    continue

                occ_key = (
                    f"{occ_wall.strftime('%Y-%m-%dT%H:%M')}_"
                    f"{rule.code()}_{int(trigger_utc.timestamp() // 60)}"
                )
                if not _claim_dispatch(
                    db,
                    entity_type="event",
                    entity_id=ev.id,
                    occurrence_key=occ_key,
                    target_at=trigger_utc,
                    now_utc=now_utc,
                ):
                    continue

                label = format_reminder_label(rule, tutto_il_giorno=bool(ev.tutto_il_giorno))
                if ev.tutto_il_giorno:
                    text = f"«{ev.titolo}» il {occ_date_label} ({label})"
                else:
                    text = f"«{ev.titolo}» alle {occ_time_label} del {occ_date_label} ({label})"

                interaction = Interaction(
                    interaction_type="EVENT_REMINDER",
                    author_id=None,
                    recipient_id=ev.user_id,
                    reference_id=ev.id,
                    content=text,
                    created_at=now_utc,
                    read_at=None,
                )
                db.add(interaction)
                created.append(interaction)

    return created


def _process_due_time_capsules(db: Session, now_utc: datetime) -> int:
    """Sblocca automaticamente le capsule temporali scadute per tutti gli utenti."""
    user_rows = (
        db.query(TimeCapsule.user_id)
        .filter(
            TimeCapsule.unlock_at <= now_utc,
            TimeCapsule.unlock_notified_at.is_(None),
        )
        .distinct()
        .all()
    )
    delivered_total = 0
    for (uid,) in user_rows:
        try:
            delivered_total += deliver_due_capsules_for_user(db, uid)
        except Exception as exc:
            logger.warning("[SCHEDULER] Errore sblocco capsule utente %s: %s", uid, exc)
            db.rollback()
    return delivered_total


def run_reminder_check_once(
    db: Session,
    now_utc: Optional[datetime] = None,
) -> Dict[str, int]:
    """Esegue un singolo ciclo completo di verifica promemoria e capsule."""
    current_utc = now_utc or datetime.now(timezone.utc)
    if current_utc.tzinfo is None:
        current_utc = current_utc.replace(tzinfo=timezone.utc)
    else:
        current_utc = current_utc.astimezone(timezone.utc)

    window_start_utc = current_utc - timedelta(minutes=CATCHUP_WINDOW_MINUTES)

    task_interactions = _process_task_reminders(db, current_utc, window_start_utc)
    event_interactions = _process_event_reminders(db, current_utc, window_start_utc)
    all_interactions = task_interactions + event_interactions

    if all_interactions:
        db.commit()
        for interaction in all_interactions:
            db.refresh(interaction)
            try:
                hydrated = notif_service._hydrate_interaction(db, interaction)
                push_service.notify_interaction_async(db, hydrated)
            except Exception as exc:
                logger.warning("[SCHEDULER] Errore invio push promemoria %s: %s", interaction.id, exc)
    else:
        db.commit()

    capsules_count = _process_due_time_capsules(db, current_utc)

    return {
        "tasks": len(task_interactions),
        "events": len(event_interactions),
        "capsules": capsules_count,
    }


def _run_tick_sync() -> None:
    db = SessionLocal()
    try:
        counts = run_reminder_check_once(db)
        if any(counts.values()):
            logger.info(
                "[SCHEDULER] Inviati promemoria: task=%d, eventi=%d, capsule=%d",
                counts["tasks"],
                counts["events"],
                counts["capsules"],
            )
    except Exception as exc:
        logger.warning("[SCHEDULER] Errore nel ciclo promemoria: %s", exc)
        db.rollback()

    try:
        maybe_run_nightly_series_progress_check(db)
    except Exception as exc:
        logger.warning("[SCHEDULER] Errore nel controllo notturno progressi Serie TV: %s", exc)
        db.rollback()

    try:
        maybe_run_backup_staleness_check(db)
    except Exception as exc:
        logger.warning("[SCHEDULER] Errore nel watchdog backup > 48h: %s", exc)
        db.rollback()
    finally:
        db.close()


async def reminder_scheduler_loop() -> None:
    """Loop asincrono permanente eseguito nel container backend su Proxmox."""
    logger.info("[SCHEDULER] Avviato loop promemoria Task/Eventi/Capsule (%ds).", SCHEDULER_INTERVAL_SECONDS)
    await asyncio.sleep(5)
    while True:
        try:
            await asyncio.to_thread(_run_tick_sync)
        except asyncio.CancelledError:
            logger.info("[SCHEDULER] Arresto loop promemoria.")
            raise
        except Exception as exc:
            logger.warning("[SCHEDULER] Eccezione imprevista loop: %s", exc)
        await asyncio.sleep(SCHEDULER_INTERVAL_SECONDS)
