"""
Recupero in sottofondo (non bloccante e limitato) delle foto autore per i Libri (Blocco 7C-QUATER).

Riusa solo `fetch_wikidata_and_wikipedia_author` e la cache `external_service_cache` (14gg),
salva la foto solo con `identity_certain=True`, usa un namespace dedicato
(`book_author_photo_profile_v1`) per non interferire con la Scheda Autore e non viene
mai chiamato durante l'apertura delle statistiche `"Autori e saghe"`.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple
from weakref import WeakKeyDictionary

from sqlalchemy import select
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
from backend.core.external_cache_models import ExternalServiceCache
from backend.domains.trackers.book_author_external import fetch_wikidata_and_wikipedia_author
from backend.domains.trackers.book_author_identity import canonicalize_author_display_name
from backend.domains.trackers.book_author_service import (
    AUTHOR_CACHE_NAMESPACE,
    AUTHOR_CACHE_TTL_SECONDS,
)
from backend.domains.trackers.book_models import UserBookLog, UserBookTracking
from backend.domains.trackers.book_provider_runtime import (
    adopt_background_enrichment_task,
    get_managed_event_loop,
    get_wikimedia_user_agent,
    is_book_provider_loop_managed,
)
from backend.domains.trackers.book_text_utils import normalize_author_canonical_key
from backend.domains.trackers.book_work_models import BookWork

logger = logging.getLogger(__name__)

AUTHOR_PHOTO_WARM_NAMESPACE = "book_author_photo_profile_v1"
AUTHOR_PHOTO_WARM_TTL_SECONDS = AUTHOR_CACHE_TTL_SECONDS  # 14 giorni
AUTHOR_PHOTO_RETRY_BACKOFF_SECONDS = 120.0
MAX_AUTHORS_PER_WORK_WARM = 2
GRADUAL_LIBRARY_WARM_MAX_AUTHORS = 2
GRADUAL_LIBRARY_WARM_COOLDOWN_SECONDS = 600.0

_author_warm_locks: KeyedAsyncLocks[str] = KeyedAsyncLocks()
_loop_semaphores: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = WeakKeyDictionary()
_user_gradual_warm_last_mono: Dict[int, float] = {}


def _get_loop_semaphore() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    sem = _loop_semaphores.get(loop)
    if sem is None:
        sem = asyncio.Semaphore(1)
        _loop_semaphores[loop] = sem
    return sem


def reset_author_photo_warm_runtime_state() -> None:
    _user_gradual_warm_last_mono.clear()


def _parse_json_dict(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _is_warm_payload_fresh(payload: Any, ref_now_epoch: float) -> bool:
    if not isinstance(payload, dict):
        return False
    ts = payload.get("checked_at_epoch")
    if not isinstance(ts, (int, float)):
        return False
    age = ref_now_epoch - float(ts)
    ttl = AUTHOR_PHOTO_RETRY_BACKOFF_SECONDS if payload.get("status") == "failed_retryable" else AUTHOR_PHOTO_WARM_TTL_SECONDS
    return age < ttl


def _check_existing_author_photo_cache_sync(db: Session, author_key: str) -> Tuple[bool, Optional[str]]:
    ref_epoch = now_utc().timestamp()
    raw_k = f"a:{author_key}"
    warm_entry = read_db_cache_entry_sync(db, AUTHOR_PHOTO_WARM_NAMESPACE, raw_k)
    if warm_entry is not None and isinstance(warm_entry.payload, dict):
        set_ram_entry(make_storage_key(AUTHOR_PHOTO_WARM_NAMESPACE, raw_k), warm_entry)
        if _is_warm_payload_fresh(warm_entry.payload, ref_epoch):
            prof = warm_entry.payload.get("profile") if isinstance(warm_entry.payload.get("profile"), dict) else {}
            url = str(prof.get("photo_url") or "").strip() if prof.get("identity_certain") else None
            return True, url or None

    prefix = f"{AUTHOR_CACHE_NAMESPACE}:a:{author_key}"
    rows = db.execute(
        select(ExternalServiceCache.cache_key, ExternalServiceCache.payload_json).where(
            ExternalServiceCache.namespace == AUTHOR_CACHE_NAMESPACE,
            ExternalServiceCache.cache_key.like(f"{prefix}%"),
        )
    ).all()
    for _ck, raw_p in rows:
        data = _parse_json_dict(raw_p)
        prof = data.get("profile") if isinstance(data.get("profile"), dict) else {}
        if prof.get("identity_certain") and str(prof.get("photo_url") or "").strip():
            return True, str(prof["photo_url"]).strip()
    return False, None


def _save_author_photo_warm_sync(
    db: Session,
    *,
    author_key: str,
    profile: Dict[str, Any],
    status: str,
) -> None:
    ref_now = now_utc()
    certain = bool(profile.get("identity_certain"))
    payload = {
        "status": status,
        "checked_at_epoch": ref_now.timestamp(),
        "checked_at_iso": ref_now.isoformat(),
        "profile": {
            "identity_certain": certain,
            "display_name": str(profile.get("display_name") or "").strip() if certain else "",
            "photo_url": str(profile.get("photo_url") or "").strip() if certain and profile.get("photo_url") else None,
            "wikidata_qid": profile.get("wikidata_qid") if certain else None,
        },
    }
    raw_k = f"a:{author_key}"
    write_db_cache_entry_sync(db, AUTHOR_PHOTO_WARM_NAMESPACE, raw_k, payload, cached_at=ref_now, max_entries=300)
    set_ram_entry(make_storage_key(AUTHOR_PHOTO_WARM_NAMESPACE, raw_k), CachedPayload(payload=payload, cached_at=ref_now))


async def warm_book_author_photo_if_needed(
    *,
    author_name: str,
    book_title: Optional[str] = None,
    book_original_title: Optional[str] = None,
    db: Optional[Session] = None,
    use_persistent_db: bool = True,
) -> Optional[str]:
    """Recupera e mette in cache la foto di un autore con single-flight, cache 14gg e certezza identità."""
    clean_name = canonicalize_author_display_name(author_name) or author_name.strip()
    author_key = normalize_author_canonical_key(clean_name, 160)
    if not author_key or not get_wikimedia_user_agent():
        return None

    ram_entry = get_ram_entry(make_storage_key(AUTHOR_PHOTO_WARM_NAMESPACE, f"a:{author_key}"))
    if ram_entry is not None and _is_warm_payload_fresh(ram_entry.payload, now_utc().timestamp()):
        prof = ram_entry.payload.get("profile") if isinstance(ram_entry.payload, dict) else {}
        return str(prof.get("photo_url") or "").strip() or None if (isinstance(prof, dict) and prof.get("identity_certain")) else None

    async with _author_warm_locks.acquire(author_key):
        if use_persistent_db:
            skip, existing_url = await run_with_db_in_thread(_check_existing_author_photo_cache_sync, author_key, db=db)
            if skip:
                return existing_url

        try:
            async with _get_loop_semaphore():
                profile = await fetch_wikidata_and_wikipedia_author(
                    author_name=clean_name, book_title=book_title, book_original_title=book_original_title
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            if use_persistent_db:
                await run_with_db_in_thread(
                    _save_author_photo_warm_sync, author_key=author_key,
                    profile={"identity_certain": False}, status="failed_retryable", db=db,
                )
            return None

        certain = bool(profile.get("identity_certain"))
        photo_url = str(profile.get("photo_url") or "").strip() if certain and profile.get("photo_url") else None
        status = "resolved" if (certain and photo_url) else ("no_photo" if certain else "uncertain")
        if use_persistent_db:
            await run_with_db_in_thread(
                _save_author_photo_warm_sync, author_key=author_key, profile=profile, status=status, db=db
            )
        return photo_url


def _load_work_authors_for_warm_sync(db: Session, work_id: int) -> Optional[Tuple[str, Optional[str], List[str]]]:
    work = db.get(BookWork, work_id)
    if work is None or work.merged_into_work_id is not None:
        return None
    authors = [str(a).strip() for a in (work.authors or []) if str(a).strip()]
    return (str(work.canonical_title), work.original_title, authors[:MAX_AUTHORS_PER_WORK_WARM]) if authors else None


async def warm_authors_for_work_if_needed(
    work_id: int,
    *,
    db: Optional[Session] = None,
    use_persistent_db: bool = True,
) -> None:
    if not get_wikimedia_user_agent():
        return
    loaded = await run_with_db_in_thread(_load_work_authors_for_warm_sync, work_id, db=db)
    if loaded is None:
        return
    title, orig_title, authors = loaded
    for author_name in authors:
        await warm_book_author_photo_if_needed(
            author_name=author_name, book_title=title, book_original_title=orig_title,
            db=db, use_persistent_db=use_persistent_db,
        )


def _select_library_authors_missing_photo_sync(
    db: Session,
    *,
    user_id: int,
    limit: int = GRADUAL_LIBRARY_WARM_MAX_AUTHORS,
) -> List[Tuple[str, str, Optional[str]]]:
    """Seleziona al massimo `limit` autori in libreria senza cache foto valida (precedenza ai libri letti)."""
    from backend.domains.trackers.book_stats_authors_helpers import load_cached_author_photos

    conn = db.connection()
    tr_rows = conn.execute(
        select(UserBookTracking.work_id, UserBookTracking.status, BookWork.canonical_title, BookWork.original_title, BookWork.authors)
        .select_from(UserBookTracking)
        .join(BookWork, BookWork.id == UserBookTracking.work_id)
        .where(UserBookTracking.user_id == user_id, UserBookTracking.work_id.is_not(None))
    ).all()
    if not tr_rows:
        return []

    read_wids = {
        int(r[0])
        for r in conn.execute(
            select(UserBookLog.work_id).where(UserBookLog.user_id == user_id, UserBookLog.work_id.is_not(None))
        ).all()
        if r[0] is not None
    }
    cached_photos = load_cached_author_photos(conn)
    ref_epoch = now_utc().timestamp()
    recent_warm_keys: set[str] = set()
    for ck, raw_p in conn.execute(
        select(ExternalServiceCache.cache_key, ExternalServiceCache.payload_json).where(
            ExternalServiceCache.namespace == AUTHOR_PHOTO_WARM_NAMESPACE
        )
    ).all():
        if _is_warm_payload_fresh(_parse_json_dict(raw_p), ref_epoch) and ":a:" in str(ck):
            recent_warm_keys.add(str(ck).split(":a:", 1)[1].strip())

    ordered = sorted(tr_rows, key=lambda r: (0 if (int(r[0]) in read_wids or str(r[1]) == "read") else 1, -int(r[0])))
    picked: List[Tuple[str, str, Optional[str]]] = []
    seen_keys: set[str] = set()
    for _wid, _st, title, orig, authors in ordered:
        for raw_a in (authors or []):
            clean = canonicalize_author_display_name(str(raw_a)) or str(raw_a).strip()
            akey = normalize_author_canonical_key(clean, 160)
            if not akey or akey in seen_keys:
                continue
            seen_keys.add(akey)
            if akey in cached_photos or akey in recent_warm_keys:
                continue
            picked.append((clean, str(title), str(orig) if orig else None))
            if len(picked) >= limit:
                return picked
    return picked


async def warm_gradual_library_author_photos(
    user_id: int,
    *,
    limit: int = GRADUAL_LIBRARY_WARM_MAX_AUTHORS,
    db: Optional[Session] = None,
    use_persistent_db: bool = True,
) -> int:
    if not get_wikimedia_user_agent():
        return 0
    missing = await run_with_db_in_thread(
        _select_library_authors_missing_photo_sync, user_id=user_id, limit=limit, db=db
    )
    for author_name, title, orig in missing:
        await warm_book_author_photo_if_needed(
            author_name=author_name, book_title=title, book_original_title=orig,
            db=db, use_persistent_db=use_persistent_db,
        )
    return len(missing)


def _spawn_on_managed_loop(coro_factory: Any, task_name: str) -> bool:
    def _spawn() -> None:
        adopt_background_enrichment_task(asyncio.create_task(coro_factory(), name=task_name))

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


def schedule_book_author_photo_warm(work_id: int) -> bool:
    if not get_wikimedia_user_agent():
        return False

    async def _runner() -> None:
        try:
            await warm_authors_for_work_if_needed(work_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug("Warm foto autore work_id=%s ignorato: %s", work_id, exc)

    return _spawn_on_managed_loop(_runner, f"book-author-photo:{work_id}")


def schedule_gradual_library_author_photos_warm(user_id: int) -> bool:
    """Passaggio graduale e limitato (max 2 autori, cooldown 10 min/utente) per la libreria esistente."""
    if not get_wikimedia_user_agent():
        return False
    now_m = time.monotonic()
    last_m = _user_gradual_warm_last_mono.get(user_id, 0.0)
    if last_m > 0.0 and (now_m - last_m) < GRADUAL_LIBRARY_WARM_COOLDOWN_SECONDS:
        return False

    async def _runner() -> None:
        try:
            await warm_gradual_library_author_photos(user_id, limit=GRADUAL_LIBRARY_WARM_MAX_AUTHORS)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug("Warm graduale foto autori user_id=%s ignorato: %s", user_id, exc)

    scheduled = _spawn_on_managed_loop(_runner, f"book-author-photo-gradual:{user_id}")
    if scheduled:
        _user_gradual_warm_last_mono[user_id] = now_m
    return scheduled
