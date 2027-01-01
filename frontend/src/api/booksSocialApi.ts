// src/api/booksSocialApi.ts
// Client HTTP tipizzato per Possesso ("Ce l'ho"), Saghe N:M e Citazioni Libri (Blocco 4C-1 / 6).
import { api } from './apiService';
import type {
  BookDailyQuoteResponse,
  BookOwnershipMutationResponse,
  BookOwnershipUpsertRequest,
  BookQuoteCreateRequest,
  BookQuoteMutationResponse,
  BookQuoteUpdateRequest,
  BookQuotesCursorPageResponse,
  BookSagaCreateRequest,
  BookSagaDeletePreviewResponse,
  BookSagaLinkWorkRequest,
  BookSagaMutationResponse,
  BookSagaSummaryItem,
  BookSagaUpdateRequest,
} from '@/types/bookSocial';

export const booksSocialApi = {
  // --- Possesso "Ce l'ho" ---
  upsertOwnership: async (
    workId: number,
    payload: BookOwnershipUpsertRequest
  ): Promise<BookOwnershipMutationResponse> => {
    const res = await api.put<BookOwnershipMutationResponse, BookOwnershipUpsertRequest>(
      `/trackers/books/${workId}/ownership`,
      payload
    );
    if (!res) throw new Error('Impossibile aggiornare il possesso.');
    return res;
  },

  deleteOwnership: async (
    workId: number,
    ownedFormat: string,
    options?: { ownershipId?: number | null; bookEditionId?: number | null }
  ): Promise<BookOwnershipMutationResponse> => {
    const qs = new URLSearchParams();
    if (options?.ownershipId != null) qs.set('ownership_id', String(options.ownershipId));
    if (options?.bookEditionId != null) qs.set('book_edition_id', String(options.bookEditionId));
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    const res = await api.delete<BookOwnershipMutationResponse>(
      `/trackers/books/${workId}/ownership/${encodeURIComponent(ownedFormat)}${suffix}`
    );
    if (!res) throw new Error('Impossibile rimuovere il formato posseduto.');
    return res;
  },

  // --- Saghe N:M ---
  getSagasSummary: async (signal?: AbortSignal): Promise<BookSagaSummaryItem[]> => {
    const res = await api.get<BookSagaSummaryItem[]>('/trackers/books/sagas-summary', { signal });
    return res ?? [];
  },

  getSagaDetail: async (sagaId: number, signal?: AbortSignal): Promise<BookSagaSummaryItem> => {
    const res = await api.get<BookSagaSummaryItem>(`/trackers/books/sagas/${sagaId}`, { signal });
    if (!res) throw new Error('Saga non trovata.');
    return res;
  },

  createSaga: async (payload: BookSagaCreateRequest): Promise<BookSagaMutationResponse> => {
    const res = await api.post<BookSagaMutationResponse, BookSagaCreateRequest>(
      '/trackers/books/sagas',
      payload
    );
    if (!res) throw new Error('Impossibile creare la saga.');
    return res;
  },

  linkWorkToSaga: async (
    sagaId: number,
    payload: BookSagaLinkWorkRequest
  ): Promise<BookSagaMutationResponse> => {
    const res = await api.post<BookSagaMutationResponse, BookSagaLinkWorkRequest>(
      `/trackers/books/sagas/${sagaId}/works`,
      payload
    );
    if (!res) throw new Error('Impossibile collegare il libro alla saga.');
    return res;
  },

  updateSagaAdmin: async (
    sagaId: number,
    payload: BookSagaUpdateRequest
  ): Promise<BookSagaMutationResponse> => {
    const res = await api.patch<BookSagaMutationResponse, BookSagaUpdateRequest>(
      `/trackers/books/sagas/${sagaId}`,
      payload
    );
    if (!res) throw new Error('Impossibile aggiornare la saga.');
    return res;
  },

  unlinkWorkFromSagaAdmin: async (
    sagaId: number,
    workId: number
  ): Promise<BookSagaMutationResponse> => {
    const res = await api.delete<BookSagaMutationResponse>(
      `/trackers/books/sagas/${sagaId}/works/${workId}`
    );
    if (!res) throw new Error('Impossibile scollegare il libro dalla saga.');
    return res;
  },

  previewDeleteSagaAdmin: async (
    sagaId: number,
    signal?: AbortSignal
  ): Promise<BookSagaDeletePreviewResponse> => {
    const res = await api.get<BookSagaDeletePreviewResponse>(
      `/trackers/books/sagas/${sagaId}/delete-preview`,
      { signal }
    );
    if (!res) throw new Error('Anteprima eliminazione saga non disponibile.');
    return res;
  },

  deleteSagaAdmin: async (sagaId: number, confirm = false): Promise<BookSagaMutationResponse> => {
    const res = await api.delete<BookSagaMutationResponse>(
      `/trackers/books/sagas/${sagaId}?confirm=${confirm ? 'true' : 'false'}`
    );
    if (!res) throw new Error('Impossibile eliminare la saga.');
    return res;
  },

  // --- Citazioni a cursore & Citazione del giorno ---
  getQuotesPage: async (options?: {
    cursor?: string | null;
    limit?: number;
    workId?: number | null;
    signal?: AbortSignal;
  }): Promise<BookQuotesCursorPageResponse> => {
    const params = new URLSearchParams();
    if (options?.cursor) params.set('cursor', options.cursor);
    if (options?.limit != null) params.set('limit', String(options.limit));
    if (options?.workId != null) params.set('work_id', String(options.workId));
    const qs = params.toString();
    const res = await api.get<BookQuotesCursorPageResponse>(
      `/trackers/books/quotes${qs ? `?${qs}` : ''}`,
      { signal: options?.signal }
    );
    if (!res) throw new Error('Impossibile caricare le citazioni.');
    return res;
  },

  getDailyQuote: async (signal?: AbortSignal): Promise<BookDailyQuoteResponse> => {
    const res = await api.get<BookDailyQuoteResponse>('/trackers/books/quotes/daily', { signal });
    if (!res) throw new Error('Impossibile caricare la citazione del giorno.');
    return res;
  },

  createQuote: async (
    workId: number,
    payload: BookQuoteCreateRequest
  ): Promise<BookQuoteMutationResponse> => {
    const res = await api.post<BookQuoteMutationResponse, BookQuoteCreateRequest>(
      `/trackers/books/${workId}/quotes`,
      payload
    );
    if (!res) throw new Error('Impossibile salvare la citazione.');
    return res;
  },

  updateQuote: async (
    quoteId: number,
    payload: BookQuoteUpdateRequest
  ): Promise<BookQuoteMutationResponse> => {
    const res = await api.patch<BookQuoteMutationResponse, BookQuoteUpdateRequest>(
      `/trackers/books/quotes/${quoteId}`,
      payload
    );
    if (!res) throw new Error('Impossibile modificare la citazione.');
    return res;
  },

  deleteQuote: async (quoteId: number): Promise<BookQuoteMutationResponse> => {
    const res = await api.delete<BookQuoteMutationResponse>(`/trackers/books/quotes/${quoteId}`);
    if (!res) throw new Error('Impossibile eliminare la citazione.');
    return res;
  },
};
