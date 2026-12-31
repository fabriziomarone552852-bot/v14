"""
Servizio transazionale di inserimento Opera + Edizione + Tracking utente (v15.10.0 Blocco 2A).

Regole garantite:
- Riuso deterministico su ISBN-13 o ID fonte identici -> MAI 500 per UNIQUE.
- Conflitto ISBN -> Opera A vs ID fonte -> Opera B: NON unisce nulla, usa Opera A (ISBN)
  e crea una proposta Admin `isbn_source_id_conflict`.
- Stesso Titolo + Autore senza ISBN/ID: MAI unione automatica (409 con candidate; con
  `force_new_work=True` crea nuova Opera + proposta Admin `same_title_author`).
- Concorrenza multi-utente: `KeyedAsyncLocks` + `pg_advisory_xact_lock` + `SAVEPOINT`.
"""
from __future__ import annotations

from typing import Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.concurrency import KeyedAsyncLocks, run_with_db_in_thread
from backend.domains.trackers.book_cover_utils import resolve_book_cover
from backend.domains.trackers.book_ingest_repository import (
    acquire_pg_advisory_lock,
    create_edition_from_external,
    create_work_from_external,
    ensure_merge_proposal_sync,
    find_edition_by_source_id,
    find_same_title_author_works,
    resolve_active_work_db,
    upsert_user_tracking_sync,
)
from backend.domains.trackers.book_text_utils import (
    extract_primary_author_norm,
    normalize_book_text,
    normalize_isbn_pair,
    parse_isbn_query,
)
from backend.domains.trackers.book_work_models import BookEdition, BookWork
from backend.domains.trackers.book_work_schemas import (
    BookCandidateWorkSummary,
    BookWorkAddRequest,
    BookWorkExternalInput,
    BookWorkIngestResponse,
    BookWorkManualCreateRequest,
)
from backend.domains.users.models import User

_work_ingest_locks: KeyedAsyncLocks[str] = KeyedAsyncLocks()


def _validate_optional_isbns(
    isbn_13: Optional[str],
    isbn_10: Optional[str],
) -> Tuple[Optional[str], Optional[str]]:
    for raw, label in ((isbn_13, "ISBN-13"), (isbn_10, "ISBN-10")):
        if raw and raw.strip():
            chk = parse_isbn_query(raw)
            if not chk.valid:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=chk.error or f"{label} non valido: controlla la cifra finale.",
                )
    return normalize_isbn_pair(isbn_13, isbn_10)


def _compute_ingest_lock_key(payload: BookWorkAddRequest, valid_isbn_13: Optional[str]) -> str:
    if payload.existing_edition_id is not None:
        return f"ed:{payload.existing_edition_id}"
    if valid_isbn_13:
        return f"isbn13:{valid_isbn_13}"
    ext = payload.external_data
    if ext is not None:
        if ext.google_books_id and ext.google_books_id.strip():
            return f"gb:{ext.google_books_id.strip()}"
        if ext.apple_track_id and ext.apple_track_id.strip():
            return f"apple:{ext.apple_track_id.strip()}"
        if ext.openlibrary_edition_key and ext.openlibrary_edition_key.strip():
            return f"oled:{ext.openlibrary_edition_key.strip()}"
        if ext.openlibrary_work_id and ext.openlibrary_work_id.strip():
            return f"olw:{ext.openlibrary_work_id.strip()}"
        t = normalize_book_text(ext.title, 120)
        a = extract_primary_author_norm(ext.authors, 80) or ""
        return f"ta:{t}|{a}"
    if payload.existing_work_id is not None:
        return f"work:{payload.existing_work_id}"
    return "invalid"


