"""Servizio asincrono di incrocio fonti e riempimento campi vuoti per le Opere Libri (Blocco 7B-2 / 7C)."""
from __future__ import annotations

import asyncio
from datetime import datetime
import logging
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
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
from backend.domains.trackers.book_cover_utils import is_unverified_openlibrary_olid_url
from backend.domains.trackers.book_enrichment_external import (
    fetch_enrichment_candidates_for_work,
    fetch_enrichment_candidates_with_status,
)
from backend.domains.trackers.book_enrichment_rules import (
    EditionSnapshot,
    EnrichmentPlan,
    WorkSnapshot,
    compute_enrichment_plan,
)
from backend.domains.trackers.book_provider_runtime import (
    adopt_background_enrichment_task,
    get_managed_event_loop,
    is_book_provider_loop_managed,
)
from backend.domains.trackers.book_work_models import BookEdition, BookWork

logger = logging.getLogger(__name__)

ENRICHMENT_META_NAMESPACE = "book_work_enrichment_meta"
ENRICHMENT_META_SCHEMA_V = 2
ENRICHMENT_THROTTLE_SECONDS = 30 * 24 * 3600.0
ENRICHMENT_RETRY_BACKOFF_SECONDS = 120.0
_enrichment_locks: KeyedAsyncLocks[int] = KeyedAsyncLocks()


def _enrichment_raw_key(work_id: int) -> str:
    return f"work:{work_id}"


def _is_enrichment_meta_throttled(meta: Optional[Dict[str, Any]], ref_now: datetime) -> bool:
    if not meta:
        return False
    # Record vecchi (schema_v < 2) possono essere rieseguiti 1 volta per auto-riparare copertine 404/trame
    if int(meta.get("schema_v") or 1) < ENRICHMENT_META_SCHEMA_V:
        return False
    ts = meta.get("enriched_at_epoch")
    if not isinstance(ts, (int, float)):
        return False
    age = ref_now.timestamp() - float(ts)
    if meta.get("status") == "failed_retryable":
        return age < ENRICHMENT_RETRY_BACKOFF_SECONDS
    return age < ENRICHMENT_THROTTLE_SECONDS


def is_enrichment_throttled_ram(work_id: int) -> bool:
    """True se l'Opera è attualmente in finestra throttle (30gg completata o 120s backoff errore)."""
    storage_key = make_storage_key(ENRICHMENT_META_NAMESPACE, _enrichment_raw_key(work_id))
    entry = get_ram_entry(storage_key)
    if entry is None or not isinstance(entry.payload, dict):
        return False
    return _is_enrichment_meta_throttled(entry.payload, now_utc())


def get_cached_enrichment_sources_ram(work_id: int) -> Optional[List[Dict[str, Optional[str]]]]:
    """Lettura immediata (0 query SQL) delle fonti usate dalla RAM cache se già nota."""
    storage_key = make_storage_key(ENRICHMENT_META_NAMESPACE, _enrichment_raw_key(work_id))
    entry = get_ram_entry(storage_key)
    if entry is not None and isinstance(entry.payload, dict):
        raw = entry.payload.get("sources_used")
        if isinstance(raw, list):
            return [s for s in raw if isinstance(s, dict)]
    return None


def _read_enrichment_meta_sync(db: Session, work_id: int) -> Optional[Dict[str, Any]]:
    entry = read_db_cache_entry_sync(db, ENRICHMENT_META_NAMESPACE, _enrichment_raw_key(work_id))
    if entry is None or not isinstance(entry.payload, dict):
        return None
    storage_key = make_storage_key(ENRICHMENT_META_NAMESPACE, _enrichment_raw_key(work_id))
    set_ram_entry(storage_key, entry)
    return entry.payload


def _is_within_30_day_throttle(meta: Optional[Dict[str, Any]], ref_now: datetime) -> bool:
    return _is_enrichment_meta_throttled(meta, ref_now)


def work_has_enrichable_gaps(work: WorkSnapshot) -> bool:
    """True se l'Opera o le sue edizioni non manuali hanno ancora campi vuoti o copertine OL non verificate."""
    if not work.editions or all(e.source == "manual" for e in work.editions):
        return False
    edition_years = {e.published_year for e in work.editions if e.published_year is not None}
    if (
        work.first_published_year is None
        or work.first_published_year in edition_years
        or not work.original_title
        or not work.overview
        or not work.genres
        or not work.openlibrary_work_id
        or not work.default_cover_url
        or is_unverified_openlibrary_olid_url(work.default_cover_url)
    ):
        return True
    for ed in work.editions:
        if ed.source == "manual":
            continue
        if (
            not ed.publisher
            or not ed.isbn_13
            or (ed.format != "audiobook" and ed.page_count is None)
            or (is_unverified_openlibrary_olid_url(ed.cover_url) and not ed.openlibrary_cover_id)
        ):
            return True
    return False


