import { useEffect } from 'react';
import { useQueryClient, type FetchQueryOptions, type QueryKey } from '@tanstack/react-query';
import { getDaysInMonth } from '@/utils/dateUtils';

export interface CalendarMonthBounds {
  year: number;
  month: number;
  daysInMonth: number;
  startStr: string;
  endStr: string;
}

export function getCalendarMonthBounds(year: number, month: number): CalendarMonthBounds {
  const normalized = new Date(year, month, 1);
  const y = normalized.getFullYear();
  const m = normalized.getMonth();
  const daysInMonth = getDaysInMonth(y, m);
  const mm = String(m + 1).padStart(2, '0');
  const dd = String(daysInMonth).padStart(2, '0');
  return {
    year: y,
    month: m,
    daysInMonth,
    startStr: `${y}-${mm}-01`,
    endStr: `${y}-${mm}-${dd}`,
  };
}

/**
 * Calcola i mesi adiacenti da precaricare per il Calendario Visioni:
 * - sempre il mese precedente `(year, month - 1)`;
 * - il mese successivo `(year, month + 1)` SOLO se non cade nel futuro rispetto a `referenceNow`.
 */
export function getAdjacentPrefetchMonths(
  year: number,
  month: number,
  referenceNow: Date = new Date()
): CalendarMonthBounds[] {
  const result: CalendarMonthBounds[] = [getCalendarMonthBounds(year, month - 1)];

  const nextCandidate = getCalendarMonthBounds(year, month + 1);
  const nowYear = referenceNow.getFullYear();
  const nowMonth = referenceNow.getMonth();
  const isNextInFuture =
    nextCandidate.year > nowYear ||
    (nextCandidate.year === nowYear && nextCandidate.month > nowMonth);

  if (!isNextInFuture) {
    result.push(nextCandidate);
  }

  return result;
}

/**
 * Estrae `(year, month)` dai dati placeholder (`date_str: "YYYY-MM-DD"`) così da mantenere
 * visibile la griglia del mese precedente mentre il nuovo mese non precaricato è in arrivo.
 */
export function resolveDisplayedCalendarMonth(
  targetYear: number,
  targetMonth: number,
  isPlaceholderData: boolean,
  firstItemDateStr: string | undefined
): { gridYear: number; gridMonth: number } {
  if (!isPlaceholderData || !firstItemDateStr) {
    return { gridYear: targetYear, gridMonth: targetMonth };
  }
  const parts = firstItemDateStr.split('-');
  if (parts.length < 2) {
    return { gridYear: targetYear, gridMonth: targetMonth };
  }
  const parsedYear = Number(parts[0]);
  const parsedMonth = Number(parts[1]) - 1;
  if (!Number.isFinite(parsedYear) || !Number.isFinite(parsedMonth) || parsedMonth < 0 || parsedMonth > 11) {
    return { gridYear: targetYear, gridMonth: targetMonth };
  }
  return { gridYear: parsedYear, gridMonth: parsedMonth };
}

export function usePrefetchAdjacentWatchCalendarMonths<
  TQueryFnData,
  TQueryKey extends QueryKey = QueryKey,
>(
  year: number,
  month: number,
  enabled: boolean,
  buildOptions: (
    startDate: string,
    endDate: string
  ) => FetchQueryOptions<TQueryFnData, Error, TQueryFnData, TQueryKey>
): void {
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!enabled) return;
    const neighbors = getAdjacentPrefetchMonths(year, month);
    for (const neighbor of neighbors) {
      void queryClient.prefetchQuery(buildOptions(neighbor.startStr, neighbor.endStr));
    }
  }, [year, month, enabled, queryClient, buildOptions]);
}
