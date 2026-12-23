import { useState, useMemo, useCallback } from 'react';
import {
  getMovieWatchCalendarQueryOptions,
  useMovieWatchCalendarQuery,
} from '@/hooks/queries/useMovieQueries';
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

export interface CalendarMovieItem {
  movieId: number;
  movieTitle: string;
  posterPath: string | null;
  watchedAt: string;
  rating?: number | null;
  notes?: string | null;
  platformName?: string | null;
}

export interface DayMovieSummary {
  dateStr: string;
  dayNumber: number;
  items: CalendarMovieItem[];
  primaryPoster: string | null;
  posters: string[];
  movieTitles: string[];
  uniqueMovieTitles: string[];
}

export interface UseMovieWatchCalendarOptions {
  enabled?: boolean;
}

export const useMovieWatchCalendar = (options?: UseMovieWatchCalendarOptions) => {
  const enabled = options?.enabled ?? true;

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

  const {
    data: calendarItems = [],
    isPending,
    isPlaceholderData,
  } = useMovieWatchCalendarQuery(monthStartStr, monthEndStr, enabled);

  usePrefetchAdjacentWatchCalendarMonths(
    year,
    month,
    enabled,
    getMovieWatchCalendarQueryOptions
  );

  const isMonthLoading = enabled && (isPending || isPlaceholderData);
  const { gridYear, gridMonth } = resolveDisplayedCalendarMonth(
    year,
    month,
    isPlaceholderData,
    calendarItems[0]?.date_str
  );

  const daysInGridMonth = useMemo(
    () => getDaysInMonth(gridYear, gridMonth),
    [gridYear, gridMonth]
  );
  const firstDayIndex = useMemo(
    () => getFirstDayIndex(gridYear, gridMonth),
    [gridYear, gridMonth]
  );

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

  // Raggruppa per data `Europe/Rome` (`date_str` calcolata dal backend)
  const watchesByDate = useMemo(() => {
    const map: Record<string, CalendarMovieItem[]> = {};
    for (const entry of calendarItems) {
      const dateKey = entry.date_str;
      if (!dateKey) continue;
      if (!map[dateKey]) {
        map[dateKey] = [];
      }
      map[dateKey].push({
        movieId: entry.movie_tmdb_id,
        movieTitle: entry.movie_title,
        posterPath: entry.poster_path ?? null,
        watchedAt: entry.watched_at,
        rating: entry.rating,
        notes: entry.notes,
        platformName: entry.platform_name,
      });
    }
    return map;
  }, [calendarItems]);

  const currentMonthDaysMap = useMemo(() => {
    const map: Record<number, DayMovieSummary> = {};

    for (let day = 1; day <= daysInGridMonth; day++) {
      const dateStr = `${gridYear}-${String(gridMonth + 1).padStart(2, '0')}-${String(day).padStart(
        2,
        '0'
      )}`;
      const items = watchesByDate[dateStr] || [];
      const posters = Array.from(
        new Set(items.map((i) => i.posterPath).filter(Boolean) as string[])
      );
      const uniqueMovieTitles = Array.from(new Set(items.map((i) => i.movieTitle)));

      map[day] = {
        dateStr,
        dayNumber: day,
        items,
        primaryPoster: posters.length > 0 ? posters[0] : null,
        posters,
        movieTitles: items.map((i) => i.movieTitle),
        uniqueMovieTitles,
      };
    }

    return map;
  }, [gridYear, gridMonth, daysInGridMonth, watchesByDate]);

  const weeks = useMemo(
    () => generateWeeksGrid(firstDayIndex, daysInGridMonth),
    [firstDayIndex, daysInGridMonth]
  );

  const monthStats = useMemo(() => {
    let totalMoviesWatched = 0;
    const daysWithWatches = new Set<number>();

    Object.values(currentMonthDaysMap).forEach((daySummary) => {
      if (daySummary.items.length > 0) {
        totalMoviesWatched += daySummary.items.length;
        daysWithWatches.add(daySummary.dayNumber);
      }
    });

    return {
      totalMoviesWatched,
      activeDaysCount: daysWithWatches.size,
    };
  }, [currentMonthDaysMap]);

  const monthName = nomiMesiLungo[month];

  return {
    year,
    month,
    monthName,
    weeks,
    currentMonthDaysMap,
    monthStats,
    goToPrevMonth,
    goToNextMonth,
    goToToday,
    setCurrentDate,
    isLoading: isMonthLoading,
    isPlaceholderData,
    firstDayIndex,
  };
};
