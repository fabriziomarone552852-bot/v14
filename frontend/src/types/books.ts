// src/types/books.ts
// Tipi TypeScript definitivi del dominio Libri (Opera + Edizioni, Blocchi 2A, 3, 4A, 6).
export * from './bookMutations';
export * from './booksDetailTypes';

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
  original_title?: string | null;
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
  first_published_year?: number | null;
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
  sources_used?: Array<{ source: string; label: string; url: string | null }>;
  existing_work_id: number | null;
  existing_edition_id: number | null;
  already_in_vita: boolean;
  candidate_existing_works: BookCandidateWorkSummary[];
  can_create_manual: boolean;
}

export interface BookPreviewRecommendationsRequest {
  title: string;
  original_title?: string | null;
  authors?: string[];
  genres?: string | null;
  isbn_13?: string | null;
  openlibrary_work_id?: string | null;
  limit?: number;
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
  cover_source?: string | null;
  fallback_cover_url?: string | null;
  fallback_cover_source?: string | null;
  fallback_overview?: string | null;
  fallback_overview_source?: string | null;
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

export interface BookWorkEditionCreateRequest {
  title?: string | null;
  publisher?: string | null;
  published_year?: number | null;
  language?: string | null;
  format?: BookFormat;
  binding_detail?: BookBindingDetail | null;
  page_count?: number | null;
  audio_duration_minutes?: number | null;
  isbn_10?: string | null;
  isbn_13?: string | null;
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
  isbn_13?: string | null;
  apple_track_id?: string | null;
  google_books_id?: string | null;
  openlibrary_edition_key?: string | null;
  openlibrary_work_id?: string | null;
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
