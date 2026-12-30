// src/api/booksProgressApi.ts
// Client HTTP tipizzato per Progressi, Cambio Edizione, "L'ho letto", Stati, Sessioni e Letture (Blocco 4B / 6).
import { api } from './apiService';
import type {
  BookEditionSwitchConfirmRequest,
  BookEditionSwitchPreviewResponse,
  BookLogDeletePreviewResponse,
  BookLogRecalculateRequest,
  BookLogUpdateRequest,
  BookMutationResponse,
  BookProgressUpdateRequest,
  BookReadCompleteRequest,
  BookRemovePreviewResponse,
  BookRestartOrRereadRequest,
  BookSessionUpdateRequest,
  BookTrackingPatchRequest,
} from '@/types/books';

export const booksProgressApi = {
  updateProgress: async (
    workId: number,
    payload: BookProgressUpdateRequest
  ): Promise<BookMutationResponse> => {
    const res = await api.post<BookMutationResponse, BookProgressUpdateRequest>(
      `/trackers/books/${workId}/progress`,
      payload
    );
    if (!res) throw new Error('Impossibile salvare il progresso.');
    return res;
  },

  previewSwitchEdition: async (
    workId: number,
    toEditionId: number,
    signal?: AbortSignal
  ): Promise<BookEditionSwitchPreviewResponse> => {
    const res = await api.get<BookEditionSwitchPreviewResponse>(
      `/trackers/books/${workId}/switch-edition/preview?to_edition_id=${toEditionId}`,
      { signal }
    );
    if (!res) throw new Error('Anteprima cambio edizione non disponibile.');
    return res;
  },

  confirmSwitchEdition: async (
    workId: number,
    payload: BookEditionSwitchConfirmRequest
  ): Promise<BookMutationResponse> => {
    const res = await api.post<BookMutationResponse, BookEditionSwitchConfirmRequest>(
      `/trackers/books/${workId}/switch-edition`,
      payload
    );
    if (!res) throw new Error('Impossibile cambiare edizione.');
    return res;
  },

  completeRead: async (
    workId: number,
    payload: BookReadCompleteRequest
  ): Promise<BookMutationResponse> => {
    const res = await api.post<BookMutationResponse, BookReadCompleteRequest>(
      `/trackers/books/${workId}/read-complete`,
      payload
    );
    if (!res) throw new Error('Impossibile completare la lettura.');
    return res;
  },

  patchTracking: async (
    workId: number,
    payload: BookTrackingPatchRequest
  ): Promise<BookMutationResponse> => {
    const res = await api.patch<BookMutationResponse, BookTrackingPatchRequest>(
      `/trackers/books/${workId}`,
      payload
    );
    if (!res) throw new Error('Impossibile aggiornare il libro.');
    return res;
  },

  resumeReading: async (workId: number): Promise<BookMutationResponse> => {
    const res = await api.post<BookMutationResponse>(`/trackers/books/${workId}/resume`);
    if (!res) throw new Error('Impossibile riprendere la lettura.');
    return res;
  },

  restartAfterDrop: async (
    workId: number,
    payload: BookRestartOrRereadRequest = {}
  ): Promise<BookMutationResponse> => {
    const res = await api.post<BookMutationResponse, BookRestartOrRereadRequest>(
      `/trackers/books/${workId}/restart`,
      payload
    );
    if (!res) throw new Error('Impossibile ricominciare da capo.');
    return res;
  },

  startReread: async (
    workId: number,
    payload: BookRestartOrRereadRequest = {}
  ): Promise<BookMutationResponse> => {
    const res = await api.post<BookMutationResponse, BookRestartOrRereadRequest>(
      `/trackers/books/${workId}/reread`,
      payload
    );
    if (!res) throw new Error('Impossibile avviare la rilettura.');
    return res;
  },

  updateSession: async (
    sessionId: number,
    payload: BookSessionUpdateRequest
  ): Promise<BookMutationResponse> => {
    const res = await api.patch<BookMutationResponse, BookSessionUpdateRequest>(
      `/trackers/books/sessions/${sessionId}`,
      payload
    );
    if (!res) throw new Error('Impossibile modificare la sessione.');
    return res;
  },

  deleteSession: async (sessionId: number): Promise<BookMutationResponse> => {
    const res = await api.delete<BookMutationResponse>(`/trackers/books/sessions/${sessionId}`);
    if (!res) throw new Error('Impossibile eliminare la sessione.');
    return res;
  },

  previewDeleteLog: async (
    logId: number,
    signal?: AbortSignal
  ): Promise<BookLogDeletePreviewResponse> => {
    const res = await api.get<BookLogDeletePreviewResponse>(
      `/trackers/books/logs/${logId}/delete-preview`,
      { signal }
    );
    if (!res) throw new Error('Anteprima eliminazione lettura non disponibile.');
    return res;
  },

  updateLog: async (logId: number, payload: BookLogUpdateRequest): Promise<BookMutationResponse> => {
    const res = await api.patch<BookMutationResponse, BookLogUpdateRequest>(
      `/trackers/books/logs/${logId}`,
      payload
    );
    if (!res) throw new Error('Impossibile modificare la lettura.');
    return res;
  },

  recalculateLogResidual: async (
    logId: number,
    payload: BookLogRecalculateRequest
  ): Promise<BookMutationResponse> => {
    const res = await api.post<BookMutationResponse, BookLogRecalculateRequest>(
      `/trackers/books/logs/${logId}/recalculate-residual`,
      payload
    );
    if (!res) throw new Error('Impossibile ricalcolare il residuo.');
    return res;
  },

  deleteLog: async (logId: number, confirm = false): Promise<BookMutationResponse> => {
    const res = await api.delete<BookMutationResponse>(
      `/trackers/books/logs/${logId}?confirm=${confirm ? 'true' : 'false'}`
    );
    if (!res) throw new Error('Impossibile eliminare la lettura.');
    return res;
  },

  previewRemoveFromLibrary: async (
    workId: number,
    signal?: AbortSignal
  ): Promise<BookRemovePreviewResponse> => {
    const res = await api.get<BookRemovePreviewResponse>(
      `/trackers/books/${workId}/remove-preview`,
      { signal }
    );
    if (!res) throw new Error('Anteprima rimozione libro non disponibile.');
    return res;
  },

  removeFromLibrary: async (
    workId: number,
    options?: { confirm?: boolean; purgeHistory?: boolean; confirmPurgeHistory?: boolean }
  ): Promise<BookMutationResponse> => {
    const params = new URLSearchParams({
      confirm: options?.confirm ? 'true' : 'false',
      purge_history: options?.purgeHistory ? 'true' : 'false',
      confirm_purge_history: options?.confirmPurgeHistory ? 'true' : 'false',
    });
    const res = await api.delete<BookMutationResponse>(
      `/trackers/books/${workId}?${params.toString()}`
    );
    if (!res) throw new Error('Impossibile rimuovere il libro.');
    return res;
  },
};
