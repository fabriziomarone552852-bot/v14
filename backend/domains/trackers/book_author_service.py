"""
Servizio Scheda Autore Libri (`GET /trackers/books/authors/detail`, Blocco 7B-2 Parte 5).

Garanzie:
- Query SQL costanti `O(1)` (3 query fisse: opera contesto + catalogo comune `book_works`/`book_editions`
  + tracking personale SOLO per `user_id` collegato).
- Privacy rigorosa: "In Vita" espone SOLO il catalogo comune, MAI chi possiede o legge un libro.
- Cache persistente in `external_service_cache` (14 gg TTL, 30 gg stale) senza modifiche allo schema DB.
- Unifica varianti ortografiche (`J.K. Rowling` == `J. K. Rowling`) e gestisce omonimi senza mai
  attribuire foto o biografia di un'altra persona.
- Una sola copertina per Opera, titoli italiani prima, riassunti e guide in fondo.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.core.concurrency import run_with_db_in_thread
from backend.core.external_cache import get_or_fetch_cached
from backend.domains.trackers.book_author_identity import (
    are_author_names_compatible,
    canonicalize_author_display_name,
    canonicalize_authors_list,
)
from backend.domains.trackers.book_author_external import (
    fetch_external_author_works,
    fetch_wikidata_and_wikipedia_author,
)
from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_models import UserBookTracking
from backend.domains.trackers.book_read_schemas import BookSourceUsedItem
from backend.domains.trackers.book_text_utils import (
    core_title_without_articles,
    normalize_author_canonical_key,
    normalize_book_text,
    normalize_edition_grouping_title,
)
from backend.domains.trackers.book_work_models import BookEdition, BookWork

AUTHOR_CACHE_NAMESPACE = "book_author_profile"
AUTHOR_CACHE_TTL_SECONDS = 14 * 24 * 3600.0
AUTHOR_CACHE_STALE_SECONDS = 30 * 24 * 3600.0

_STUDY_GUIDE_RE = re.compile(
    r"\b(?:analisi\s+del\s+libro|riassunto|guida\s+alla\s+lettura|guida\s+allo\s+studio|"
    r"scheda\s+di\s+lettura|study\s+guide|reading\s+guide|book\s+summary|key\s+takeaways)\b",
    re.IGNORECASE,
)


class BookAuthorWorkItem(BaseModel):
    item_key: str
    section: str  # 'library' | 'vita' | 'external'
    work_id: Optional[int] = None
    title: str
    subtitle: Optional[str] = None
    authors: List[str] = Field(default_factory=list)
    published_year: Optional[int] = None
    cover_url: Optional[str] = None
    language: Optional[str] = None
    format: Optional[str] = None
    isbn_13: Optional[str] = None
    apple_track_id: Optional[str] = None
    openlibrary_work_id: Optional[str] = None
    openlibrary_cover_id: Optional[int] = None
    source: str = "vita_catalog"
    source_url: Optional[str] = None
    overview: Optional[str] = None
    genres: Optional[str] = None
    in_user_library: bool = False
    user_status: Optional[str] = None
    is_study_guide: bool = False


class BookAuthorDetailResponse(BaseModel):
    query_name: str
    display_name: str
    identity_certain: bool = False
    photo_url: Optional[str] = None
    birth_date: Optional[str] = None
    death_date: Optional[str] = None
    place_of_birth: Optional[str] = None
    biography: Optional[str] = None
    library_works_count: int = 0
    in_library_works: List[BookAuthorWorkItem] = Field(default_factory=list)
    in_vita_works: List[BookAuthorWorkItem] = Field(default_factory=list)
    other_works: List[BookAuthorWorkItem] = Field(default_factory=list)
    sources_used: List[BookSourceUsedItem] = Field(default_factory=list)


def _is_study_guide(title: str, subtitle: Optional[str] = None) -> bool:
    norm = normalize_book_text(f"{title} {subtitle or ''}", 250)
    return bool(norm and _STUDY_GUIDE_RE.search(norm))


def _load_local_author_catalog_sync(
    db: Session,
    *,
    user_id: int,
    author_key: str,
    context_work_id: Optional[int],
    author_name: str = "",
) -> Tuple[Optional[str], Optional[str], List[BookAuthorWorkItem], List[BookAuthorWorkItem]]:
    """
    Carica in esattamente 3 query SQL `O(1)`:
    1. Tutte le Opere attive (`book_works`) con filtro autore normalizzato in Python (`SQL_ASCII`-safe)
    2. Edizioni delle Opere corrispondenti
    3. Tracking personale dell'utente collegato (`user_id`) — MAI dati di altri utenti!
    """
    effective_author_name = author_name.strip() or author_key
    # Query 1: Opere attive del catalogo comune
    all_works = list(
        db.execute(
            select(BookWork)
            .where(BookWork.merged_into_work_id.is_(None))
            .order_by(BookWork.first_published_year.asc().nullslast(), BookWork.id.asc())
        ).scalars().all()
    )
    context_title: Optional[str] = None
    context_orig: Optional[str] = None
    matched_works: List[BookWork] = []
    for w in all_works:
        if context_work_id is not None and w.id == context_work_id:
            context_title = w.canonical_title
            context_orig = w.original_title
        w_authors = [str(a).strip() for a in (w.authors or []) if str(a).strip()]
        if any(
            normalize_author_canonical_key(a, 160) == author_key
            or are_author_names_compatible(a, effective_author_name)
            for a in w_authors
        ):
            matched_works.append(w)

    if not matched_works:
        return context_title, context_orig, [], []

    matched_ids = [w.id for w in matched_works]

    # Query 2: Edizioni delle sole Opere corrispondenti
    eds = list(
        db.execute(
            select(BookEdition)
            .where(BookEdition.work_id.in_(matched_ids))
            .order_by(desc(BookEdition.is_default_italian), BookEdition.id.asc())
        ).scalars().all()
    )
    eds_by_work: Dict[int, List[BookEdition]] = {}
    eds_by_id: Dict[int, BookEdition] = {}
    for e in eds:
        eds_by_id[e.id] = e
        eds_by_work.setdefault(e.work_id, []).append(e)

    # Query 3: Tracking SOLO dell'utente collegato (privacy rigorosa)
    trackings = list(
        db.execute(
            select(UserBookTracking).where(
                UserBookTracking.user_id == user_id,
                UserBookTracking.work_id.in_(matched_ids),
            )
        ).scalars().all()
    )
    tr_by_work: Dict[int, UserBookTracking] = {
        int(t.work_id): t for t in trackings if t.work_id is not None
    }

    in_lib: List[BookAuthorWorkItem] = []
    in_vita: List[BookAuthorWorkItem] = []

    for w in matched_works:
        tr = tr_by_work.get(w.id)
        w_eds = eds_by_work.get(w.id, [])
        rep = eds_by_id.get(tr.edition_id) if (tr and tr.edition_id) else (w_eds[0] if w_eds else None)
        cov, _ = resolve_book_cover(
            custom_poster_path=tr.custom_poster_path if tr else None,
            edition_cover_url=rep.cover_url if rep else None,
            edition_cover_source=rep.cover_source if rep else None,
            edition_openlibrary_cover_id=rep.openlibrary_cover_id if rep else None,
            edition_openlibrary_edition_key=rep.openlibrary_edition_key if rep else None,
            work_default_cover_url=w.default_cover_url,
            work_cover_source=w.cover_source,
            edition_google_books_id=rep.google_books_id if rep else None,
        )
        item = BookAuthorWorkItem(
            item_key=f"work:{w.id}",
            section="library" if tr is not None else "vita",
            work_id=w.id,
            title=w.canonical_title,
            subtitle=w.subtitle,
            authors=canonicalize_authors_list(str(a).strip() for a in (w.authors or []) if str(a).strip()),
            published_year=w.first_published_year or (rep.published_year if rep else None),
            cover_url=cov,
            language=rep.language if rep else None,
            format=rep.format if rep else None,
            isbn_13=rep.isbn_13 if rep else None,
            openlibrary_work_id=w.openlibrary_work_id,
            source=rep.source if rep else "vita_catalog",
            source_url=rep.source_url if rep else None,
            in_user_library=tr is not None,
            user_status=tr.status if tr is not None else None,
            is_study_guide=_is_study_guide(w.canonical_title, w.subtitle),
        )
        if tr is not None:
            in_lib.append(item)
        else:
            in_vita.append(item)

    return context_title, context_orig, in_lib, in_vita


async def get_book_author_detail(
    db: Optional[Session],
    *,
    user_id: int,
    name: str,
    work_id: Optional[int] = None,
    use_persistent_db: bool = True,
) -> BookAuthorDetailResponse:
    """Scheda Autore completa con cache esterna 14gg, disambiguazione omonimi e 0 connessioni DB durante HTTP."""
    clean_name = canonicalize_author_display_name(name) or name.strip()
    author_key = normalize_author_canonical_key(clean_name, 160)
    if not author_key:
        return BookAuthorDetailResponse(query_name=clean_name, display_name=clean_name)

    ctx_title, ctx_orig, in_lib, in_vita = await run_with_db_in_thread(
        _load_local_author_catalog_sync,
        user_id=user_id,
        author_name=clean_name,
        author_key=author_key,
        context_work_id=work_id,
        db=db,
    )

    cache_key = f"a:{author_key}|b:{normalize_book_text(ctx_title, 60)}" if ctx_title else f"a:{author_key}"

    async def _fetch_bundle() -> Dict[str, Any]:
        profile = await fetch_wikidata_and_wikipedia_author(
            author_name=clean_name,
            book_title=ctx_title,
            book_original_title=ctx_orig,
        )
        ext_works = await fetch_external_author_works(
            author_name=profile.get("display_name") or clean_name,
            ol_author_id=profile.get("openlibrary_author_id"),
            use_persistent_db=use_persistent_db,
            cache_db=db,
        )
        return {"profile": profile, "external_works": ext_works}

    bundle: Dict[str, Any] = {"profile": {}, "external_works": []}
    try:
        cached = await get_or_fetch_cached(
            namespace=AUTHOR_CACHE_NAMESPACE,
            raw_key=cache_key,
            ttl_seconds=AUTHOR_CACHE_TTL_SECONDS,
            max_stale_age_seconds=AUTHOR_CACHE_STALE_SECONDS,
            fetcher=_fetch_bundle,
            db=db,
            use_persistent_db=use_persistent_db,
            max_entries=150,
            unavailable_detail="Profilo autore temporaneamente non disponibile.",
        )
        if isinstance(cached.payload, dict):
            bundle = cached.payload
    except Exception:
        pass

    profile = bundle.get("profile") if isinstance(bundle.get("profile"), dict) else {}
    ext_raw = bundle.get("external_works") if isinstance(bundle.get("external_works"), list) else []

    # Deduplica 1 copertina per Opera rispetto a libreria + catalogo Vita + altre opere esterne
    # (unifica anche varianti edizione tipo "Lo Hobbit. Illustrato dall'autore" / "(illustrato)")
    seen_ol_works: Set[str] = set()
    seen_isbns: Set[str] = set()
    seen_cores: Set[str] = set()
    seen_ed_titles: Set[str] = set()
    for local_item in (*in_lib, *in_vita):
        if local_item.openlibrary_work_id:
            seen_ol_works.add(local_item.openlibrary_work_id)
        if local_item.isbn_13:
            seen_isbns.add(local_item.isbn_13)
        ed_t = normalize_edition_grouping_title(local_item.title, 180)
        if ed_t:
            seen_ed_titles.add(ed_t)
        core = core_title_without_articles(ed_t or local_item.title, 180)
        if core:
            seen_cores.add(core)

    # Ordina prima candidati italiani (con copertina), poi gli altri, e sposta riassunti/guide in fondo
    ranked_ext = sorted(
        [e for e in ext_raw if isinstance(e, dict) and str(e.get("title") or "").strip()],
        key=lambda e: (
            1 if _is_study_guide(str(e.get("title") or ""), e.get("subtitle")) else 0,
            0 if str(e.get("language") or "").lower().startswith("it") else 1,
            0 if e.get("cover_url") else 1,
            normalize_book_text(str(e.get("title") or ""), 120),
        ),
    )

    other_works: List[BookAuthorWorkItem] = []
    sources_map: Dict[str, BookSourceUsedItem] = {}
    for s in profile.get("sources") or []:
        if isinstance(s, dict) and s.get("source"):
            sc = str(s["source"])
            sources_map[sc] = BookSourceUsedItem(
                source=sc,
                label=str(s.get("label") or sc),
                url=s.get("url"),
            )

    for idx, raw in enumerate(ranked_ext):
        title = str(raw.get("title") or "").strip()
        olw = raw.get("openlibrary_work_id")
        isbn13 = raw.get("isbn_13")
        ed_t = normalize_edition_grouping_title(title, 180)
        core = core_title_without_articles(ed_t or title, 180)
        if (
            (olw and olw in seen_ol_works)
            or (isbn13 and isbn13 in seen_isbns)
            or (ed_t and ed_t in seen_ed_titles)
            or (core and core in seen_cores)
        ):
            continue
        if olw:
            seen_ol_works.add(str(olw))
        if isbn13:
            seen_isbns.add(str(isbn13))
        if ed_t:
            seen_ed_titles.add(ed_t)
        if core:
            seen_cores.add(core)
        src = str(raw.get("source") or "open_library")
        if src == "apple_books" and "apple_books" not in sources_map:
            sources_map["apple_books"] = BookSourceUsedItem(
                source="apple_books", label="Apple Books", url="https://books.apple.com/it/"
            )
        elif src == "open_library" and "open_library" not in sources_map:
            sources_map["open_library"] = BookSourceUsedItem(
                source="open_library",
                label="Open Library",
                url=(
                    f"https://openlibrary.org/authors/{profile['openlibrary_author_id']}"
                    if profile.get("openlibrary_author_id")
                    else "https://openlibrary.org"
                ),
            )
        other_works.append(
            BookAuthorWorkItem(
                item_key=f"ext:{src}:{raw.get('apple_track_id') or olw or idx}",
                section="external",
                work_id=None,
                title=title,
                subtitle=raw.get("subtitle"),
                authors=[str(a) for a in (raw.get("authors") or [clean_name]) if str(a).strip()],
                published_year=raw.get("published_year"),
                cover_url=raw.get("cover_url"),
                language=raw.get("language"),
                format=raw.get("format"),
                isbn_13=isbn13,
                apple_track_id=raw.get("apple_track_id"),
                openlibrary_work_id=olw,
                openlibrary_cover_id=raw.get("openlibrary_cover_id"),
                source=src,
                source_url=raw.get("source_url"),
                overview=raw.get("overview"),
                genres=raw.get("genres"),
                in_user_library=False,
                user_status=None,
                is_study_guide=_is_study_guide(title, raw.get("subtitle")),
            )
        )

    certain = bool(profile.get("identity_certain"))
    raw_disp = str(profile.get("display_name") or clean_name) if certain else clean_name
    final_disp = canonicalize_author_display_name(raw_disp) or clean_name
    return BookAuthorDetailResponse(
        query_name=clean_name,
        display_name=final_disp,
        identity_certain=certain,
        photo_url=profile.get("photo_url") if certain else None,
        birth_date=profile.get("birth_date") if certain else None,
        death_date=profile.get("death_date") if certain else None,
        place_of_birth=profile.get("place_of_birth") if certain else None,
        biography=profile.get("biography") if certain else None,
        library_works_count=len(in_lib),
        in_library_works=in_lib,
        in_vita_works=in_vita,
        other_works=other_works,
        sources_used=list(sources_map.values()),
    )
