// src/hooks/queries/useBookStatsQueries.ts
// Hook TanStack Query on-demand per Statistiche, Autori e Saghe, Calendario e Obiettivi Libri.
import { useQuery } from '@tanstack/react-query';
import { booksApi } from '@/api/booksApi';
import { ENABLE_BOOKS_TRACKER } from '@/config/featureFlags';
import { bookKeys } from './bookKeys';
import type {
  BookAuthorsSagasStatsResponse,
  BookFullStatsResponse,
  BookReadingCalendarMonthResponse,
  BookYearlyGoalResponse,
} from '@/types/bookStats';
import type { StatsPeriodRange } from '@/types/statsPeriod';

export const BOOK_STATS_STALE_MS = 1000 * 60 * 3;
export const BOOK_FULL_STATS_STALE_MS = 1000 * 60 * 5;
export const BOOK_CALENDAR_STALE_MS = 1000 * 60 * 5;

export interface BookStatsQueryGateOptions {
  enabled?: boolean;
  allowWhenReleaseDisabled?: boolean;
}

function isBookStatsQueryActive(options?: BookStatsQueryGateOptions): boolean {
  const flagEnabled = options?.allowWhenReleaseDisabled ? true : ENABLE_BOOKS_TRACKER;
  return flagEnabled && (options?.enabled ?? true);
}

/** Statistiche complete: abilitate solo a schermata pronta / apertura modale (`enabled` default `false`). */
export function useBookFullStats(
  period?: StatsPeriodRange,
  options?: BookStatsQueryGateOptions
) {
  const startDate = period?.startDate ?? null;
  const endDate = period?.endDate ?? null;
  return useQuery<BookFullStatsResponse>({
    queryKey: bookKeys.fullStats(startDate, endDate),
    queryFn: ({ signal }) => booksApi.getFullStats({ startDate, endDate, signal }),
    enabled: isBookStatsQueryActive({ ...options, enabled: options?.enabled ?? false }),
    staleTime: BOOK_FULL_STATS_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

/** Scheda "Autori e saghe": caricata SOLO aprendo la scheda (`enabled` default `false`, 0 HTTP esterni). */
export function useBookAuthorsSagasStats(
  period?: StatsPeriodRange,
  options?: BookStatsQueryGateOptions
) {
  const startDate = period?.startDate ?? null;
  const endDate = period?.endDate ?? null;
  return useQuery<BookAuthorsSagasStatsResponse>({
    queryKey: bookKeys.authorsSagasStats(startDate, endDate),
    queryFn: ({ signal }) => booksApi.getAuthorsSagasStats({ startDate, endDate, signal }),
    enabled: isBookStatsQueryActive({ ...options, enabled: options?.enabled ?? false }),
    staleTime: BOOK_FULL_STATS_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

/** Calendario mensile lettura (`Europe/Rome`): abilitato solo quando aperto (`enabled` default `false`). */
export function useBookReadingCalendar(
  year: number,
  month: number,
  options?: BookStatsQueryGateOptions
) {
  return useQuery<BookReadingCalendarMonthResponse>({
    queryKey: bookKeys.readingCalendar(year, month),
    queryFn: ({ signal }) => booksApi.getReadingCalendar(year, month, signal),
    enabled: isBookStatsQueryActive({ ...options, enabled: options?.enabled ?? false }),
    staleTime: BOOK_CALENDAR_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

export function useBookYearlyGoal(
  year?: number | null,
  options?: BookStatsQueryGateOptions
) {
  return useQuery<BookYearlyGoalResponse>({
    queryKey: bookKeys.goal(year),
    queryFn: ({ signal }) => booksApi.getYearlyGoal({ year, signal }),
    enabled: isBookStatsQueryActive(options),
    staleTime: BOOK_STATS_STALE_MS,
    refetchOnWindowFocus: false,
  });
}
