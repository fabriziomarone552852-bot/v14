"""
Interfaccia sostituibile (`BookRecommendationProvider`), schemi Pydantic e regole unificate
di ammissibilità utente per i Consigliati Libri (v15.10.0 Blocco 3).

Regole vincolanti (valide SIA per Motore di Vita SIA per Big Book e futuro provider AI):
- Ammessi: libri non in libreria e libri in libreria con stato `to_read` ("Da leggere") mai letti.
- Esclusi: il libro aperto, libri in stato `reading`, `on_hold`, `read`, `dropped` e qualsiasi
  libro già letto almeno una volta (`>= 1` riga in `book_user_logs`), anche se tornato `to_read`.
- Vale sull'intera Opera (tutte le edizioni) e segue eventuali Opere unite (`merged_into_work_id`).
- Ogni Opera compare una sola volta.
- Privacy: carica e valuta ESCLUSIVAMENTE i dati dell'utente collegato (`user_id`),
  mai librerie o recensioni di altri utenti.
- Query SQL costanti `O(1)` (6 query fisse, indipendenti dal numero di libri in catalogo).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
import re
from typing import Dict, List, Optional, Protocol, Sequence, Set, Tuple

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_models import UserBookLog, UserBookTracking
from backend.domains.trackers.book_saga_models import BookSaga, BookWorkSaga
from backend.domains.trackers.book_text_utils import (
    extract_primary_author_norm,
    normalize_author_canonical_key,
    normalize_book_text,
)
from backend.domains.trackers.book_author_identity import author_family_group_key
from backend.domains.trackers.book_work_models import BookEdition, BookWork

IN_LIBRARY_BADGE = "Nella tua libreria"
REASON_NEXT_IN_SAGA = "Prossimo della saga"
REASON_SAME_AUTHOR = "Stesso autore"
REASON_SIMILAR_GENRE = "Genere simile"
REASON_BIG_BOOK_SIMILAR = "Libro simile"

_STATUS_EXCLUSION_RANK: Dict[str, int] = {
    "read": 5,
    "reading": 4,
    "on_hold": 3,
    "dropped": 2,
    "to_read": 1,
}


class BookWorkRecommendationItem(BaseModel):
    """Singolo libro consigliato (Motore di Vita, Big Book on-demand o futuro provider AI)."""

    item_key: str
    title: str
    authors: List[str] = Field(default_factory=list)
    published_year: Optional[int] = None
    genres: Optional[str] = None
    isbn_13: Optional[str] = None
    cover_url: Optional[str] = None
    cover_source: Optional[str] = None
    language: Optional[str] = None
    format: Optional[str] = None
    page_count: Optional[int] = None

    reason_code: str
    reason_label: str
    saga_name: Optional[str] = None
    saga_position: Optional[str] = None

    source: str
    source_url: Optional[str] = None
    big_book_id: Optional[int] = None

    # Stato esclusivo dell'utente collegato (MAI dati di altri utenti)
    in_user_library: bool = False
    user_status: Optional[str] = None
    in_library_badge: Optional[str] = None
    show_add_button: bool = True
    open_work_id: Optional[int] = None
    edition_id: Optional[int] = None

    # Azione client: 'open_work' | 'open_preview' | 'search_in_vita' (obbligatoria per Big Book!)
    action_mode: str = "open_work"
    search_query: Optional[str] = None


class BookWorkRecommendationsResponse(BaseModel):
    """Risposta strutturata dei consigliati Libri."""

    work_id: int
    provider: str
    recommendations: List[BookWorkRecommendationItem] = Field(default_factory=list)
    fallback_used: bool = False
    message: Optional[str] = None
    attribution_label: Optional[str] = None
    attribution_url: Optional[str] = None
    quota_used_today_utc: Optional[int] = None
    quota_daily_limit_utc: Optional[int] = None


@dataclass
class BookRecommendationContext:
    user_id: int
    work_id: int
    limit: int = 6
    include_external: bool = True
    db: Optional[Session] = None
    use_persistent_db: bool = True


class BookRecommendationProvider(Protocol):
    """Interfaccia sostituibile per collegare in futuro anche un provider AI senza cambiare le schermate."""

    provider_id: str

    async def recommend(self, ctx: BookRecommendationContext) -> BookWorkRecommendationsResponse:
        ...


@dataclass
class CatalogEligibilitySnapshot:
    canonical_open_work: BookWork
    works_by_id: Dict[int, BookWork] = field(default_factory=dict)
    active_works_by_id: Dict[int, BookWork] = field(default_factory=dict)
    canonical_id_map: Dict[int, int] = field(default_factory=dict)
    editions_by_canonical_work: Dict[int, List[BookEdition]] = field(default_factory=dict)
    editions_by_id: Dict[int, BookEdition] = field(default_factory=dict)
    sagas_by_id: Dict[int, BookSaga] = field(default_factory=dict)
    saga_links_by_canonical_work: Dict[int, List[BookWorkSaga]] = field(default_factory=dict)
    saga_links_by_saga: Dict[int, List[Tuple[int, BookWorkSaga]]] = field(default_factory=dict)
    # Stato ESCLUSIVO dell'utente collegato (zero dati di altri utenti!)
    read_canonical_work_ids: Set[int] = field(default_factory=set)
    tracking_by_canonical_work: Dict[int, UserBookTracking] = field(default_factory=dict)

    def resolve_work_id(self, work_id: int) -> int:
        return self.canonical_id_map.get(work_id, work_id)

    def evaluate_work_eligibility(self, work_id: int) -> Tuple[bool, Optional[UserBookTracking]]:
        """
        Regola Sezione A:
        - Escluso il libro aperto (`canonical_open_work.id`)
        - Escluso qualsiasi libro letto almeno una volta (`read_canonical_work_ids`)
        - Se presente in libreria dell'utente: ammesso SOLO se `status == 'to_read'`
        - Se non presente in libreria: ammesso.
        """
        cid = self.resolve_work_id(work_id)
        if cid == self.canonical_open_work.id:
            return False, None
        if cid in self.read_canonical_work_ids:
            return False, None
        tr = self.tracking_by_canonical_work.get(cid)
        if tr is not None:
            if tr.status == "to_read":
                return True, tr
            return False, None
        return True, None


def normalize_authors_set(authors: Sequence[object]) -> Set[str]:
    out: Set[str] = set()
    for a in authors or []:
        norm = author_family_group_key(str(a)) or normalize_author_canonical_key(str(a), 180)
        if norm and norm not in ("autor", "author", "unknown", "anonimo", "anonymous", "aa vv"):
            out.add(norm)
    return out


def normalize_genres_set(genres: Optional[str]) -> Set[str]:
    if not genres:
        return set()
    parts = re.split(r"[,;/|]+", genres)
    out: Set[str] = set()
    for part in parts:
        norm = normalize_book_text(part, 80)
        if len(norm) >= 2:
            out.add(norm)
    return out


def format_saga_position(link: BookWorkSaga) -> Optional[str]:
    if link.position_label and link.position_label.strip():
        return link.position_label.strip()
    if link.position is None:
        return None
    dec = Decimal(link.position).normalize()
    text_val = format(dec, "f")
    if "." in text_val:
        text_val = text_val.rstrip("0").rstrip(".")
    return text_val


def pick_edition_for_recommendation(
    editions: Sequence[BookEdition],
    user_tracking: Optional[UserBookTracking],
    editions_by_id: Dict[int, BookEdition],
) -> Optional[BookEdition]:
    """Per libri in libreria usa l'edizione scelta dall'utente; altrimenti preferisce quella italiana."""
    if user_tracking is not None and user_tracking.edition_id is not None:
        chosen = editions_by_id.get(user_tracking.edition_id)
        if chosen is not None:
            return chosen
    if not editions:
        return None
    for ed in editions:
        if ed.is_default_italian:
            return ed
    for ed in editions:
        if (ed.language or "").lower().startswith("it"):
            return ed
    return editions[0]


def build_local_work_rec_item(
    work: BookWork,
    snap: CatalogEligibilitySnapshot,
    *,
    reason_code: str,
    reason_label: str,
    user_tracking: Optional[UserBookTracking],
    source: str = "vita_catalog",
    saga_name: Optional[str] = None,
    saga_position: Optional[str] = None,
    big_book_id: Optional[int] = None,
) -> BookWorkRecommendationItem:
    eds = snap.editions_by_canonical_work.get(work.id, [])
    rep = pick_edition_for_recommendation(eds, user_tracking, snap.editions_by_id)
    cover_url, cover_src = resolve_book_cover(
        custom_poster_path=user_tracking.custom_poster_path if user_tracking else None,
        edition_cover_url=rep.cover_url if rep else None,
        edition_cover_source=rep.cover_source if rep else None,
        edition_openlibrary_cover_id=rep.openlibrary_cover_id if rep else None,
        edition_openlibrary_edition_key=rep.openlibrary_edition_key if rep else None,
        work_default_cover_url=work.default_cover_url,
        work_cover_source=work.cover_source,
        edition_google_books_id=rep.google_books_id if rep else None,
    )
    in_lib = user_tracking is not None
    return BookWorkRecommendationItem(
        item_key=f"work:{work.id}",
        title=work.canonical_title,
        authors=[str(a) for a in (work.authors or []) if str(a).strip()],
        published_year=work.first_published_year or (rep.published_year if rep else None),
        genres=work.genres,
        isbn_13=rep.isbn_13 if rep else None,
        cover_url=cover_url,
        cover_source=cover_src,
        language=rep.language if rep else None,
        format=rep.format if rep else None,
        page_count=rep.page_count if rep else None,
        reason_code=reason_code,
        reason_label=reason_label,
        saga_name=saga_name,
        saga_position=saga_position,
        source=source,
        source_url=rep.source_url if rep else None,
        big_book_id=big_book_id or work.big_book_id,
        in_user_library=in_lib,
        user_status=user_tracking.status if in_lib and user_tracking else None,
        in_library_badge=IN_LIBRARY_BADGE if in_lib else None,
        show_add_button=not in_lib,
        open_work_id=work.id,
        edition_id=rep.id if rep else None,
        action_mode="open_work",
    )


def load_catalog_and_user_eligibility_sync(
    db: Session,
    *,
    user_id: int,
    open_work_id: int,
    synthetic_open_work: Optional[BookWork] = None,
) -> CatalogEligibilitySnapshot:
    """
    Carica l'intero snapshot in SOLA LETTURA con 6 query SQL fisse O(1) (indipendenti da 3 vs 25+ libri):
    1) `book_works`, 2) `book_editions`, 3) `book_sagas`, 4) `book_work_sagas`,
    5) `user_book_tracking` del solo `user_id`, 6) `book_user_logs` del solo `user_id`.
    Supporta anche `synthetic_open_work` per i consigliati in anteprima (0 scritture DB).
    """
    all_works = list(db.execute(select(BookWork)).scalars().all())
    works_by_id: Dict[int, BookWork] = {w.id: w for w in all_works}
    if synthetic_open_work is None and open_work_id not in works_by_id:
        raise HTTPException(status_code=404, detail="Opera non trovata.")

    canonical_id_map: Dict[int, int] = {}
    for w in all_works:
        cur = w
        seen: Set[int] = set()
        while cur.merged_into_work_id is not None and cur.id not in seen:
            seen.add(cur.id)
            nxt = works_by_id.get(cur.merged_into_work_id)
            if nxt is None:
                break
            cur = nxt
        canonical_id_map[w.id] = cur.id

    canonical_open = synthetic_open_work if synthetic_open_work is not None else works_by_id[canonical_id_map[open_work_id]]
    active_works_by_id = {w.id: w for w in all_works if w.merged_into_work_id is None}

    all_editions = list(db.execute(select(BookEdition)).scalars().all())
    editions_by_canonical_work: Dict[int, List[BookEdition]] = {}
    editions_by_id: Dict[int, BookEdition] = {}
    for ed in all_editions:
        editions_by_id[ed.id] = ed
        cid = canonical_id_map.get(ed.work_id, ed.work_id)
        editions_by_canonical_work.setdefault(cid, []).append(ed)

    all_sagas = list(db.execute(select(BookSaga)).scalars().all())
    sagas_by_id = {s.id: s for s in all_sagas}

    all_saga_links = list(db.execute(select(BookWorkSaga)).scalars().all())
    saga_links_by_canonical_work: Dict[int, List[BookWorkSaga]] = {}
    saga_links_by_saga: Dict[int, List[Tuple[int, BookWorkSaga]]] = {}
    for sl in all_saga_links:
        cid = canonical_id_map.get(sl.work_id, sl.work_id)
        saga_links_by_canonical_work.setdefault(cid, []).append(sl)
        saga_links_by_saga.setdefault(sl.saga_id, []).append((cid, sl))

    user_trackings = list(
        db.execute(
            select(UserBookTracking).where(
                UserBookTracking.user_id == user_id,
                UserBookTracking.work_id.is_not(None),
            )
        ).scalars().all()
    )
    tracking_by_canonical_work: Dict[int, UserBookTracking] = {}
    for tr in user_trackings:
        if tr.work_id is None:
            continue
        cid = canonical_id_map.get(tr.work_id, tr.work_id)
        prev = tracking_by_canonical_work.get(cid)
        if prev is None or _STATUS_EXCLUSION_RANK.get(tr.status, 0) > _STATUS_EXCLUSION_RANK.get(prev.status, 0):
            tracking_by_canonical_work[cid] = tr

    user_log_work_ids = db.execute(
        select(UserBookLog.work_id).where(
            UserBookLog.user_id == user_id,
            UserBookLog.work_id.is_not(None),
        )
    ).scalars().all()
    read_canonical_work_ids = {
        canonical_id_map.get(int(wid), int(wid))
        for wid in user_log_work_ids
        if wid is not None
    }

    return CatalogEligibilitySnapshot(
        canonical_open_work=canonical_open,
        works_by_id=works_by_id,
        active_works_by_id=active_works_by_id,
        canonical_id_map=canonical_id_map,
        editions_by_canonical_work=editions_by_canonical_work,
        editions_by_id=editions_by_id,
        sagas_by_id=sagas_by_id,
        saga_links_by_canonical_work=saga_links_by_canonical_work,
        saga_links_by_saga=saga_links_by_saga,
        read_canonical_work_ids=read_canonical_work_ids,
        tracking_by_canonical_work=tracking_by_canonical_work,
    )


def find_local_work_by_meta(
    snap: CatalogEligibilitySnapshot,
    *,
    big_book_id: Optional[int] = None,
    isbn_13: Optional[str] = None,
    title: Optional[str] = None,
    authors: Sequence[str] = (),
) -> Optional[BookWork]:
    """Collega un libro esterno a un'Opera attiva in Vita senza creare nuove righe."""
    if big_book_id is not None:
        for w in snap.active_works_by_id.values():
            if w.big_book_id == big_book_id:
                return w
    if isbn_13:
        for cid, eds in snap.editions_by_canonical_work.items():
            if any(ed.isbn_13 == isbn_13 for ed in eds):
                return snap.active_works_by_id.get(cid)
    norm_t = normalize_book_text(title, 300)
    prim_a = extract_primary_author_norm(authors, 200)
    if norm_t and prim_a:
        for w in snap.active_works_by_id.values():
            if w.normalized_title == norm_t and w.primary_author_norm == prim_a:
                return w
    return None
