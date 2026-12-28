// src/api/feedbackApi.ts
import { apiClient } from './client';
import type {
  FeedbackReport,
  FeedbackReportCreatePayload,
  FeedbackReportUpdatePayload,
  FeedbackFilterParams,
  FeedbackReportsPageParams,
  FeedbackReportsPageResponse,
} from '@/types/feedback';

/**
 * Invia una nuova segnalazione di bug, problema grafico o suggerimento.
 */
export async function createFeedbackReport(
  payload: FeedbackReportCreatePayload
): Promise<FeedbackReport> {
  const response = await apiClient.post<FeedbackReport>('/feedback/reports', payload);
  return response.data;
}

/**
 * Recupera una pagina di segnalazioni con cursore keyset e KPI aggregati dal server (SuperUser).
 */
export async function fetchFeedbackReportsPage(
  params: FeedbackReportsPageParams,
  signal?: AbortSignal
): Promise<FeedbackReportsPageResponse> {
  const response = await apiClient.get<FeedbackReportsPageResponse>('/feedback/reports/page', {
    params: {
      limit: params.limit ?? 30,
      cursor: params.cursor || undefined,
      status: params.status && params.status !== 'all' ? params.status : undefined,
      severity: params.severity && params.severity !== 'all' ? params.severity : undefined,
      type: params.type && params.type !== 'all' ? params.type : undefined,
      q: params.q?.trim() || undefined,
    },
    signal,
  });
  return response.data;
}

/**
 * Recupera l'elenco di tutte le segnalazioni (endpoint legacy, SuperUser).
 */
export async function fetchFeedbackReports(
  params?: FeedbackFilterParams,
  signal?: AbortSignal
): Promise<FeedbackReport[]> {
  const response = await apiClient.get<FeedbackReport[]>('/feedback/reports', {
    params: {
      status: params?.status || undefined,
      severity: params?.severity || undefined,
      type: params?.type || undefined,
      limit: params?.limit ?? undefined,
    },
    signal,
  });
  return response.data;
}

/**
 * Recupera le proprie segnalazioni inviate dall'utente autenticato.
 */
export async function fetchMyFeedbackReports(limit?: number): Promise<FeedbackReport[]> {
  const response = await apiClient.get<FeedbackReport[]>('/feedback/my-reports', {
    params: { limit: limit ?? undefined },
  });
  return response.data;
}

/**
 * Recupera il dettaglio di una singola segnalazione.
 */
export async function getFeedbackReport(reportId: number): Promise<FeedbackReport> {
  const response = await apiClient.get<FeedbackReport>(`/feedback/reports/${reportId}`);
  return response.data;
}

/**
 * Aggiorna lo stato o le note amministrative di una segnalazione (Riservato SuperUser).
 */
export async function updateFeedbackReport(
  reportId: number,
  payload: FeedbackReportUpdatePayload
): Promise<FeedbackReport> {
  const response = await apiClient.patch<FeedbackReport>(
    `/feedback/reports/${reportId}`,
    payload
  );
  return response.data;
}

/**
 * Elimina definitivamente una segnalazione (Riservato SuperUser).
 */
export async function deleteFeedbackReport(reportId: number): Promise<void> {
  await apiClient.delete(`/feedback/reports/${reportId}`);
}