def _ingest_book_work_sync(
    db: Session,
    current_user_id: int,
    payload: BookWorkAddRequest,
    lock_key: str,
    valid_10: Optional[str],
    valid_13: Optional[str],
) -> BookWorkIngestResponse:
    acquire_pg_advisory_lock(db, lock_key)

    work: Optional[BookWork] = None
    edition: Optional[BookEdition] = None
    reused_work = False
    reused_edition = False
    proposal_created = False
    proposal_reason: Optional[str] = None

    if payload.existing_edition_id is not None:
        edition = db.get(BookEdition, payload.existing_edition_id)
        if edition is None:
            raise HTTPException(status_code=404, detail="Edizione non trovata nel catalogo.")
        work = resolve_active_work_db(db, edition.work_id)
        reused_work = True
        reused_edition = True

    ext = payload.external_data
    if edition is None and ext is not None:
        ed_by_isbn = (
            db.execute(select(BookEdition).where(BookEdition.isbn_13 == valid_13)).scalar_one_or_none()
            if valid_13
            else None
        )
        ed_by_source = find_edition_by_source_id(db, ext)

        if ed_by_isbn is not None and ed_by_source is not None:
            w_isbn = resolve_active_work_db(db, ed_by_isbn.work_id)
            w_src = resolve_active_work_db(db, ed_by_source.work_id)
            if w_isbn is not None and w_src is not None and w_isbn.id != w_src.id:
                work = w_isbn
                edition = ed_by_isbn
                reused_work = True
                reused_edition = True
                proposal_created = ensure_merge_proposal_sync(
                    db, w_isbn.id, w_src.id, "isbn_source_id_conflict"
                )
                proposal_reason = "isbn_source_id_conflict"
            else:
                work = w_isbn or w_src
                edition = ed_by_isbn
                reused_work = True
                reused_edition = True
        elif ed_by_isbn is not None:
            work = resolve_active_work_db(db, ed_by_isbn.work_id)
            edition = ed_by_isbn
            reused_work = True
            reused_edition = True
        elif ed_by_source is not None:
            work = resolve_active_work_db(db, ed_by_source.work_id)
            edition = ed_by_source
            reused_work = True
            reused_edition = True

        if work is None:
            norm_title = normalize_book_text(ext.title, 300)
            primary_author_norm = extract_primary_author_norm(ext.authors, 200)

            if payload.existing_work_id is not None:
                work = resolve_active_work_db(db, payload.existing_work_id)
                if work is None:
                    raise HTTPException(status_code=404, detail="Opera selezionata non trovata.")
                reused_work = True
            elif ext.openlibrary_work_id and ext.openlibrary_work_id.strip():
                by_olw = db.execute(
                    select(BookWork).where(BookWork.openlibrary_work_id == ext.openlibrary_work_id.strip())
                ).scalar_one_or_none()
                if by_olw is not None:
                    work = resolve_active_work_db(db, by_olw.id)
                    reused_work = True

            if work is None:
                same_ta_works = find_same_title_author_works(db, norm_title, primary_author_norm)
                if same_ta_works and not payload.force_new_work:
                    candidates = [
                        BookCandidateWorkSummary(
                            work_id=w.id,
                            canonical_title=w.canonical_title,
                            authors=[str(a) for a in (w.authors or [])],
                            first_published_year=w.first_published_year,
                            cover_url=w.default_cover_url,
                        ).model_dump()
                        for w in same_ta_works
                    ]
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail={
                            "code": "CANDIDATE_WORKS_FOUND",
                            "message": (
                                "Esiste già un'Opera in Vita con lo stesso titolo e autore. "
                                "Scegli se aggiungerlo a quell'Opera oppure creare un libro diverso."
                            ),
                            "candidates": candidates,
                        },
                    )
                try:
                    with db.begin_nested():
                        work = create_work_from_external(
                            db, current_user_id, ext, norm_title, primary_author_norm
                        )
                except IntegrityError:
                    if ext.openlibrary_work_id:
                        by_olw = db.execute(
                            select(BookWork).where(
                                BookWork.openlibrary_work_id == ext.openlibrary_work_id.strip()
                            )
                        ).scalar_one_or_none()
                        if by_olw is not None:
                            work = resolve_active_work_db(db, by_olw.id)
                            reused_work = True
                    if work is None:
                        raise

                if same_ta_works and payload.force_new_work and work is not None:
                    for cand_w in same_ta_works:
                        if ensure_merge_proposal_sync(db, cand_w.id, work.id, "same_title_author"):
                            proposal_created = True
                            proposal_reason = "same_title_author"

        if edition is None and work is not None:
            try:
                with db.begin_nested():
                    edition = create_edition_from_external(
                        db, current_user_id, work.id, ext, valid_10, valid_13
                    )
            except IntegrityError:
                winner = (
                    db.execute(select(BookEdition).where(BookEdition.isbn_13 == valid_13)).scalar_one_or_none()
                    if valid_13
                    else None
                ) or find_edition_by_source_id(db, ext)
                if winner is None:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Edizione già creata in parallelo: riprova l'operazione.",
                    )
                edition = winner
                winner_work = resolve_active_work_db(db, winner.work_id)
                if winner_work is not None:
                    work = winner_work
                reused_work = True
                reused_edition = True

    if work is None and payload.existing_work_id is not None:
        work = resolve_active_work_db(db, payload.existing_work_id)
        if work is None:
            raise HTTPException(status_code=404, detail="Opera non trovata nel catalogo.")
        reused_work = True
        if edition is None:
            edition = db.execute(
                select(BookEdition).where(BookEdition.work_id == work.id).limit(1)
            ).scalar_one_or_none()
            reused_edition = edition is not None

    if work is None:
        raise HTTPException(status_code=400, detail="Specificare existing_work_id, existing_edition_id o external_data.")

    tracking, prev_reads_count = upsert_user_tracking_sync(db, current_user_id, work, edition, payload)
    db.commit()

    resolved_cover, resolved_src = resolve_book_cover(
        custom_poster_path=tracking.custom_poster_path,
        edition_cover_url=edition.cover_url if edition else None,
        edition_cover_source=edition.cover_source if edition else None,
        edition_openlibrary_cover_id=edition.openlibrary_cover_id if edition else None,
        edition_openlibrary_edition_key=edition.openlibrary_edition_key if edition else None,
        work_default_cover_url=work.default_cover_url,
        work_cover_source=work.cover_source,
        edition_google_books_id=edition.google_books_id if edition else None,
    )

    return BookWorkIngestResponse(
        work_id=work.id,
        edition_id=edition.id if edition else None,
        tracking_id=tracking.id,
        canonical_title=work.canonical_title,
        authors=[str(a) for a in (work.authors or [])],
        status=tracking.status,
        preferred_format=tracking.preferred_format,
        isbn_13=edition.isbn_13 if edition else None,
        isbn_10=edition.isbn_10 if edition else None,
        resolved_cover_url=resolved_cover,
        resolved_cover_source=resolved_src,
        reused_existing_work=reused_work,
        reused_existing_edition=reused_edition,
        merge_proposal_created=proposal_created,
        merge_proposal_reason=proposal_reason,
        current_cycle_number=int(tracking.current_cycle_number or 1),
        previously_read=prev_reads_count > 0,
        previous_reads_count=prev_reads_count,
        previously_read_notice="Hai già letto questo libro" if prev_reads_count > 0 else None,
    )


