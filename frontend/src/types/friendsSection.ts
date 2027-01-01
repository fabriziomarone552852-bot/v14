// src/types/friendsSection.ts
// Tipi TypeScript unificati per la Sezione Amici (Blocco 4D — Film, Serie TV, Puntate e Libri).
import type { TrackerReviewTagItem } from './trackers';

export type FriendsMediaType = 'movie' | 'series' | 'episode' | 'book';

export interface FriendMediaCommentItem {
  id: string;
  author_id: string;
  author_name: string;
  author_avatar: string | null;
  text: string;
  created_at: string;
}

export interface FriendMediaSummaryItem {
  friend_id: number;
  friend_name: string;
  friend_avatar: string | null;
  status: string;
  status_label: string;
  activity_count: number;
  activity_label: string;
  reviews_count?: number;
  reviews_label?: string | null;
  ratings_count: number;
  average_rating: number | null;
  average_stars: number | null;
  rounded_half_stars: number | null;
  display_stars: string | null;
  last_visible_activity_date: string | null;
  has_logs: boolean;
}

export interface FriendsSectionSummaryResponse {
  media_type: FriendsMediaType;
  target_id: number;
  redirected_from_target_id: number | null;
  friends_count: number;
  rated_friends_count: number;
  friends_average_rating: number | null;
  friends_average_stars: number | null;
  friends_rounded_half_stars: number | null;
  friends_display_stars: string | null;
  friends: FriendMediaSummaryItem[];
}

export interface FriendMediaLogEntry {
  log_id: number;
  friend_id: number;
  rating: number | null;
  stars: number | null;
  rounded_half_stars: number | null;
  display_stars: string | null;
  is_private: boolean;
  review_visibility: string;
  notes: string | null;
  display_note: string | null;
  activity_date: string | null;
  activity_year: number | null;
  activity_date_precision: string | null;
  platform_name: string | null;
  format: string | null;
  tags: TrackerReviewTagItem[];
  comments: FriendMediaCommentItem[];
  comments_count: number;
}

export interface FriendMediaDetailPageResponse {
  media_type: FriendsMediaType;
  target_id: number;
  redirected_from_target_id: number | null;
  friend_id: number;
  friend_name: string;
  friend_avatar: string | null;
  status: string;
  status_label: string;
  activity_count: number;
  activity_label: string;
  reviews_count?: number;
  reviews_label?: string | null;
  ratings_count: number;
  average_rating: number | null;
  average_stars: number | null;
  rounded_half_stars: number | null;
  display_stars: string | null;
  items: FriendMediaLogEntry[];
  focused_log: FriendMediaLogEntry | null;
  next_cursor: string | null;
  has_more: boolean;
  cursor_reset: boolean;
  total_returned: number;
}

export interface FriendLogLocateResponse {
  found: boolean;
  accessible: boolean;
  is_mine: boolean;
  message: string | null;
  friend_id: number | null;
  friend_name: string | null;
  friend_avatar: string | null;
  log: FriendMediaLogEntry | null;
}
