// src/types/bookMutations.ts
// Tipi TypeScript definitivi per Progressi, Cambio Edizione, "L'ho letto", Stati, Correzioni ed Eliminazioni (Blocco 4B / 6).
import type {
  BookAbandonedAttemptItem,
  BookDatePrecision,
  BookFormat,
  BookLogDetailItem,
  BookProgressUnit,
  BookReviewVisibility,
  BookSessionPageItem,
  BookStatus,
  BookSummaryItem,
} from './books';
import type { BookDashboardStatsResponse } from './bookStats';

export interface BookProgressUpdateRequest {
  unit: BookProgressUnit;
  value: number;
  record_session?: boolean;
  session_date?: string | null;
  session_rome_date?: string | null;
  started_rome_date?: string | null;
  duration_minutes?: number | null;
  note?: string | null;
  total_pages_override?: number | null;
  total_minutes_override?: number | null;
  client_base_updated_at?: string | null;
  expected_cycle_number?: number | null;
  allow_stale_override?: boolean;
}

export interface BookStaleProgressConflictDetail {
  code: 'STALE_PROGRESS_CONFLICT';
  work_id: number;
  server_status: string;
  server_cycle_number: number;
  server_page: number;
  server_minutes: number;
  server_percent: number;
  server_updated_at: string | null;
  client_unit: BookProgressUnit;
  client_value: number;
  client_session_rome_date: string | null;
  message: string;
}

export interface BookEditionSwitchPreviewResponse {
  work_id: number;
  redirected_from_work_id: number | null;
  from_edition_id: number | null;
  to_edition_id: number;
  from_format: BookFormat;
  to_format: BookFormat;
  current_percent: number;
  current_page: number;
  current_minutes: number;
  proposed_page: number | null;
  proposed_minutes: number | null;
  target_total_pages: number | null;
  target_total_minutes: number | null;
}

export interface BookEditionSwitchConfirmRequest {
  to_edition_id: number;
  new_page?: number | null;
  new_minutes?: number | null;
  new_percent?: number | null;
  preferred_format?: BookFormat | null;
  total_pages_override?: number | null;
  total_minutes_override?: number | null;
}

export interface BookReadCompleteRequest {
  finished_date_precision?: BookDatePrecision;
  finished_rome_date?: string | null;
  finished_at?: string | null;
  finished_year?: number | null;
  started_rome_date?: string | null;
  rating?: number | null;
  notes?: string | null;
  private_notes?: string | null;
  review_visibility?: BookReviewVisibility;
  as_reread?: boolean;
  edition_id?: number | null;
  reading_format?: BookFormat | null;
  tag_ids?: number[] | null;
  idempotency_key?: string | null;
}

export interface BookTrackingPatchRequest {
  status?: BookStatus | null;
  preferred_format?: BookFormat | null;
  edition_id?: number | null;
  total_pages_override?: number | null;
  total_minutes_override?: number | null;
  started_rome_date?: string | null;
  dropped_rome_date?: string | null;
  personal_italy_release_date?: string | null;
  custom_poster_path?: string | null;
  custom_backdrop_path?: string | null;
}

export interface BookRestartOrRereadRequest {
  started_rome_date?: string | null;
  edition_id?: number | null;
  preferred_format?: BookFormat | null;
}

export interface BookSessionUpdateRequest {
  pages_read?: number | null;
  from_page?: number | null;
  to_page?: number | null;
  audio_minutes_delta?: number | null;
  from_minutes?: number | null;
  to_minutes?: number | null;
  from_percent?: number | null;
  to_percent?: number | null;
  session_date?: string | null;
  session_rome_date?: string | null;
  duration_minutes?: number | null;
  note?: string | null;
}

export interface BookLogUpdateRequest {
  finished_date_precision?: BookDatePrecision | null;
  finished_rome_date?: string | null;
  finished_year?: number | null;
  started_rome_date?: string | null;
  rating?: number | null;
  notes?: string | null;
  private_notes?: string | null;
  review_visibility?: BookReviewVisibility | null;
  reading_format?: BookFormat | null;
  edition_id?: number | null;
  tag_ids?: number[] | null;
}

export interface BookLogRecalculateRequest {
  total_pages?: number | null;
  total_minutes?: number | null;
}

export interface BookSessionCorrectionSuggestion {
  session_id: number;
  session_rome_date: string | null;
  current_from_page: number | null;
  current_to_page: number | null;
  current_pages_read: number;
  proposed_to_page: number | null;
  proposed_pages_read: number | null;
  current_from_minutes: number | null;
  current_to_minutes: number | null;
  current_audio_minutes_delta: number;
  proposed_to_minutes: number | null;
  proposed_audio_minutes_delta: number | null;
  current_to_percent: number | null;
  proposed_to_percent: number | null;
  message: string;
}

export interface BookLogDeletePreviewResponse {
  log_id: number;
  work_id: number;
  cycle_number: number;
  is_current_cycle: boolean;
  will_reopen_to_reading: boolean;
  resulting_status: BookStatus | null;
  sessions_to_delete_count: number;
  requires_confirmation: boolean;
}

export interface BookRemovePreviewResponse {
  work_id: number;
  redirected_from_work_id: number | null;
  logs_count: number;
  review_comments_count: number;
  review_tags_count: number;
  sessions_count: number;
  quotes_count: number;
  abandoned_attempts_count: number;
  ownerships_count: number;
  lists_count: number;
  requires_confirmation: boolean;
  will_remove_description: string;
  will_preserve_description: string;
  purge_history_description: string;
  lists_preserved_notice: string;
}

export interface BookMutationResponse {
  work_id: number;
  redirected_from_work_id: number | null;
  summary_item: BookSummaryItem | null;
  session: BookSessionPageItem | null;
  log: BookLogDetailItem | null;
  abandoned_attempt: BookAbandonedAttemptItem | null;
  stats_delta: BookDashboardStatsResponse | null;
  changed: boolean;
  suggest_mark_as_read: boolean;
  missing_total_pages: boolean;
  missing_total_minutes: boolean;
  proposed_started_rome_date: string | null;
  correction_only_applied: boolean;
  position_below_logged_sessions: boolean;
  suggested_session_correction: BookSessionCorrectionSuggestion | null;
  position_mismatch: boolean;
  position_mismatch_detail: string | null;
  idempotent_replay: boolean;
  reopened_to_reading: boolean;
  deleted_sessions_count: number;
  removed_from_library: boolean;
  purged_history: boolean;
  purged_counts: Record<string, number> | null;
  preserved_counts: Record<string, number> | null;
  lists_preserved_notice: string | null;
}

export function isStaleProgressConflictDetail(
  val: unknown
): val is BookStaleProgressConflictDetail {
  return Boolean(
    val &&
      typeof val === 'object' &&
      'code' in val &&
      (val as { code?: unknown }).code === 'STALE_PROGRESS_CONFLICT'
  );
}
