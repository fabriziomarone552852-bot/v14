"""
Mutazioni Admin Saghe Libri (Blocco 7C):
- Aggiornamento persistente (`name`, `admin_overrides`, `link/unlink` con blocco auto-link)
- Unione transazionale di due saghe senza errori UNIQUE.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.admin.books_admin_catalog_schemas import (
    AdminBookSagaSummaryItem,
    AdminBookSagaUpdateRequest,
)
from backend.domains.trackers.book_author_identity import canonicalize_authors_list
from backend.domains.trackers.book_saga_full_rules import normalize_admin_saga_overrides
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_saga_order_check import normalize_saga_match_key
from backend.domains.trackers.book_work_models import BookWork


def _parse_pos_decimal(pos_str: Optional[str]) -> Optional[Decimal]:
    if not pos_str or not str(pos_str).strip():
        return None
    try:
        return Decimal(str(pos_str).strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        return None


def update_admin_book_saga_sync(
    db: Session,
    *,
    saga_id: int,
    payload: AdminBookSagaUpdateRequest,
) -> AdminBookSagaSummaryItem:
    """Applica correzioni persistenti Admin sulla saga (valgono subito per tutti gli utenti)."""
    from backend.domains.admin.books_admin_sagas_service import list_admin_book_sagas

    saga = db.get(BookSaga, saga_id)
    if saga is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saga non trovata.")

    ov = normalize_admin_saga_overrides(saga.admin_overrides)
    hidden_keys = set(ov["hidden_keys"])
    hidden_qids = set(ov["hidden_qids"])
    pos_overrides: Dict[str, Optional[str]] = dict(ov["position_overrides"])
    added_volumes: List[Dict[str, Any]] = list(ov["added_volumes"])

    if payload.name is not None:
        new_name = payload.name.strip()
        new_norm = normalize_saga_match_key(new_name)
        clash = db.execute(
            select(BookSaga).where(BookSaga.normalized_name == new_norm, BookSaga.id != saga.id)
        ).scalar_one_or_none()
        if clash is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Esiste già una saga chiamata '{clash.name}'. Usa 'Unisci saghe' per fonderle.",
            )
        saga.name = new_name
        saga.normalized_name = new_norm

    for k in payload.hide_keys or []:
        ck = k.strip()
        if not ck:
            continue
        hidden_keys.add(ck)
        if ck.startswith("wd:"):
            hidden_qids.add(ck[3:])
        elif ck.startswith("Q"):
            hidden_qids.add(ck)
            hidden_keys.add(f"wd:{ck}")

    for k in payload.restore_keys or []:
        ck = k.strip()
        hidden_keys.discard(ck)
        if ck.startswith("wd:"):
            hidden_qids.discard(ck[3:])
        elif ck.startswith("Q"):
            hidden_qids.discard(ck)
            hidden_keys.discard(f"wd:{ck}")

    if payload.position_overrides is not None:
        for k, v in payload.position_overrides.items():
            ck = k.strip()
            if not ck:
                continue
            cleaned_pos = (v or "").strip() or None
            pos_overrides[ck] = cleaned_pos
            if ck.startswith("work:"):
                try:
                    wid = int(ck.split(":", 1)[1])
                    link = db.execute(
                        select(BookWorkSaga).where(
                            BookWorkSaga.saga_id == saga.id, BookWorkSaga.work_id == wid
                        )
                    ).scalar_one_or_none()
                    if link is not None:
                        link.position_label = cleaned_pos
                        link.position = _parse_pos_decimal(cleaned_pos)
                except ValueError:
                    pass

    if payload.add_volume is not None:
        av = payload.add_volume
        if av.work_id is not None:
            w = db.get(BookWork, av.work_id)
            if w is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Opera da aggiungere non trovata.")
            existing_link = db.execute(
                select(BookWorkSaga).where(BookWorkSaga.saga_id == saga.id, BookWorkSaga.work_id == w.id)
            ).scalar_one_or_none()
            if existing_link is None:
                db.add(
                    BookWorkSaga(
                        saga_id=saga.id,
                        work_id=w.id,
                        position=_parse_pos_decimal(av.position),
                        position_label=(av.position or "").strip() or None,
                    )
                )
            else:
                existing_link.position = _parse_pos_decimal(av.position)
                existing_link.position_label = (av.position or "").strip() or None
            w.saga_auto_link_blocked = True
            hidden_keys.discard(f"work:{w.id}")
        else:
            key = (av.key or "").strip() or f"manual:{uuid.uuid4().hex[:10]}"
            added_volumes = [x for x in added_volumes if x.get("key") != key]
            added_volumes.append(
                {
                    "key": key,
                    "work_id": None,
                    "title": av.title.strip(),
                    "authors": canonicalize_authors_list(av.authors),
                    "position": (av.position or "").strip() or None,
                    "published_year": av.published_year,
                }
            )

    if payload.remove_added_key:
        rk = payload.remove_added_key.strip()
        added_volumes = [x for x in added_volumes if x.get("key") != rk]
        pos_overrides.pop(rk, None)
        hidden_keys.discard(rk)

    if payload.link_work_id is not None:
        w = db.get(BookWork, payload.link_work_id)
        if w is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Opera da collegare non trovata.")
        link = db.execute(
            select(BookWorkSaga).where(BookWorkSaga.saga_id == saga.id, BookWorkSaga.work_id == w.id)
        ).scalar_one_or_none()
        pos_clean = (payload.link_position or "").strip() or None
        if link is None:
            db.add(
                BookWorkSaga(
                    saga_id=saga.id,
                    work_id=w.id,
                    position=_parse_pos_decimal(pos_clean),
                    position_label=pos_clean,
                )
            )
        else:
            link.position = _parse_pos_decimal(pos_clean)
            link.position_label = pos_clean
        w.saga_auto_link_blocked = True
        hidden_keys.discard(f"work:{w.id}")

    if payload.unlink_work_id is not None:
        link = db.execute(
            select(BookWorkSaga).where(
                BookWorkSaga.saga_id == saga.id, BookWorkSaga.work_id == payload.unlink_work_id
            )
        ).scalar_one_or_none()
        if link is not None:
            db.delete(link)
        w = db.get(BookWork, payload.unlink_work_id)
        if w is not None:
            w.saga_auto_link_blocked = True

    next_ov = {
        "hidden_keys": sorted(hidden_keys),
        "hidden_qids": sorted(hidden_qids),
        "position_overrides": pos_overrides,
        "added_volumes": added_volumes,
    }
    has_any_ov = bool(
        next_ov["hidden_keys"]
        or next_ov["hidden_qids"]
        or next_ov["position_overrides"]
        or next_ov["added_volumes"]
    )
    saga.admin_overrides = next_ov if has_any_ov else None
    saga.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(saga)
    return list_admin_book_sagas(db, q=saga.name)[0]


def merge_admin_book_sagas_sync(
    db: Session,
    *,
    target_saga_id: int,
    source_saga_id: int,
) -> AdminBookSagaSummaryItem:
    """Unisce `source_saga_id` dentro `target_saga_id` in una singola transazione senza conflitti UNIQUE."""
    from backend.domains.admin.books_admin_sagas_service import list_admin_book_sagas

    if target_saga_id == source_saga_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Seleziona due saghe diverse da unire.",
        )
    target = db.get(BookSaga, target_saga_id)
    source = db.get(BookSaga, source_saga_id)
    if target is None or source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saga non trovata.")

    target_wids = {
        int(wid)
        for wid in db.execute(
            select(BookWorkSaga.work_id).where(BookWorkSaga.saga_id == target.id)
        ).scalars().all()
    }
    src_links = list(
        db.execute(select(BookWorkSaga).where(BookWorkSaga.saga_id == source.id)).scalars().all()
    )
    for lnk in src_links:
        if lnk.work_id in target_wids:
            db.delete(lnk)
        else:
            lnk.saga_id = target.id
            target_wids.add(lnk.work_id)

    t_ov = normalize_admin_saga_overrides(target.admin_overrides)
    s_ov = normalize_admin_saga_overrides(source.admin_overrides)
    merged_added = list(t_ov["added_volumes"])
    seen_ak = {x.get("key") for x in merged_added}
    for x in s_ov["added_volumes"]:
        if x.get("key") not in seen_ak:
            merged_added.append(x)
            seen_ak.add(x.get("key"))
    merged_ov = {
        "hidden_keys": sorted(set(t_ov["hidden_keys"]) | set(s_ov["hidden_keys"])),
        "hidden_qids": sorted(set(t_ov["hidden_qids"]) | set(s_ov["hidden_qids"])),
        "position_overrides": {**s_ov["position_overrides"], **t_ov["position_overrides"]},
        "added_volumes": merged_added,
    }
    if any(merged_ov.values()):
        target.admin_overrides = merged_ov
    if not target.external_saga_key and source.external_saga_key:
        target.external_saga_key = source.external_saga_key
    target.updated_at = datetime.now(timezone.utc)
    db.flush()
    db.delete(source)
    db.commit()
    db.refresh(target)
    return list_admin_book_sagas(db, q=target.name)[0]
