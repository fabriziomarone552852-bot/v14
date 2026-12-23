// src/hooks/queries/movieKeys.ts

/**
 * Centralized TanStack Query key factory for Movie Tracker split (`v15.9.13`).
 *
 * Notice the isolated root prefixes:
 * - `['trackers', 'movies', ...]` -> catalog summary, stats, watch-calendar, upcoming, quotes, extras, reviews
 * - `['trackers', 'movie-detail', tmdbId]` -> on-demand per-movie detail (`overview`, `logs`, `quotes`, `comments`)
 * - `['trackers', 'tag-reviews', tagId]` -> on-demand grouped reviews for a clicked media tag
 *
 * Keeping `movie-detail` outside `['trackers', 'movies']` (and outside `VOLATILE_TRACKER_SEGMENTS`)
 * prevents catalog invalidations from cascading into mass refetches of cached movie details
 * and enables 7-day offline persistence with 25-entry LRU pruning in IndexedDB.
 */
export const movieKeys = {
  catalogRoot: ['trackers', 'movies'] as const,
  summary: () => ['trackers', 'movies', 'summary'] as const,
  stats: () => ['trackers', 'movies', 'stats'] as const,
  fullStatsAll: () => ['trackers', 'movies', 'full-stats'] as const,
  fullStats: (startDate?: string | null, endDate?: string | null) =>
    ['trackers', 'movies', 'full-stats', startDate ?? null, endDate ?? null] as const,
  watchCalendarAll: () => ['trackers', 'movies', 'watch-calendar'] as const,
  watchCalendar: (startDate: string, endDate: string) =>
    ['trackers', 'movies', 'watch-calendar', startDate, endDate] as const,
  collectionsSummary: () => ['trackers', 'movies', 'collections-summary'] as const,
  upcomingAll: () => ['trackers', 'movies', 'upcoming'] as const,
  upcoming: (startDate?: string, endDate?: string) =>
    ['trackers', 'movies', 'upcoming', startDate, endDate] as const,
  quotes: () => ['trackers', 'movies', 'quotes'] as const,
  genres: () => ['trackers', 'movies', 'genres'] as const,
  providersCatalog: () => ['trackers', 'movies', 'providers'] as const,
  singleProviders: (tmdbId?: number) =>
    ['trackers', 'movies', tmdbId, 'single-providers'] as const,
  extras: (tmdbId: number) => ['trackers', 'movies', tmdbId, 'extras'] as const,
  friendsReviews: (tmdbId?: number) =>
    ['trackers', 'movies', tmdbId, 'friends-reviews'] as const,

  detailsRoot: ['trackers', 'movie-detail'] as const,
  detail: (tmdbId?: number) => ['trackers', 'movie-detail', tmdbId] as const,

  tagReviewsAll: ['trackers', 'tag-reviews'] as const,
  tagReviews: (tagId?: number | null) => ['trackers', 'tag-reviews', tagId ?? null] as const,
};
