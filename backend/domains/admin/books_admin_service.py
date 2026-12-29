"""
Servizi Admin Libri (v15.10.0 Blocco 2B):
- Elenco proposte di unione a cursore keyset (`O(1)` query costanti, zero `OFFSET`, zero N+1)
- Approvazione / esclusione proposte
- Elenco registro unioni/separazioni a cursore (MAI `reversal_snapshot` nelle risposte)
- Modifica `italy_release_date` comune (solo Admin)
- Rimozione o aggiornamento trama/copertina per una singola fonte (`overview_source` / `cover_source`).
"""
from __future__ import annotations

import base64
from datetime import date, datetime, timezone
import json
from typing import Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.domains.admin.books_admin_merge_service import merge_book_works
from backend.domains.admin.books_admin_schemas import (
    AdminBookLedgerSummary,
    AdminBookMergeActionResponse,
    AdminBookMergeLedgerPage,
    AdminBookMergeProposalItem,
    AdminBookMergeProposalsPage,
    AdminBookPurgeSourceContentRequest,
    AdminBookPurgeSourceContentResponse,
    AdminBookWorkBrief,
)
from backend.domains.trackers.book_cover_utils import sanitize_persisted_cover_url
from backend.domains.trackers.book_saga_models import (
    BookWorkMergeLedger,
    BookWorkMergeProposal,
)
from backend.domains.trackers.book_text_utils import utf8_safe_truncate
from backend.domains.trackers.book_work_models import BookEdition, BookWork


def _encode_id_cursor(last_id: int) -> str:
    raw = json.dumps({"id": int(last_id)}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _decode_id_cursor(cursor: Optional[str]) -> Optional[int]:
    if not cursor:
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8"))
        val = int(data["id"])
        return val if val >= 0 else None
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cursore di paginazione non valido.",
        ) from exc


def list_merge_proposals_page(
    db: Session,
    *,
    status_filter: Optional[str] = "pending",
    cursor: Optional[str] = None,
    limit: int = 20,
) -> AdminBookMergeProposalsPage:
    """
    Elenco paginato a cursore keyset (`id DESC`) con numero COSTANTE `O(1)` di query SQL
    (indipendente da 3 o 25+ proposte, zero `OFFSET`, zero testi personali).
    """
    safe_limit = max(1, min(limit, 50))
    cursor_id = _decode_id_cursor(cursor)

    stmt = select(BookWorkMergeProposal)
    if status_filter and status_filter != "all":
        stmt = stmt.where(BookWorkMergeProposal.status == status_filter)
    if cursor_id is not None:
        stmt = stmt.where(BookWorkMergeProposal.id < cursor_id)
    stmt = stmt.order_by(BookWorkMergeProposal.id.desc()).limit(safe_limit + 1)

    rows = list(db.execute(stmt).scalars().all())
    has_more = len(rows) > safe_limit
    page_rows = rows[:safe_limit]

    total_pending = int(
        db.scalar(
            select(func.count(BookWorkMergeProposal.id)).where(
                BookWorkMergeProposal.status == "pending"
            )
        )
        or 0
    )

    work_ids = sorted(
        {r.left_work_id for r in page_rows} | {r.right_work_id for r in page_rows}
    )
    works_map: Dict[int, BookWork] = {}
    ed_counts: Dict[int, int] = {}
    if work_ids:
        works = list(db.execute(select(BookWork).where(BookWork.id.in_(work_ids))).scalars().all())
        works_map = {w.id: w for w in works}
        ed_rows = db.execute(
            select(BookEdition.work_id, func.count(BookEdition.id))
            .where(BookEdition.work_id.in_(work_ids))
            .group_by(BookEdition.work_id)
        ).all()
        ed_counts = {int(wid): int(cnt) for wid, cnt in ed_rows}

    def _brief(wid: int) -> Optional[AdminBookWorkBrief]:
        w = works_map.get(wid)
        if w is None:
            return None
        return AdminBookWorkBrief(
            id=w.id,
            canonical_title=w.canonical_title,
            authors=[str(a) for a in (w.authors or [])],
            first_published_year=w.first_published_year,
            italy_release_date=w.italy_release_date,
            merged_into_work_id=w.merged_into_work_id,
            editions_count=ed_counts.get(w.id, 0),
        )

    items = [
        AdminBookMergeProposalItem(
            id=r.id,
            left_work_id=r.left_work_id,
            right_work_id=r.right_work_id,
            match_reason=r.match_reason,
            status=r.status,
            created_at=r.created_at,
            resolved_at=r.resolved_at,
            resolved_by_user_id=r.resolved_by_user_id,
            left_work=_brief(r.left_work_id),
            right_work=_brief(r.right_work_id),
        )
        for r in page_rows
    ]
    next_cursor = _encode_id_cursor(page_rows[-1].id) if has_more and page_rows else None
    return AdminBookMergeProposalsPage(
        items=items,
        next_cursor=next_cursor,
        has_more=has_more,
        total_pending=total_pending,
    )


