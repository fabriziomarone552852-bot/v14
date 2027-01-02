"""
Servizi Admin Libri per lettura e dettaglio Saghe (Blocco 7C).
Mutazioni (`update_admin_book_saga_sync`, `merge_admin_book_sagas_sync`) re-esportate da `books_admin_sagas_mutations.py`.
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.database import SessionLocal
from backend.domains.admin.books_admin_catalog_schemas import (
    AdminBookSagaDetailResponse,
    AdminBookSagaSummaryItem,
    AdminSagaVolumeView,
)
from backend.domains.admin.books_admin_catalog_service import _hydrate_works_details
from backend.domains.admin.books_admin_sagas_mutations import (
    merge_admin_book_sagas_sync,
    update_admin_book_saga_sync,
)
from backend.domains.trackers.book_author_identity import canonicalize_authors_list
from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_saga_full_helpers import (
    fetch_wikidata_saga_volumes_raw,
    format_ordinal_label,
)
from backend.domains.trackers.book_saga_full_rules import normalize_admin_saga_overrides
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_saga_order_check import normalize_saga_match_key
from backend.domains.trackers.book_saga_suggestion_service import (
    fetch_or_cached_wikidata_saga_payload,
)
from backend.domains.trackers.book_work_models import BookWork

__all__ = [
    "get_admin_book_saga_detail_async",
    "list_admin_book_sagas",
    "merge_admin_book_sagas_sync",
    "update_admin_book_saga_sync",
]


def list_admin_book_sagas(
    db: Session,
    *,
    q: Optional[str] = None,
    limit: int = 200,
) -> List[AdminBookSagaSummaryItem]:
    """Elenco limitato delle saghe (manuali e automatiche) con conteggi aggregati."""
    safe_limit = max(1, min(int(limit), 500))
    stmt = select(BookSaga).order_by(BookSaga.name.asc())
    clean_q = (q or "").strip()
    if clean_q:
        like_raw = f"%{clean_q}%"
        stmt = stmt.where(
            BookSaga.name.ilike(like_raw)
            | BookSaga.normalized_name.ilike(f"%{normalize_saga_match_key(clean_q)}%")
        )
    sagas = list(db.execute(stmt.limit(safe_limit)).scalars().all())
    if not sagas:
        return []
    sids = [s.id for s in sagas]
    counts = {
        int(sid): int(cnt)
        for sid, cnt in db.execute(
            select(BookWorkSaga.saga_id, func.count(BookWorkSaga.id))
            .where(BookWorkSaga.saga_id.in_(sids))
            .group_by(BookWorkSaga.saga_id)
        ).all()
    }
    out: List[AdminBookSagaSummaryItem] = []
    for s in sagas:
        ov = normalize_admin_saga_overrides(s.admin_overrides)
        out.append(
            AdminBookSagaSummaryItem(
                id=s.id,
                name=s.name,
                source=s.source or "manual",
                external_saga_key=s.external_saga_key,
                works_count=counts.get(s.id, 0),
                hidden_count=len(ov["hidden_keys"]) + len(ov["hidden_qids"]),
                added_count=len(ov["added_volumes"]),
                updated_at=s.updated_at,
            )
        )
    return out


def _load_admin_saga_db_part_sync(saga_id: int) -> Dict[str, Any]:
    with SessionLocal() as db:
        saga = db.get(BookSaga, saga_id)
        if saga is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saga non trovata.")
        rows = db.execute(
            select(BookWorkSaga, BookWork)
            .join(BookWork, BookWork.id == BookWorkSaga.work_id)
            .where(BookWorkSaga.saga_id == saga.id, BookWork.merged_into_work_id.is_(None))
            .order_by(
                BookWorkSaga.position.asc().nullslast(),
                BookWork.first_published_year.asc().nullslast(),
                BookWork.id.asc(),
            )
        ).all()
        works = [w for _, w in rows]
        hydrated = _hydrate_works_details(db, works)
        hydrated_by_id = {w.id: w for w in hydrated}

        db_vols: List[Dict[str, Any]] = []
        for link, w in rows:
            pos_str = link.position_label or (
                format_ordinal_label(float(link.position)) if link.position is not None else None
            )
            hd = hydrated_by_id.get(w.id)
            first_ed = hd.editions[0] if (hd and hd.editions) else None
            cov, _ = resolve_book_cover(
                edition_cover_url=first_ed.cover_url if first_ed else None,
                edition_cover_source=first_ed.cover_source if first_ed else None,
                work_default_cover_url=w.default_cover_url,
                work_cover_source=w.cover_source,
            )
            db_vols.append(
                {
                    "work_id": w.id,
                    "title": w.canonical_title,
                    "original_title": w.original_title,
                    "authors": canonicalize_authors_list(w.authors or []),
                    "position": pos_str,
                    "published_year": w.first_published_year,
                    "cover_url": cov,
                }
            )
        return {
            "id": saga.id,
            "name": saga.name,
            "source": saga.source or "manual",
            "external_saga_key": saga.external_saga_key,
            "admin_overrides": normalize_admin_saga_overrides(saga.admin_overrides),
            "db_vols": db_vols,
            "linked_works": hydrated,
        }


async def get_admin_book_saga_detail_async(saga_id: int) -> AdminBookSagaDetailResponse:
    """Restituisce la vista Admin della saga (tutti i volumi DB + Wikidata + aggiunti, inclusi i nascosti)."""
    ctx = await asyncio.to_thread(_load_admin_saga_db_part_sync, saga_id)
    ov = ctx["admin_overrides"]
    hidden_keys = set(ov["hidden_keys"])
    hidden_qids = set(ov["hidden_qids"])
    pos_overrides: Dict[str, Optional[str]] = dict(ov["position_overrides"])

    wd_qid = ctx["external_saga_key"]
    if not wd_qid and ctx["db_vols"]:
        sample = ctx["db_vols"][0]
        p = await fetch_or_cached_wikidata_saga_payload(
            title=sample["title"],
            original_title=sample.get("original_title"),
            authors=sample.get("authors") or [],
            db=None,
            use_persistent_db=True,
        )
        if p and p.get("found") and p.get("saga_qid"):
            wd_qid = str(p["saga_qid"])

    volumes: List[AdminSagaVolumeView] = []
    seen_keys: set[str] = set()

    if wd_qid and str(wd_qid).startswith("Q"):
        raw_vols, wd_down = await fetch_wikidata_saga_volumes_raw(
            str(wd_qid), db=None, use_persistent_db=True
        )
        if not wd_down and raw_vols:
            for rv in raw_vols:
                qid = str(rv.get("qid") or "")
                ikey = f"wd:{qid}"
                if not qid or ikey in seen_keys:
                    continue
                seen_keys.add(ikey)
                base_pos = format_ordinal_label(rv.get("ord"))
                eff_pos = pos_overrides[ikey] if ikey in pos_overrides else base_pos
                is_hid = (ikey in hidden_keys) or (qid in hidden_qids)
                volumes.append(
                    AdminSagaVolumeView(
                        item_key=ikey,
                        wikidata_qid=qid,
                        title=str(rv.get("it_label") or rv.get("en_label") or qid),
                        authors=list(rv.get("authors") or []),
                        position=eff_pos,
                        base_position=base_pos,
                        published_year=rv.get("pub_year"),
                        origin="wikidata",
                        is_hidden=is_hid,
                    )
                )

    for dv in ctx["db_vols"]:
        wid = int(dv["work_id"])
        ikey = f"work:{wid}"
        if ikey in seen_keys:
            continue
        seen_keys.add(ikey)
        base_pos = dv.get("position")
        eff_pos = pos_overrides[ikey] if ikey in pos_overrides else base_pos
        volumes.append(
            AdminSagaVolumeView(
                item_key=ikey,
                work_id=wid,
                title=dv["title"],
                authors=list(dv.get("authors") or []),
                position=eff_pos,
                base_position=base_pos,
                published_year=dv.get("published_year"),
                cover_url=dv.get("cover_url"),
                origin="catalog",
                is_hidden=(ikey in hidden_keys),
            )
        )

    for av in ov["added_volumes"]:
        akey = str(av.get("key") or "")
        if not akey or akey in seen_keys:
            continue
        seen_keys.add(akey)
        base_pos = av.get("position")
        eff_pos = pos_overrides[akey] if akey in pos_overrides else base_pos
        volumes.append(
            AdminSagaVolumeView(
                item_key=akey,
                work_id=av.get("work_id"),
                title=str(av.get("title") or "Volume"),
                authors=list(av.get("authors") or []),
                position=eff_pos,
                base_position=base_pos,
                published_year=av.get("published_year"),
                origin="manual_override",
                is_hidden=(akey in hidden_keys),
                is_manual_added=True,
            )
        )

    return AdminBookSagaDetailResponse(
        id=ctx["id"],
        name=ctx["name"],
        source=ctx["source"],
        external_saga_key=wd_qid,
        admin_overrides=ov,
        volumes=volumes,
        linked_works=ctx["linked_works"],
    )
