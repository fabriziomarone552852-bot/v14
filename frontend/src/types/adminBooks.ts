// src/types/adminBooks.ts
// Tipi TypeScript dedicati (zero any) per il Pannello Admin Libri (Blocco 7C, solo SuperUser).

export interface AdminBooksOverviewCounts {
  pending_proposals_count: number;
  works_count: number;
  sagas_count: number;
}

export interface AdminBookWorkBrief {
  id: number;
  canonical_title: string;
  authors: string[];
  first_published_year: number | null;
  italy_release_date: string | null;
  default_cover_url: string | null;
  merged_into_work_id: number | null;
  saga_auto_link_blocked: boolean;
  editions_count: number;
}

export interface AdminBookEditionItem {
  id: number;
  work_id: number;
  title: string;
  subtitle: string | null;
  publisher: string | null;
  published_year: number | null;
  language: string | null;
  format: 'paper' | 'ebook' | 'audiobook';
  binding_detail: string | null;
  page_count: number | null;
  audio_duration_minutes: number | null;
  isbn_10: string | null;
  isbn_13: string | null;
  cover_url: string | null;
  cover_source: string | null;
  source: string;
  is_default_italian: boolean;
  admin_locked_fields: string[];
  users_count: number;
  logs_count: number;
}

export interface AdminBookSagaLinkBrief {
  saga_id: number;
  saga_name: string;
  position: string | null;
}

export interface AdminBookWorkDetailItem {
  id: number;
  canonical_title: string;
  original_title: string | null;
  authors: string[];
  overview: string | null;
  overview_source: string | null;
  genres: string | null;
  first_published_year: number | null;
  italy_release_date: string | null;
  default_cover_url: string | null;
  cover_source: string | null;
  merged_into_work_id: number | null;
  saga_auto_link_blocked: boolean;
  admin_locked_fields: string[];
  editions_count: number;
  users_count: number;
  logs_count: number;
  sagas: AdminBookSagaLinkBrief[];
  editions: AdminBookEditionItem[];
}

export interface AdminBookWorksPage {
  items: AdminBookWorkDetailItem[];
  next_cursor: string | null;
  has_more: boolean;
  total_count: number;
}

export interface AdminBookWorkUpdatePayload {
  canonical_title?: string | null;
  original_title?: string | null;
  authors?: string[];
  overview?: string | null;
  genres?: string | null;
  first_published_year?: number | null;
  italy_release_date?: string | null;
  default_cover_url?: string | null;
}

export interface AdminBookEditionUpdatePayload {
  title?: string | null;
  publisher?: string | null;
  language?: string | null;
  format?: 'paper' | 'ebook' | 'audiobook';
  binding_detail?: string | null;
  isbn_13?: string | null;
  isbn_10?: string | null;
  page_count?: number | null;
  audio_duration_minutes?: number | null;
  published_year?: number | null;
  cover_url?: string | null;
}

export interface AdminBookIsbnConflictDetail {
  code: 'ISBN_CONFLICT';
  message: string;
  isbn_13: string;
  conflicting_edition_id: number;
  conflicting_work_id: number;
  conflicting_work_title: string;
  same_work: boolean;
}

export interface AdminBookImpactCounts {
  editions_count: number;
  users_affected: number;
  overlapping_users: number;
  active_reading_conflicts: number;
  logs_count: number;
  sessions_count: number;
  abandoned_attempts_count: number;
  quotes_count: number;
  list_items_count: number;
  ownerships_count: number;
  sagas_count: number;
}

export interface AdminBookMergeProposalItem {
  id: number;
  left_work_id: number;
  right_work_id: number;
  match_reason: string;
  status: string;
  created_at: string;
  resolved_at: string | null;
  left_work: AdminBookWorkBrief | null;
  right_work: AdminBookWorkBrief | null;
}

export interface AdminBookMergeProposalsPage {
  items: AdminBookMergeProposalItem[];
  next_cursor: string | null;
  has_more: boolean;
  total_pending: number;
}

export interface AdminBookMergePreview {
  source_work: AdminBookWorkBrief;
  target_work: AdminBookWorkBrief;
  counts: AdminBookImpactCounts;
}

export interface AdminBookSplitPreview {
  source_work: AdminBookWorkBrief;
  edition_ids: number[];
  remaining_editions_count: number;
  counts: AdminBookImpactCounts;
}

export interface AdminBookLedgerSummary {
  id: number;
  operation_type: string;
  target_work_id: number;
  source_work_id: number | null;
  affected_edition_ids: number[];
  performed_at: string;
  reverted_at: string | null;
  moved_trackings_count: number;
  moved_logs_count: number;
  moved_sessions_count: number;
  moved_quotes_count: number;
}

export interface AdminBookMergeLedgerPage {
  items: AdminBookLedgerSummary[];
  next_cursor: string | null;
  has_more: boolean;
}

export interface AdminBookMergeActionResponse {
  ledger_id: number;
  operation_type: string;
  source_work_id: number | null;
  target_work_id: number;
  already_merged: boolean;
  already_reverted: boolean;
  counts: AdminBookImpactCounts;
}

export interface AdminSagaVolumeView {
  item_key: string;
  wikidata_qid: string | null;
  work_id: number | null;
  title: string;
  authors: string[];
  position: string | null;
  base_position: string | null;
  published_year: number | null;
  cover_url: string | null;
  origin: 'wikidata' | 'catalog' | 'manual_override';
  is_hidden: boolean;
  is_manual_added: boolean;
}

export interface AdminBookSagaSummaryItem {
  id: number;
  name: string;
  source: string;
  external_saga_key: string | null;
  works_count: number;
  hidden_count: number;
  added_count: number;
  updated_at: string | null;
}

export interface AdminBookSagaDetail {
  id: number;
  name: string;
  source: string;
  external_saga_key: string | null;
  volumes: AdminSagaVolumeView[];
  linked_works: AdminBookWorkDetailItem[];
}

export interface AdminBookSagaUpdatePayload {
  name?: string;
  hide_keys?: string[];
  restore_keys?: string[];
  position_overrides?: Record<string, string | null>;
  add_volume?: {
    work_id?: number | null;
    title: string;
    authors?: string[];
    position?: string | null;
    published_year?: number | null;
  };
  remove_added_key?: string;
  link_work_id?: number;
  link_position?: string | null;
  unlink_work_id?: number;
}

export interface AdminBookPurgePreview {
  source: 'apple_books' | 'open_library';
  action: 'clear' | 'update';
  work_id: number | null;
  target_overview: boolean;
  target_cover: boolean;
  works_overview_affected: number;
  works_cover_affected: number;
  editions_cover_affected: number;
  distinct_works_affected: number;
}

export interface AdminBookPurgeResponse {
  source: string;
  action: string;
  works_overview_updated: number;
  works_cover_updated: number;
  editions_cover_updated: number;
  distinct_works_updated: number;
}