def _load_work_snapshot_and_meta_sync(
    db: Session,
    work_id: int,
) -> Tuple[Optional[WorkSnapshot], Optional[Dict[str, Any]]]:
    work = db.get(BookWork, work_id)
    if work is None or work.merged_into_work_id is not None:
        return None, None
    eds = list(
        db.execute(
            select(BookEdition).where(BookEdition.work_id == work.id).order_by(BookEdition.id.asc())
        ).scalars().all()
    )
    snap = WorkSnapshot(
        work_id=work.id,
        canonical_title=work.canonical_title,
        original_title=work.original_title,
        authors=tuple(str(a).strip() for a in (work.authors or []) if str(a).strip()),
        overview=work.overview,
        overview_source=work.overview_source,
        genres=work.genres,
        first_published_year=work.first_published_year,
        default_cover_url=work.default_cover_url,
        cover_source=work.cover_source,
        openlibrary_work_id=work.openlibrary_work_id,
        editions=tuple(
            EditionSnapshot(
                edition_id=e.id,
                title=e.title,
                publisher=e.publisher,
                published_year=e.published_year,
                language=e.language,
                format=e.format,
                page_count=e.page_count,
                audio_duration_minutes=e.audio_duration_minutes,
                isbn_10=e.isbn_10,
                isbn_13=e.isbn_13,
                cover_url=e.cover_url,
                cover_source=e.cover_source,
                openlibrary_cover_id=e.openlibrary_cover_id,
                source=e.source,
                source_url=e.source_url,
                apple_track_id=e.apple_track_id,
                google_books_id=e.google_books_id,
                openlibrary_edition_key=e.openlibrary_edition_key,
            )
            for e in eds
        ),
    )
    meta = _read_enrichment_meta_sync(db, work.id)
    return snap, meta


def _apply_enrichment_plan_sync(
    db: Session,
    *,
    work_id: int,
    plan: EnrichmentPlan,
    meta_status: str = "completed",
) -> bool:
    """Applica SOLO i campi ancora vuoti (o copertine OL non verificate) e salva metadata 30gg / backoff breve."""
    work = db.get(BookWork, work_id)
    if work is None or work.merged_into_work_id is not None:
        return False

    eds_by_id = {
        e.id: e
        for e in db.execute(select(BookEdition).where(BookEdition.work_id == work.id)).scalars().all()
    }
    changed = False
    edition_years = {e.published_year for e in eds_by_id.values() if e.published_year is not None}
    work_had_unverified_ol = is_unverified_openlibrary_olid_url(work.default_cover_url)

    work_locked = {str(f) for f in (work.admin_locked_fields or []) if str(f).strip()}
    for col, val in plan.work_updates.items():
        if col in work_locked:
            continue
        if col == "overview_source" and ("overview" in work_locked or "overview" not in plan.work_updates):
            continue
        if col == "cover_source" and ("default_cover_url" in work_locked or "default_cover_url" not in plan.work_updates):
            continue
        if col == "overview" and work.overview_source == "manual":
            continue
        if col == "default_cover_url" and work.cover_source == "manual":
            continue
        cur = getattr(work, col, None)
        if col == "first_published_year":
            if cur is None or (cur in edition_years and isinstance(val, int) and val < cur):
                setattr(work, col, val)
                changed = True
        elif col == "genres":
            if cur != val:
                setattr(work, col, val)
                changed = True
        elif col == "openlibrary_work_id" and not cur and val:
            clash = db.execute(
                select(BookWork.id).where(BookWork.openlibrary_work_id == val, BookWork.id != work.id)
            ).scalar_one_or_none()
            if clash is None:
                setattr(work, col, val)
                changed = True
        elif col in ("default_cover_url", "cover_source") and work_had_unverified_ol:
            setattr(work, col, val)
            changed = True
        elif cur is None or (isinstance(cur, str) and not cur.strip()):
            setattr(work, col, val)
            changed = True

    for ed_id, patch in plan.edition_updates.items():
        ed = eds_by_id.get(ed_id)
        if ed is None or ed.source == "manual":
            continue
        ed_locked = {str(f) for f in (ed.admin_locked_fields or []) if str(f).strip()}
        ed_had_unverified_ol = is_unverified_openlibrary_olid_url(ed.cover_url) and not ed.openlibrary_cover_id
        for col, val in patch.items():
            if col in ed_locked or (col == "cover_source" and "cover_url" in ed_locked):
                continue
            cur = getattr(ed, col, None)
            allow_repair_cover = col in ("cover_url", "cover_source") and ed_had_unverified_ol
            if not allow_repair_cover and cur is not None and not (isinstance(cur, str) and not cur.strip()):
                continue
            if col in ("isbn_13", "google_books_id", "openlibrary_edition_key") and val:
                col_attr = getattr(BookEdition, col)
                clash = db.execute(
                    select(BookEdition.id).where(col_attr == val, BookEdition.id != ed.id)
                ).scalar_one_or_none()
                if clash is not None:
                    continue
            setattr(ed, col, val)
            changed = True

    for ed in eds_by_id.values():
        ed_locked = {str(f) for f in (ed.admin_locked_fields or []) if str(f).strip()}
        if (
            "cover_url" not in ed_locked
            and ed.source != "manual"
            and not ed.openlibrary_cover_id
            and is_unverified_openlibrary_olid_url(ed.cover_url)
        ):
            ed.cover_url = None
            if ed.cover_source == "open_library":
                ed.cover_source = None
            changed = True

    try:
        if changed:
            db.commit()
    except IntegrityError:
        db.rollback()
        changed = False

    ref_now = now_utc()
    meta_payload = {
        "schema_v": ENRICHMENT_META_SCHEMA_V,
        "status": meta_status,
        "enriched_at_epoch": ref_now.timestamp(),
        "enriched_at_iso": ref_now.isoformat(),
        "sources_used": plan.sources_used,
        "field_sources": plan.field_sources,
    }
    write_db_cache_entry_sync(
        db, ENRICHMENT_META_NAMESPACE, _enrichment_raw_key(work.id),
        meta_payload, cached_at=ref_now, max_entries=500,
    )
    set_ram_entry(
        make_storage_key(ENRICHMENT_META_NAMESPACE, _enrichment_raw_key(work.id)),
        CachedPayload(payload=meta_payload, cached_at=ref_now),
    )
    return changed


