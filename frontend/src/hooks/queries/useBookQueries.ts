// src/hooks/queries/useBookQueries.ts
// Hook TanStack Query definitivi per il dominio Libri (`v15.10.0` Blocco 6).
// - AbortSignal ovunque, enabled solo quando visibile + feature flag rispettato, staleTime espliciti.
// - All'apertura sezione partono al massimo 3 richieste (`summary`, `stats`, `dailyQuote`);
//   `full-stats`, `sagas-summary`, `reading-calendar` e dettaglio partono solo on-demand o a schermata pronta.
import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query';
import { booksApi, type BookPreviewQueryParams } from '@/api/booksApi';
import { ENABLE_BOOKS_TRACKER } from '@/config/featureFlags';
import { bookKeys } from './bookKeys';
import type {
  BookGoogleOverviewResponse,
  BookPreviewRecommendationsRequest,
  BookPreviewResponse,
  BookSessionsPageResponse,
  BookSummaryItem,
  BookWorkDetailResponse,
  BookWorkRecommendationsResponse,
} from '@/types/books';
import type {
  BookDailyQuoteResponse,
  BookQuotesCursorPageResponse,
  BookSagaFullResponse,
  BookSagaSummaryItem,
} from '@/types/bookSocial';
import type {
  BookDashboardStatsResponse,
  BookFullStatsResponse,
  BookReadingCalendarMonthResponse,
  BookYearlyGoalResponse,
} from '@/types/bookStats';
import type { StatsPeriodRange } from '@/types/statsPeriod';

export const BOOKS_SUMMARY_STALE_MS = 1000 * 60 * 15; // 15 min (mutazioni aggiornano 0ms/0 GET)
export const BOOK_DETAIL_STALE_MS = 1000 * 60 * 5;
export const BOOK_STATS_STALE_MS = 1000 * 60 * 3;
export const BOOK_FULL_STATS_STALE_MS = 1000 * 60 * 5;
export const BOOK_CALENDAR_STALE_MS = 1000 * 60 * 5;
export const BOOK_SAGAS_STALE_MS = 1000 * 60 * 10;
export const BOOK_QUOTES_STALE_MS = 1000 * 60 * 5;
export const BOOK_RECS_STALE_MS = 1000 * 60 * 15;
export const BOOK_PREVIEW_STALE_MS = 1000 * 60 * 10;

export interface BookQueryGateOptions {
  enabled?: boolean;
  /** Permette ai test unitari/preview di forzare l'abilitazione anche se il flag di rilascio è false. */
  bypassFeatureFlag?: boolean;
}

function isBookQueryActive(options?: BookQueryGateOptions): boolean {
  const flagOk = Boolean(options?.bypassFeatureFlag) || ENABLE_BOOKS_TRACKER;
  return flagOk && (options?.enabled ?? true);
}

/**
 * 1/3 all'apertura sezione: libreria leggera 1:1 (`GET /trackers/books/summary`).
 */
