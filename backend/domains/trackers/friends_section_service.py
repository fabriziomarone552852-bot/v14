"""
Servizio di dominio unificato per la Sezione Amici (Blocco 4D — Film, Serie TV, Puntate e Libri).

Un solo punto di verità per:
- Calcolo delle medie (solo log con voto `rating > 0`, mai `0` per nessun voto, media delle medie
  per il riquadro "AMICI" così ogni amico pesa esattamente una volta).
- Formattazione stelle a mezzo punto + numero preciso italiano (es. `"4,2"`).
- Etichette di stato e conteggio visioni/letture reali (senza inventare visioni complete per le serie
  né contare gli abbandoni tra le letture dei libri).
- Mascheramento rigoroso delle recensioni `private` (solo voto/stato/conteggio; mai testo, tag,
  commenti, conteggio commenti o data) e assenza totale di `private_notes`.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
import math
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.domains.trackers.friends_section_queries import (
    ROME_TZ,
    FriendLogAggregateRow,
    RawTrackedFriend,
    get_accepted_friend_ids_sync,
    is_accepted_active_friend_sync,
    load_friend_logs_cursor_page_sync,
    load_log_aggregates_sql_sync,
    load_series_complete_watches_sql_sync,
    load_tracked_friends_sync,
    resolve_target_sync,
)
from backend.domains.trackers.friends_section_schemas import (
    FriendMediaCommentItem,
    FriendMediaDetailPageResponse,
    FriendMediaLogEntry,
    FriendMediaSummaryItem,
    FriendsMediaType,
    FriendsSectionSummaryResponse,
)
from backend.domains.trackers.schemas import TrackerReviewTagItem

_PRIVATE_PLACEHOLDER = "Recensione privata"

_STATUS_LABELS: Dict[str, Dict[str, str]] = {
    "movie": {"watched": "Visto", "to_watch": "Da vedere", "dropped": "Abbandonato"},
    "series": {
        "watching": "In corso",
        "completed": "Completata",
        "plan_to_watch": "Da iniziare",
        "on_hold": "In pausa",
        "dropped": "Abbandonata",
    },
    "episode": {"watched": "Vista"},
    "book": {
        "read": "Letto",
        "reading": "In lettura",
        "to_read": "Da leggere",
        "on_hold": "In pausa",
        "dropped": "Abbandonato",
    },
}


def round_to_half_star(stars: float) -> float:
    """Arrotonda una media in stelle (0..5) al mezzo punto coerente con `ratingUtils.ts`."""
    floor_val = math.floor(stars)
    frac = stars - floor_val
    if 0.25 <= frac <= 0.75:
        return float(floor_val + 0.5)
    if frac > 0.75:
        return float(floor_val + 1.0)
    return float(floor_val)


def format_italian_stars(stars: float) -> str:
    """Formatta il numero preciso a 1 decimale con virgola italiana (es. `4.2` -> `'4,2'`)."""
    return f"{stars:.1f}".replace(".", ",")


def _rating_metrics_from_10(
    avg_rating_10: Optional[float],
) -> Tuple[Optional[float], Optional[float], Optional[float], Optional[str]]:
    if avg_rating_10 is None or avg_rating_10 <= 0:
        return None, None, None, None
    exact_stars = float(avg_rating_10) / 2.0
    rounded_stars_1 = round(exact_stars, 1)
    return (
        round(float(avg_rating_10), 2),
        rounded_stars_1,
        round_to_half_star(exact_stars),
        format_italian_stars(rounded_stars_1),
    )


def _to_rome_date(dt: Optional[datetime]) -> Optional[date]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ROME_TZ).date()


def build_status_label(media_type: FriendsMediaType, raw_status: str) -> str:
    norm = (raw_status or "").strip().lower()
    return _STATUS_LABELS.get(media_type, {}).get(norm, raw_status or "")


def build_activity_label(
    media_type: FriendsMediaType,
    raw_status: str,
    activity_count: int,
) -> str:
    if activity_count > 0:
        if media_type == "movie":
            return "Visto 1 volta" if activity_count == 1 else f"Visto {activity_count} volte"
        if media_type in ("series", "episode"):
            return "Vista 1 volta" if activity_count == 1 else f"Vista {activity_count} volte"
        return "Letto 1 volta" if activity_count == 1 else f"Letto {activity_count} volte"
    return build_status_label(media_type, raw_status)


def _resolve_activity_count(
    media_type: FriendsMediaType,
    agg: Optional[FriendLogAggregateRow],
    series_complete_watches: Optional[int],
) -> int:
    if media_type == "series":
        return int(series_complete_watches or 0)
    return int(agg.logs_count) if agg is not None else 0


def _resolve_last_visible_date(
    media_type: FriendsMediaType,
    agg: Optional[FriendLogAggregateRow],
) -> Optional[date]:
    if agg is None:
        return None
    if media_type == "book":
        return agg.max_visible_rome_date
    return _to_rome_date(agg.max_visible_dt)


def _build_summary_item(
    media_type: FriendsMediaType,
    tf: RawTrackedFriend,
    agg: Optional[FriendLogAggregateRow],
    series_complete_watches: Optional[int],
) -> FriendMediaSummaryItem:
    act_count = _resolve_activity_count(media_type, agg, series_complete_watches)
    ratings_cnt = int(agg.ratings_count) if agg is not None else 0
    avg_10, avg_stars, half_stars, disp_stars = _rating_metrics_from_10(
        agg.avg_rating_10 if (agg is not None and ratings_cnt > 0) else None
    )
    return FriendMediaSummaryItem(
        friend_id=tf.user_id, friend_name=tf.username, friend_avatar=tf.avatar_url,
        status=tf.status, status_label=build_status_label(media_type, tf.status),
        activity_count=act_count, activity_label=build_activity_label(media_type, tf.status, act_count),
        ratings_count=ratings_cnt, average_rating=avg_10, average_stars=avg_stars,
        rounded_half_stars=half_stars, display_stars=disp_stars,
        last_visible_activity_date=_resolve_last_visible_date(media_type, agg),
        has_logs=bool(agg is not None and agg.logs_count > 0),
    )


def _serialize_log_entry(
    *,
    media_type: FriendsMediaType,
    log: Any,
    platform_name: Optional[str],
    tags_map: Dict[int, List[dict]],
    comments_map: Dict[int, List[dict]],
) -> FriendMediaLogEntry:
    vis = (getattr(log, "review_visibility", None) or "friends_only").strip().lower()
    is_private = vis == "private"
    raw_rating = getattr(log, "rating", None)
    valid_rating = float(raw_rating) if (raw_rating is not None and float(raw_rating) > 0) else None
    r_10, r_stars, r_half, r_disp = _rating_metrics_from_10(valid_rating)

    if is_private:
        # Privacy 4D: solo voto; mai testo, tag, commenti, conteggio commenti, data, piattaforma o formato.
        return FriendMediaLogEntry(
            log_id=int(log.id),
            friend_id=int(log.user_id),
            rating=r_10,
            stars=r_stars,
            rounded_half_stars=r_half,
            display_stars=r_disp,
            is_private=True,
            review_visibility="private",
            display_note=_PRIVATE_PLACEHOLDER,
        )

    act_date: Optional[date] = None
    act_year: Optional[int] = None
    act_precision: Optional[str] = None
    book_format: Optional[str] = None
    if media_type == "book":
        act_precision = (getattr(log, "finished_date_precision", None) or "day").strip().lower()
        if act_precision == "day":
            act_date = getattr(log, "finished_rome_date", None) or _to_rome_date(getattr(log, "finished_at", None))
            act_year = act_date.year if act_date is not None else getattr(log, "finished_year", None)
        elif act_precision == "year":
            act_date = None
            act_year = getattr(log, "finished_year", None)
        else:
            act_date = None
            act_year = None
        book_format = getattr(log, "reading_format", None)
    else:
        raw_dt = getattr(log, "watched_at", None)
        if raw_dt is None and media_type in ("movie", "series"):
            raw_dt = getattr(log, "updated_at", None) or getattr(log, "created_at", None)
        act_date = _to_rome_date(raw_dt)
        act_year = act_date.year if act_date is not None else None
        act_precision = "day" if act_date is not None else "unknown"

    raw_notes = getattr(log, "notes", None)
    cleaned_notes = raw_notes if (isinstance(raw_notes, str) and raw_notes.strip()) else None
    raw_tags = tags_map.get(int(log.id), [])
    raw_comments = comments_map.get(int(log.id), [])
    comment_items = [FriendMediaCommentItem(**c) for c in raw_comments]

    return FriendMediaLogEntry(
        log_id=int(log.id), friend_id=int(log.user_id),
        rating=r_10, stars=r_stars, rounded_half_stars=r_half, display_stars=r_disp,
        is_private=False, review_visibility=vis, notes=cleaned_notes, display_note=cleaned_notes,
        activity_date=act_date, activity_year=act_year, activity_date_precision=act_precision,
        platform_name=platform_name if media_type in ("movie", "episode") else None,
        format=book_format, tags=[TrackerReviewTagItem(**t) for t in raw_tags],
        comments=comment_items, comments_count=len(comment_items),
    )


def get_friends_section_summary_sync(
    db: Session,
    *,
    current_user_id: int,
    media_type: FriendsMediaType,
    target_id: int,
    limit: int = 50,
) -> FriendsSectionSummaryResponse:
    """Livello 1 unificato: 1 riga per amico accettato + media AMICI a peso uguale per amico."""
    canonical_id, redirected_from, ep_series_id = resolve_target_sync(db, media_type, target_id)
    if canonical_id is None:
        return FriendsSectionSummaryResponse(
            media_type=media_type,
            target_id=target_id,
            redirected_from_target_id=None,
        )

    friend_ids = get_accepted_friend_ids_sync(db, current_user_id)
    if not friend_ids:
        return FriendsSectionSummaryResponse(
            media_type=media_type,
            target_id=canonical_id,
            redirected_from_target_id=redirected_from,
        )

    tracked_friends = load_tracked_friends_sync(
        db,
        media_type=media_type,
        target_id=canonical_id,
        friend_ids=friend_ids,
        limit=limit,
        episode_series_tmdb_id=ep_series_id,
    )
    if not tracked_friends:
        return FriendsSectionSummaryResponse(
            media_type=media_type,
            target_id=canonical_id,
            redirected_from_target_id=redirected_from,
        )

    tracked_ids = [tf.user_id for tf in tracked_friends]
    agg_map = load_log_aggregates_sql_sync(
        db, media_type=media_type, target_id=canonical_id, user_ids=tracked_ids
    )
    series_watches_map: Dict[int, int] = (
        load_series_complete_watches_sql_sync(db, series_tmdb_id=canonical_id, user_ids=tracked_ids)
        if media_type == "series"
        else {}
    )

    items: List[FriendMediaSummaryItem] = []
    exact_friend_avgs_10: List[float] = []
    for tf in tracked_friends:
        agg = agg_map.get(tf.user_id)
        item = _build_summary_item(media_type, tf, agg, series_watches_map.get(tf.user_id))
        items.append(item)
        if agg is not None and agg.ratings_count > 0 and agg.avg_rating_10 is not None:
            exact_friend_avgs_10.append(float(agg.avg_rating_10))

    # Ordine deterministico: attività visibile più recente, poi presenza voti, conteggio, nome.
    items.sort(
        key=lambda it: (
            0 if it.last_visible_activity_date is not None else 1,
            -(it.last_visible_activity_date.toordinal()) if it.last_visible_activity_date else 0,
            0 if it.ratings_count > 0 else 1,
            -it.activity_count,
            it.friend_name.lower(),
            it.friend_id,
        )
    )

    box_avg_10 = (
        sum(exact_friend_avgs_10) / len(exact_friend_avgs_10)
        if exact_friend_avgs_10
        else None
    )
    f_avg_10, f_avg_stars, f_half, f_disp = _rating_metrics_from_10(box_avg_10)

    return FriendsSectionSummaryResponse(
        media_type=media_type,
        target_id=canonical_id,
        redirected_from_target_id=redirected_from,
        friends_count=len(items),
        rated_friends_count=len(exact_friend_avgs_10),
        friends_average_rating=f_avg_10,
        friends_average_stars=f_avg_stars,
        friends_rounded_half_stars=f_half,
        friends_display_stars=f_disp,
        friends=items,
    )


def get_friend_section_detail_sync(
    db: Session,
    *,
    current_user_id: int,
    media_type: FriendsMediaType,
    target_id: int,
    friend_id: int,
    cursor: Optional[str] = None,
    limit: int = 20,
    focus_log_id: Optional[int] = None,
) -> FriendMediaDetailPageResponse:
    """Livello 2 on-demand: dettaglio paginato a cursore di tutte le visioni/letture di un amico."""
    # Controllo amicizia PRIMA di accedere ai dati del titolo (zero leak su non-amici/SuperUser).
    friend_user = is_accepted_active_friend_sync(db, current_user_id, friend_id)
    if friend_user is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Puoi consultare solo le attività dei tuoi amici accettati.",
        )

    canonical_id, redirected_from, ep_series_id = resolve_target_sync(db, media_type, target_id)
    if canonical_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Titolo non trovato.")

    tracked = load_tracked_friends_sync(
        db,
        media_type=media_type,
        target_id=canonical_id,
        friend_ids=[friend_id],
        limit=1,
        episode_series_tmdb_id=ep_series_id,
    )
    if not tracked:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nessuna attività di questo amico su questo titolo.",
        )
    tf = tracked[0]
    agg_map = load_log_aggregates_sql_sync(
        db, media_type=media_type, target_id=canonical_id, user_ids=[friend_id]
    )
    agg = agg_map.get(friend_id)
    series_watches_map: Dict[int, int] = (
        load_series_complete_watches_sql_sync(db, series_tmdb_id=canonical_id, user_ids=[friend_id])
        if media_type == "series"
        else {}
    )
    summary_item = _build_summary_item(media_type, tf, agg, series_watches_map.get(friend_id))

    (
        page_rows,
        focused_row,
        next_cursor,
        has_more,
        cursor_reset,
        tags_map,
        comments_map,
    ) = load_friend_logs_cursor_page_sync(
        db,
        media_type=media_type,
        target_id=canonical_id,
        friend_id=friend_id,
        cursor=cursor,
        limit=limit,
        focus_log_id=focus_log_id,
    )

    entries = [
        _serialize_log_entry(
            media_type=media_type,
            log=lg,
            platform_name=plat,
            tags_map=tags_map,
            comments_map=comments_map,
        )
        for lg, plat, _ in page_rows
    ]
    focused_entry = (
        _serialize_log_entry(
            media_type=media_type,
            log=focused_row[0],
            platform_name=focused_row[1],
            tags_map=tags_map,
            comments_map=comments_map,
        )
        if focused_row is not None
        else None
    )

    return FriendMediaDetailPageResponse(
        media_type=media_type, target_id=canonical_id, redirected_from_target_id=redirected_from,
        friend_id=summary_item.friend_id, friend_name=summary_item.friend_name,
        friend_avatar=summary_item.friend_avatar, status=summary_item.status,
        status_label=summary_item.status_label, activity_count=summary_item.activity_count,
        activity_label=summary_item.activity_label, ratings_count=summary_item.ratings_count,
        average_rating=summary_item.average_rating, average_stars=summary_item.average_stars,
        rounded_half_stars=summary_item.rounded_half_stars, display_stars=summary_item.display_stars,
        items=entries, focused_log=focused_entry, next_cursor=next_cursor,
        has_more=has_more, cursor_reset=cursor_reset, total_returned=len(entries),
    )
