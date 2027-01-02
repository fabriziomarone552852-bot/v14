// src/types/bookSocial.ts
// Tipi TypeScript definitivi per Possesso ("Ce l'ho"), Saghe N:M e Citazioni Libri (Blocco 4C-1 / 6).
import type { BookFormat, BookOwnershipItem, BookSummaryItem } from './books';
import type { BookDashboardStatsResponse } from './bookStats';

export interface BookOwnershipUpsertRequest {
  owned_format: BookFormat;
  copies_count?: number;
  book_edition_id?: number | null;
  ownership_id?: number | null;
}

export interface BookOwnershipMutationResponse {
  work_id: number;
  redirected_from_work_id: number | null;
  ownerships: BookOwnershipItem[];
  owned_formats: string[];
  is_obtained: boolean;
  summary_item: BookSummaryItem | null;
  stats_delta: BookDashboardStatsResponse | null;
  changed: boolean;
}

export interface BookSagaCreateRequest {
  name: string;
  description?: string | null;
  total_planned_volumes?: number | null;
  force_use_existing?: boolean;
}

export interface BookSagaUpdateRequest {
  name?: string | null;
  description?: string | null;
  total_planned_volumes?: number | null;
}

export interface BookSagaLinkWorkRequest {
  work_id: number;
  position?: number | string | null;
  position_label?: string | null;
}

export interface BookSagaWorkItem {
  work_id: number;
  canonical_title: string;
  authors: string[];
  cover_url: string | null;
  position: string | null;
  position_numeric: number | null;
  position_label: string | null;
  in_user_library: boolean;
  user_status: string | null;
  is_read: boolean;
  is_reading: boolean;
  is_abandoned: boolean;
  owned_formats: string[];
  is_obtained: boolean;
}

export interface BookSagaNextVolumeInfo {
  work_id: number;
  canonical_title: string;
  position: string | null;
  user_status: string | null;
  status_label: string;
  display_label: string | null;
  is_reading: boolean;
  is_abandoned: boolean;
}

export interface BookSagaSummaryItem {
  saga_id: number;
  name: string;
  description: string | null;
  total_planned_volumes: number | null;
  known_works_count: number;
  read_count: number;
  reading_count: number;
  abandoned_count: number;
  owned_count: number;
  is_complete: boolean | null;
  next_volume: BookSagaNextVolumeInfo | null;
  next_readable_volume: BookSagaNextVolumeInfo | null;
  abandoned_volumes: BookSagaNextVolumeInfo[];
  missing_volumes: number[];
  works: BookSagaWorkItem[];
}

export interface BookSagaDeletePreviewResponse {
  saga_id: number;
  saga_name: string;
  linked_works_count: number;
}

export interface BookSagaMutationResponse {
  saga: BookSagaSummaryItem | null;
  reused_existing: boolean;
  work_id: number | null;
  redirected_from_work_id: number | null;
  summary_item: BookSummaryItem | null;
  deleted_saga_id: number | null;
  unlinked_works_count: number;
  stats_delta: BookDashboardStatsResponse | null;
}

export interface BookSagaSuggestionItem {
  saga_name: string;
  position: string | null;
  matched_existing_saga_id: number | null;
  source: string;
  source_url: string | null;
  notice: string;
}

export interface BookSagaSuggestionResponse {
  work_id: number;
  available: boolean;
  suggestion: BookSagaSuggestionItem | null;
}

export interface BookSagaFullVolumeItem {
  item_key: string;
  wikidata_qid: string | null;
  work_id: number | null;
  title: string;
  original_title: string | null;
  authors: string[];
  position: string | null;
  published_year: number | null;
  is_unreleased: boolean;
  is_novella_or_prologue: boolean;
  cover_url: string | null;
  cover_source: string | null;
  isbn_13: string | null;
  apple_track_id: string | null;
  openlibrary_work_id: string | null;
  source: string;
  source_url: string | null;
  in_user_library: boolean;
  user_status: string | null;
  is_read: boolean;
  is_reading: boolean;
  is_abandoned: boolean;
  is_current: boolean;
}

export interface BookSagaFullItem {
  saga_id: number | null;
  saga_qid: string | null;
  name: string;
  source_url: string | null;
  order_is_uncertain: boolean;
  source_unavailable: boolean;
  total_reliable?: boolean;
  total_volumes: number;
  read_count: number;
  in_library_count: number;
  volumes: BookSagaFullVolumeItem[];
}

export interface BookSagaFullResponse {
  sagas: BookSagaFullItem[];
  source_unavailable: boolean;
}

export interface BookQuoteCreateRequest {
  quote_text: string;
  page_number?: number | null;
}

export interface BookQuoteUpdateRequest {
  quote_text?: string | null;
  page_number?: number | null;
}

export interface BookQuoteFeedItem {
  id: number;
  work_id: number;
  book_title: string;
  authors: string[];
  cover_url: string | null;
  quote_text: string;
  page_number: number | null;
  created_at: string;
  updated_at: string | null;
}

export interface BookQuotesCursorPageResponse {
  items: BookQuoteFeedItem[];
  next_cursor: string | null;
  has_more: boolean;
  cursor_reset: boolean;
  total_returned: number;
}

export interface BookDailyQuoteResponse {
  quote: BookQuoteFeedItem | null;
  rome_date: string;
  total_quotes: number;
}

export interface BookQuoteMutationResponse {
  work_id: number;
  redirected_from_work_id: number | null;
  quote: BookQuoteFeedItem | null;
  deleted_quote_id: number | null;
  summary_item: BookSummaryItem | null;
  stats_delta: BookDashboardStatsResponse | null;
}
