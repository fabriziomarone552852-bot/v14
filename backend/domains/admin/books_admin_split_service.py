"""
Separazione edizioni in nuova Opera e relativa anteprima con soli conteggi (v15.10.0 Blocco 2B).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.domains.admin.books_admin_merge_service import (
    acquire_ordered_work_locks,
    build_work_brief,
)
from backend.domains.admin.books_admin_schemas import (
    AdminBookImpactCounts,
    AdminBookMergeActionResponse,
    AdminBookSplitPreviewResponse,
)
from backend.domains.trackers.book_models import (
    UserBookLog,
    UserBookReadingSession,
    UserBookTracking,
)
from backend.domains.trackers.book_saga_models import BookWorkMergeLedger
from backend.domains.trackers.book_text_utils import (
    extract_primary_author_norm,
    normalize_book_text,
    utf8_safe_truncate,
)
from backend.domains.trackers.book_work_models import (
    BookAbandonedAttempt,
    BookEdition,
    BookWork,
)
from backend.domains.trackers.media_ownership_models import UserMediaOwnership


def _validate_split_request(
    db: Session,
    source_work_id: int,
    edition_ids: Sequence[int],
) -> Tuple[BookWork, List[BookEdition], int]:
    src = db.get(BookWork, source_work_id)
    if src is None:
        raise HTTPException(status_code=404, detail="Opera sorgente non trovata.")
    if src.merged_into_work_id is not None:
        raise HTTPException(status_code=409, detail="Impossibile separare edizioni da un'Opera già unita.")
    unique_ids = sorted({int(e) for e in edition_ids})
    all_eds = list(db.execute(select(BookEdition).where(BookEdition.work_id == source_work_id)).scalars().all())
    by_id = {e.id: e for e in all_eds}
    chosen = [by_id[eid] for eid in unique_ids if eid in by_id]
    if len(chosen) != len(unique_ids):
        raise HTTPException(status_code=404, detail="Una o più edizioni non appartengono all'Opera indicata.")
    remaining = len(all_eds) - len(chosen)
    if remaining < 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Deve rimanere almeno un'edizione nell'Opera originale.",
        )
    return src, chosen, remaining


def preview_split_editions(
    db: Session,
    source_work_id: int,
    edition_ids: Sequence[int],
) -> AdminBookSplitPreviewResponse:
    """Anteprima in sola lettura di una separazione edizioni: SOLO conteggi aggregati."""
    src, chosen, remaining = _validate_split_request(db, source_work_id, edition_ids)
    ed_ids = [e.id for e in chosen]
    tr_users = set(
        db.execute(
            select(UserBookTracking.user_id).where(
                UserBookTracking.work_id == source_work_id,
                UserBookTracking.edition_id.in_(ed_ids),
            )
        ).scalars().all()
    )
    counts = AdminBookImpactCounts(
        editions_count=len(ed_ids),
        users_affected=len(tr_users),
        logs_count=int(
            db.scalar(
                select(func.count(UserBookLog.id)).where(
                    UserBookLog.work_id == source_work_id, UserBookLog.edition_id.in_(ed_ids)
                )
            )
            or 0
        ),
        sessions_count=int(
            db.scalar(
                select(func.count(UserBookReadingSession.id)).where(
                    UserBookReadingSession.work_id == source_work_id,
                    UserBookReadingSession.edition_id.in_(ed_ids),
                )
            )
            or 0
        ),
        abandoned_attempts_count=int(
            db.scalar(
                select(func.count(BookAbandonedAttempt.id)).where(
                    BookAbandonedAttempt.work_id == source_work_id,
                    BookAbandonedAttempt.edition_id.in_(ed_ids),
                )
            )
            or 0
        ),
        ownerships_count=int(
            db.scalar(
                select(func.count(UserMediaOwnership.id)).where(
                    UserMediaOwnership.media_type == "book",
                    UserMediaOwnership.book_work_id == source_work_id,
                    UserMediaOwnership.book_edition_id.in_(ed_ids),
                )
            )
            or 0
        ),
    )
    return AdminBookSplitPreviewResponse(
        source_work=build_work_brief(db, src),
        edition_ids=ed_ids,
        remaining_editions_count=remaining,
        counts=counts,
    )


def split_book_editions(
    db: Session,
    *,
    source_work_id: int,
    edition_ids: Sequence[int],
    admin_user_id: int,
    new_canonical_title: Optional[str] = None,
) -> AdminBookMergeActionResponse:
    """Separa una o più edizioni in una nuova Opera in un'unica transazione reversibile."""
    with acquire_ordered_work_locks(db, [source_work_id]):
        src, chosen, _ = _validate_split_request(db, source_work_id, edition_ids)
        ed_ids = [e.id for e in chosen]
        lead = chosen[0]
        now_utc = datetime.now(timezone.utc)

        title = (
            utf8_safe_truncate((new_canonical_title or lead.title or src.canonical_title).strip(), 300)
            or src.canonical_title
        )
        authors = lead.authors if lead.authors else list(src.authors or [])
        authors_text = (
            utf8_safe_truncate(", ".join(str(a) for a in authors if str(a).strip()), 500)
            if authors
            else None
        )
        primary_author_norm = extract_primary_author_norm([str(a) for a in authors], 200)

        try:
            new_work = BookWork(
                canonical_title=title,
                subtitle=lead.subtitle,
                normalized_title=normalize_book_text(title, 300) or "senza titolo",
                authors=list(authors),
                authors_text=authors_text,
                primary_author_norm=primary_author_norm,
                genres=src.genres,
                first_published_year=lead.published_year or src.first_published_year,
                default_cover_url=lead.cover_url if lead.cover_source != "google_books" else None,
                cover_source=lead.cover_source if lead.cover_source != "google_books" else None,
                created_by_user_id=admin_user_id,
                created_at=now_utc,
            )
            db.add(new_work)
            db.flush()

            snapshot: Dict[str, Any] = {
                "source_work_id": source_work_id,
                "target_work_id": new_work.id,
                "moved_edition_ids": ed_ids,
                "moved_tracking_ids": [],
                "moved_logs": [],
                "moved_sessions": [],
                "moved_abandoned": [],
                "moved_ownership_ids": [],
            }

            for ed in chosen:
                ed.work_id = new_work.id

            tr_users: Set[int] = set()
            for tr in (
                db.execute(
                    select(UserBookTracking).where(
                        UserBookTracking.work_id == source_work_id,
                        UserBookTracking.edition_id.in_(ed_ids),
                    )
                )
                .scalars()
                .all()
            ):
                snapshot["moved_tracking_ids"].append(
                    {"id": tr.id, "user_id": tr.user_id, "old_cycle": int(tr.current_cycle_number or 1)}
                )
                tr.work_id = new_work.id
                tr_users.add(tr.user_id)

            for lg in (
                db.execute(
                    select(UserBookLog).where(
                        UserBookLog.work_id == source_work_id,
                        UserBookLog.edition_id.in_(ed_ids),
                    )
                )
                .scalars()
                .all()
            ):
                snapshot["moved_logs"].append(
                    {"id": lg.id, "user_id": lg.user_id, "old_cycle": int(lg.cycle_number or 1)}
                )
                lg.work_id = new_work.id

            for sess in (
                db.execute(
                    select(UserBookReadingSession).where(
                        UserBookReadingSession.work_id == source_work_id,
                        UserBookReadingSession.edition_id.in_(ed_ids),
                    )
                )
                .scalars()
                .all()
            ):
                snapshot["moved_sessions"].append(
                    {"id": sess.id, "user_id": sess.user_id, "old_cycle": int(sess.cycle_number or 1)}
                )
                sess.work_id = new_work.id

            for ab in (
                db.execute(
                    select(BookAbandonedAttempt).where(
                        BookAbandonedAttempt.work_id == source_work_id,
                        BookAbandonedAttempt.edition_id.in_(ed_ids),
                    )
                )
                .scalars()
                .all()
            ):
                snapshot["moved_abandoned"].append(
                    {"id": ab.id, "user_id": ab.user_id, "old_cycle": int(ab.cycle_number or 1)}
                )
                ab.work_id = new_work.id

            for own in (
                db.execute(
                    select(UserMediaOwnership).where(
                        UserMediaOwnership.media_type == "book",
                        UserMediaOwnership.book_work_id == source_work_id,
                        UserMediaOwnership.book_edition_id.in_(ed_ids),
                    )
                )
                .scalars()
                .all()
            ):
                snapshot["moved_ownership_ids"].append({"id": own.id, "user_id": own.user_id})
                own.book_work_id = new_work.id

            ledger = BookWorkMergeLedger(
                operation_type="split_edition",
                target_work_id=new_work.id,
                source_work_id=source_work_id,
                affected_edition_ids=ed_ids,
                reversal_snapshot=snapshot,
                performed_by_user_id=admin_user_id,
                performed_at=now_utc,
            )
            db.add(ledger)
            db.flush()
            db.commit()
        except Exception:
            db.rollback()
            raise

        counts = AdminBookImpactCounts(
            editions_count=len(ed_ids),
            users_affected=len(tr_users),
            logs_count=len(snapshot["moved_logs"]),
            sessions_count=len(snapshot["moved_sessions"]),
            abandoned_attempts_count=len(snapshot["moved_abandoned"]),
            ownerships_count=len(snapshot["moved_ownership_ids"]),
        )
        return AdminBookMergeActionResponse(
            ledger_id=ledger.id,
            operation_type="split_edition",
            source_work_id=source_work_id,
            target_work_id=new_work.id,
            counts=counts,
        )
