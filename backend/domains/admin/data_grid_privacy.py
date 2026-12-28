"""Server-side privacy masking, anomaly detection and write guards for Admin Data Grids."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, List, Optional, Set

from fastapi import HTTPException, status

from backend.domains.admin.data_grid_schemas import AdminEventItem, AdminTaskItem
from backend.domains.events.models import Event
from backend.domains.tasks.models import Task

MASKED_TEXT = "***"
PRIVATE_TEXT_FIELDS = frozenset({"titolo", "descrizione", "luogo"})
PRIVATE_TEXT_FORBIDDEN_DETAIL = (
    "Non puoi modificare titolo, descrizione o luogo di elementi appartenenti ad altri utenti."
)
OWNERSHIP_CHANGE_FORBIDDEN_DETAIL = (
    "Non puoi cambiare il proprietario di elementi appartenenti ad altri utenti."
)
CROSS_USER_CATEGORY_FORBIDDEN_DETAIL = (
    "Puoi assegnare solo categorie appartenenti allo stesso proprietario dell'elemento."
)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def can_viewer_read_owner_text(
    viewer_user_id: int,
    owner_user_id: int,
    *,
    shared_with_viewer: bool = False,
) -> bool:
    """Policy unica di visibilità testo privato in Admin.

    Un elemento altrui è leggibile in chiaro solo se il viewer ne ha già diritto
    fuori dall'Admin (proprietario o, in futuro, condivisione/assegnazione esplicita).
    """
    return viewer_user_id == owner_user_id or shared_with_viewer


def compute_event_anomalies(ev: Event) -> List[str]:
    """Calcola codici anomalia di un evento senza esporre alcun testo privato."""
    anomalies: List[str] = []
    if not ev.titolo or not ev.titolo.strip():
        anomalies.append("missing_title")
    if ev.data_fine is not None and _as_utc(ev.data_fine) < _as_utc(ev.data_inizio):
        anomalies.append("invalid_dates")
    return anomalies


def compute_task_anomalies(
    task: Task,
    now_utc: Optional[datetime] = None,
) -> List[str]:
    """Calcola codici anomalia di un'attività senza esporre alcun testo privato."""
    ref_now = _as_utc(now_utc) if now_utc is not None else datetime.now(timezone.utc)
    anomalies: List[str] = []
    if not task.titolo or not task.titolo.strip():
        anomalies.append("missing_title")
    if task.data_scadenza is not None and _as_utc(task.data_scadenza) < _as_utc(task.data_start):
        anomalies.append("invalid_dates")
    if (
        not task.fatto
        and task.data_scadenza is not None
        and _as_utc(task.data_scadenza) < (ref_now - timedelta(days=60))
    ):
        anomalies.append("overdue_60d")
    return anomalies


def assert_private_text_mutation_allowed(
    *,
    owner_user_id: int,
    viewer_user_id: int,
    fields_set: Set[str],
    payload_values: Optional[dict[str, Any]] = None,
    payload_user_id: Optional[int] = None,
    shared_with_viewer: bool = False,
) -> None:
    """Blocca con 403 qualunque scrittura sui testi privati o cambio proprietario di elementi altrui.

    Impedisce anche che un client vecchio (es. v15.9.18) o una coda offline
    salvi mai `"***"` nel database o riassegni `user_id` per leggere testi privati.
    """
    if can_viewer_read_owner_text(
        viewer_user_id,
        owner_user_id,
        shared_with_viewer=shared_with_viewer,
    ):
        return

    if "user_id" in fields_set and payload_user_id != owner_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=OWNERSHIP_CHANGE_FORBIDDEN_DETAIL,
        )

    if fields_set.intersection(PRIVATE_TEXT_FIELDS):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=PRIVATE_TEXT_FORBIDDEN_DETAIL,
        )

    if payload_values:
        if "user_id" in payload_values and payload_values["user_id"] != owner_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=OWNERSHIP_CHANGE_FORBIDDEN_DETAIL,
            )
        for field in PRIVATE_TEXT_FIELDS:
            if field in payload_values and payload_values[field] is not None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=PRIVATE_TEXT_FORBIDDEN_DETAIL,
                )


def serialize_admin_event(
    ev: Event,
    viewer_user_id: int,
    *,
    shared_with_viewer: bool = False,
    force_mask: bool = False,
    linked_tasks_count: int = 0,
) -> AdminEventItem:
    """Serializza un evento per l'Admin mascherando i testi altrui con `'***'`."""
    can_read = (not force_mask) and can_viewer_read_owner_text(
        viewer_user_id,
        ev.user_id,
        shared_with_viewer=shared_with_viewer,
    )
    anomalies = compute_event_anomalies(ev)
    return AdminEventItem(
        id=ev.id,
        user_id=ev.user_id,
        username=ev.user.username if ev.user else f"User #{ev.user_id}",
        titolo=ev.titolo if can_read else MASKED_TEXT,
        descrizione=(
            ev.descrizione
            if can_read
            else (MASKED_TEXT if ev.descrizione else None)
        ),
        data_inizio=ev.data_inizio,
        data_fine=ev.data_fine,
        tutto_il_giorno=ev.tutto_il_giorno,
        luogo=(ev.luogo if can_read else (MASKED_TEXT if ev.luogo else None)),
        user_category_id=ev.user_category_id,
        category_name=ev.category.category_name if ev.category else None,
        rrule=ev.rrule,
        linked_tasks_count=linked_tasks_count,
        is_text_masked=not can_read,
        has_anomaly=bool(anomalies),
        anomaly_types=anomalies,
    )


def serialize_admin_task(
    task: Task,
    viewer_user_id: int,
    *,
    shared_with_viewer: bool = False,
    force_mask: bool = False,
    now_utc: Optional[datetime] = None,
) -> AdminTaskItem:
    """Serializza un'attività per l'Admin mascherando i testi altrui con `'***'`."""
    can_read = (not force_mask) and can_viewer_read_owner_text(
        viewer_user_id,
        task.user_id,
        shared_with_viewer=shared_with_viewer,
    )
    anomalies = compute_task_anomalies(task, now_utc=now_utc)
    return AdminTaskItem(
        id=task.id,
        user_id=task.user_id,
        username=task.user.username if task.user else f"User #{task.user_id}",
        titolo=task.titolo if can_read else MASKED_TEXT,
        descrizione=(
            task.descrizione
            if can_read
            else (MASKED_TEXT if task.descrizione else None)
        ),
        data_start=task.data_start,
        data_scadenza=task.data_scadenza,
        priorita=(
            task.priorita.value
            if hasattr(task.priorita, "value")
            else str(task.priorita)
        ),
        fatto=task.fatto,
        data_fatto=task.data_fatto,
        luogo=(task.luogo if can_read else (MASKED_TEXT if task.luogo else None)),
        user_category_id=task.user_category_id,
        category_name=task.category.category_name if task.category else None,
        parent_id=task.parent_id,
        is_text_masked=not can_read,
        has_anomaly=bool(anomalies),
        anomaly_types=anomalies,
    )
