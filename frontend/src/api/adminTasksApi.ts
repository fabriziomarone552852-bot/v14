// src/api/adminTasksApi.ts
import { apiClient } from './client';
import type { AdminBulkDeleteResponse, AdminGridDatePreset } from './adminEventsApi';

export type TaskPriority = 'Alta' | 'Media' | 'Bassa';
export type AdminTaskSortField =
  | 'data_scadenza'
  | 'titolo'
  | 'priorita'
  | 'username'
  | 'fatto'
  | 'category_name';
export type AdminTaskStatusFilter = 'all' | 'pending' | 'completed';

export interface AdminTaskItem {
  id: number;
  user_id: number;
  username: string;
  titolo: string;
  descrizione?: string | null;
  data_start: string;
  data_scadenza?: string | null;
  priorita: TaskPriority;
  fatto: boolean;
  data_fatto?: string | null;
  luogo?: string | null;
  user_category_id?: number | null;
  category_name?: string | null;
  parent_id?: number | null;
  is_text_masked?: boolean;
  has_anomaly?: boolean;
  anomaly_types?: string[];
}

export interface AdminTaskUpdatePayload {
  titolo?: string;
  descrizione?: string | null;
  data_start?: string;
  data_scadenza?: string | null;
  priorita?: TaskPriority;
  fatto?: boolean;
  luogo?: string | null;
  user_category_id?: number | null;
  user_id?: number;
}

export interface AdminTasksPageParams {
  limit?: number;
  cursor?: string | null;
  sort_by?: AdminTaskSortField;
  sort_dir?: 'asc' | 'desc';
  date_preset?: AdminGridDatePreset;
  start_date?: string;
  end_date?: string;
  user_id?: number;
  category_id?: number;
  priority?: TaskPriority | 'all';
  status?: AdminTaskStatusFilter;
  only_anomalies?: boolean;
  q?: string;
}

export interface AdminTasksPageResponse {
  items: AdminTaskItem[];
  next_cursor: string | null;
  has_more: boolean;
  cursor_reset: boolean;
  total_count: number;
  filtered_count: number;
  completed_count: number;
  anomalies_count: number;
}

export async function fetchAdminTasksPage(
  params: AdminTasksPageParams,
  signal?: AbortSignal
): Promise<AdminTasksPageResponse> {
  const res = await apiClient.get<AdminTasksPageResponse>('/admin/tasks/page', {
    params: {
      limit: params.limit ?? 50,
      cursor: params.cursor || undefined,
      sort_by: params.sort_by ?? 'data_scadenza',
      sort_dir: params.sort_dir ?? 'desc',
      date_preset:
        params.date_preset && params.date_preset !== 'all' && params.date_preset !== 'custom'
          ? params.date_preset
          : undefined,
      start_date: params.date_preset === 'custom' && params.start_date ? params.start_date : undefined,
      end_date: params.date_preset === 'custom' && params.end_date ? params.end_date : undefined,
      user_id: params.user_id,
      category_id: params.category_id,
      priority: params.priority && params.priority !== 'all' ? params.priority : undefined,
      status: params.status && params.status !== 'all' ? params.status : undefined,
      only_anomalies: params.only_anomalies || undefined,
      q: params.q?.trim() || undefined,
    },
    signal,
  });
  return res.data;
}

export async function fetchAdminTasks(
  userId?: number,
  signal?: AbortSignal
): Promise<AdminTaskItem[]> {
  const res = await apiClient.get<AdminTaskItem[]>('/admin/tasks', {
    params: userId ? { user_id: userId } : undefined,
    signal,
  });
  return res.data;
}

export async function updateAdminTask(
  taskId: number,
  payload: AdminTaskUpdatePayload
): Promise<AdminTaskItem> {
  const res = await apiClient.patch<AdminTaskItem>(`/admin/tasks/${taskId}`, payload);
  return res.data;
}

export async function deleteAdminTask(taskId: number): Promise<void> {
  await apiClient.delete(`/admin/tasks/${taskId}`);
}

export async function bulkDeleteAdminTasks(ids: number[]): Promise<AdminBulkDeleteResponse> {
  const res = await apiClient.post<AdminBulkDeleteResponse>('/admin/tasks/bulk-delete', { ids });
  return res.data;
}
