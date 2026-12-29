"""
Anteprima in sola lettura ed esecuzione confermata di `purge-source-content` per Admin Libri (v15.10.0).

Garanzie:
- Accetta SOLO fonti esterne (`apple_books` | `open_library`), MAI `manual`.
- Richiede conferma esplicita (`confirm=True`) dopo l'anteprima con il conteggio dei libri coinvolti.
- NON tocca mai i dati manuali (`overview_source='manual'` / `cover_source='manual'`)
  né le copertine personalizzate degli utenti (`UserBookTracking.custom_poster_path`/`custom_backdrop_path`).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.admin.books_admin_schemas import (
    AdminBookPurgeSourceContentPreviewResponse,
    AdminBookPurgeSourceContentRequest,
    AdminBookPurgeSourceContentResponse,
)
from backend.domains.trackers.book_cover_utils import sanitize_persisted_cover_url
from backend.domains.trackers.book_text_utils import utf8_safe_truncate
from backend.domains.trackers.book_work_models import BookEdition, BookWork

PURGEABLE_EXTERNAL_SOURCES = frozenset({"apple_books", "open_library"})


def preview_purge_source_content(
    db: Session,
    *,
    source: str,
    action: str = "clear",
    work_id: Optional[int] = None,
    target_overview: bool = True,
    target_cover: bool = True,
) -> AdminBookPurgeSourceContentPreviewResponse:
    """Anteprima in sola lettura con il numero di libri/edizioni coinvolti (zero modifiche)."""
    if source not in PURGEABLE_EXTERNAL_SOURCES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Fonte non ammessa per purge-source-content: consentite solo apple_books o open_library (mai manual).",
        )
    if action not in ("clear", "update"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Azione non valida: consentite solo clear o update.",
        )

    affected_work_ids: set[int] = set()
    ov_cnt = 0
    wk_cov_cnt = 0
    ed_cov_cnt = 0

    if target_overview:
        stmt_ov = select(BookWork.id).where(BookWork.overview_source == source)
        if work_id is not None:
            stmt_ov = stmt_ov.where(BookWork.id == work_id)
        ov_ids = [int(i) for i in db.execute(stmt_ov).scalars().all()]
        ov_cnt = len(ov_ids)
        affected_work_ids.update(ov_ids)

    if target_cover:
        stmt_wc = select(BookWork.id).where(BookWork.cover_source == source)
        if work_id is not None:
            stmt_wc = stmt_wc.where(BookWork.id == work_id)
        wc_ids = [int(i) for i in db.execute(stmt_wc).scalars().all()]
        wk_cov_cnt = len(wc_ids)
        affected_work_ids.update(wc_ids)

        stmt_ec = select(BookEdition.id, BookEdition.work_id).where(BookEdition.cover_source == source)
        if work_id is not None:
            stmt_ec = stmt_ec.where(BookEdition.work_id == work_id)
        ec_rows = db.execute(stmt_ec).all()
        ed_cov_cnt = len(ec_rows)
        affected_work_ids.update(int(wid) for _, wid in ec_rows)

    return AdminBookPurgeSourceContentPreviewResponse(
        source=source,  # type: ignore[arg-type]
        action=action,  # type: ignore[arg-type]
        work_id=work_id,
        target_overview=target_overview,
        target_cover=target_cover,
        works_overview_affected=ov_cnt,
        works_cover_affected=wk_cov_cnt,
        editions_cover_affected=ed_cov_cnt,
        distinct_works_affected=len(affected_work_ids),
        preserves_user_custom_covers=True,
        preserves_manual_entries=True,
    )


def purge_or_update_source_content(
    db: Session,
    *,
    payload: AdminBookPurgeSourceContentRequest,
) -> AdminBookPurgeSourceContentResponse:
    """Rimuove o aggiorna trama/copertina di una fonte esterna previa conferma esplicita."""
    if payload.confirm is not True:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Conferma esplicita obbligatoria (`confirm=true`) dopo aver verificato l'anteprima.",
        )
    src = payload.source
    if src not in PURGEABLE_EXTERNAL_SOURCES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Impossibile rimuovere o sovrascrivere contenuti manuali tramite purge-source-content.",
        )

    now_utc = datetime.now(timezone.utc)
    ov_updated = 0
    wk_cov_updated = 0
    ed_cov_updated = 0
    touched_work_ids: set[int] = set()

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
            touched_work_ids.add(w.id)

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
            touched_work_ids.add(w.id)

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
            touched_work_ids.add(ed.work_id)

    db.commit()
    return AdminBookPurgeSourceContentResponse(
        source=src,
        action=payload.action,
        works_overview_updated=ov_updated,
        works_cover_updated=wk_cov_updated,
        editions_cover_updated=ed_cov_updated,
        distinct_works_updated=len(touched_work_ids),
    )
