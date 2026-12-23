// src/hooks/trackers/useSeriesWatchCalendar.ts
import { useState, useMemo, useCallback } from 'react';
import {
  getSeriesWatchCalendarQueryOptions,
  useSeriesWatchCalendarQuery,
} from '@/hooks/queries/useTrackersQueries';
import { seriesKeys } from '@/hooks/queries/seriesKeys';
import {
  getFirstDayIndex,
  getDaysInMonth,
  generateWeeksGrid,
  nomiMesiLungo,
} from '@/utils/dateUtils';
import {
  getCalendarMonthBounds,
  resolveDisplayedCalendarMonth,
  usePrefetchAdjacentWatchCalendarMonths,
} from './watchCalendarPrefetchUtils';
import { useWatchCalendarLoadGuard } from './useWatchCalendarLoadGuard';
import type { SeriesSummary, TVSeries } from '@/types/trackers';

export interface CalendarWatchItem {
  seriesId: number;
  seriesTitle: string;
  posterPath: string | null;
  episodeId: number;
  seasonNumber: number;
  episodeNumber: number;
  episodeTitle?: string | null;
  watchedAt: string;
  rating?: number | null;
  notes?: string | null;
}

export interface DaySeriesPoster {
  seriesId: number;
  seriesTitle: string;
  posterPath: string | null;
}

export interface DayWatchSummary {
  dateStr: string;
  dayNumber: number;
  items: CalendarWatchItem[];
  seriesList: DaySeriesPoster[];
  primaryPoster: string | null;
  uniqueSeriesTitles: string[];
}

export interface UseSeriesWatchCalendarOptions {
  enabled?: boolean;
  slowTimeoutMs?: number;
}

export const useSeriesWatchCalendar = (
  optionsOrInitialSeries?: UseSeriesWatchCalendarOptions | ReadonlyArray<SeriesSummary | TVSeries>
) => {
  const parsedOptions =
    optionsOrInitialSeries && !Array.isArray(optionsOrInitialSeries)
      ? (optionsOrInitialSeries as UseSeriesWatchCalendarOptions)
      : undefined;
  const enabled = parsedOptions?.enabled ?? true;

  const [currentDate, setCurrentDate] = useState<Date>(() => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), 1);
  });

  const year = currentDate.getFullYear();
  const month = currentDate.getMonth();
  const { startStr: monthStartStr, endStr: monthEndStr } = useMemo(
    () => getCalendarMonthBounds(year, month),
    [year, month]
  );

  const monthQueryKey = useMemo(
    () => seriesKeys.watchCalendar(monthStartStr, monthEndStr),
    [monthStartStr, monthEndStr]
  );

  const {
    data: calendarItems = [],
    isPending,
    isFetching,
    isPlaceholderData,
    isError,
    isPaused,
    fetchStatus,
    refetch,
  } = useSeriesWatchCalendarQuery(monthStartStr, monthEndStr, enabled);

  const loadGuard = useWatchCalendarLoadGuard({
    enabled,
    queryKey: monthQueryKey,
    isPending,
    isFetching,
    isPlaceholderData,
    isError,
    isPaused: isPaused || fetchStatus === 'paused',
    refetch,
    slowTimeoutMs: parsedOptions?.slowTimeoutMs,
  });

  const canPrefetchNeighbors =
    enabled && !isPending && !isPlaceholderData && !loadGuard.hasLoadIssue;

  usePrefetchAdjacentWatchCalendarMonths(
    year,
    month,
    canPrefetchNeighbors,
    getSeriesWatchCalendarQueryOptions
  );

  const { gridYear, gridMonth } = resolveDisplayedCalendarMonth(
    year,
    month,
    isPlaceholderData,
    calendarItems[0]?.date_str
  );
  const daysInGridMonth = getDaysInMonth(gridYear, gridMonth);

  const goToPrevMonth = useCallback(() => {
    setCurrentDate((prev) => new Date(prev.getFullYear(), prev.getMonth() - 1, 1));
  }, []);

  const goToNextMonth = useCallback(() => {
    setCurrentDate((prev) => new Date(prev.getFullYear(), prev.getMonth() + 1, 1));
  }, []);

  const goToToday = useCallback(() => {
    const now = new Date();
    setCurrentDate(new Date(now.getFullYear(), now.getMonth(), 1));
  }, []);

  const watchesByDate = useMemo(() => {
    const map: Record<string, CalendarWatchItem[]> = {};
    for (const row of calendarItems) {
      if (!map[row.date_str]) {
        map[row.date_str] = [];
      }
      map[row.date_str].push({
        seriesId: row.series_id,
        seriesTitle: row.series_title,
        posterPath: row.poster_path ?? null,
        episodeId: row.episode_id,
        seasonNumber: row.season_number,
        episodeNumber: row.episode_number,
        episodeTitle: row.episode_title,
        watchedAt: row.watched_at,
        rating: row.rating,
        notes: row.notes,
      });
    }
    return map;
  }, [calendarItems]);

  const firstDayIdx = getFirstDayIndex(gridYear, gridMonth);
  const weeks = useMemo(
    () => generateWeeksGrid(firstDayIdx, daysInGridMonth),
    [firstDayIdx, daysInGridMonth]
  );

  const currentMonthDaysMap = useMemo(() => {
    const map: Record<number, DayWatchSummary> = {};

    for (let day = 1; day <= daysInGridMonth; day++) {
      const dateStr = `${gridYear}-${String(gridMonth + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
      const items = watchesByDate[dateStr] || [];

      if (items.length > 0) {
        const uniqueTitles = Array.from(new Set(items.map((i) => i.seriesTitle)));
        const seenSeriesIds = new Set<number>();
        const seriesList: DaySeriesPoster[] = [];
        items.forEach((item) => {
          if (!seenSeriesIds.has(item.seriesId)) {
            seenSeriesIds.add(item.seriesId);
            seriesList.push({
              seriesId: item.seriesId,
              seriesTitle: item.seriesTitle,
              posterPath: item.posterPath,
            });
          }
        });
        const primaryPoster = seriesList[0]?.posterPath || null;
        map[day] = {
          dateStr,
          dayNumber: day,
          items,
          seriesList,
          primaryPoster,
          uniqueSeriesTitles: uniqueTitles,
        };
      }
    }

    return map;
  }, [gridYear, gridMonth, daysInGridMonth, watchesByDate]);

  const monthStats = useMemo(() => {
    let totalEpisodes = 0;
    const seriesSet = new Set<number>();
    let activeDays = 0;

    Object.values(currentMonthDaysMap).forEach((daySummary) => {
      activeDays += 1;
      totalEpisodes += daySummary.items.length;
      daySummary.items.forEach((item) => seriesSet.add(item.seriesId));
    });

    return {
      totalEpisodes,
      uniqueSeriesCount: seriesSet.size,
      activeDaysCount: activeDays,
    };
  }, [currentMonthDaysMap]);

  return {
    currentDate,
    setCurrentDate,
    year,
    month,
    monthName: nomiMesiLungo[month],
    weeks,
    watchesByDate,
    currentMonthDaysMap,
    monthStats,
    goToPrevMonth,
    goToNextMonth,
    goToToday,
    isLoading: loadGuard.isLoading,
    hasLoadIssue: loadGuard.hasLoadIssue,
    loadIssueReason: loadGuard.loadIssueReason,
    loadIssueMessage: loadGuard.loadIssueMessage,
    retryMonth: loadGuard.retryMonth,
    isPlaceholderData,
  };
};

export default useSeriesWatchCalendar;
