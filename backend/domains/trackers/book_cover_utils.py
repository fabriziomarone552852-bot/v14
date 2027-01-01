"""
Utilità copertine libri (ordine prioritario Rev. 3) e parsing stretto degli header
HTTP `Cache-Control` / `Expires` (Google Books ToS §5e).

Regole vincolanti:
1. Google Books: MAI salvare URL copertina, trama o voto medio nel DB; l'URL copertina
   si deriva a runtime da `google_books_id` (`build_google_runtime_cover_url`).
2. Open Library: SOLO Cover ID o OLID con `?default=false`, MAI `/b/isbn/`.
3. Apple Books: salva solo URL testuale (`mzstatic.com`, `600x600bb`), MAI il file binario.
4. Ordine prioritario copertina:
   (1) scelta personale utente -> (2) Open Library stessa edizione -> (3) Apple Books ->
   (4) Google Books (derivata a runtime) -> (5) segnaposto (`None`).
"""
from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import re
from typing import Mapping, Optional, Tuple

GOOGLE_RUNTIME_COVER_TEMPLATE = (
    "https://books.google.com/books/content?id={gb_id}&printsec=frontcover&img=1&zoom=1"
)
OPEN_LIBRARY_COVER_ID_TEMPLATE = "https://covers.openlibrary.org/b/id/{cover_id}-L.jpg?default=false"
OPEN_LIBRARY_COVER_OLID_TEMPLATE = "https://covers.openlibrary.org/b/olid/{olid}-L.jpg?default=false"
_APPLE_SIZE_RE = re.compile(r"\d+x\d+bb")
_MAX_AGE_RE = re.compile(r"(?:^|,)\s*(?:s-maxage|max-age)\s*=\s*(\d+)", re.IGNORECASE)


def build_google_runtime_cover_url(google_books_id: Optional[str]) -> Optional[str]:
    """Deriva a runtime l'URL copertina Google Books dal solo `google_books_id` (mai salvata nel DB)."""
    if not google_books_id:
        return None
    raw = google_books_id.strip()
    if not raw:
        return None
    clean_id = raw if raw.replace("_", "").replace("-", "").isalnum() else re.sub(r"[^A-Za-z0-9_\-]", "", raw)
    if not clean_id:
        return None
    return GOOGLE_RUNTIME_COVER_TEMPLATE.format(gb_id=clean_id)


def is_known_placeholder_cover_url(url: Optional[str]) -> bool:
    """Scarta URL noti di segnaposto da Google, Open Library o Apple."""
    if not url or not isinstance(url, str):
        return False
    low = url.strip().lower()
    if not low:
        return True
    if "no_cover" in low or "nocover" in low or "image_not_available" in low or "placeholder" in low:
        return True
    if "covers.openlibrary.org" in low and "/b/id/0-" in low:
        return True
    return False


def is_unverified_openlibrary_olid_url(url: Optional[str]) -> bool:
    """True se l'URL usa `/b/olid/OL...M-L.jpg` senza `cover_id` confermato (spesso 404)."""
    if not url or not isinstance(url, str):
        return False
    return "covers.openlibrary.org/b/olid/" in url.lower()


def build_openlibrary_cover_url(
    cover_id: Optional[int] = None,
    edition_key: Optional[str] = None,
    *,
    allow_olid_fallback: bool = False,
) -> Optional[str]:
    """
    Costruisce l'URL copertina Open Library da `cover_id` confermato (`?default=false`),
    mai da `/b/isbn/`. L'OLID (`/b/olid/`) è usato SOLO se esplicitamente richiesto/verificato,
    perché Open Library restituisce 404 quando l'edizione non possiede `covers`.
    """
    if isinstance(cover_id, int) and cover_id > 0:
        return OPEN_LIBRARY_COVER_ID_TEMPLATE.format(cover_id=cover_id)
    if allow_olid_fallback and edition_key and edition_key.strip():
        clean_olid = edition_key.strip().split("/")[-1]
        if re.fullmatch(r"OL\d+M", clean_olid):
            return OPEN_LIBRARY_COVER_OLID_TEMPLATE.format(olid=clean_olid)
    return None


