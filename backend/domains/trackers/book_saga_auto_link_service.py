"""Servizio di collegamento automatico delle saghe Libri in sottofondo (Blocco 7B-3 / 7C-QUATER)."""
from __future__ import annotations

import asyncio
from datetime import datetime
from decimal import Decimal, InvalidOperation
import hashlib
import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.concurrency import KeyedAsyncLocks, run_with_db_in_thread
from backend.core.external_cache import (
    CachedPayload,
    get_ram_entry,
    make_storage_key,
    now_utc,
    read_db_cache_entry_sync,
    set_ram_entry,
    write_db_cache_entry_sync,
)
from backend.domains.trackers.book_provider_runtime import (
    adopt_background_enrichment_task,
    get_managed_event_loop,
    is_book_provider_loop_managed,
)
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_saga_suggestion_service import (
    fetch_or_cached_wikidata_saga_payload,
    match_existing_saga_in_vita,
    normalize_saga_match_key,
)
from backend.domains.trackers.book_text_utils import normalize_book_text, utf8_safe_truncate
from backend.domains.trackers.book_work_models import BookEdition, BookWork

logger = logging.getLogger(__name__)

SAGA_AUTOLINK_META_NAMESPACE = "book_work_saga_autolink_meta"
SAGA_AUTOLINK_SCHEMA_V = 2
SAGA_AUTOLINK_THROTTLE_SECONDS = 30 * 24 * 3600.0
SAGA_AUTOLINK_RETRY_BACKOFF_SECONDS = 120.0
_autolink_locks: KeyedAsyncLocks[int] = KeyedAsyncLocks()


def _meta_raw_key(work_id: int) -> str:
    return f"work:{work_id}"


def _is_autolink_meta_throttled(meta: Optional[Dict[str, Any]], ref_now: datetime) -> bool:
    if not isinstance(meta, dict):
        return False
    # Record vecchi (schema_v < 2) con not_found si rivalutano 1 volta (auto-riparazione Azkaban)
    if int(meta.get("schema_v") or 1) < SAGA_AUTOLINK_SCHEMA_V and meta.get("status") != "linked":
        return False
    ts = meta.get("checked_at_epoch")
    if not isinstance(ts, (int, float)):
        return False
    age = ref_now.timestamp() - float(ts)
    if meta.get("status") == "failed_retryable":
        return age < SAGA_AUTOLINK_RETRY_BACKOFF_SECONDS
    return age < SAGA_AUTOLINK_THROTTLE_SECONDS


def is_saga_autolink_throttled_ram(work_id: int) -> bool:
    entry = get_ram_entry(make_storage_key(SAGA_AUTOLINK_META_NAMESPACE, _meta_raw_key(work_id)))
    if entry is None or not isinstance(entry.payload, dict):
        return False
    return _is_autolink_meta_throttled(entry.payload, now_utc())


def clear_saga_autolink_throttle_sync(db: Session, work_id: int) -> None:
    """Invalida il throttle 30 giorni quando un Admin riattiva manualmente l'auto-link."""
    ref_now = now_utc()
    payload = {"checked_at_epoch": 0.0, "status": "admin_reset", "saga_id": None}
    write_db_cache_entry_sync(db, SAGA_AUTOLINK_META_NAMESPACE, _meta_raw_key(work_id), payload, cached_at=ref_now, max_entries=1000)
    set_ram_entry(make_storage_key(SAGA_AUTOLINK_META_NAMESPACE, _meta_raw_key(work_id)), CachedPayload(payload=payload, cached_at=ref_now))


def _acquire_autolink_saga_lock(db: Session, key: str) -> None:
    if db.bind is None or db.bind.dialect.name != "postgresql":
        return
    digest = hashlib.blake2b(f"vita:book_saga_auto:{key}".encode("utf-8"), digest_size=8).digest()
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": int.from_bytes(digest, "big", signed=True)})


