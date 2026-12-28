// src/api/adminSeriesProgressApi.ts
import { apiClient } from './client';

export type SeriesProgressMode = 'shadow' | 'table' | 'legacy';

export interface AdminTriggersHealth {
  total_expected: number;
  installed_count: number;
  enabled_count: number;
  all_enabled: boolean;
  active_in_legacy_note: string;
}

export interface AdminProgressCheckRun {
  id: number;
  trigger_source: string;
  started_at: string;
  finished_at: string;
  checked_users: number;
  checked_series: number;
  mismatches_fixed: number;
  orphans_cleaned: number;
}

export interface AdminProgressMismatchSample {
  rome_day: string;
  user_id: number;
  series_tmdb_id: number;
  endpoint: string;
  occurrences: number;
  diff_sample: Record<string, unknown>;
  last_seen_at: string;
}

export interface AdminPromotionChecklistItem {
  key: string;
  label: string;
  met: boolean;
  detail: string;
}

export interface AdminSeriesProgressStatus {
  mode: SeriesProgressMode;
  triggers: AdminTriggersHealth;
  tracked_pairs_count: number;
  progress_rows_count: number;
  dirty_rows_count: number;
  shadow_mismatches_total: number;
  shadow_mismatches_last_7d: number;
  shadow_skipped_total: number;
  shadow_skipped_last_7d: number;
  fallback_errors_total: number;
  fallback_errors_last_7d: number;
  last_check_run: AdminProgressCheckRun | null;
  recent_samples: AdminProgressMismatchSample[];
  promotion_checklist: AdminPromotionChecklistItem[];
}

export interface AdminRunProgressCheckResponse {
  message: string;
  reconciled_or_populated: number;
  check_run: AdminProgressCheckRun;
  status: AdminSeriesProgressStatus;
}

export async function fetchAdminSeriesProgressStatus(): Promise<AdminSeriesProgressStatus> {
  const res = await apiClient.get<AdminSeriesProgressStatus>('/admin/system/series-progress');
  return res.data;
}

export async function updateAdminSeriesProgressMode(
  mode: SeriesProgressMode,
): Promise<AdminSeriesProgressStatus> {
  const res = await apiClient.patch<AdminSeriesProgressStatus>('/admin/system/series-progress/mode', {
    mode,
  });
  return res.data;
}

export async function triggerAdminSeriesProgressCheck(): Promise<AdminRunProgressCheckResponse> {
  const res = await apiClient.post<AdminRunProgressCheckResponse>('/admin/system/series-progress/check');
  return res.data;
}
