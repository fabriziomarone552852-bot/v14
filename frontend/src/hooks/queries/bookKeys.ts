// src/hooks/queries/bookKeys.ts
import type { FriendsMediaType } from '@/types/friendsSection';

/**
 * Factory centralizzata delle query key TanStack Query per il dominio Libri (`v15.10.0` Blocco 6)
 * e per la Sezione Amici unificata (Blocco 4D — Film, Serie TV, Puntate e Libri).
 *
 * Isolamento prefissi:
 * - `['trackers', 'books', ...]` -> libreria leggera (`/summary`), contatori (`/stats`), obiettivo, citazioni, saghe,
 *   statistiche complete, calendario, ricerca, anteprima, consigliati, trama Google e Big Book.
 * - `['trackers', 'book-detail', workId]` -> scheda Opera on-demand, FUORI dal prefisso catalogo
 *   (evita refetch a cascata e abilita la persistenza offline 7 giorni con LRU 25 schede in IndexedDB).
 * - `['trackers', 'friends-section', mediaType, targetId]` -> Sezione Amici Livello 1 (mai persistita offline).
 * - `['trackers', 'friends-section-detail', mediaType, targetId, friendId, focusLogId]` -> Livello 2 on-demand.
 */
export const bookKeys = {
  catalogRoot: ['trackers', 'books'] as const,
  summary: () => ['trackers', 'books', 'summary'] as const,
  stats: (year?: number | null) =>
    year != null
      ? (['trackers', 'books', 'stats', year] as const)
      : (['trackers', 'books', 'stats'] as const),
  statsAll: () => ['trackers', 'books', 'stats'] as const,
  goal: (year?: number | null) =>
    year != null
      ? (['trackers', 'books', 'goal', year] as const)
      : (['trackers', 'books', 'goal'] as const),
  goalAll: () => ['trackers', 'books', 'goal'] as const,
  fullStatsAll: () => ['trackers', 'books', 'full-stats'] as const,
  fullStats: (startDate?: string | null, endDate?: string | null) =>
    ['trackers', 'books', 'full-stats', startDate ?? null, endDate ?? null] as const,
  authorsSagasStatsAll: () => ['trackers', 'books', 'authors-sagas-stats'] as const,
  authorsSagasStats: (startDate?: string | null, endDate?: string | null) =>
    ['trackers', 'books', 'authors-sagas-stats', startDate ?? null, endDate ?? null] as const,
  readingCalendarAll: () => ['trackers', 'books', 'reading-calendar'] as const,
  readingCalendar: (year: number, month: number) =>
    ['trackers', 'books', 'reading-calendar', year, month] as const,
  sagasSummary: () => ['trackers', 'books', 'sagas-summary'] as const,
  sagasFull: (lookupKey: string) => ['trackers', 'books', 'sagas-full', lookupKey] as const,
  sagaDetail: (sagaId?: number | null) =>
    ['trackers', 'books', 'sagas', sagaId ?? null] as const,
  quotesAll: () => ['trackers', 'books', 'quotes'] as const,
  quotesListRoot: () => ['trackers', 'books', 'quotes', 'list'] as const,
  quotes: (workId?: number | null) =>
    ['trackers', 'books', 'quotes', 'list', workId ?? null] as const,
  dailyQuote: () => ['trackers', 'books', 'quotes', 'daily'] as const,

  // Paginazione sessioni a cursore (sola 1ª pagina persistita)
  sessionsRoot: () => ['trackers', 'books', 'sessions'] as const,
  sessions: (workId?: number | null) =>
    ['trackers', 'books', 'sessions', workId ?? null] as const,

  // Query volatili (MAI persistite su dispositivo — escluse in `indexedDbPersister.ts`)
  googleOverview: (workId?: number | null) =>
    ['trackers', 'books', 'google-overview', workId ?? null] as const,
  recommendations: (workId?: number | null, limit = 6) =>
    ['trackers', 'books', 'recommendations', workId ?? null, limit] as const,
  previewRecommendations: (previewRecsKey: string, limit = 6) =>
    ['trackers', 'books', 'preview', 'recommendations', previewRecsKey, limit] as const,
  similarLive: (workId?: number | null, limit = 6) =>
    ['trackers', 'books', 'similar-live', workId ?? null, limit] as const,
  searchLocal: (query: string, page = 1) =>
    ['trackers', 'books', 'search-local', query, page] as const,
  search: (query: string, page = 1, lang = 'it') =>
    ['trackers', 'books', 'search', query, page, lang] as const,
  preview: (previewKey: string) =>
    ['trackers', 'books', 'preview', previewKey] as const,

  // Scheda Opera isolata fuori dal prefisso catalogo (LRU 25 in IndexedDB)
  detailsRoot: ['trackers', 'book-detail'] as const,
  detail: (workId?: number | null) =>
    ['trackers', 'book-detail', workId ?? null] as const,
};

export const friendsSectionKeys = {
  root: ['trackers', 'friends-section'] as const,
  detailsRoot: ['trackers', 'friends-section-detail'] as const,
  summary: (mediaType: FriendsMediaType, targetId?: number | null) =>
    ['trackers', 'friends-section', mediaType, targetId ?? null] as const,
  detail: (
    mediaType: FriendsMediaType,
    targetId?: number | null,
    friendId?: number | null,
    focusLogId?: number | null
  ) =>
    [
      'trackers',
      'friends-section-detail',
      mediaType,
      targetId ?? null,
      friendId ?? null,
      focusLogId ?? null,
    ] as const,
  locateLog: (
    mediaType: FriendsMediaType,
    targetId?: number | null,
    logId?: number | null
  ) => ['trackers', 'friends-section-locate', mediaType, targetId ?? null, logId ?? null] as const,
};
