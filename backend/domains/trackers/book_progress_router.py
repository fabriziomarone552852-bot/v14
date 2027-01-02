"""
Sotto-router per il Blocco 4B (progressi, cambio edizione, "L'ho letto", stati, correzioni ed eliminazioni).

Separato in due `APIRouter` senza prefisso:
- `progress_static_router`: rotte con primo segmento statico (`/logs/...`, `/sessions/...`),
  montate in `book_router.py` PRIMA di `/{work_id}`.
- `progress_work_router`: rotte parametriche `/{work_id}/...` e `PATCH/DELETE /{work_id}`,
  montate in `book_router.py` nella sezione parametrica.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.core.deps import get_current_app_user, get_db
from backend.domains.trackers import book_logs_write_service as logs_service
from backend.domains.trackers import book_progress_service as progress_service
from backend.domains.trackers import book_sessions_write_service as sessions_service
from backend.domains.trackers import book_state_service as state_service
from backend.domains.trackers.book_progress_schemas import (
    BookEditionSwitchConfirmRequest,
    BookEditionSwitchPreviewResponse,
    BookLogDeletePreviewResponse,
    BookLogRecalculateRequest,
    BookLogUpdateRequest,
    BookMutationResponse,
    BookProgressUpdateRequest,
    BookReadCompleteRequest,
    BookRemovePreviewResponse,
    BookRestartOrRereadRequest,
    BookSessionUpdateRequest,
    BookTrackingPatchRequest,
)
from backend.domains.users.models import User

progress_static_router = APIRouter()
progress_work_router = APIRouter()


# ============================================================================
# ROTTE STATICHE (`/logs/...`, `/sessions/...`) — montate PRIMA di `/{work_id}`
# ============================================================================

@progress_static_router.get("/logs/{log_id}/delete-preview", response_model=BookLogDeletePreviewResponse)
def preview_delete_book_log(
    log_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Anteprima eliminazione lettura (distingue ciclo corrente da ciclo precedente con conteggio sessioni)."""
    return logs_service.preview_delete_book_log_sync(db, user_id=current_user.id, log_id=log_id)