async def add_book_work(
    db: Optional[Session],
    current_user: User,
    payload: BookWorkAddRequest,
) -> BookWorkIngestResponse:
    if (
        payload.existing_work_id is None
        and payload.existing_edition_id is None
        and payload.external_data is None
    ):
        raise HTTPException(
            status_code=400,
            detail="Specificare existing_work_id, existing_edition_id o external_data.",
        )

    valid_10: Optional[str] = None
    valid_13: Optional[str] = None
    if payload.external_data is not None:
        valid_10, valid_13 = _validate_optional_isbns(
            payload.external_data.isbn_13,
            payload.external_data.isbn_10,
        )

    lock_key = _compute_ingest_lock_key(payload, valid_13)
    async with _work_ingest_locks.acquire(lock_key):
        res = await run_with_db_in_thread(
            _ingest_book_work_sync,
            current_user.id,
            payload,
            lock_key,
            valid_10,
            valid_13,
            db=db,
        )
    # Completamento dati mancanti in sottofondo (0 ms aggiunti alla risposta; saltato su inserimenti manuali)
    if db is None and not (payload.external_data is not None and (payload.external_data.source or "").lower() == "manual"):
        from backend.domains.trackers.book_enrichment_service import schedule_book_work_enrichment

        schedule_book_work_enrichment(res.work_id)
    return res


async def create_manual_book_work(
    db: Optional[Session],
    current_user: User,
    payload: BookWorkManualCreateRequest,
) -> BookWorkIngestResponse:
    ext = BookWorkExternalInput(
        source="manual",
        title=payload.title,
        subtitle=payload.subtitle,
        authors=payload.authors,
        overview=payload.overview,
        publisher=payload.publisher,
        published_date=payload.published_date,
        published_year=payload.published_year,
        page_count=payload.page_count,
        audio_duration_minutes=payload.audio_duration_minutes,
        isbn_10=payload.isbn_10,
        isbn_13=payload.isbn_13,
        language=payload.language,
        genres=payload.genres,
        format=payload.format,
        binding_detail=payload.binding_detail,
        cover_url=payload.cover_url,
    )
    req = BookWorkAddRequest(
        existing_work_id=payload.existing_work_id,
        force_new_work=payload.force_new_work,
        external_data=ext,
        status=payload.status,
        preferred_format=payload.format,
    )
    return await add_book_work(db, current_user, req)