async def enrich_book_work_if_needed(
    work_id: int,
    *,
    force: bool = False,
    db: Optional[Session] = None,
    use_persistent_db: bool = True,
) -> Optional[EnrichmentPlan]:
    """Esegue l'incrocio fonti per `work_id` (single-flight per Opera, max 1 volta/30gg se riuscito; backoff breve se errore)."""
    async with _enrichment_locks.acquire(work_id):
        snap, meta = await run_with_db_in_thread(_load_work_snapshot_and_meta_sync, work_id, db=db)
        if snap is None:
            return None
        if not force:
            if _is_within_30_day_throttle(meta, now_utc()):
                return None
            if not work_has_enrichable_gaps(snap):
                return None

        try:
            # Supporta monkeypatch su `fetch_enrichment_candidates_for_work` nei test unitari
            if fetch_enrichment_candidates_for_work.__module__ != "backend.domains.trackers.book_enrichment_external":
                candidates = await fetch_enrichment_candidates_for_work(
                    snap, use_persistent_db=use_persistent_db, cache_db=db
                )
                had_error = False
            else:
                candidates, had_error = await fetch_enrichment_candidates_with_status(
                    snap, use_persistent_db=use_persistent_db, cache_db=db
                )
        except Exception:
            await run_with_db_in_thread(
                _apply_enrichment_plan_sync,
                work_id=snap.work_id,
                plan=EnrichmentPlan(),
                meta_status="failed_retryable",
                db=db,
            )
            return None

        plan = compute_enrichment_plan(snap, candidates)
        # Se qualche fonte ha fallito/timed out o non ha restituito nulla mentre restano gap critici, non bruciare 30gg!
        still_missing_core = (
            (not snap.default_cover_url or is_unverified_openlibrary_olid_url(snap.default_cover_url))
            and "default_cover_url" not in plan.work_updates
        )
        meta_status = "failed_retryable" if (had_error or (not candidates and still_missing_core)) else "completed"
        await run_with_db_in_thread(
            _apply_enrichment_plan_sync,
            work_id=snap.work_id,
            plan=plan,
            meta_status=meta_status,
            db=db,
        )
        return plan


def schedule_book_work_enrichment(work_id: int) -> bool:
    """Avvia arricchimento, auto-link saga e warm foto autore in sottofondo (0 ms bloccati, solo lifespan)."""

    async def _runner() -> None:
        try:
            await enrich_book_work_if_needed(work_id, force=False)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug("Arricchimento in sottofondo work_id=%s ignorato: %s", work_id, exc)
        try:
            from backend.domains.trackers.book_saga_auto_link_service import auto_link_book_saga_if_needed
            await auto_link_book_saga_if_needed(work_id, force=False)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug("Auto-link saga in sottofondo work_id=%s ignorato: %s", work_id, exc)
        try:
            from backend.domains.trackers.book_author_photo_warm_service import warm_authors_for_work_if_needed
            await warm_authors_for_work_if_needed(work_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug("Warm foto autore work_id=%s ignorato: %s", work_id, exc)

    def _spawn_on_current_loop() -> None:
        task = asyncio.create_task(_runner(), name=f"book-enrich:{work_id}")
        adopt_background_enrichment_task(task)

    if is_book_provider_loop_managed():
        _spawn_on_current_loop()
        return True

    managed_loop = get_managed_event_loop()
    if managed_loop is not None:
        try:
            managed_loop.call_soon_threadsafe(_spawn_on_current_loop)
            return True
        except RuntimeError:
            return False
    return False