def approve_merge_proposal(
    db: Session,
    *,
    proposal_id: int,
    admin_user_id: int,
    preferred_target_work_id: Optional[int] = None,
) -> AdminBookMergeActionResponse:
    prop = db.get(BookWorkMergeProposal, proposal_id)
    if prop is None:
        raise HTTPException(status_code=404, detail="Proposta di unione non trovata.")
    if prop.status == "dismissed":
        raise HTTPException(status_code=409, detail="Proposta già ignorata.")

    if preferred_target_work_id is not None:
        if preferred_target_work_id not in (prop.left_work_id, prop.right_work_id):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="target_work_id deve essere una delle due Opere della proposta.",
            )
        target_id = preferred_target_work_id
        source_id = prop.right_work_id if target_id == prop.left_work_id else prop.left_work_id
    else:
        target_id = prop.left_work_id
        source_id = prop.right_work_id

    return merge_book_works(
        db,
        source_work_id=source_id,
        target_work_id=target_id,
        admin_user_id=admin_user_id,
    )


def dismiss_merge_proposal(
    db: Session,
    *,
    proposal_id: int,
    admin_user_id: int,
) -> AdminBookMergeProposalItem:
    prop = db.get(BookWorkMergeProposal, proposal_id)
    if prop is None:
        raise HTTPException(status_code=404, detail="Proposta di unione non trovata.")
    if prop.status == "approved":
        raise HTTPException(status_code=409, detail="Proposta già approvata e unita.")
    prop.status = "dismissed"
    prop.resolved_by_user_id = admin_user_id
    prop.resolved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(prop)
    return AdminBookMergeProposalItem(
        id=prop.id,
        left_work_id=prop.left_work_id,
        right_work_id=prop.right_work_id,
        match_reason=prop.match_reason,
        status=prop.status,
        created_at=prop.created_at,
        resolved_at=prop.resolved_at,
        resolved_by_user_id=prop.resolved_by_user_id,
    )


def list_merge_ledger_page(
    db: Session,
    *,
    cursor: Optional[str] = None,
    limit: int = 20,
) -> AdminBookMergeLedgerPage:
    """Elenco registro operazioni a cursore keyset: espone SOLO ID e conteggi, MAI `reversal_snapshot`."""
    safe_limit = max(1, min(limit, 50))
    cursor_id = _decode_id_cursor(cursor)

    stmt = select(BookWorkMergeLedger)
    if cursor_id is not None:
        stmt = stmt.where(BookWorkMergeLedger.id < cursor_id)
    stmt = stmt.order_by(BookWorkMergeLedger.id.desc()).limit(safe_limit + 1)
    rows = list(db.execute(stmt).scalars().all())
    has_more = len(rows) > safe_limit
    page_rows = rows[:safe_limit]

    items: List[AdminBookLedgerSummary] = []
    for row in page_rows:
        snap = row.reversal_snapshot if isinstance(row.reversal_snapshot, dict) else {}
        items.append(
            AdminBookLedgerSummary(
                id=row.id,
                operation_type=row.operation_type,
                target_work_id=row.target_work_id,
                source_work_id=row.source_work_id,
                affected_edition_ids=[int(e) for e in (row.affected_edition_ids or [])],
                performed_by_user_id=row.performed_by_user_id,
                performed_at=row.performed_at,
                reverted_at=row.reverted_at,
                reverted_by_user_id=row.reverted_by_user_id,
                moved_trackings_count=len(snap.get("moved_tracking_ids") or []) + len(snap.get("merged_trackings") or []),
                moved_logs_count=len(snap.get("moved_logs") or []),
                moved_sessions_count=len(snap.get("moved_sessions") or []),
                moved_abandoned_count=len(snap.get("moved_abandoned") or []),
                moved_quotes_count=len(snap.get("moved_quote_ids") or []),
                moved_list_items_count=len(snap.get("moved_list_item_ids") or []) + len(snap.get("deduped_list_items") or []),
                moved_ownerships_count=len(snap.get("moved_ownership_ids") or []) + len(snap.get("combined_ownerships") or []),
                moved_sagas_count=len(snap.get("moved_saga_link_ids") or []) + len(snap.get("deduped_saga_links") or []),
            )
        )
    next_cursor = _encode_id_cursor(page_rows[-1].id) if has_more and page_rows else None
    return AdminBookMergeLedgerPage(items=items, next_cursor=next_cursor, has_more=has_more)