def _parse_position_decimal(raw: Optional[str]) -> Tuple[Optional[Decimal], Optional[str]]:
    if raw is None or not str(raw).strip():
        return None, None
    clean = str(raw).strip().replace(",", ".")
    try:
        dec = Decimal(clean)
        if dec < 0 or dec > Decimal("9999.99"):
            return None, None
        return dec, None
    except (InvalidOperation, ValueError):
        return None, utf8_safe_truncate(clean, 32)


def _load_autolink_candidate_sync(
    db: Session,
    work_id: int,
) -> Optional[Dict[str, Any]]:
    work = db.get(BookWork, work_id)
    if work is None or work.merged_into_work_id is not None or work.saga_auto_link_blocked:
        return None
    existing_link = db.execute(
        select(BookWorkSaga.id).where(BookWorkSaga.work_id == work.id).limit(1)
    ).scalar_one_or_none()
    if existing_link is not None:
        return None
    authors = [str(a).strip() for a in (work.authors or []) if str(a).strip()]
    if not authors:
        return None
    ed_sources = list(
        db.execute(select(BookEdition.source).where(BookEdition.work_id == work.id)).scalars().all()
    )
    if ed_sources and all(s == "manual" for s in ed_sources):
        return None
    meta_entry = read_db_cache_entry_sync(db, SAGA_AUTOLINK_META_NAMESPACE, _meta_raw_key(work.id))
    meta_payload = meta_entry.payload if (meta_entry and isinstance(meta_entry.payload, dict)) else None
    if meta_entry is not None:
        set_ram_entry(make_storage_key(SAGA_AUTOLINK_META_NAMESPACE, _meta_raw_key(work.id)), meta_entry)
    return {
        "work_id": work.id,
        "title": work.canonical_title,
        "original_title": work.original_title,
        "authors": authors,
        "meta": meta_payload,
    }


def _record_autolink_check_sync(db: Session, work_id: int, status_tag: str, saga_id: Optional[int] = None) -> None:
    ref_now = now_utc()
    payload = {
        "schema_v": SAGA_AUTOLINK_SCHEMA_V,
        "checked_at_epoch": ref_now.timestamp(),
        "checked_at_iso": ref_now.isoformat(),
        "status": status_tag,
        "saga_id": saga_id,
    }
    write_db_cache_entry_sync(
        db,
        SAGA_AUTOLINK_META_NAMESPACE,
        _meta_raw_key(work_id),
        payload,
        cached_at=ref_now,
        max_entries=1000,
    )
    set_ram_entry(
        make_storage_key(SAGA_AUTOLINK_META_NAMESPACE, _meta_raw_key(work_id)),
        CachedPayload(payload=payload, cached_at=ref_now),
    )


