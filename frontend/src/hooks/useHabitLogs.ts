// src/hooks/useHabitLogs.ts
import { useCallback, useMemo } from 'react';
import { useInfiniteQuery } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import type { RoutinePeriod } from '@/components/day/RoutineColumn';
import { useQueryLoadGuard } from '@/hooks/ui/useQueryLoadGuard';

export interface HabitLogItem {
  id: number;
  habit_id: number;
  data_riferimento: string;
  count: number;
}

export interface HabitLogStatsSummary {
  total_logs: number;
  completed_days: number;
  current_streak: number;
  longest_streak: number;
}

export interface HabitLogPageResponse {
  items: HabitLogItem[];
  next_cursor: string | null;
  has_more: boolean;
  total_count: number;
  stats?: HabitLogStatsSummary;
}

export interface LogDisplayItem {
  date: string;
  done: number;
  target: number;
}

export interface MonthGroupedHabitLog {
  month: string;
  logs: LogDisplayItem[];
}

export const HABIT_LOG_PAGE_SIZE = 30;
const HABIT_LOGS_STALE_TIME_MS = 5 * 60 * 1000;

const MESI_IT = [
  'Gennaio',
  'Febbraio',
  'Marzo',
  'Aprile',
  'Maggio',
  'Giugno',
  'Luglio',
  'Agosto',
  'Settembre',
  'Ottobre',
  'Novembre',
  'Dicembre',
];

export async function fetchHabitLogsPage(
  habitId: number,
  cursor: string | undefined,
  signal?: AbortSignal
): Promise<HabitLogPageResponse> {
  const params: Record<string, string | number> = {
    habit_id: habitId,
    limit: HABIT_LOG_PAGE_SIZE,
  };
  if (cursor) {
    params.cursor = cursor;
  }
  try {
    const res = await api.get<HabitLogPageResponse>('/habit-log/page', { params, signal });
    if (res && Array.isArray(res.items)) {
      return {
        items: res.items,
        next_cursor: res.next_cursor ?? null,
        has_more: Boolean(res.has_more && res.next_cursor),
        total_count: typeof res.total_count === 'number' ? res.total_count : res.items.length,
        stats: res.stats,
      };
    }
    return { items: [], next_cursor: null, has_more: false, total_count: 0 };
  } catch (err: unknown) {
    // Fallback retrocompatibilità per deploy sfalsati contro server <= v15.9.18 senza /habit-log/page
    const status =
      typeof err === 'object' && err !== null && 'response' in err
        ? (err as { response?: { status?: number } }).response?.status
        : undefined;
    if (!cursor && (status === 404 || status === 422)) {
      const legacy = await api.get<HabitLogItem[] | { items?: HabitLogItem[] }>(
        `/habit-log?habit_id=${habitId}`,
        { signal }
      );
      const items = Array.isArray(legacy) ? legacy : (legacy?.items ?? []);
      return {
        items,
        next_cursor: null,
        has_more: false,
        total_count: items.length,
      };
    }
    throw err;
  }
}

export const useHabitLogs = (habitId?: number, periods?: RoutinePeriod[]) => {
  const enabled = Boolean(habitId);
  const queryKey = useMemo(() => ['habitLogs', habitId] as const, [habitId]);

  const query = useInfiniteQuery<
    HabitLogPageResponse,
    Error,
    { pages: HabitLogPageResponse[]; pageParams: Array<string | undefined> },
    readonly ['habitLogs', number | undefined],
    string | undefined
  >({
    queryKey,
    initialPageParam: undefined,
    queryFn: ({ pageParam, signal }) =>
      fetchHabitLogsPage(habitId as number, pageParam, signal),
    getNextPageParam: (lastPage) =>
      lastPage.has_more && lastPage.next_cursor ? lastPage.next_cursor : undefined,
    enabled,
    staleTime: HABIT_LOGS_STALE_TIME_MS,
    refetchOnWindowFocus: false,
  });

  const loadGuard = useQueryLoadGuard({
    enabled,
    queryKey,
    isPending: query.isPending,
    isFetching: query.isFetching,
    isPlaceholderData: false,
    isError: query.isError && !query.data,
    isPaused: query.fetchStatus === 'paused',
    refetch: query.refetch,
    messages: {
      error: 'Impossibile caricare lo storico completamenti.',
      paused: 'Connessione in attesa. Tocca Riprova per caricare lo storico.',
      timeout: 'Il caricamento dello storico sta impiegando più del previsto.',
    },
  });

  const fullLogs = useMemo<HabitLogItem[]>(() => {
    if (!query.data?.pages) return [];
    const seen = new Set<number>();
    const merged: HabitLogItem[] = [];
    for (const page of query.data.pages) {
      for (const item of page.items) {
        if (item && !seen.has(item.id)) {
          seen.add(item.id);
          merged.push(item);
        }
      }
    }
    return merged;
  }, [query.data]);

  const totalCount = useMemo<number | null>(() => {
    const firstPage = query.data?.pages?.[0];
    if (!firstPage) return null;
    return firstPage.total_count;
  }, [query.data]);

  const stats = query.data?.pages?.[0]?.stats ?? null;

  const groupedLogs = useMemo<MonthGroupedHabitLog[]>(() => {
    if (fullLogs.length === 0) return [];

    const groups: Record<string, LogDisplayItem[]> = {};
    const validLogs = fullLogs.filter(
      (l): l is HabitLogItem => Boolean(l && typeof l.data_riferimento === 'string')
    );

    [...validLogs]
      .sort((a, b) => (b.data_riferimento || '').localeCompare(a.data_riferimento || ''))
      .forEach((log) => {
        const rawDate = log.data_riferimento;
        if (!rawDate || rawDate.length < 10) return;

        const [year, month, day] = rawDate.substring(0, 10).split('-').map(Number);
        if (isNaN(year) || isNaN(month) || isNaN(day)) return;

        const dateObj = new Date(year, month - 1, day, 12, 0, 0);
        const monthName = `${MESI_IT[dateObj.getMonth()]} ${dateObj.getFullYear()}`;
        if (!groups[monthName]) groups[monthName] = [];

        const targetPeriod = Array.isArray(periods)
          ? periods.find(
              (p) =>
                p.data_inizio &&
                p.data_inizio <= rawDate &&
                (!p.data_fine || p.data_fine >= rawDate)
            )
          : undefined;

        groups[monthName].push({
          date: `${String(dateObj.getDate()).padStart(2, '0')}/${String(dateObj.getMonth() + 1).padStart(2, '0')}`,
          done: log.count ?? 1,
          target: targetPeriod ? targetPeriod.target : 1,
        });
      });

    return Object.keys(groups).map((month) => ({ month, logs: groups[month] }));
  }, [fullLogs, periods]);

  const loadMore = useCallback(() => {
    if (query.hasNextPage && !query.isFetchingNextPage) {
      void query.fetchNextPage();
    }
  }, [query]);

  return {
    groupedLogs,
    totalCount,
    loadedCount: fullLogs.length,
    stats,
    isLoading: loadGuard.isLoading,
    isFetching: query.isFetching,
    hasLoadIssue: loadGuard.hasLoadIssue,
    loadIssueMessage: loadGuard.loadIssueMessage,
    retryLogs: loadGuard.retry,
    hasNextPage: Boolean(query.hasNextPage),
    isFetchingNextPage: query.isFetchingNextPage,
    isFetchNextPageError: Boolean(query.isFetchNextPageError),
    loadMore,
  };
};
