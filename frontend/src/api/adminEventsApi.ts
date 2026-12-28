// src/api/adminEventsApi.ts
import { apiClient } from './client';

export type AdminEventSortField = 'data_inizio' | 'titolo' | 'username' | 'category_name';
export type AdminGridDatePreset = 'all' | 'today' | '7days' | 'month' | 'year' | 'custom';
export type AdminEventTimeFilter = 'all' | 'all-day' | 'timed';

export interface AdminEventItem {
  id: number;
  user_id: number;
  username: string;
  titolo: string;
  descrizione?: string | null;
  data_inizio: string;
  data_fine?: string | null;
  tutto_il_giorno: boolean;
  luogo?: string | null;
  user_category_id?: number | null;
  category_name?: string | null;
  rrule?: string | null;
  linked_tasks_count?: number;
  is_text_masked?: boolean;
  has_anomaly?: boolean;
  anomaly_types?: string[];
}

export interface AdminEventUpdatePayload {
  titolo?: string;
  descrizione?: string | null;
  data_inizio?: string;
  data_fine?: string | null;
  tutto_il_giorno?: boolean;
  luogo?: string | null;
  user_category_id?: number | null;
  user_id?: number;
  rrule?: string | null;
}

export interface AdminCategoryOption {
  id: number;
  user_id: number;
  username?: string | null;
  category_name: string;
  colore?: string | null;
  genre: number;
}

export interface AdminEventsPageParams {
  limit?: number;
  cursor?: string | null;
  sort_by?: AdminEventSortField;
  sort_dir?: 'asc' | 'desc';
  date_preset?: AdminGridDatePreset;
  start_date?: string;
  end_date?: string;
  user_id?: number;
  category_id?: number;
  time_filter?: AdminEventTimeFilter;
  only_anomalies?: boolean;
  q?: string;
}

export interface AdminEventsPageResponse {
  items: AdminEventItem[];
  next_cursor: string | null;
  has_more: boolean;
  cursor_reset: boolean;
  total_count: number;
  filtered_count: number;
  anomalies_count: number;
}

export interface AdminBulkDeleteResponse {
  deleted_count: number;
  missing_ids: number[];
}

export async function fetchAdminEventsPage(
  params: AdminEventsPageParams,
  signal?: AbortSignal
): Promise<AdminEventsPageResponse> {
  const res = await apiClient.get<AdminEventsPageResponse>('/admin/events/page', {
    params: {
      limit: params.limit ?? 50,
      cursor: params.cursor || undefined,
      sort_by: params.sort_by ?? 'data_inizio',
      sort_dir: params.sort_dir ?? 'desc',
      date_preset:
        params.date_preset && params.date_preset !== 'all' && params.date_preset !== 'custom'
          ? params.date_preset
          : undefined,
      start_date: params.date_preset === 'custom' && params.start_date ? params.start_date : undefined,
      end_date: params.date_preset === 'custom' && params.end_date ? params.end_date : undefined,
      user_id: params.user_id,
      category_id: params.category_id,
      time_filter:
        params.time_filter && params.time_filter !== 'all' ? params.time_filter : undefined,
      only_anomalies: params.only_anomalies || undefined,
      q: params.q?.trim() || undefined,
    },
    signal,
  });
  return res.data;
}

export async function fetchAdminEvents(
  userId?: number,
  signal?: AbortSignal
): Promise<AdminEventItem[]> {
  const res = await apiClient.get<AdminEventItem[]>('/admin/events', {
    params: userId ? { user_id: userId } : undefined,
    signal,
  });
  return res.data;
}

export async function updateAdminEvent(
  eventId: number,
  payload: AdminEventUpdatePayload
): Promise<AdminEventItem> {
  const res = await apiClient.patch<AdminEventItem>(`/admin/events/${eventId}`, payload);
  return res.data;
}

export async function deleteAdminEvent(eventId: number): Promise<void> {
  await apiClient.delete(`/admin/events/${eventId}`);
}

export async function bulkDeleteAdminEvents(ids: number[]): Promise<AdminBulkDeleteResponse> {
  const res = await apiClient.post<AdminBulkDeleteResponse>('/admin/events/bulk-delete', { ids });
  return res.data;
}

export async function fetchAdminCategories(options?: {
  signal?: AbortSignal;
}): Promise<AdminCategoryOption[]> {
  const res = await apiClient.get<AdminCategoryOption[]>('/admin/categories', {
    signal: options?.signal,
  });
  return res.data;
}
