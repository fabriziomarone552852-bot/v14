// src/types/books.ts
// Tipi TypeScript definitivi del dominio Libri (Opera + Edizioni, Blocchi 2A, 3, 4A, 6).
import type { TrackerReviewTagItem } from './trackers';

export * from './bookMutations';

export type BookStatus = 'to_read' | 'reading' | 'read' | 'on_hold' | 'dropped';
export type BookFormat = 'paper' | 'ebook' | 'audiobook';
export type BookBindingDetail = 'paperback' | 'hardcover';
export type BookProgressUnit = 'pages' | 'percent' | 'minutes';
export type BookDatePrecision = 'day' | 'year' | 'unknown';
export type BookReviewVisibility = 'private' | 'friends_only' | 'public';

export const BOOK_FORMAT_OPTIONS: ReadonlyArray<{
  value: BookFormat;
  label: string;
  shortLabel: string;
}> = [
  { value: 'paper', label: 'Carta', shortLabel: 'Carta' },
  { value: 'ebook', label: 'eBook', shortLabel: 'eBook' },
  { value: 'audiobook', label: 'Audiolibro', shortLabel: 'Audio' },
];

export const BOOK_FORMAT_LABELS: Record<BookFormat, string> = {
  paper: 'Carta',
  ebook: 'eBook',
  audiobook: 'Audiolibro',
};

export const BOOK_BINDING_LABELS: Record<BookBindingDetail, string> = {
  paperback: 'Brossura',
  hardcover: 'Copertina rigida',
};

export function getBookFormatLabel(format?: string | null): string {
  if (!format) return '';
  if (format === 'paper' || format === 'ebook' || format === 'audiobook') {
    return BOOK_FORMAT_LABELS[format];
  }
  return format;
}

// ============================================================================
// RICERCA, ANTEPRIMA & INGESTIONE (BLOCCO 2A)
// ============================================================================

export interface BookSearchResult {
  external_id: string;
  apple_track_id: string | null;
  google_books_id: string | null;
  open_library_key: string | null;
  openlibrary_work_id: string | null;
  openlibrary_edition_key: string | null;
  openlibrary_cover_id: number | null;
  isbn_10: string | null;
  isbn_13: string | null;
  source: string;
  source_url: string | null;
  format: string;
  title: string;
  subtitle: string | null;
  authors: string[];
  overview: string | null;
  overview_source: string | null;
  publisher: string | null;
  published_date: string | null;
  italy_release_date: string | null;
  published_year: number | null;
  page_count: number | null;
  language: string | null;
  genres: string | null;
  cover_url: string | null;
  cover_source: string | null;
  runtime_cover_url: string | null;
  average_rating: number | null;
  source_ratings_count: number | null;
  existing_book_id: number | null;
  existing_work_id: number | null;
  existing_edition_id: number | null;
  already_in_vita: boolean;
  in_vita_badge: string | null;
  match_kind: string | null;
  candidate_existing_work_id: number | null;
  candidate_existing_work_title: string | null;
  visual_group_key: string | null;
}

export interface BookSearchVisualGroup {
  group_key: string;
  display_title: string;
  display_authors: string[];
  existing_vita_work_id: number | null;
  in_vita_badge: string | null;
  items: BookSearchResult[];
}

export interface BookPaginatedSearch {
  page: number;
  results: BookSearchResult[];
  total_pages: number;
  total_results: number;
  provider: string;
  groups: BookSearchVisualGroup[];
  sources_status: Record<string, string>;
  pending_sources: string[];
  unavailable_sources: string[];
  local_matches_count: number;
  can_create_manual: boolean;
  normalized_isbn_13: string | null;
  notice: string | null;
}

export interface BookCandidateWorkSummary {
  work_id: number;
  canonical_title: string;
  authors: string[];
  first_published_year: number | null;
  cover_url: string | null;
  editions_count: number;
  in_vita_badge: string;
}