def _apply_auto_link_saga_sync(
    db: Session,
    *,
    work_id: int,
    saga_name: str,
    saga_qid: Optional[str],
    aliases: Sequence[str],
    position: Optional[str],
) -> Optional[int]:
    """Transazione atomica con advisory lock: crea/riusa saga senza doppioni e collega l'Opera."""
    clean_name = utf8_safe_truncate(saga_name.strip(), 255)
    norm_name = normalize_book_text(clean_name, 255)
    loose_key = normalize_saga_match_key(clean_name) or norm_name
    if not clean_name or not norm_name:
        _record_autolink_check_sync(db, work_id, "invalid_name")
        return None

    # Lock ordinati deterministicamente per evitare deadlock tra 2 libri aggiunti contemporaneamente
    lock_keys = sorted({k for k in (f"qid:{saga_qid}" if saga_qid else None, f"key:{loose_key}", f"norm:{norm_name}") if k})
    for lk in lock_keys:
        _acquire_autolink_saga_lock(db, lk)

    work = db.get(BookWork, work_id)
    if work is None or work.merged_into_work_id is not None or work.saga_auto_link_blocked:
        return None
    if db.execute(select(BookWorkSaga.id).where(BookWorkSaga.work_id == work.id).limit(1)).scalar_one_or_none() is not None:
        return None

    all_sagas = [
        (int(sid), str(sname))
        for sid, sname in db.execute(select(BookSaga.id, BookSaga.name).order_by(BookSaga.id.asc())).all()
    ]
    all_candidates = list(dict.fromkeys([clean_name, *[str(a) for a in aliases if a]]))
    matched = match_existing_saga_in_vita(all_candidates, all_sagas)

    ext_saga_key = utf8_safe_truncate(f"wikidata:{saga_qid}", 120) if saga_qid else None
    if matched is not None:
        saga_id = matched[0]
        if ext_saga_key:
            existing_saga = db.get(BookSaga, saga_id)
            if existing_saga is not None and not existing_saga.external_saga_key:
                existing_saga.external_saga_key = ext_saga_key
    else:
        saga = BookSaga(
            name=clean_name,
            normalized_name=norm_name,
            source="wikidata",
            external_saga_key=ext_saga_key,
            created_by_user_id=None,
        )
        try:
            with db.begin_nested():
                db.add(saga)
                db.flush()
            saga_id = saga.id
        except IntegrityError:
            winner = db.execute(select(BookSaga).where(BookSaga.normalized_name == norm_name)).scalar_one_or_none()
            if winner is None:
                return None
            if ext_saga_key and not winner.external_saga_key:
                winner.external_saga_key = ext_saga_key
            saga_id = winner.id

    pos_dec, pos_lbl = _parse_position_decimal(position)
    link = BookWorkSaga(
        saga_id=saga_id,
        work_id=work.id,
        position=pos_dec,
        position_label=pos_lbl,
        created_by_user_id=None,
    )
    try:
        with db.begin_nested():
            db.add(link)
            db.flush()
    except IntegrityError:
        pass

    db.commit()
    _record_autolink_check_sync(db, work.id, "linked", saga_id=saga_id)
    return saga_id


async def _try_match_sibling_known_saga(
    cand: Dict[str, Any],
    *,
    db: Optional[Session] = None,
    use_persistent_db: bool = True,
) -> Optional[Dict[str, Any]]:
    """
    Regola della "saga sorella": un libro si collega SOLO se il suo titolo pulito compare
    realmente nell'elenco dei volumi Wikidata di quella saga (MAI solo perché ha lo stesso autore).
    """
    from backend.domains.trackers.book_enrichment_types import (
        extract_title_lookup_variants,
        is_boxset_or_collection_title,
        is_comic_or_adaptation_title,
    )
    from backend.domains.trackers.book_saga_full_db import load_sibling_sagas_for_authors_sync
    from backend.domains.trackers.book_saga_full_helpers import fetch_wikidata_saga_volumes_raw, format_ordinal_label
    from backend.domains.trackers.book_text_utils import normalize_edition_grouping_title

    if is_boxset_or_collection_title(cand.get("title")) or is_comic_or_adaptation_title(cand.get("title")):
        return None
    siblings = await run_with_db_in_thread(load_sibling_sagas_for_authors_sync, cand["authors"], db=db)
    if not siblings:
        return None
    target_norms = {
        normalize_edition_grouping_title(v, 160)
        for v in extract_title_lookup_variants(cand.get("title"), cand.get("original_title"))
        if normalize_edition_grouping_title(v, 160)
    }
    if not target_norms:
        return None

    for sib in siblings[:8]:
        sib_payload = await fetch_or_cached_wikidata_saga_payload(
            title=sib["sample_title"], original_title=sib["sample_original_title"],
            authors=sib["sample_authors"], db=db, use_persistent_db=use_persistent_db,
        )
        sqid = sib_payload.get("saga_qid") if isinstance(sib_payload, dict) else None
        if not sqid:
            continue
        vols, unavail = await fetch_wikidata_saga_volumes_raw(sqid, db=db, use_persistent_db=use_persistent_db)
        if unavail or not vols:
            continue
        for v in vols:
            v_norms = {
                normalize_edition_grouping_title(ev, 160)
                for lbl in (v.get("it_label"), v.get("en_label")) if lbl
                for ev in extract_title_lookup_variants(lbl) if normalize_edition_grouping_title(ev, 160)
            }
            if target_norms & v_norms:
                pos = format_ordinal_label(v.get("ord")) if v.get("order_consistent", True) else None
                return {"saga_name": sib["saga_name"], "saga_qid": sqid, "aliases": [sib["saga_name"]], "position": pos}
    return None


