// src/types/booksDetailTypes.ts
// Tipi TypeScript per la scheda dettaglio Opera + Edizioni, sessioni, letture, possesso e consigliati.
import type { FriendMediaCommentItem } from './friendsSection';
import type { TrackerReviewTagItem } from './trackers';
import type {
  BookDatePrecision,
  BookProgressUnit,
  BookReviewVisibility,
  BookStatus,
  BookSummarySagaBrief,
} from './books';

export interface BookEditionDetailItem {
  id: number;
  work_id: number;
  title: string;
  subtitle: string | null;
  authors: string[];
  publisher: string | null;
  published_date: string | null;
  published_year: number | null;
  language: string | null;
  format: string;
  binding_detail: string | null;
  page_count: number | null;
  audio_duration_minutes: number | null;
  isbn_10: string | null;
  isbn_13: string | null;
  cover_url: string | null;
  cover_source: string | null;
  source: string;
  source_url: string | null;
  apple_track_id: string | null;
  google_books_id: string | null;
  openlibrary_edition_key: string | null;
  is_default_italian: boolean;
}

export interface BookTrackingDetailState {
  tracking_id: number;
  work_id: number;
  edition_id: number | null;
  status: BookStatus | string;
  preferred_format: string | null;
  is_rereading: boolean;
  current_cycle_number: number;
  progress_unit: BookProgressUnit | string;
  current_page: number;
  progress_percent: number;
  current_minutes: number;
  effective_total_pages: number | null;
  effective_total_minutes: number | null;
  total_pages_override: number | null;
  total_minutes_override: number | null;
  personal_italy_release_date: string | null;
  current_segment_number: number;
  segment_start_page: number;
  segment_start_minutes: number;
  prior_segments_unlogged_pages: number;
  prior_segments_unlogged_audio_minutes: number;
  started_at: string | null;
  started_rome_date: string | null;
  dropped_rome_date: string | null;
  dropped_unlogged_pages: number;
  dropped_unlogged_audio_minutes: number;
  obtained_at: string | null;
  custom_poster_path: string | null;
  custom_backdrop_path: string | null;
  added_at: string | null;
  updated_at: string | null;
}

export interface BookSessionPageItem {
  id: number;
  work_id: number;
  edition_id: number | null;
  reading_log_id: number | null;
  cycle_number: number;
  segment_number: number;
  reading_format: string | null;
  input_unit: string | null;
  from_page: number | null;
  to_page: number | null;
  pages_read: number;
  from_percent: number | null;
  to_percent: number | null;
  percent_delta: number | null;
  from_minutes: number | null;
  to_minutes: number | null;
  audio_minutes_delta: number | null;
  duration_minutes: number | null;
  session_date: string;
  session_rome_date: string | null;
  session_rome_hour: number | null;
  note: string | null;
  created_at: string;
}

export interface BookSessionsPageResponse {
  work_id: number;
  items: BookSessionPageItem[];
  next_cursor: string | null;
  has_more: boolean;
  cursor_reset: boolean;
  total_returned: number;
}

export interface BookLogDetailItem {
  id: number;
  work_id: number;
  edition_id: number | null;
  cycle_number: number;
  reading_format: string | null;
  rating: number | null;
  notes: string | null;
  private_notes: string | null;
  review_visibility: BookReviewVisibility | string;
  started_rome_date: string | null;
  finished_rome_date: string | null;
  finished_year: number | null;
  finished_date_precision: BookDatePrecision | string;
  has_reading_sessions: boolean;
  residual_pages: number;
  residual_audio_minutes: number;
  created_at: string;
  updated_at: string;
  tags: TrackerReviewTagItem[];
  comments?: FriendMediaCommentItem[];
}

export interface BookAbandonedAttemptItem {
  id: number;
  work_id: number;
  edition_id: number | null;
  cycle_number: number;
  reading_format: string;
  started_rome_date: string | null;
  dropped_rome_date: string | null;
  stopped_page: number;
  stopped_percent: number;
  stopped_minutes: number;
  unlogged_pages: number;
  unlogged_audio_minutes: number;
  created_at: string;
}

