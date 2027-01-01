// src/api/booksApi.ts
// Client HTTP tipizzato per Libreria, Scheda, Ricerca, Consigliati e Statistiche Libri.
// Le operazioni di progresso/stati e possesso/saghe/citazioni sono delegate a `booksProgressApi` e `booksSocialApi`.
import { api } from './apiService';
import { booksProgressApi } from './booksProgressApi';
import { booksSocialApi } from './booksSocialApi';
import type {
  BookAuthorDetailResponse,
  BookEditionDetailItem,
  BookGoogleOverviewResponse,
  BookPaginatedSearch,
  BookPreviewRecommendationsRequest,
  BookPreviewResponse,
  BookSessionsPageResponse,
  BookSummaryItem,
  BookWorkAddRequest,
  BookWorkDetailResponse,
  BookWorkEditionCreateRequest,
  BookWorkIngestResponse,
  BookWorkManualCreateRequest,
  BookWorkRecommendationsResponse,
} from '@/types/books';
import type {
  BookDashboardStatsResponse,
  BookFullStatsResponse,
  BookReadingCalendarMonthResponse,
  BookYearlyGoalResponse,
  BookYearlyGoalUpdateRequest,
} from '@/types/bookStats';
import type {
  BookSagaFullResponse,
  BookSagaSuggestionResponse,
} from '@/types/bookSocial';

export interface BookPreviewQueryParams {
  title: string;
  source?: string;
  author?: string | null;
  isbn_13?: string | null;
  isbn_10?: string | null;
  google_books_id?: string | null;
  apple_track_id?: string | null;
  openlibrary_work_id?: string | null;
  openlibrary_edition_key?: string | null;
  openlibrary_cover_id?: number | null;
  cover_url?: string | null;
  overview?: string | null;
  source_url?: string | null;
  publisher?: string | null;
  published_date?: string | null;
  published_year?: number | null;
  page_count?: number | null;
  language?: string | null;
  genres?: string | null;
  format?: string;
}

