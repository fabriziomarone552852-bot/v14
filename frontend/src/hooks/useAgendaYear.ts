// frontend/src/hooks/useAgendaYear.ts
import { useEffect } from 'react';
import { useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import {
  useWatchCalendarLoadGuard,
  type WatchCalendarLoadIssueReason,
} from '@/hooks/trackers/useWatchCalendarLoadGuard';
import type { DbYearlyEntry, DbBingoEntry } from '@/types/yearlyentries';
import type { DbEvent } from '@/types/events';
import type { DbTask } from '@/types/tasks';
import type { DailyEntry } from '@/types/dailyentries';
import type { Habit } from '@/types/habits';

export interface SyncYearApiPayload {
  year: number;
  entries?: DbYearlyEntry[];
  bingo?: DbBingoEntry[];
  events?: DbEvent[];
  tasks?: DbTask[];
  daily_entries?: DailyEntry[];
  habits?: Habit[];
}

export interface SyncYearResponse {
  year: number;
  entries: DbYearlyEntry[];
  bingo: DbBingoEntry[];
  events: DbEvent[];
  tasks: DbTask[];
  dailyEntries: DailyEntry[];
  habits: Habit[];
}

const YEAR_SYNC_STALE_TIME_MS = 5 * 60 * 1000;
const YEAR_SYNC_GC_TIME_MS = 30 * 60 * 1000;
const ADJACENT_PREFETCH_IDLE_DELAY_MS = 150;

export function getYearSyncLoadIssueMessage(
  reason: WatchCalendarLoadIssueReason | null
): string | null {
  if (reason === 'error') {
    return "Impossibile caricare i dati dell'anno selezionato.";
  }
  if (reason === 'paused') {
    return "Connessione in attesa. Tocca Riprova per caricare l'anno.";
  }
  if (reason === 'timeout') {
    return "Il caricamento dell'anno sta impiegando più del previsto.";
  }
  return null;
}

export const fetchYearData = async (
  year: number,
  signal?: AbortSignal
): Promise<SyncYearResponse> => {
  const raw = await api.get<SyncYearApiPayload>(`/sync/year?year=${year}`, { signal });
  if (!raw) {
    throw new Error(`Impossibile caricare i dati dell'anno ${year}`);
  }

  const bingo = Array.isArray(raw.bingo)
    ? [...raw.bingo].sort((a, b) => (a.posizione ?? a.id) - (b.posizione ?? b.id))
    : [];
  const dailyEntries = Array.isArray(raw.daily_entries)
    ? raw.daily_entries.filter((e) => e.tipo === 'PX')
    : [];

  return {
    year: typeof raw.year === 'number' ? raw.year : year,
    entries: Array.isArray(raw.entries) ? raw.entries : [],
    bingo,
    events: Array.isArray(raw.events) ? raw.events : [],
    tasks: Array.isArray(raw.tasks) ? raw.tasks : [],
    dailyEntries,
    habits: Array.isArray(raw.habits) ? raw.habits : [],
  };
};

export const getYearSyncQueryOptions = (year: number) => ({
  queryKey: ['yearSync', year] as const,
  queryFn: ({ signal }: { signal: AbortSignal }) => fetchYearData(year, signal),
  staleTime: YEAR_SYNC_STALE_TIME_MS,
  gcTime: YEAR_SYNC_GC_TIME_MS,
});

export function resolveVisibleYearData(
  rawYearData: SyncYearResponse | undefined,
  selectedYear: number
): SyncYearResponse | undefined {
  return rawYearData && rawYearData.year === selectedYear ? rawYearData : undefined;
}

export function prefetchAdjacentYears(queryClient: QueryClient, year: number): void {
  const nextYear = year + 1;
  const prevYear = year - 1;

  void queryClient.prefetchQuery(getYearSyncQueryOptions(nextYear));
  void queryClient.prefetchQuery(getYearSyncQueryOptions(prevYear));
}

export interface UseAgendaYearOptions {
  slowTimeoutMs?: number;
  idleStallTimeoutMs?: number;
}

export const useAgendaYear = (year: number, options?: UseAgendaYearOptions) => {
  const queryClient = useQueryClient();
  const queryOptions = getYearSyncQueryOptions(year);
  const queryKey = queryOptions.queryKey;

  const {
    data: rawYearData,
    isPending,
    isFetching,
    isSuccess,
    isError,
    fetchStatus,
    refetch,
  } = useQuery<SyncYearResponse>(queryOptions);

  // Garantisce che anche cambiando anno velocemente siano esposti solo i dati dell'anno selezionato
  const yearData = resolveVisibleYearData(rawYearData, year);

  const loadGuard = useWatchCalendarLoadGuard({
    enabled: true,
    queryKey,
    isPending: isPending || yearData === undefined,
    isFetching,
    isPlaceholderData: false,
    isError,
    isPaused: fetchStatus === 'paused',
    refetch,
    slowTimeoutMs: options?.slowTimeoutMs,
    idleStallTimeoutMs: options?.idleStallTimeoutMs,
  });

  // Prefetch differito di year + 1 e year - 1 SOLO dopo il completamento dell'anno a schermo
  useEffect(() => {
    if (!isSuccess || isFetching || !yearData) return;

    const timerId = setTimeout(() => {
      prefetchAdjacentYears(queryClient, year);
    }, ADJACENT_PREFETCH_IDLE_DELAY_MS);

    return () => {
      clearTimeout(timerId);
    };
  }, [year, isSuccess, isFetching, yearData, queryClient]);

  return {
    yearData,
    isLoading: loadGuard.isLoading,
    isError,
    hasLoadIssue: loadGuard.hasLoadIssue,
    loadIssueReason: loadGuard.loadIssueReason,
    loadIssueMessage: getYearSyncLoadIssueMessage(loadGuard.loadIssueReason),
    retryYear: loadGuard.retryMonth,
    queryKey,
  };
};