@progress_static_router.post("/logs/{log_id}/recalculate-residual", response_model=BookMutationResponse)
def recalculate_book_log_residual(
    log_id: int,
    payload: BookLogRecalculateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Ricalcola esplicitamente il residuo di una lettura completata dopo l'aggiunta del totale pagine/minuti."""
    return logs_service.recalculate_book_log_residual_sync(
        db, user_id=current_user.id, log_id=log_id, payload=payload
    )


@progress_static_router.patch("/logs/{log_id}", response_model=BookMutationResponse)
def update_book_log(
    log_id: int,
    payload: BookLogUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Modifica una lettura finita (date, precisione, voto, recensione, note private, visibilità)."""
    return logs_service.update_book_log_sync(
        db, user_id=current_user.id, log_id=log_id, payload=payload
    )


@progress_static_router.delete("/logs/{log_id}", response_model=BookMutationResponse)
def delete_book_log(
    log_id: int,
    confirm: bool = Query(False, description="Obbligatorio per eliminare una lettura di un ciclo precedente"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Elimina una lettura finita (riapre in lettura se ciclo corrente; elimina sessioni con conferma se ciclo vecchio)."""
    return logs_service.delete_book_log_sync(
        db, user_id=current_user.id, log_id=log_id, confirm=confirm
    )


@progress_static_router.patch("/sessions/{session_id}", response_model=BookMutationResponse)
def update_book_session(
    session_id: int,
    payload: BookSessionUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Modifica una sessione di lettura ricalcolando i residui senza spostare la posizione attuale."""
    return sessions_service.update_book_session_sync(
        db, user_id=current_user.id, session_id=session_id, payload=payload
    )


@progress_static_router.delete("/sessions/{session_id}", response_model=BookMutationResponse)
def delete_book_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Elimina una sessione di lettura ricalcolando i residui e segnalando eventuale disallineamento."""
    return sessions_service.delete_book_session_sync(
        db, user_id=current_user.id, session_id=session_id
    )


# ============================================================================
# ROTTE PARAMETRICHE `/{work_id}/...`
# ============================================================================

@progress_work_router.post("/{work_id}/progress", response_model=BookMutationResponse)
def update_book_progress(
    work_id: int,
    payload: BookProgressUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Aggiorna la posizione assoluta raggiunta (pagine, percentuale o minuti) con sessione facoltativa."""
    return progress_service.update_book_progress_sync(
        db, user_id=current_user.id, work_id=work_id, payload=payload
    )


@progress_work_router.get("/{work_id}/switch-edition/preview", response_model=BookEditionSwitchPreviewResponse)
def preview_switch_edition(
    work_id: int,
    to_edition_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Anteprima cambio edizione a metà lettura (percentuale attuale e nuova posizione proposta)."""
    return progress_service.preview_edition_switch_sync(
        db, user_id=current_user.id, work_id=work_id, to_edition_id=to_edition_id
    )


@progress_work_router.post("/{work_id}/switch-edition", response_model=BookMutationResponse)
def confirm_switch_edition(
    work_id: int,
    payload: BookEditionSwitchConfirmRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Conferma cambio edizione a tratti (nessuna sessione passata modificata)."""
    return progress_service.confirm_edition_switch_sync(
        db, user_id=current_user.id, work_id=work_id, payload=payload
    )


@progress_work_router.post("/{work_id}/read-complete", response_model=BookMutationResponse)
def complete_book_read(
    work_id: int,
    payload: BookReadCompleteRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Azione 'L'ho letto' (unica via per lo stato letto, idempotente sul doppio tocco)."""
    res = logs_service.complete_book_read_sync(
        db, user_id=current_user.id, work_id=work_id, payload=payload
    )
    from backend.domains.trackers.book_author_photo_warm_service import schedule_book_author_photo_warm

    schedule_book_author_photo_warm(res.work_id)
    return res


@progress_work_router.post("/{work_id}/resume", response_model=BookMutationResponse)
def resume_book(
    work_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """'Riprendi' da pausa o abbandono mantenendo ciclo e posizione."""
    return state_service.resume_book_sync(db, user_id=current_user.id, work_id=work_id)


@progress_work_router.post("/{work_id}/restart", response_model=BookMutationResponse)
def restart_book_after_drop(
    work_id: int,
    payload: BookRestartOrRereadRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """'Ricomincia da capo' dopo abbandono: salva il tentativo abbandonato e apre un nuovo ciclo da zero."""
    return state_service.restart_book_after_drop_sync(
        db, user_id=current_user.id, work_id=work_id, payload=payload
    )


@progress_work_router.post("/{work_id}/reread", response_model=BookMutationResponse)
def start_book_reread(
    work_id: int,
    payload: BookRestartOrRereadRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """'Avvia rilettura' su un libro letto: nuovo ciclo da zero preservando tutte le letture precedenti."""
    return state_service.start_reread_sync(
        db, user_id=current_user.id, work_id=work_id, payload=payload
    )


@progress_work_router.get("/{work_id}/remove-preview", response_model=BookRemovePreviewResponse)
def preview_remove_book(
    work_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Anteprima rimozione libro dalla libreria con conteggi e dettaglio di cosa resta."""
    return sessions_service.preview_remove_book_sync(
        db, user_id=current_user.id, work_id=work_id
    )


@progress_work_router.patch("/{work_id}", response_model=BookMutationResponse)
def patch_book_tracking(
    work_id: int,
    payload: BookTrackingPatchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Aggiorna stato (eccetto 'read'), formato, totali personali, date o personalizzazioni."""
    return state_service.patch_book_tracking_sync(
        db, user_id=current_user.id, work_id=work_id, payload=payload
    )


@progress_work_router.delete("/{work_id}", response_model=BookMutationResponse)
def remove_book_from_library(
    work_id: int,
    confirm: bool = Query(False, description="Obbligatorio se esistono letture, sessioni, citazioni o abbandoni"),
    purge_history: bool = Query(False, description="Opzione facoltativa: elimina anche tutto lo storico utente sul libro"),
    confirm_purge_history: bool = Query(False, description="Conferma separata obbligatoria se purge_history=true"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_app_user),
):
    """Rimuove il libro dalla libreria personale (opzionalmente elimina anche lo storico utente; liste e catalogo restano intatti)."""
    return sessions_service.remove_book_from_library_sync(
        db,
        user_id=current_user.id,
        work_id=work_id,
        confirm=confirm,
        purge_history=purge_history,
        confirm_purge_history=confirm_purge_history,
    )
