// src/hooks/queries/seriesKeys.ts

/**
 * Centralized TanStack Query key factory for TV Series split (`v15.9.9`).
 *
 * Notice the three isolated root prefixes:
 * - `['trackers', 'series', ...]` -> catalog summary, stats, watch-calendar, providers, extras, reviews
 * - `['trackers', 'series-detail', tmdbId]` -> on-demand per-series detail + full episodes
 * - `['trackers', 'diary', ...]` -> mobile diary next cards + paginated infinite history
 *
 * Keeping `series-detail` and `diary` outside `['trackers', 'series']` ensures that
 * catalog invalidations never cascade into sequential multi-page refetches of
 * `useInfiniteQuery` (`diaryHistory`) or mass refetches of cached series details.
 */
export const seriesKeys = {
  catalogRoot: ['trackers', 'series'] as const,
  summary: () => ['trackers', 'series', 'summary'] as const,
  stats: () => ['trackers', 'series', 'stats'] as const,
  fullStatsAll: () => ['trackers', 'series', 'full-stats'] as const,
  fullStats: (startDate?: string | null, endDate?: string | null) =>
    ['trackers', 'series', 'full-stats', startDate ?? null, endDate ?? null] as const,
  watchCalendarAll: () => ['trackers', 'series', 'watch-calendar'] as const,
  watchCalendar: (startDate: string, endDate: string) =>
    ['trackers', 'series', 'watch-calendar', startDate, endDate] as const,
  providers: (tmdbId?: number) => ['trackers', 'series', 'providers', tmdbId] as const,
  extras: (tmdbId: number) => ['trackers', 'series', tmdbId, 'extras'] as const,
  friendsSeriesReviews: (tmdbId?: number) =>
    ['trackers', 'series', tmdbId, 'friends-reviews'] as const,
  friendsSeasonReviews: (tmdbId?: number, seasonNumber?: number | null) =>
    ['trackers', 'series', tmdbId, 'seasons', seasonNumber, 'friends-reviews'] as const,

  detailsRoot: ['trackers', 'series-detail'] as const,
  detail: (tmdbId?: number) => ['trackers', 'series-detail', tmdbId] as const,

  diaryRoot: ['trackers', 'diary'] as const,
  diaryNext: () => ['trackers', 'diary', 'next'] as const,
  diaryHistory: () => ['trackers', 'diary', 'history'] as const,
};
