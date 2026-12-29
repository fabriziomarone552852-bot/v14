"""Caricatori batch (O(1) query) per il contesto delle notifiche con campi proprietario/permessi."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional, Set, Tuple

from sqlalchemy import and_, desc, or_, select
from sqlalchemy.orm import Session

from backend.domains.users.models import User


@dataclass
class HydrationContextMaps:
    authors: Dict[int, Tuple[str, str | None]] = field(default_factory=dict)
    series: Dict[int, Tuple[str, int, int, Optional[str]]] = field(default_factory=dict)
    episodes: Dict[int, Tuple[str, int, int, int, Optional[str]]] = field(default_factory=dict)
    seasons: Dict[int, Tuple[str, int, int, int, Optional[str]]] = field(default_factory=dict)
    movies: Dict[int, Tuple[str, int, int, Optional[str]]] = field(default_factory=dict)
    # log_id -> (title, canonical_work_or_book_id, owner_id, visibility, cover_url, is_work_id)
    books: Dict[int, Tuple[str, int, int, Optional[str], Optional[str], bool]] = field(default_factory=dict)
    accepted_friend_pairs: Set[Tuple[int, int]] = field(default_factory=set)
    shopping_single_viewer: Optional[int] = None
    shopping_single: Dict[int, Tuple[str, bool]] = field(default_factory=dict)
    shopping_multi: Dict[int, Tuple[str, int, Optional[int], Optional[int]]] = field(default_factory=dict)
    shopping_memberships: Set[Tuple[int, int]] = field(default_factory=set)
    tasks: Dict[int, Tuple[str, str | None, int]] = field(default_factory=dict)
    events: Dict[int, Tuple[str, str | None, int]] = field(default_factory=dict)


def load_authors_map(db: Session, author_ids: Set[int]) -> Dict[int, Tuple[str, str | None]]:
    if not author_ids:
        return {}
    rows = db.execute(
        select(User.id, User.username, User.profile_picture_url).where(User.id.in_(author_ids))
    ).all()
    return {uid: (uname, avatar) for uid, uname, avatar in rows}


def load_review_contexts(
    db: Session,
    ctx: HydrationContextMaps,
    *,
    series_log_ids: Set[int],
    episode_log_ids: Set[int],
    season_log_ids: Set[int],
    movie_log_ids: Set[int],
    book_log_ids: Set[int],
    book_viewer_ids: Optional[Set[int]] = None,
) -> None:
    if series_log_ids:
        from backend.domains.trackers.models import TMDBSeries, UserSeriesLog

        rows = db.execute(
            select(
                UserSeriesLog.id,
                TMDBSeries.title,
                TMDBSeries.tmdb_id,
                UserSeriesLog.user_id,
                UserSeriesLog.review_visibility,
            )
            .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeriesLog.series_tmdb_id)
            .where(UserSeriesLog.id.in_(series_log_ids))
        ).all()
        ctx.series = {lid: (t, tid, oid, vis) for lid, t, tid, oid, vis in rows}

    if episode_log_ids:
        from backend.domains.trackers.models import TMDBEpisode, TMDBSeries, UserEpisodeLog

        rows = db.execute(
            select(
                UserEpisodeLog.id,
                UserEpisodeLog.episode_id,
                TMDBEpisode.season_number,
                TMDBEpisode.episode_number,
                TMDBSeries.title,
                TMDBSeries.tmdb_id,
                UserEpisodeLog.user_id,
                UserEpisodeLog.review_visibility,
            )
            .join(TMDBEpisode, TMDBEpisode.id == UserEpisodeLog.episode_id)
            .join(TMDBSeries, TMDBSeries.tmdb_id == TMDBEpisode.series_tmdb_id)
            .where(UserEpisodeLog.id.in_(episode_log_ids))
        ).all()
        for lid, ep_id, s_num, e_num, s_title, s_tmdb_id, oid, vis in rows:
            ctx.episodes[lid] = (f"S{s_num}E{e_num} di {s_title}", s_tmdb_id, ep_id, oid, vis)

    if season_log_ids:
        from backend.domains.trackers.models import TMDBSeries, UserSeasonLog

        rows = db.execute(
            select(
                UserSeasonLog.id,
                UserSeasonLog.season_number,
                TMDBSeries.title,
                TMDBSeries.tmdb_id,
                UserSeasonLog.user_id,
                UserSeasonLog.review_visibility,
            )
            .join(TMDBSeries, TMDBSeries.tmdb_id == UserSeasonLog.series_tmdb_id)
            .where(UserSeasonLog.id.in_(season_log_ids))
        ).all()
        for lid, s_num, s_title, s_tmdb_id, oid, vis in rows:
            s_label = "Episodi Speciali" if s_num == 0 else f"Stagione {s_num}"
            ctx.seasons[lid] = (f"{s_label} di {s_title}", s_tmdb_id, s_num, oid, vis)

    if movie_log_ids:
        from backend.domains.trackers.models import TMDBMovie, UserMovieLog

        rows = db.execute(
            select(
                UserMovieLog.id,
                TMDBMovie.title,
                TMDBMovie.tmdb_id,
                UserMovieLog.user_id,
                UserMovieLog.review_visibility,
            )
            .join(TMDBMovie, TMDBMovie.tmdb_id == UserMovieLog.movie_tmdb_id)
            .where(UserMovieLog.id.in_(movie_log_ids))
        ).all()
        ctx.movies = {lid: (t, tid, oid, vis) for lid, t, tid, oid, vis in rows}

    if book_log_ids:
        from backend.domains.social.models import Friendship
        from backend.domains.trackers.book_cover_utils import resolve_book_cover
        from backend.domains.trackers.book_models import BookCatalog, UserBookLog
        from backend.domains.trackers.book_work_models import BookEdition, BookWork

        rows = db.execute(
            select(
                UserBookLog.id,
                UserBookLog.work_id,
                UserBookLog.book_id,
                UserBookLog.user_id,
                UserBookLog.review_visibility,
                BookCatalog.title,
                BookCatalog.cover_url,
            )
            .outerjoin(BookCatalog, BookCatalog.id == UserBookLog.book_id)
            .where(UserBookLog.id.in_(book_log_ids))
        ).all()

        # Risolve in batch le Opere canoniche seguendo eventuali catene `merged_into_work_id`
        raw_work_ids: Set[int] = {int(r[1]) for r in rows if r[1] is not None}
        works_by_id: Dict[int, BookWork] = {}
        frontier = set(raw_work_ids)
        for _ in range(8):
            missing = frontier - set(works_by_id.keys())
            if not missing:
                break
            batch = db.execute(select(BookWork).where(BookWork.id.in_(missing))).scalars().all()
            next_frontier: Set[int] = set()
            for w in batch:
                works_by_id[w.id] = w
                if w.merged_into_work_id is not None:
                    next_frontier.add(int(w.merged_into_work_id))
            frontier = next_frontier

        def _resolve_canonical(wid: int) -> Optional[BookWork]:
            cur_id = wid
            seen: Set[int] = set()
            while cur_id in works_by_id and cur_id not in seen:
                seen.add(cur_id)
                w_obj = works_by_id[cur_id]
                if w_obj.merged_into_work_id is None:
                    return w_obj
                cur_id = int(w_obj.merged_into_work_id)
            return works_by_id.get(wid)

        canonical_work_ids: Set[int] = set()
        for r in rows:
            if r[1] is not None:
                cw = _resolve_canonical(int(r[1]))
                if cw is not None:
                    canonical_work_ids.add(cw.id)

        editions_by_work: Dict[int, BookEdition] = {}
        if canonical_work_ids:
            for ed in db.execute(
                select(BookEdition)
                .where(BookEdition.work_id.in_(canonical_work_ids))
                .order_by(desc(BookEdition.is_default_italian), BookEdition.id.asc())
            ).scalars().all():
                if ed.work_id not in editions_by_work:
                    editions_by_work[ed.work_id] = ed

        owner_ids: Set[int] = set()
        for lid, wid, bid, oid, vis, leg_title, leg_cov in rows:
            owner_ids.add(int(oid))
            if wid is not None:
                cw = _resolve_canonical(int(wid))
                if cw is None:
                    continue
                ed = editions_by_work.get(cw.id)
                use_work_default = bool(cw.default_cover_url)
                cov_url, _ = resolve_book_cover(
                    edition_cover_url=None if use_work_default else (ed.cover_url if ed else None),
                    edition_cover_source=None if use_work_default else (ed.cover_source if ed else None),
                    edition_openlibrary_cover_id=None if use_work_default else (ed.openlibrary_cover_id if ed else None),
                    edition_openlibrary_edition_key=None if use_work_default else (ed.openlibrary_edition_key if ed else None),
                    work_default_cover_url=cw.default_cover_url,
                    work_cover_source=cw.cover_source,
                    edition_google_books_id=ed.google_books_id if ed else None,
                )
                ctx.books[int(lid)] = (cw.canonical_title, cw.id, int(oid), vis, cov_url, True)
            elif bid is not None and leg_title is not None:
                ctx.books[int(lid)] = (str(leg_title), int(bid), int(oid), vis, leg_cov, False)

        # Carica in 1 sola query le amicizie accettate tra proprietari recensioni e destinatari/viewer
        viewers = {v for v in (book_viewer_ids or set()) if v is not None}
        if owner_ids and viewers:
            f_rows = db.execute(
                select(Friendship.requester_id, Friendship.addressee_id).where(
                    Friendship.status == "accepted",
                    or_(
                        and_(Friendship.requester_id.in_(owner_ids), Friendship.addressee_id.in_(viewers)),
                        and_(Friendship.addressee_id.in_(owner_ids), Friendship.requester_id.in_(viewers)),
                    ),
                )
            ).all()
            for r_id, a_id in f_rows:
                ctx.accepted_friend_pairs.add((int(r_id), int(a_id)))
                ctx.accepted_friend_pairs.add((int(a_id), int(r_id)))


def load_shopping_and_agenda_contexts(
    db: Session,
    ctx: HydrationContextMaps,
    *,
    shopping_list_ids: Set[int],
    shopping_viewer_ids: Set[int],
    task_ids: Set[int],
    event_ids: Set[int],
) -> None:
    if shopping_list_ids and shopping_viewer_ids:
        from backend.domains.shopping.models.groups import ShoppingGroup, ShoppingGroupMember
        from backend.domains.shopping.models.lists import ShoppingList

        single_viewer = next(iter(shopping_viewer_ids)) if len(shopping_viewer_ids) == 1 else None
        ctx.shopping_single_viewer = single_viewer

        if single_viewer is not None:
            rows = db.execute(
                select(
                    ShoppingList.id,
                    ShoppingList.name,
                    ShoppingList.owner_id,
                    ShoppingGroup.owner_id,
                    ShoppingGroupMember.id,
                )
                .outerjoin(
                    ShoppingGroup,
                    and_(
                        ShoppingGroup.id == ShoppingList.group_id,
                        ShoppingGroup.deleted_at.is_(None),
                    ),
                )
                .outerjoin(
                    ShoppingGroupMember,
                    and_(
                        ShoppingGroupMember.group_id == ShoppingGroup.id,
                        ShoppingGroupMember.user_id == single_viewer,
                        ShoppingGroupMember.removed_at.is_(None),
                    ),
                )
                .where(ShoppingList.id.in_(shopping_list_ids))
            ).all()
            for sid, name, list_oid, grp_oid, member_row_id in rows:
                allowed = (
                    list_oid == single_viewer
                    or grp_oid == single_viewer
                    or member_row_id is not None
                )
                ctx.shopping_single[sid] = (name, allowed)
        else:
            rows = db.execute(
                select(
                    ShoppingList.id,
                    ShoppingList.name,
                    ShoppingList.owner_id,
                    ShoppingList.group_id,
                    ShoppingGroup.owner_id,
                )
                .outerjoin(
                    ShoppingGroup,
                    and_(
                        ShoppingGroup.id == ShoppingList.group_id,
                        ShoppingGroup.deleted_at.is_(None),
                    ),
                )
                .where(ShoppingList.id.in_(shopping_list_ids))
            ).all()
            group_ids_needed: Set[int] = set()
            for sid, name, list_oid, grp_id, grp_oid in rows:
                ctx.shopping_multi[sid] = (name, list_oid, grp_id, grp_oid)
                if grp_id is not None and grp_oid is not None:
                    group_ids_needed.add(grp_id)
            if group_ids_needed:
                mem_rows = db.execute(
                    select(ShoppingGroupMember.group_id, ShoppingGroupMember.user_id).where(
                        ShoppingGroupMember.group_id.in_(group_ids_needed),
                        ShoppingGroupMember.user_id.in_(shopping_viewer_ids),
                        ShoppingGroupMember.removed_at.is_(None),
                    )
                ).all()
                ctx.shopping_memberships = {(gid, uid) for gid, uid in mem_rows}

    if task_ids:
        from backend.domains.tasks.models import Task

        rows = db.execute(
            select(Task.id, Task.titolo, Task.data_scadenza, Task.user_id).where(
                Task.id.in_(task_ids)
            )
        ).all()
        for tid, titolo, scad, owner_id in rows:
            ctx.tasks[tid] = (titolo, scad.strftime("%Y-%m-%d") if scad else None, owner_id)

    if event_ids:
        from backend.domains.events.models import Event

        rows = db.execute(
            select(Event.id, Event.titolo, Event.data_inizio, Event.user_id).where(
                Event.id.in_(event_ids)
            )
        ).all()
        for eid, titolo, inizio, owner_id in rows:
            ctx.events[eid] = (titolo, inizio.strftime("%Y-%m-%d") if inizio else None, owner_id)