export interface BookPreviewResponse {
  title: string;
  subtitle: string | null;
  authors: string[];
  source: string;
  source_url: string | null;
  attribution_label: string | null;
  overview: string | null;
  overview_source: string | null;
  google_overview_deferred: boolean;
  publisher: string | null;
  published_date: string | null;
  italy_release_date: string | null;
  published_year: number | null;
  page_count: number | null;
  language: string | null;
  genres: string | null;
  format: string;
  isbn_10: string | null;
  isbn_13: string | null;
  apple_track_id: string | null;
  google_books_id: string | null;
  openlibrary_work_id: string | null;
  openlibrary_edition_key: string | null;
  openlibrary_cover_id: number | null;
  resolved_cover_url: string | null;
  resolved_cover_source: string | null;
  existing_work_id: number | null;
  existing_edition_id: number | null;
  already_in_vita: boolean;
  candidate_existing_works: BookCandidateWorkSummary[];
  can_create_manual: boolean;
}

export interface BookWorkExternalInput {
  source?: string;
  source_url?: string | null;
  apple_track_id?: string | null;
  google_books_id?: string | null;
  openlibrary_work_id?: string | null;
  openlibrary_edition_key?: string | null;
  openlibrary_cover_id?: number | null;
  goodreads_book_id?: string | null;
  storygraph_book_uid?: string | null;
  isbn_10?: string | null;
  isbn_13?: string | null;
  title: string;
  subtitle?: string | null;
  original_title?: string | null;
  authors?: string[];
  overview?: string | null;
  publisher?: string | null;
  published_date?: string | null;
  italy_release_date?: string | null;
  published_year?: number | null;
  page_count?: number | null;
  audio_duration_minutes?: number | null;
  language?: string | null;
  genres?: string | null;
  format?: BookFormat;
  binding_detail?: BookBindingDetail | null;
  cover_url?: string | null;
  average_rating?: number | null;
}

export interface BookWorkAddRequest {
  existing_work_id?: number | null;
  existing_edition_id?: number | null;
  force_new_work?: boolean;
  external_data?: BookWorkExternalInput | null;
  status?: BookStatus;
  preferred_format?: BookFormat | null;
  total_pages_override?: number | null;
  total_minutes_override?: number | null;
  obtained_at?: string | null;
  is_obtained?: boolean | null;
}

export interface BookWorkManualCreateRequest {
  title: string;
  subtitle?: string | null;
  authors?: string[];
  overview?: string | null;
  publisher?: string | null;
  published_date?: string | null;
  published_year?: number | null;
  page_count?: number | null;
  audio_duration_minutes?: number | null;
  isbn_10?: string | null;
  isbn_13?: string | null;
  language?: string | null;
  genres?: string | null;
  format?: BookFormat;
  binding_detail?: BookBindingDetail | null;
  cover_url?: string | null;
  status?: BookStatus;
  existing_work_id?: number | null;
  force_new_work?: boolean;
}

export interface BookWorkIngestResponse {
  work_id: number;
  edition_id: number | null;
  tracking_id: number;
  canonical_title: string;
  authors: string[];
  status: string;
  preferred_format: string | null;
  isbn_13: string | null;
  isbn_10: string | null;
  resolved_cover_url: string | null;
  resolved_cover_source: string | null;
  reused_existing_work: boolean;
  reused_existing_edition: boolean;
  merge_proposal_created: boolean;
  merge_proposal_reason: string | null;
  current_cycle_number: number;
  previously_read: boolean;
  previous_reads_count: number;
  previously_read_notice: string | null;
}

// ============================================================================
// LIBRERIA LEGGERA & SCHEDA OPERA (BLOCCO 4A)
// ============================================================================

export interface BookSummarySagaBrief {
  saga_id: number;
  saga_name: string;
  position: string | null;
}

export interface BookSummaryItem {
  tracking_id: number;
  work_id: number;
  edition_id: number | null;
  title: string;
  authors: string[];
  genres: string | null;
  cover_url: string | null;
  cover_source: string | null;
  status: BookStatus | string;
  is_rereading: boolean;
  current_cycle_number: number;
  preferred_format: string | null;
  edition_format: string | null;
  edition_language: string | null;
  progress_unit: BookProgressUnit | string;
  current_page: number;
  progress_percent: number;
  current_minutes: number;
  effective_total_pages: number | null;
  effective_total_minutes: number | null;
  total_pages_override: number | null;
  total_minutes_override: number | null;
  my_rating: number | null;
  read_count: number;
  owned_formats: string[];
  is_obtained: boolean;
  sagas: BookSummarySagaBrief[];
  first_published_year: number | null;
  italy_release_date: string | null;
  personal_italy_release_date: string | null;
  started_rome_date: string | null;
  last_finished_rome_date: string | null;
  added_at: string | null;
  updated_at: string | null;
}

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