export interface BookQuoteDetailItem {
  id: number;
  work_id: number;
  quote_text: string;
  page_number: number | null;
  created_at: string;
}

export interface BookOwnershipItem {
  id: number;
  book_work_id: number;
  book_edition_id: number | null;
  owned_format: string;
  copies_count: number;
  location_label: string | null;
  loaned_to: string | null;
  loaned_at: string | null;
  loan_notes: string | null;
  obtained_at: string | null;
  created_at: string;
}

export interface BookSourceUsedItem {
  source: string;
  label: string;
  url: string | null;
}

export interface BookWorkDetailResponse {
  work_id: number;
  requested_work_id: number;
  redirected_from_work_id: number | null;
  canonical_title: string;
  subtitle: string | null;
  original_title: string | null;
  authors: string[];
  overview: string | null;
  overview_source: string | null;
  google_overview_available: boolean;
  genres: string | null;
  first_published_year: number | null;
  italy_release_date: string | null;
  cover_url: string | null;
  cover_source: string | null;
  average_rating?: number | null;
  average_rating_source?: string | null;
  sources_used?: BookSourceUsedItem[];
  enrichment_pending?: boolean;
  editions: BookEditionDetailItem[];
  sagas: BookSummarySagaBrief[];
  in_user_library: boolean;
  tracking: BookTrackingDetailState | null;
  logs: BookLogDetailItem[];
  abandoned_attempts: BookAbandonedAttemptItem[];
  quotes: BookQuoteDetailItem[];
  ownerships: BookOwnershipItem[];
  sessions_page: BookSessionsPageResponse;
}

export interface BookGoogleOverviewResponse {
  work_id: number;
  google_books_id: string | null;
  overview: string | null;
  attribution_label: string | null;
  source_url: string | null;
  available: boolean;
  message: string | null;
}

export interface BookAuthorWorkItem {
  item_key: string;
  section: 'library' | 'vita' | 'external' | string;
  work_id: number | null;
  title: string;
  subtitle: string | null;
  authors: string[];
  published_year: number | null;
  cover_url: string | null;
  language: string | null;
  format: string | null;
  isbn_13: string | null;
  apple_track_id: string | null;
  openlibrary_work_id: string | null;
  openlibrary_cover_id: number | null;
  source: string;
  source_url: string | null;
  overview: string | null;
  genres: string | null;
  in_user_library: boolean;
  user_status: string | null;
  is_study_guide: boolean;
}

export interface BookAuthorDetailResponse {
  query_name: string;
  display_name: string;
  identity_certain: boolean;
  photo_url: string | null;
  birth_date: string | null;
  death_date: string | null;
  place_of_birth: string | null;
  biography: string | null;
  library_works_count: number;
  in_library_works: BookAuthorWorkItem[];
  in_vita_works: BookAuthorWorkItem[];
  other_works: BookAuthorWorkItem[];
  sources_used: BookSourceUsedItem[];
}

// ============================================================================
// CONSIGLIATI (BLOCCO 3)
// ============================================================================

export interface BookWorkRecommendationItem {
  item_key: string;
  title: string;
  authors: string[];
  published_year: number | null;
  genres: string | null;
  isbn_13: string | null;
  cover_url: string | null;
  cover_source: string | null;
  language: string | null;
  format: string | null;
  page_count: number | null;
  reason_code: string;
  reason_label: string;
  saga_name: string | null;
  saga_position: string | null;
  source: string;
  source_url: string | null;
  big_book_id: number | null;
  in_user_library: boolean;
  user_status: string | null;
  in_library_badge: string | null;
  show_add_button: boolean;
  open_work_id: number | null;
  edition_id: number | null;
  action_mode: 'open_work' | 'open_preview' | 'search_in_vita' | string;
  search_query: string | null;
}

export interface BookWorkRecommendationsResponse {
  work_id: number;
  provider: string;
  recommendations: BookWorkRecommendationItem[];
  fallback_used: boolean;
  message: string | null;
  attribution_label: string | null;
  attribution_url: string | null;
  quota_used_today_utc: number | null;
  quota_daily_limit_utc: number | null;
}
