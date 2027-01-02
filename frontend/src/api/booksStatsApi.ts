// src/api/booksStatsApi.ts
// Client HTTP dedicato a Statistiche, Autori e Saghe, Calendario Mensile e Obiettivi Libri.
import { api } from './apiService';
import type {
  BookAuthorsSagasStatsResponse,
  BookDashboardStatsResponse,
  BookFullStatsResponse,
  BookReadingCalendarMonthResponse,
  BookYearlyGoalResponse,
  BookYearlyGoalUpdateRequest,
} from '@/types/bookStats';

export const booksStatsApi = {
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

  getAuthorsSagasStats: async (options?: {
    startDate?: string | null;
    endDate?: string | null;
    signal?: AbortSignal;
  }): Promise<BookAuthorsSagasStatsResponse> => {
    const params = new URLSearchParams();
    if (options?.startDate) params.set('start_date', options.startDate);
    if (options?.endDate) params.set('end_date', options.endDate);
    const qs = params.toString();
    const res = await api.get<BookAuthorsSagasStatsResponse>(
      `/trackers/books/stats/authors-sagas${qs ? `?${qs}` : ''}`,
      { signal: options?.signal }
    );
    if (!res) throw new Error('Impossibile caricare autori e saghe.');
    return res;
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