export function useBooksSummary(options?: BookQueryGateOptions) {
  return useQuery<BookSummaryItem[]>({
    queryKey: bookKeys.summary(),
    queryFn: ({ signal }) => booksApi.getSummary(signal),
    enabled: isBookQueryActive(options),
    staleTime: BOOKS_SUMMARY_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

/**
 * 2/3 all'apertura sezione: contatori sintetici e obiettivo (`GET /trackers/books/stats`).
 */
export function useBookDashboardStats(
  year?: number | null,
  options?: BookQueryGateOptions
) {
  return useQuery<BookDashboardStatsResponse>({
    queryKey: bookKeys.stats(year),
    queryFn: ({ signal }) => booksApi.getDashboardStats({ year, signal }),
    enabled: isBookQueryActive(options),
    staleTime: BOOK_STATS_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

/**
 * 3/3 all'apertura sezione: citazione del giorno leggera (`GET /trackers/books/quotes/daily`).
 */
export function useBookDailyQuote(options?: BookQueryGateOptions) {
  return useQuery<BookDailyQuoteResponse>({
    queryKey: bookKeys.dailyQuote(),
    queryFn: ({ signal }) => booksApi.getDailyQuote(signal),
    enabled: isBookQueryActive(options),
    staleTime: BOOK_QUOTES_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

/**
 * Scheda completa Opera (`['trackers', 'book-detail', workId]`, fuori dal prefisso catalogo).
 * Se il server risponde con un'Opera canonica diversa perché unita (`redirected_from_work_id`),
 * aggiorna subito la chiave canonica e rimuove il duplicato della vecchia chiave unita.
 */
export function useBookWorkDetail(
  workId: number | null | undefined,
  options?: BookQueryGateOptions
) {
  const queryClient = useQueryClient();
  const active = Boolean(workId && workId > 0) && isBookQueryActive(options);

  return useQuery<BookWorkDetailResponse>({
    queryKey: bookKeys.detail(workId),
    queryFn: async ({ signal }) => {
      const requestedId = workId as number;
      const detail = await booksApi.getWorkDetail(requestedId, signal);
      if (detail.work_id !== requestedId) {
        queryClient.setQueryData<BookWorkDetailResponse>(bookKeys.detail(detail.work_id), detail);
        // Rimuove il vecchio workId unito dalla cache summary e dalla cache detail per non lasciare doppioni
        queryClient.setQueryData<BookSummaryItem[]>(bookKeys.summary(), (old) => {
          if (!old) return old;
          const hasCanonical = old.some((item) => item.work_id === detail.work_id);
          if (hasCanonical) {
            return old.filter((item) => item.work_id !== requestedId);
          }
          return old.map((item) =>
            item.work_id === requestedId ? { ...item, work_id: detail.work_id } : item
          );
        });
        queueMicrotask(() => {
          queryClient.removeQueries({
            queryKey: bookKeys.detail(requestedId),
            exact: true,
          });
        });
      }
      return detail;
    },
    enabled: active,
    staleTime: BOOK_DETAIL_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

/**
 * Paginazione sessioni di lettura a cursore (`0 OFFSET`). Solo la 1ª pagina viene salvata in IndexedDB.
 */
export function useBookSessionsInfinite(
  workId: number | null | undefined,
  options?: BookQueryGateOptions & { limit?: number }
) {
  const active = Boolean(workId && workId > 0) && isBookQueryActive(options);
  return useInfiniteQuery<BookSessionsPageResponse>({
    queryKey: bookKeys.sessions(workId),
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      booksApi.getSessionsPage(workId as number, {
        cursor: typeof pageParam === 'string' ? pageParam : null,
        limit: options?.limit ?? 30,
        signal,
      }),
    getNextPageParam: (lastPage) =>
      lastPage.has_more && lastPage.next_cursor ? lastPage.next_cursor : undefined,
    enabled: active,
    staleTime: BOOK_DETAIL_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

/**
 * Trama Google Books on-demand: chiamata separata, MAI salvata in IndexedDB.
 * Offline restituisce subito un messaggio pulito senza errori né cache persistente.
 */
export function useBookGoogleOverview(
  workId: number | null | undefined,
  options?: BookQueryGateOptions
) {
  const active = Boolean(workId && workId > 0) && isBookQueryActive(options);
  return useQuery<BookGoogleOverviewResponse>({
    queryKey: bookKeys.googleOverview(workId),
    queryFn: async ({ signal }) => {
      if (typeof navigator !== 'undefined' && navigator.onLine === false) {
        return {
          work_id: workId as number,
          google_books_id: null,
          overview: null,
          attribution_label: 'Powered by Google',
          source_url: null,
          available: false,
          message: 'Trama non disponibile senza connessione',
        };
      }
      return booksApi.getGoogleOverview(workId as number, signal);
    },
    enabled: active,
    staleTime: 0,
    gcTime: 1000 * 60 * 5,
    retry: false,
    refetchOnWindowFocus: false,
  });
}

/**
 * Consigliati del Motore di Vita predefinito (zero chiamate a Big Book, mai persistiti offline).
 */
export function useBookRecommendations(
  workId: number | null | undefined,
  options?: BookQueryGateOptions & { limit?: number; includeExternal?: boolean }
) {
  const limit = options?.limit ?? 6;
  const active = Boolean(workId && workId > 0) && isBookQueryActive(options);
  return useQuery<BookWorkRecommendationsResponse>({
    queryKey: bookKeys.recommendations(workId, limit),
    queryFn: ({ signal }) =>
      booksApi.getRecommendations(workId as number, {
        limit,
        includeExternal: options?.includeExternal ?? true,
        signal,
      }),
    enabled: active,
    staleTime: BOOK_RECS_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

export function useBookPreviewRecommendations(
  payload: BookPreviewRecommendationsRequest | null | undefined,
  options?: BookQueryGateOptions
) {
  const limit = payload?.limit ?? 6;
  const stableKey = payload
    ? `${payload.title.trim().toLowerCase()}|${(payload.authors ?? []).join(',').toLowerCase()}|${payload.genres ?? ''}|${payload.openlibrary_work_id ?? ''}`
    : '';
  const active = Boolean(payload && payload.title.trim()) && isBookQueryActive(options);
  return useQuery<BookWorkRecommendationsResponse>({
    queryKey: bookKeys.previewRecommendations(stableKey, limit),
    queryFn: ({ signal }) =>
      booksApi.getPreviewRecommendations(
        { ...(payload as BookPreviewRecommendationsRequest), limit },
        signal
      ),
    enabled: active,
    staleTime: BOOK_PREVIEW_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

/**
 * Anteprima in sola lettura di un risultato ricerca (zero scritture DB, mai persistita offline).
 */
export function useBookPreview(
  params: BookPreviewQueryParams | null,
  options?: BookQueryGateOptions
) {
  const previewKey = params
    ? `${params.source ?? 'any'}:${params.isbn_13 ?? ''}:${params.apple_track_id ?? ''}:${params.google_books_id ?? ''}:${params.openlibrary_edition_key ?? ''}:${params.title}`
    : '';
  const active = Boolean(params && params.title.trim()) && isBookQueryActive(options);
  return useQuery<BookPreviewResponse>({
    queryKey: bookKeys.preview(previewKey),
    queryFn: ({ signal }) => booksApi.getPreview(params as BookPreviewQueryParams, signal),
    enabled: active,
    staleTime: BOOK_PREVIEW_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

/**
 * Statistiche complete: abilitate solo a schermata pronta / apertura modale statistiche (`enabled` default `false`).
 */
export function useBookFullStats(
  period?: StatsPeriodRange,
  options?: BookQueryGateOptions
) {
  const startDate = period?.startDate ?? null;
  const endDate = period?.endDate ?? null;
  return useQuery<BookFullStatsResponse>({
    queryKey: bookKeys.fullStats(startDate, endDate),
    queryFn: ({ signal }) => booksApi.getFullStats({ startDate, endDate, signal }),
    enabled: isBookQueryActive({ ...options, enabled: options?.enabled ?? false }),
    staleTime: BOOK_FULL_STATS_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

/**
 * Calendario mensile lettura (`Europe/Rome`): abilitato solo quando aperto (`enabled` default `false`).
 */
export function useBookReadingCalendar(
  year: number,
  month: number,
  options?: BookQueryGateOptions
) {
  return useQuery<BookReadingCalendarMonthResponse>({
    queryKey: bookKeys.readingCalendar(year, month),
    queryFn: ({ signal }) => booksApi.getReadingCalendar(year, month, signal),
    enabled: isBookQueryActive({ ...options, enabled: options?.enabled ?? false }),
    staleTime: BOOK_CALENDAR_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

export function useBookYearlyGoal(
  year?: number | null,
  options?: BookQueryGateOptions
) {
  return useQuery<BookYearlyGoalResponse>({
    queryKey: bookKeys.goal(year),
    queryFn: ({ signal }) => booksApi.getYearlyGoal({ year, signal }),
    enabled: isBookQueryActive(options),
    staleTime: BOOK_STATS_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

/**
 * Saghe dell'utente: parte solo a schermata pronta / apertura tab Saghe (`enabled` default `false`).
 */
export function useBookSagasSummary(options?: BookQueryGateOptions) {
  return useQuery<BookSagaSummaryItem[]>({
    queryKey: bookKeys.sagasSummary(),
    queryFn: ({ signal }) => booksApi.getSagasSummary(signal),
    enabled: isBookQueryActive({ ...options, enabled: options?.enabled ?? false }),
    staleTime: BOOK_SAGAS_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

export function useBookFullSagas(
  params: {
    workId?: number | null;
    title?: string | null;
    author?: string | null;
    originalTitle?: string | null;
  } | null,
  options?: BookQueryGateOptions
) {
  const validWorkId = params?.workId && params.workId > 0 ? params.workId : null;
  const cleanTitle = params?.title?.trim() || '';
  const cleanAuthor = params?.author?.trim() || '';
  const cleanOriginal = params?.originalTitle?.trim() || '';
  const lookupKey = validWorkId
    ? `work:${validWorkId}`
    : `${cleanTitle.toLowerCase()}|${cleanAuthor.toLowerCase()}|${cleanOriginal.toLowerCase()}`;
  const hasLookup = Boolean(validWorkId || cleanTitle);
  return useQuery<BookSagaFullResponse>({
    queryKey: bookKeys.sagasFull(lookupKey),
    queryFn: ({ signal }) =>
      booksApi.getFullSagas(
        {
          workId: validWorkId,
          title: cleanTitle || null,
          author: cleanAuthor || null,
          originalTitle: cleanOriginal || null,
        },
        signal
      ),
    enabled: hasLookup && isBookQueryActive({ ...options, enabled: options?.enabled ?? false }),
    staleTime: BOOK_SAGAS_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

export function useBookSagaDetail(
  sagaId: number | null | undefined,
  options?: BookQueryGateOptions
) {
  const active = Boolean(sagaId && sagaId > 0) && isBookQueryActive(options);
  return useQuery<BookSagaSummaryItem>({
    queryKey: bookKeys.sagaDetail(sagaId),
    queryFn: ({ signal }) => booksApi.getSagaDetail(sagaId as number, signal),
    enabled: active,
    staleTime: BOOK_SAGAS_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

/**
 * Elenco citazioni a cursore keyset (`0 OFFSET`). Solo la 1ª pagina viene salvata in IndexedDB.
 */
export function useBookQuotesInfinite(
  options?: BookQueryGateOptions & { workId?: number | null; limit?: number }
) {
  return useInfiniteQuery<BookQuotesCursorPageResponse>({
    queryKey: bookKeys.quotes(options?.workId ?? null),
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      booksApi.getQuotesPage({
        cursor: typeof pageParam === 'string' ? pageParam : null,
        limit: options?.limit ?? 30,
        workId: options?.workId ?? null,
        signal,
      }),
    getNextPageParam: (lastPage) =>
      lastPage.has_more && lastPage.next_cursor ? lastPage.next_cursor : undefined,
    enabled: isBookQueryActive({ ...options, enabled: options?.enabled ?? false }),
    staleTime: BOOK_QUOTES_STALE_MS,
    refetchOnWindowFocus: false,
  });
}