def is_forbidden_openlibrary_isbn_cover(url: Optional[str]) -> bool:
    """True se l'URL punta all'endpoint vietato `covers.openlibrary.org/b/isbn/`."""
    if not url:
        return False
    return "covers.openlibrary.org/b/isbn/" in url.lower()


def is_google_cover_url(url: Optional[str]) -> bool:
    """True se l'URL appartiene a Google Books (mai persistibile nel DB)."""
    if not url:
        return False
    lowered = url.lower()
    return "books.google." in lowered or "googleusercontent.com" in lowered


def upgrade_apple_artwork_url(raw_art: Optional[str]) -> Optional[str]:
    """Converte la miniatura Apple Books (`mzstatic.com`) in URL HD `600x600bb` HTTPS."""
    if not isinstance(raw_art, str):
        return None
    trimmed = raw_art.strip()
    if not trimmed.startswith(("http://", "https://")):
        return None
    return _APPLE_SIZE_RE.sub("600x600bb", trimmed.replace("http://", "https://"))


def sanitize_persisted_cover_url(
    cover_url: Optional[str],
    source: Optional[str],
    *,
    openlibrary_cover_id: Optional[int] = None,
    openlibrary_edition_key: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Restituisce `(cover_url_salvabile, cover_source)` rispettando rigorosamente i ToS:
    - Google Books: MAI salvata nel DB (`None, None`).
    - Open Library: solo Cover ID o OLID con `?default=false`, MAI `/b/isbn/`.
    - Apple Books: solo URL testuale `mzstatic.com` HD.
    - Manuale: URL HTTP(S) testuale (esclusi URL Google e `/b/isbn/`).
    """
    src = (source or "").strip().lower()
    if src == "google_books":
        return None, None

    if src == "open_library":
        ol_url = build_openlibrary_cover_url(openlibrary_cover_id, openlibrary_edition_key)
        if ol_url:
            return ol_url, "open_library"
        if (
            cover_url
            and not is_forbidden_openlibrary_isbn_cover(cover_url)
            and not is_unverified_openlibrary_olid_url(cover_url)
            and "covers.openlibrary.org/b/id/" in cover_url
            and not is_known_placeholder_cover_url(cover_url)
        ):
            normalized = cover_url if "default=false" in cover_url else f"{cover_url}?default=false"
            return normalized[:500], "open_library"
        return None, None

    if src == "apple_books":
        upgraded = upgrade_apple_artwork_url(cover_url)
        return (upgraded[:500], "apple_books") if upgraded else (None, None)

    if cover_url and cover_url.strip().startswith(("http://", "https://")):
        trimmed = cover_url.strip()
        if is_google_cover_url(trimmed) or is_forbidden_openlibrary_isbn_cover(trimmed):
            return None, None
        return trimmed[:500], (src or "manual")[:32]
    return None, None


def resolve_book_cover(
    *,
    custom_poster_path: Optional[str] = None,
    edition_cover_url: Optional[str] = None,
    edition_cover_source: Optional[str] = None,
    edition_openlibrary_cover_id: Optional[int] = None,
    edition_openlibrary_edition_key: Optional[str] = None,
    work_default_cover_url: Optional[str] = None,
    work_cover_source: Optional[str] = None,
    edition_google_books_id: Optional[str] = None,
    fallback_italian_cover_url: Optional[str] = None,
    fallback_italian_cover_source: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Ordine prioritario Rev. 3 + fallback edizione italiana:
    1. Scelta personale dell'utente (`custom_poster_path`)
    2. Open Library solo se riferita alla stessa edizione (`openlibrary_cover_id` / `openlibrary_edition_key`)
    3. Apple Books (`cover_source == 'apple_books'` su edizione o opera)
    4. Altra edizione italiana della stessa Opera con copertina valida (se l'edizione attiva non ne ha)
    5. Google Books (URL derivata a runtime SOLO se Google non ha dichiarato assenza di copertina)
    6. Eventuale altra copertina manuale salvata, altrimenti `None` (segnaposto unico di Vita).
    """
    if custom_poster_path and custom_poster_path.strip() and not is_known_placeholder_cover_url(custom_poster_path):
        return custom_poster_path.strip(), "user_custom"

    ol_same_edition = build_openlibrary_cover_url(
        edition_openlibrary_cover_id,
        edition_openlibrary_edition_key,
    )
    if ol_same_edition:
        return ol_same_edition, "open_library"
    if (
        edition_cover_source == "open_library"
        and edition_cover_url
        and not is_forbidden_openlibrary_isbn_cover(edition_cover_url)
        and not is_unverified_openlibrary_olid_url(edition_cover_url)
        and not is_known_placeholder_cover_url(edition_cover_url)
    ):
        return edition_cover_url, "open_library"

    if edition_cover_source == "apple_books" and edition_cover_url and not is_known_placeholder_cover_url(edition_cover_url):
        return edition_cover_url, "apple_books"
    if work_cover_source == "apple_books" and work_default_cover_url and not is_known_placeholder_cover_url(work_default_cover_url):
        return work_default_cover_url, "apple_books"

    if (
        fallback_italian_cover_url
        and not is_google_cover_url(fallback_italian_cover_url)
        and not is_unverified_openlibrary_olid_url(fallback_italian_cover_url)
        and not is_known_placeholder_cover_url(fallback_italian_cover_url)
    ):
        return fallback_italian_cover_url, fallback_italian_cover_source or "apple_books"

    if edition_cover_source != "google_books_no_cover":
        gb_runtime = build_google_runtime_cover_url(edition_google_books_id)
        if gb_runtime:
            return gb_runtime, "google_books_runtime"

    if (
        edition_cover_url
        and not is_google_cover_url(edition_cover_url)
        and not is_forbidden_openlibrary_isbn_cover(edition_cover_url)
        and not is_unverified_openlibrary_olid_url(edition_cover_url)
        and not is_known_placeholder_cover_url(edition_cover_url)
    ):
        return edition_cover_url, edition_cover_source or "manual"
    if (
        work_default_cover_url
        and not is_google_cover_url(work_default_cover_url)
        and not is_forbidden_openlibrary_isbn_cover(work_default_cover_url)
        and not is_unverified_openlibrary_olid_url(work_default_cover_url)
        and not is_known_placeholder_cover_url(work_default_cover_url)
    ):
        return work_default_cover_url, work_cover_source or "manual"

    return None, None


def parse_http_cache_ttl_seconds(
    headers: Mapping[str, str],
    now_utc: Optional[datetime] = None,
) -> Optional[float]:
    """
    Calcola la durata massima di cache consentita dagli header HTTP `Cache-Control` / `Expires`.
    Regole Google Books ToS §5e:
    - Se `no-store`, `no-cache`, `max-age=0` o nessuna direttiva valida -> `None` (ZERO cache).
    - Altrimenti restituisce i secondi positivi esatti concessi dall'header (nessuna estensione fissa).
    """
    norm_headers = {k.lower(): v for k, v in headers.items()}
    cc = norm_headers.get("cache-control", "")
    cc_lower = cc.lower()

    if "no-store" in cc_lower or "no-cache" in cc_lower:
        return None

    match = _MAX_AGE_RE.search(cc)
    if match:
        seconds = int(match.group(1))
        return float(seconds) if seconds > 0 else None

    expires_raw = norm_headers.get("expires")
    if expires_raw:
        try:
            exp_dt = parsedate_to_datetime(expires_raw.strip())
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=timezone.utc)
            else:
                exp_dt = exp_dt.astimezone(timezone.utc)
            ref_now = now_utc or datetime.now(timezone.utc)
            if ref_now.tzinfo is None:
                ref_now = ref_now.replace(tzinfo=timezone.utc)
            delta = (exp_dt - ref_now).total_seconds()
            return float(delta) if delta > 0 else None
        except Exception:
            return None

    return None