def update_common_italy_release_date(
    db: Session,
    *,
    work_id: int,
    italy_release_date: Optional[date],
) -> AdminBookWorkBrief:
    """Aggiorna la `italy_release_date` comune di un'Opera (riservato esclusivamente agli Admin)."""
    work = db.get(BookWork, work_id)
    if work is None:
        raise HTTPException(status_code=404, detail="Opera non trovata.")
    work.italy_release_date = italy_release_date
    work.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(work)
    ed_cnt = db.scalar(select(func.count(BookEdition.id)).where(BookEdition.work_id == work.id)) or 0
    return AdminBookWorkBrief(
        id=work.id,
        canonical_title=work.canonical_title,
        authors=[str(a) for a in (work.authors or [])],
        first_published_year=work.first_published_year,
        italy_release_date=work.italy_release_date,
        merged_into_work_id=work.merged_into_work_id,
        editions_count=int(ed_cnt),
    )


def purge_or_update_source_content(
    db: Session,
    *,
    payload: AdminBookPurgeSourceContentRequest,
) -> AdminBookPurgeSourceContentResponse:
    """
    Rimuove (`action='clear'`) o aggiorna (`action='update'`) trama e/o copertina
    attribuite a una singola fonte (`overview_source` / `cover_source`).
    """
    src = payload.source
    now_utc = datetime.now(timezone.utc)
    ov_updated = 0
    wk_cov_updated = 0
    ed_cov_updated = 0

    if payload.action == "update":
        if payload.work_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Per action='update' è obbligatorio specificare work_id.",
            )
        if payload.target_cover and payload.new_cover_url:
            sanitized_cov, _ = sanitize_persisted_cover_url(payload.new_cover_url, src)
            if sanitized_cov is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="URL copertina non valida o vietata dai termini della fonte.",
                )
        else:
            sanitized_cov = None
    else:
        sanitized_cov = None

    if payload.target_overview:
        stmt_ov = select(BookWork).where(BookWork.overview_source == src)
        if payload.work_id is not None:
            stmt_ov = stmt_ov.where(BookWork.id == payload.work_id)
        for w in db.execute(stmt_ov).scalars().all():
            if payload.action == "clear":
                w.overview = None
                w.overview_source = None
            else:
                w.overview = payload.new_overview
                w.overview_source = src if payload.new_overview else None
            w.updated_at = now_utc
            ov_updated += 1

    if payload.target_cover:
        stmt_wcov = select(BookWork).where(BookWork.cover_source == src)
        if payload.work_id is not None:
            stmt_wcov = stmt_wcov.where(BookWork.id == payload.work_id)
        for w in db.execute(stmt_wcov).scalars().all():
            if payload.action == "clear":
                w.default_cover_url = None
                w.cover_source = None
            else:
                w.default_cover_url = utf8_safe_truncate(sanitized_cov, 500)
                w.cover_source = src if sanitized_cov else None
            w.updated_at = now_utc
            wk_cov_updated += 1

        stmt_ecov = select(BookEdition).where(BookEdition.cover_source == src)
        if payload.work_id is not None:
            stmt_ecov = stmt_ecov.where(BookEdition.work_id == payload.work_id)
        for ed in db.execute(stmt_ecov).scalars().all():
            if payload.action == "clear":
                ed.cover_url = None
                ed.cover_source = None
                if src == "open_library":
                    ed.openlibrary_cover_id = None
            else:
                ed.cover_url = utf8_safe_truncate(sanitized_cov, 500)
                ed.cover_source = src if sanitized_cov else None
            ed.updated_at = now_utc
            ed_cov_updated += 1

    db.commit()
    return AdminBookPurgeSourceContentResponse(
        source=src,
        action=payload.action,
        works_overview_updated=ov_updated,
        works_cover_updated=wk_cov_updated,
        editions_cover_updated=ed_cov_updated,
    )
