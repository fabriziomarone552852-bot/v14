"""
Router Admin dedicato alla gestione Opere/Edizioni Libri (v15.10.0 Blocco 2B).
Tutti gli endpoint sono protetti da `deps.require_superuser` (403 per utenti non Admin).
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.core import deps
from backend.domains.admin import books_admin_merge_service as merge_service
from backend.domains.admin import books_admin_revert_service as revert_service
from backend.domains.admin import books_admin_service as admin_books_service
from backend.domains.admin import books_admin_split_service as split_service
from backend.domains.admin.books_admin_schemas import (
    AdminBookItalyReleaseDateUpdate,
    AdminBookMergeActionResponse,
    AdminBookMergeLedgerPage,
    AdminBookMergePreviewResponse,
    AdminBookMergeProposalItem,
    AdminBookMergeProposalsPage,
    AdminBookMergeRequest,
    AdminBookProposalApproveRequest,
    AdminBookPurgeSourceContentPreviewResponse,
    AdminBookPurgeSourceContentRequest,
    AdminBookPurgeSourceContentResponse,
    AdminBookSagaAutoLinkUpdate,
    AdminBookSplitPreviewResponse,
    AdminBookSplitRequest,
    AdminBookWorkBrief,
)
from backend.domains.users.models import User

books_admin_router = APIRouter(
    prefix="/books",
    tags=["admin-books"],
    dependencies=[Depends(deps.require_superuser)],
)


@books_admin_router.get("/merge-proposals", response_model=AdminBookMergeProposalsPage)
def list_book_merge_proposals(
    status: Optional[str] = Query("pending"),
    cursor: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    """Elenco a cursore delle proposte di unione Libri (solo Admin, O(1) query costanti)."""
    return admin_books_service.list_merge_proposals_page(
        db, status_filter=status, cursor=cursor, limit=limit
    )


@books_admin_router.post(
    "/merge-proposals/{proposal_id}/approve",
    response_model=AdminBookMergeActionResponse,
)
def approve_book_merge_proposal(
    proposal_id: int,
    payload: Optional[AdminBookProposalApproveRequest] = None,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    """Approva una proposta ed esegue l'unione transazionale reversibile delle due Opere."""
    return admin_books_service.approve_merge_proposal(
        db,
        proposal_id=proposal_id,
        admin_user_id=current_user.id,
        preferred_target_work_id=payload.target_work_id if payload else None,
    )


@books_admin_router.post(
    "/merge-proposals/{proposal_id}/dismiss",
    response_model=AdminBookMergeProposalItem,
)
def dismiss_book_merge_proposal(
    proposal_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    """Ignora una proposta di unione marcandola come `dismissed`."""
    return admin_books_service.dismiss_merge_proposal(
        db, proposal_id=proposal_id, admin_user_id=current_user.id
    )


@books_admin_router.get("/works/merge-preview", response_model=AdminBookMergePreviewResponse)
def get_book_merge_preview(
    source_work_id: int = Query(..., ge=1),
    target_work_id: int = Query(..., ge=1),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    """Anteprima in sola lettura di un'unione: espone SOLO conteggi aggregati (zero testi personali)."""
    return merge_service.preview_merge_works(db, source_work_id, target_work_id)


@books_admin_router.post("/works/merge", response_model=AdminBookMergeActionResponse)
def execute_book_merge(
    payload: AdminBookMergeRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    """Unisce `source_work_id` dentro `target_work_id` in un'unica transazione con lock."""
    return merge_service.merge_book_works(
        db,
        source_work_id=payload.source_work_id,
        target_work_id=payload.target_work_id,
        admin_user_id=current_user.id,
    )


@books_admin_router.get("/works/split-preview", response_model=AdminBookSplitPreviewResponse)
def get_book_split_preview(
    source_work_id: int = Query(..., ge=1),
    edition_ids: List[int] = Query(..., min_length=1),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    """Anteprima in sola lettura di una separazione edizioni: espone SOLO conteggi aggregati."""
    return split_service.preview_split_editions(db, source_work_id, edition_ids)


@books_admin_router.post("/works/split-edition", response_model=AdminBookMergeActionResponse)
def execute_book_split_edition(
    payload: AdminBookSplitRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    """Separa una o più edizioni in una nuova Opera in un'unica transazione reversibile."""
    return split_service.split_book_editions(
        db,
        source_work_id=payload.source_work_id,
        edition_ids=payload.edition_ids,
        admin_user_id=current_user.id,
        new_canonical_title=payload.new_canonical_title,
    )


@books_admin_router.get("/merge-ledger", response_model=AdminBookMergeLedgerPage)
def list_book_merge_ledger(
    cursor: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    """Elenco a cursore del registro unioni/separazioni (solo ID e conteggi, mai `reversal_snapshot`)."""
    return admin_books_service.list_merge_ledger_page(db, cursor=cursor, limit=limit)


@books_admin_router.post(
    "/merge-ledger/{ledger_id}/revert",
    response_model=AdminBookMergeActionResponse,
)
def revert_book_merge_ledger(
    ledger_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    """Annulla un'unione o separazione conservando i dati creati/modificati successivamente."""
    return revert_service.revert_merge_ledger_entry(
        db, ledger_id=ledger_id, admin_user_id=current_user.id
    )


@books_admin_router.patch(
    "/works/{work_id}/italy-release-date",
    response_model=AdminBookWorkBrief,
)
def update_book_work_italy_release_date(
    work_id: int,
    payload: AdminBookItalyReleaseDateUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    """Aggiorna la `italy_release_date` comune dell'Opera (solo Admin)."""
    return admin_books_service.update_common_italy_release_date(
        db, work_id=work_id, italy_release_date=payload.italy_release_date
    )


@books_admin_router.patch(
    "/works/{work_id}/saga-auto-link",
    response_model=AdminBookWorkBrief,
)
def update_book_work_saga_auto_link(
    work_id: int,
    payload: AdminBookSagaAutoLinkUpdate,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    """Riattiva o blocca manualmente il collegamento automatico saga per un'Opera (solo Admin)."""
    return admin_books_service.update_work_saga_auto_link_blocked(
        db, work_id=work_id, blocked=payload.blocked
    )


@books_admin_router.get(
    "/purge-source-content/preview",
    response_model=AdminBookPurgeSourceContentPreviewResponse,
)
def preview_purge_book_source_content(
    source: str = Query(..., description="Fonte esterna: apple_books o open_library"),
    action: str = Query("clear"),
    work_id: Optional[int] = Query(None, ge=1),
    target_overview: bool = Query(True),
    target_cover: bool = Query(True),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    """Anteprima in sola lettura con il conteggio di libri/edizioni coinvolti prima di `purge-source-content`."""
    return admin_books_service.preview_purge_source_content(
        db,
        source=source,
        action=action,
        work_id=work_id,
        target_overview=target_overview,
        target_cover=target_cover,
    )


@books_admin_router.post(
    "/purge-source-content",
    response_model=AdminBookPurgeSourceContentResponse,
)
def purge_or_update_book_source_content(
    payload: AdminBookPurgeSourceContentRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.require_superuser),
):
    """Rimuove o aggiorna trama/copertina attribuite a una singola fonte esterna (richiede conferma esplicita)."""
    return admin_books_service.purge_or_update_source_content(db, payload=payload)