async def auto_link_book_saga_if_needed(
    work_id: int,
    *,
    force: bool = False,
    db: Optional[Session] = None,
    use_persistent_db: bool = True,
) -> Optional[int]:
    """Collega automaticamente la saga se l'abbinamento Wikidata è certo e coerente (backoff breve su errori)."""
    async with _autolink_locks.acquire(work_id):
        cand = await run_with_db_in_thread(_load_autolink_candidate_sync, work_id, db=db)
        if cand is None:
            return None
        meta = cand.get("meta")
        if not force and _is_autolink_meta_throttled(meta, now_utc()):
            return None

        payload = await fetch_or_cached_wikidata_saga_payload(
            title=cand["title"],
            original_title=cand["original_title"],
            authors=cand["authors"],
            db=db,
            use_persistent_db=use_persistent_db,
        )
        if payload is None:
            # Errore transitorio di rete/timeout/HTTP: NON bruciare i 30 giorni!
            await run_with_db_in_thread(_record_autolink_check_sync, work_id, "failed_retryable", db=db)
            return None

        if not payload.get("found"):
            sib_match = await _try_match_sibling_known_saga(cand, db=db, use_persistent_db=use_persistent_db)
            if sib_match is not None:
                return await run_with_db_in_thread(
                    _apply_auto_link_saga_sync,
                    work_id=cand["work_id"],
                    saga_name=sib_match["saga_name"],
                    saga_qid=sib_match["saga_qid"],
                    aliases=sib_match["aliases"],
                    position=sib_match["position"],
                    db=db,
                )
            await run_with_db_in_thread(_record_autolink_check_sync, work_id, "not_found", db=db)
            return None

        if not payload.get("certain") or not payload.get("order_consistent", True):
            await run_with_db_in_thread(_record_autolink_check_sync, work_id, "uncertain_or_order_conflict", db=db)
            return None

        linked_id = await run_with_db_in_thread(
            _apply_auto_link_saga_sync,
            work_id=cand["work_id"],
            saga_name=str(payload.get("saga_name") or ""),
            saga_qid=payload.get("saga_qid"),
            aliases=payload.get("aliases") or [],
            position=payload.get("position"),
            db=db,
        )
        if linked_id is not None and payload.get("saga_qid"):
            try:
                from backend.domains.trackers.book_saga_full_helpers import fetch_wikidata_saga_volumes_raw

                await fetch_wikidata_saga_volumes_raw(
                    str(payload["saga_qid"]), db=db, use_persistent_db=use_persistent_db
                )
            except Exception:
                pass
        return linked_id


def schedule_book_saga_auto_link(work_id: int) -> bool:
    """Avvia il collegamento saga in sottofondo limitato (0 ms bloccati, solo in lifespan gestito)."""

    async def _runner() -> None:
        try:
            await auto_link_book_saga_if_needed(work_id, force=False)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug("Auto-link saga work_id=%s ignorato: %s", work_id, exc)

    def _spawn() -> None:
        task = asyncio.create_task(_runner(), name=f"book-saga-autolink:{work_id}")
        adopt_background_enrichment_task(task)

    if is_book_provider_loop_managed():
        _spawn()
        return True
    managed_loop = get_managed_event_loop()
    if managed_loop is not None:
        try:
            managed_loop.call_soon_threadsafe(_spawn)
            return True
        except RuntimeError:
            return False
    return False
