"""
Helper puri (senza HTTP esterni) per la scheda Statistiche Libri "Autori e saghe"
(Blocco 7C-TER Parte 2): filtro date, foto autore dalla sola `external_service_cache`
e classifica Top 10 autori con dedup tramite `book_author_identity`.
"""
from __future__ import annotations

from datetime import date
import json
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from sqlalchemy import Connection, select

from backend.core.external_cache_models import ExternalServiceCache
from backend.domains.trackers.book_author_identity import (
    are_author_names_compatible,
    canonicalize_author_display_name,
)
from backend.domains.trackers.book_author_service import AUTHOR_CACHE_NAMESPACE
from backend.domains.trackers.book_saga_full_schemas import BookSagaFullVolumeItem
from backend.domains.trackers.book_stats_authors_sagas_schemas import BookAuthorStatItem
from backend.domains.trackers.book_text_utils import normalize_author_canonical_key


def normalize_authors_sagas_dates(
    start_date: Optional[date], end_date: Optional[date]
) -> Tuple[bool, Optional[date], Optional[date]]:
    if start_date is None and end_date is None:
        return False, None, None
    if start_date is not None and end_date is not None and end_date < start_date:
        return True, end_date, start_date
    return True, start_date, end_date


def log_in_period(
    precision: str,
    fin_date: Optional[date],
    fin_year: Optional[int],
    f_start: Optional[date],
    f_end: Optional[date],
) -> bool:
    if f_start is None and f_end is None:
        return True
    if precision == "day" and fin_date is not None:
        return (f_start is None or fin_date >= f_start) and (f_end is None or fin_date <= f_end)
    if precision == "year" and fin_year is not None:
        return (f_start is None or f_start <= date(fin_year, 1, 1)) and (
            f_end is None or f_end >= date(fin_year, 12, 31)
        )
    return False


def log_sort_date(precision: str, fin_date: Optional[date], fin_year: Optional[int]) -> date:
    if precision == "day" and fin_date is not None:
        return fin_date
    if precision == "year" and fin_year is not None:
        return date(fin_year, 12, 31)
    return date.min


def parse_cache_payload_json(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def load_cached_author_photos(conn: Connection) -> Dict[str, str]:
    """Legge solo foto autore già presenti e verificate (`identity_certain=True`) in `external_service_cache`."""
    rows = conn.execute(
        select(ExternalServiceCache.cache_key, ExternalServiceCache.payload_json).where(
            ExternalServiceCache.namespace == AUTHOR_CACHE_NAMESPACE
        )
    ).all()
    photos: Dict[str, str] = {}
    for cache_key, raw_payload in rows:
        payload = parse_cache_payload_json(raw_payload)
        profile = payload.get("profile") if isinstance(payload.get("profile"), dict) else {}
        photo = str(profile.get("photo_url") or "").strip()
        if not photo or not profile.get("identity_certain"):
            continue
        disp_key = normalize_author_canonical_key(str(profile.get("display_name") or ""), 160)
        if disp_key and disp_key not in photos:
            photos[disp_key] = photo
        ck = str(cache_key or "")
        if ":a:" in ck:
            tail = ck.split(":a:", 1)[1].split("|", 1)[0].strip()
            if tail and tail not in photos:
                photos[tail] = photo
    return photos


def build_top_authors(
    *,
    period_finish_by_work: Dict[int, Tuple[date, int]],
    tracked_by_work: Dict[int, Dict[str, Any]],
    cached_photos: Dict[str, str],
) -> Tuple[int, List[BookAuthorStatItem]]:
    total_distinct = len(period_finish_by_work)
    if total_distinct <= 0:
        return 0, []

    clusters: List[Dict[str, Any]] = []
    for wid, (fin_d, log_id) in period_finish_by_work.items():
        meta = tracked_by_work.get(wid)
        if meta is None:
            continue
        raw_authors: Sequence[str] = meta["authors"]
        work_seen_clusters: Set[int] = set()
        for raw_name in raw_authors:
            disp = canonicalize_author_display_name(raw_name) or raw_name.strip()
            if not disp:
                continue
            akey = normalize_author_canonical_key(disp, 160)
            if not akey:
                continue
            matched_idx: Optional[int] = None
            for idx, cl in enumerate(clusters):
                if cl["author_key"] == akey or are_author_names_compatible(disp, cl["display_name"]):
                    matched_idx = idx
                    break
            if matched_idx is None:
                matched_idx = len(clusters)
                clusters.append(
                    {
                        "author_key": akey,
                        "display_name": disp,
                        "works": set(),
                        "last_date": date.min,
                        "last_log_id": 0,
                        "context_work_id": wid,
                    }
                )
            if matched_idx in work_seen_clusters:
                continue
            work_seen_clusters.add(matched_idx)
            cl = clusters[matched_idx]
            cl["works"].add(wid)
            if (fin_d, log_id) > (cl["last_date"], cl["last_log_id"]):
                cl["last_date"] = fin_d
                cl["last_log_id"] = log_id
                cl["context_work_id"] = wid

    ranked = sorted(
        clusters,
        key=lambda c: (-len(c["works"]), -c["last_date"].toordinal(), -c["last_log_id"], c["display_name"].casefold()),
    )[:10]

    items: List[BookAuthorStatItem] = []
    for cl in ranked:
        cnt = len(cl["works"])
        photo = cached_photos.get(cl["author_key"])
        if photo is None:
            for k, url in cached_photos.items():
                if are_author_names_compatible(cl["display_name"], k):
                    photo = url
                    break
        items.append(
            BookAuthorStatItem(
                author_key=cl["author_key"],
                display_name=cl["display_name"],
                photo_url=photo,
                books_count=cnt,
                percentage=round((cnt / total_distinct) * 100.0, 1),
                last_read_date=cl["last_date"].isoformat() if cl["last_date"] > date.min else None,
                context_work_id=cl["context_work_id"],
            )
        )
    return total_distinct, items


def is_side_saga_volume(vol: BookSagaFullVolumeItem) -> bool:
    if vol.is_novella_or_prologue:
        return True
    if vol.position:
        try:
            pos_val = float(str(vol.position).strip().replace(",", "."))
            if pos_val < 1.0 or not pos_val.is_integer():
                return True
        except ValueError:
            pass
    return False