export const booksApi = {
  // --- Libreria & Scheda (Blocco 4A) ---
  getSummary: async (signal?: AbortSignal): Promise<BookSummaryItem[]> => {
    const res = await api.get<BookSummaryItem[]>('/trackers/books/summary', { signal });
    return res ?? [];
  },

  getWorkDetail: async (workId: number, signal?: AbortSignal): Promise<BookWorkDetailResponse> => {
    const res = await api.get<BookWorkDetailResponse>(`/trackers/books/${workId}`, { signal });
    if (!res) throw new Error('Scheda libro non trovata.');
    return res;
  },

  getSessionsPage: async (
    workId: number,
    options?: { cursor?: string | null; limit?: number; signal?: AbortSignal }
  ): Promise<BookSessionsPageResponse> => {
    const params = new URLSearchParams();
    if (options?.cursor) params.set('cursor', options.cursor);
    if (options?.limit != null) params.set('limit', String(options.limit));
    const qs = params.toString();
    const res = await api.get<BookSessionsPageResponse>(
      `/trackers/books/${workId}/sessions${qs ? `?${qs}` : ''}`,
      { signal: options?.signal }
    );
    if (!res) throw new Error('Impossibile caricare le sessioni di lettura.');
    return res;
  },

  getGoogleOverview: async (
    workId: number,
    signal?: AbortSignal
  ): Promise<BookGoogleOverviewResponse> => {
    const res = await api.get<BookGoogleOverviewResponse>(
      `/trackers/books/${workId}/google-overview`,
      { signal }
    );
    if (!res) {
      return {
        work_id: workId,
        google_books_id: null,
        overview: null,
        attribution_label: 'Powered by Google',
        source_url: null,
        available: false,
        message: 'Trama Google non disponibile.',
      };
    }
    return res;
  },

  getPreviewRecommendations: async (
    payload: BookPreviewRecommendationsRequest,
    signal?: AbortSignal
  ): Promise<BookWorkRecommendationsResponse> => {
    const res = await api.post<BookWorkRecommendationsResponse>(
      '/trackers/books/preview-recommendations',
      payload,
      { signal }
    );
    if (!res) {
      return {
        work_id: 0,
        provider: 'vita',
        recommendations: [],
        fallback_used: false,
        attribution_label: null,
        attribution_url: null,
        message: 'Nessun libro consigliato disponibile al momento.',
        quota_used_today_utc: null,
        quota_daily_limit_utc: null,
      };
    }
    return res;
  },

  // --- Ricerca progressiva, Anteprima & Aggiunta (Blocco 2A) ---
  searchLocal: async (
    query: string,
    options?: { page?: number; signal?: AbortSignal }
  ): Promise<BookPaginatedSearch> => {
    const params = new URLSearchParams({ query, page: String(options?.page ?? 1) });
    const res = await api.get<BookPaginatedSearch>(
      `/trackers/books/search/local?${params.toString()}`,
      { signal: options?.signal }
    );
    if (!res) throw new Error('Errore nella ricerca locale libri.');
    return res;
  },

  searchExternal: async (
    query: string,
    options?: { page?: number; lang?: string; signal?: AbortSignal }
  ): Promise<BookPaginatedSearch> => {
    const params = new URLSearchParams({
      query,
      page: String(options?.page ?? 1),
      lang: options?.lang ?? 'it',
    });
    const res = await api.get<BookPaginatedSearch>(
      `/trackers/books/search?${params.toString()}`,
      { signal: options?.signal }
    );
    if (!res) throw new Error('Errore nella ricerca libri.');
    return res;
  },

  completePendingSearch: async (
    query: string,
    sources: ReadonlyArray<string>,
    options?: { page?: number; lang?: string; signal?: AbortSignal }
  ): Promise<BookPaginatedSearch> => {
    const params = new URLSearchParams({
      query,
      sources: sources.join(','),
      page: String(options?.page ?? 1),
      lang: options?.lang ?? 'it',
    });
    const res = await api.get<BookPaginatedSearch>(
      `/trackers/books/search/complete?${params.toString()}`,
      { signal: options?.signal }
    );
    if (!res) throw new Error('Errore nel completamento ricerca libri.');
    return res;
  },

  getPreview: async (
    paramsInput: BookPreviewQueryParams,
    signal?: AbortSignal
  ): Promise<BookPreviewResponse> => {
    const params = new URLSearchParams();
    params.set('title', paramsInput.title);
    if (paramsInput.source) params.set('source', paramsInput.source);
    if (paramsInput.author) params.set('author', paramsInput.author);
    if (paramsInput.isbn_13) params.set('isbn_13', paramsInput.isbn_13);
    if (paramsInput.isbn_10) params.set('isbn_10', paramsInput.isbn_10);
    if (paramsInput.google_books_id) params.set('google_books_id', paramsInput.google_books_id);
    if (paramsInput.apple_track_id) params.set('apple_track_id', paramsInput.apple_track_id);
    if (paramsInput.openlibrary_work_id) params.set('openlibrary_work_id', paramsInput.openlibrary_work_id);
    if (paramsInput.openlibrary_edition_key) params.set('openlibrary_edition_key', paramsInput.openlibrary_edition_key);
    if (paramsInput.openlibrary_cover_id != null) params.set('openlibrary_cover_id', String(paramsInput.openlibrary_cover_id));
    if (paramsInput.cover_url) params.set('cover_url', paramsInput.cover_url);
    if (paramsInput.overview) params.set('overview', paramsInput.overview);
    if (paramsInput.source_url) params.set('source_url', paramsInput.source_url);
    if (paramsInput.publisher) params.set('publisher', paramsInput.publisher);
    if (paramsInput.published_date) params.set('published_date', paramsInput.published_date);
    if (paramsInput.published_year != null) params.set('published_year', String(paramsInput.published_year));
    if (paramsInput.page_count != null) params.set('page_count', String(paramsInput.page_count));
    if (paramsInput.language) params.set('language', paramsInput.language);
    if (paramsInput.genres) params.set('genres', paramsInput.genres);
    if (paramsInput.format) params.set('format', paramsInput.format);
    const res = await api.get<BookPreviewResponse>(`/trackers/books/preview?${params.toString()}`, {
      signal,
    });
    if (!res) throw new Error('Anteprima libro non disponibile.');
    return res;
  },

  addWork: async (payload: BookWorkAddRequest): Promise<BookWorkIngestResponse> => {
    const res = await api.post<BookWorkIngestResponse, BookWorkAddRequest>('/trackers/books', payload);
    if (!res) throw new Error('Impossibile aggiungere il libro.');
    return res;
  },

  createManualWork: async (payload: BookWorkManualCreateRequest): Promise<BookWorkIngestResponse> => {
    const res = await api.post<BookWorkIngestResponse, BookWorkManualCreateRequest>(
      '/trackers/books/manual',
      payload
    );
    if (!res) throw new Error('Impossibile creare il libro manuale.');
    return res;
  },

  addEditionToWork: async (
    workId: number,
    payload: BookWorkEditionCreateRequest
  ): Promise<BookEditionDetailItem> => {
    const res = await api.post<BookEditionDetailItem, BookWorkEditionCreateRequest>(
      `/trackers/books/${workId}/editions`,
      payload
    );
    if (!res) throw new Error("Impossibile aggiungere l'edizione.");
    return res;
  },

  // --- Consigliati (Blocco 3) ---
  getRecommendations: async (
    workId: number,
    options?: { limit?: number; includeExternal?: boolean; signal?: AbortSignal }
  ): Promise<BookWorkRecommendationsResponse> => {
    const params = new URLSearchParams();
    if (options?.limit != null) params.set('limit', String(options.limit));
    if (options?.includeExternal !== undefined) {
      params.set('include_external', options.includeExternal ? 'true' : 'false');
    }
    const qs = params.toString();
    const res = await api.get<BookWorkRecommendationsResponse>(
      `/trackers/books/${workId}/recommendations${qs ? `?${qs}` : ''}`,
      { signal: options?.signal }
    );
    if (!res) throw new Error('Impossibile caricare i consigliati.');
    return res;
  },

  fetchSimilarLiveBigBook: async (
    workId: number,
    options?: { limit?: number; signal?: AbortSignal }
  ): Promise<BookWorkRecommendationsResponse> => {
    const params = new URLSearchParams();
    if (options?.limit != null) params.set('limit', String(options.limit));
    const qs = params.toString();
    const res = await api.post<BookWorkRecommendationsResponse>(
      `/trackers/books/${workId}/similar-live${qs ? `?${qs}` : ''}`,
      undefined,
      { signal: options?.signal }
    );
    if (!res) throw new Error('Impossibile cercare altri libri simili.');
    return res;
  },

  // --- Progressi, Cambio Edizione, "L'ho letto", Stati & Correzioni (delegati a booksProgressApi) ---
  ...booksProgressApi,

  // --- Possesso, Saghe & Citazioni (Blocco 4C-1, delegati a booksSocialApi) ---
  ...booksSocialApi,

  // --- Statistiche, Calendario & Obiettivi (Blocco 5) ---
  getDashboardStats: async (
    options?: { year?: number | null; signal?: AbortSignal }
  ): Promise<BookDashboardStatsResponse> => {
    const qs = options?.year != null ? `?year=${options.year}` : '';
    const res = await api.get<BookDashboardStatsResponse>(`/trackers/books/stats${qs}`, {
      signal: options?.signal,
    });
    if (!res) throw new Error('Impossibile caricare i contatori libri.');
    return res;
  },

  getFullStats: async (options?: {
    startDate?: string | null;
    endDate?: string | null;
    signal?: AbortSignal;
  }): Promise<BookFullStatsResponse> => {
    const params = new URLSearchParams();
    if (options?.startDate) params.set('start_date', options.startDate);
    if (options?.endDate) params.set('end_date', options.endDate);
    const qs = params.toString();
    const res = await api.get<BookFullStatsResponse>(
      `/trackers/books/full-stats${qs ? `?${qs}` : ''}`,
      { signal: options?.signal }
    );
    if (!res) throw new Error('Impossibile caricare le statistiche complete libri.');
    return res;
  },

  getAuthorDetail: async (
    name: string,
    options?: { workId?: number | null; signal?: AbortSignal }
  ): Promise<BookAuthorDetailResponse> => {
    const params = new URLSearchParams({ name });
    if (options?.workId != null) params.set('work_id', String(options.workId));
    const res = await api.get<BookAuthorDetailResponse>(
      `/trackers/books/authors/detail?${params.toString()}`,
      { signal: options?.signal }
    );
    if (!res) throw new Error('Impossibile caricare la scheda autore.');
    return res;
  },

  getSagaSuggestion: async (
    workId: number,
    signal?: AbortSignal
  ): Promise<BookSagaSuggestionResponse> => {
    const res = await api.get<BookSagaSuggestionResponse>(
      `/trackers/books/${workId}/saga-suggestion`,
      { signal }
    );
    return res ?? { work_id: workId, available: false, suggestion: null };
  },

  getFullSagas: async (
    params: {
      workId?: number | null;
      title?: string | null;
      author?: string | null;
      originalTitle?: string | null;
    },
    signal?: AbortSignal
  ): Promise<BookSagaFullResponse> => {
    const qs = new URLSearchParams();
    if (params.workId != null && params.workId > 0) qs.set('work_id', String(params.workId));
    if (params.title?.trim()) qs.set('title', params.title.trim());
    if (params.author?.trim()) qs.set('author', params.author.trim());
    if (params.originalTitle?.trim()) qs.set('original_title', params.originalTitle.trim());
    const query = qs.toString();
    const res = await api.get<BookSagaFullResponse>(
      `/trackers/books/sagas/full${query ? `?${query}` : ''}`,
      { signal }
    );
    return res ?? { sagas: [], source_unavailable: false };
  },

  getReadingCalendar: async (
    year: number,
    month: number,
    signal?: AbortSignal
  ): Promise<BookReadingCalendarMonthResponse> => {
    const res = await api.get<BookReadingCalendarMonthResponse>(
      `/trackers/books/reading-calendar?year=${year}&month=${month}`,
      { signal }
    );
    if (!res) throw new Error('Impossibile caricare il calendario di lettura.');
    return res;
  },

  getYearlyGoal: async (
    options?: { year?: number | null; signal?: AbortSignal }
  ): Promise<BookYearlyGoalResponse> => {
    const qs = options?.year != null ? `?year=${options.year}` : '';
    const res = await api.get<BookYearlyGoalResponse>(`/trackers/books/goal${qs}`, {
      signal: options?.signal,
    });
    if (!res) throw new Error("Impossibile caricare l'obiettivo annuale libri.");
    return res;
  },

  updateYearlyGoal: async (
    payload: BookYearlyGoalUpdateRequest
  ): Promise<BookYearlyGoalResponse> => {
    const res = await api.put<BookYearlyGoalResponse, BookYearlyGoalUpdateRequest>(
      '/trackers/books/goal',
      payload
    );
    if (!res) throw new Error("Impossibile aggiornare l'obiettivo annuale libri.");
    return res;
  },
};
