"""
Schemi Pydantic unificati per la Sezione Amici (Blocco 4D).

Un solo formato di risposta condiviso per tutti e quattro i tipi di media:
- `movie` (Film)
- `series` (Serie TV)
- `episode` (Singole puntate)
- `book` (Libri — Opera canonica, con redirect automatico per Opere unite)

Privacy garantita anche a livello di schema: `private_notes` è intenzionalmente assente.
"""
from __future__ import annotations

from datetime import date
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from backend.domains.trackers.schemas import TrackerReviewTagItem

FriendsMediaType = Literal["movie", "series", "episode", "book"]


class FriendMediaCommentItem(BaseModel):
    """Commento sotto una singola visione o lettura visibile agli amici."""

    id: str
    author_id: str
    author_name: str
    author_avatar: Optional[str] = None
    text: str
    created_at: str


class FriendMediaSummaryItem(BaseModel):
    """Livello 1: una sola riga riepilogativa per amico accettato."""

    friend_id: int
    friend_name: str
    friend_avatar: Optional[str] = None
    status: str
    status_label: str
    activity_count: int = 0
    activity_label: str
    reviews_count: int = 0
    reviews_label: Optional[str] = None
    ratings_count: int = 0
    average_rating: Optional[float] = None
    average_stars: Optional[float] = None
    rounded_half_stars: Optional[float] = None
    display_stars: Optional[str] = None
    last_visible_activity_date: Optional[date] = None
    has_logs: bool = False


class FriendsSectionSummaryResponse(BaseModel):
    """
    Risposta Livello 1 (`GET /trackers/friends/{media_type}/{target_id}`).

    Il riquadro "AMICI" (`friends_average_*`) è la media delle medie dei singoli amici
    con almeno un voto, così ogni amico pesa esattamente una volta.
    """

    media_type: FriendsMediaType
    target_id: int
    redirected_from_target_id: Optional[int] = None
    friends_count: int = 0
    rated_friends_count: int = 0
    friends_average_rating: Optional[float] = None
    friends_average_stars: Optional[float] = None
    friends_rounded_half_stars: Optional[float] = None
    friends_display_stars: Optional[str] = None
    friends: List[FriendMediaSummaryItem] = Field(default_factory=list)


class FriendMediaLogEntry(BaseModel):
    """
    Singola visione o lettura nel Livello 2.

    Se `is_private` è True:
    - `rating`, `stars`, `rounded_half_stars`, `display_stars` restano visibili se presenti;
    - `notes`, `activity_date`, `activity_year`, `activity_date_precision`, `platform_name`,
      `format` sono sempre `None`;
    - `display_note` vale `"Recensione privata"`;
    - `tags = []`, `comments = []`, `comments_count = 0`.
    """

    log_id: int
    friend_id: int
    rating: Optional[float] = None
    stars: Optional[float] = None
    rounded_half_stars: Optional[float] = None
    display_stars: Optional[str] = None
    is_private: bool = False
    review_visibility: str = "friends_only"
    notes: Optional[str] = None
    display_note: Optional[str] = None
    activity_date: Optional[date] = None
    activity_year: Optional[int] = None
    activity_date_precision: Optional[str] = None
    platform_name: Optional[str] = None
    format: Optional[str] = None
    tags: List[TrackerReviewTagItem] = Field(default_factory=list)
    comments: List[FriendMediaCommentItem] = Field(default_factory=list)
    comments_count: int = 0


class FriendMediaDetailPageResponse(BaseModel):
    """
    Risposta Livello 2 (`GET /trackers/friends/{media_type}/{target_id}/{friend_id}`).

    Caricata on-demand al tocco sull'amico, paginata a cursore keyset opaco (`0 OFFSET`).
    """

    media_type: FriendsMediaType
    target_id: int
    redirected_from_target_id: Optional[int] = None
    friend_id: int
    friend_name: str
    friend_avatar: Optional[str] = None
    status: str
    status_label: str
    activity_count: int = 0
    activity_label: str
    reviews_count: int = 0
    reviews_label: Optional[str] = None
    ratings_count: int = 0
    average_rating: Optional[float] = None
    average_stars: Optional[float] = None
    rounded_half_stars: Optional[float] = None
    display_stars: Optional[str] = None
    items: List[FriendMediaLogEntry] = Field(default_factory=list)
    focused_log: Optional[FriendMediaLogEntry] = None
    next_cursor: Optional[str] = None
    has_more: bool = False
    cursor_reset: bool = False
    total_returned: int = 0


class FriendLogLocateResponse(BaseModel):
    """Risoluzione sicura di un `log_id` da notifica commento (0 dati nascosti se non accessibile)."""

    found: bool = False
    accessible: bool = False
    is_mine: bool = False
    message: Optional[str] = None
    friend_id: Optional[int] = None
    friend_name: Optional[str] = None
    friend_avatar: Optional[str] = None
    log: Optional[FriendMediaLogEntry] = None
