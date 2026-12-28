import { useQuery, useInfiniteQuery, keepPreviousData } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { movieKeys } from './movieKeys';
import type {
  MovieSummary,
  MovieDetail,
  MediaTagGroupedReviewsPayload,
  TMDBPaginatedMovieSearch,
  UpcomingMovie,
  MovieDashboardStats,
  MovieFullStats,
  MovieWatchCalendarItem,
  MovieCollectionsSummaryMap,
  MovieExtras,
  FriendMovieLog,
  MovieQuote,
} from '@/types/movies';

const FIFTEEN_MINUTES_MS = 1000 * 60 * 15;
const SEVEN_DAYS_MS = 1000 * 60 * 60 * 24 * 7;

export const useMyMovies = () => {
  return useQuery<MovieSummary[]>({
    queryKey: movieKeys.summary(),
    queryFn: async () => {
      const data = await api.get<MovieSummary[]>('/trackers/movies/summary');
      return (data || []) as MovieSummary[];
    },
    staleTime: FIFTEEN_MINUTES_MS, // 15 minuti (le mutazioni aggiornano ottimisticamente e applicano risposte canoniche a 0 GET)
    refetchOnWindowFocus: false,
  });
};

export const useSearchTMDBMovies = (query: string, page: number = 1, enabled: boolean = false) => {
  return useQuery<TMDBPaginatedMovieSearch>({
    queryKey: ['trackers', 'movies', 'search', query, page],
    queryFn: async () => {
      const data = await api.get<TMDBPaginatedMovieSearch>('/trackers/movies/search', {
        params: { query, page },
      });
      return data as TMDBPaginatedMovieSearch;
    },
    enabled: enabled && query.trim().length > 0,
  });
};

export interface TMDBMovieQueryFilterParams {
  with_genres?: string;
  without_genres?: string;
  with_watch_providers?: string;
  primary_release_year?: string;
  with_people?: string;
  people_mode?: 'AND' | 'OR';
  sort_by?: string;
}

export const useInfiniteSearchTMDBMovies = (
  query: string,
  enabled: boolean = false,
  filterParams?: TMDBMovieQueryFilterParams
) => {
  return useInfiniteQuery<TMDBPaginatedMovieSearch>({
    queryKey: [
      'trackers',
      'movies',
      'search',
      'infinite',
      query,
      filterParams?.with_genres || '',
      filterParams?.without_genres || '',
      filterParams?.with_watch_providers || '',
      filterParams?.primary_release_year || '',
      filterParams?.with_people || '',
      filterParams?.people_mode || 'AND',
      filterParams?.sort_by || '',
    ],
    queryFn: async ({ pageParam = 1 }) => {
      const params: Record<string, string | number> = {
        query,
        page: pageParam as number,
      };
      if (filterParams?.with_genres) params.with_genres = filterParams.with_genres;
      if (filterParams?.without_genres) params.without_genres = filterParams.without_genres;
      if (filterParams?.with_watch_providers) {
        params.with_watch_providers = filterParams.with_watch_providers;
      }
      if (filterParams?.primary_release_year) {
        params.primary_release_year = filterParams.primary_release_year;
      }
      if (filterParams?.with_people) {
        params.with_people = filterParams.with_people;
        if (filterParams.people_mode) params.people_mode = filterParams.people_mode;
      }
      if (filterParams?.sort_by) params.sort_by = filterParams.sort_by;

      const data = await api.get<TMDBPaginatedMovieSearch>('/trackers/movies/search', {
        params,
      });
      return data as TMDBPaginatedMovieSearch;
    },
    initialPageParam: 1,
    getNextPageParam: (lastPage) => {
      if (lastPage && lastPage.page < lastPage.total_pages) {
        return lastPage.page + 1;
      }
      return undefined;
    },
    enabled:
      enabled && (query.trim().length > 0 || Boolean(filterParams?.with_people?.trim())),
  });
};

export const useInfiniteDiscoverTMDBMovies = (
  filterParams: TMDBMovieQueryFilterParams,
  enabled: boolean = false
) => {
  return useInfiniteQuery<TMDBPaginatedMovieSearch>({
    queryKey: [
      'trackers',
      'movies',
      'discover',
      'infinite',
      filterParams.with_genres || '',
      filterParams.without_genres || '',
      filterParams.with_watch_providers || '',
      filterParams.primary_release_year || '',
      filterParams.with_people || '',
      filterParams.people_mode || 'AND',
      filterParams.sort_by || '',
    ],
    queryFn: async ({ pageParam = 1 }) => {
      const params: Record<string, string | number> = { page: pageParam as number };
      if (filterParams.with_genres) params.with_genres = filterParams.with_genres;
      if (filterParams.without_genres) params.without_genres = filterParams.without_genres;
      if (filterParams.with_watch_providers) {
        params.with_watch_providers = filterParams.with_watch_providers;
      }
      if (filterParams.primary_release_year) {
        params.primary_release_year = filterParams.primary_release_year;
      }
      if (filterParams.with_people) {
        params.with_people = filterParams.with_people;
        if (filterParams.people_mode) params.people_mode = filterParams.people_mode;
      }
      if (filterParams.sort_by) params.sort_by = filterParams.sort_by;

      const data = await api.get<TMDBPaginatedMovieSearch>('/trackers/movies/discover', { params });
      return data as TMDBPaginatedMovieSearch;
    },
    initialPageParam: 1,
    getNextPageParam: (lastPage) => {
      if (lastPage && lastPage.page < lastPage.total_pages) {
        return lastPage.page + 1;
      }
      return undefined;
    },
    enabled,
  });
};


export const useTMDBMovieGenres = () => {
  return useQuery<{ id: number; name: string }[]>({
    queryKey: movieKeys.genres(),
    queryFn: async () => {
      const data = await api.get<{ id: number; name: string }[]>('/trackers/movies/genres');
      return data || [];
    },
    staleTime: 1000 * 60 * 60 * 24, // 24 ore
    refetchOnWindowFocus: false,
  });
};

export interface TMDBCatalogProviderItem {
  provider_id: number;
  provider_name: string;
  logo_path?: string | null;
  display_priority?: number;
  display_priorities?: Record<string, number>;
}

export const useTMDBMovieProviders = () => {
  return useQuery<TMDBCatalogProviderItem[]>({
    queryKey: movieKeys.providersCatalog(),
    queryFn: async () => {
      const data = await api.get<TMDBCatalogProviderItem[]>('/trackers/movies/providers');
      return data || [];
    },
    staleTime: 1000 * 60 * 60 * 24, // 24 ore
    refetchOnWindowFocus: false,
  });
};

export interface MovieProvidersResponse {
  flatrate?: { provider_id: number; provider_name: string; logo_path?: string | null }[];
  buy?: { provider_id: number; provider_name: string; logo_path?: string | null }[];
  rent?: { provider_id: number; provider_name: string; logo_path?: string | null }[];
}

export const useMovieProviders = (tmdbId?: number, enabled: boolean = true) => {
  return useQuery<MovieProvidersResponse | null>({
    queryKey: movieKeys.singleProviders(tmdbId),
    queryFn: async () => {
      if (!tmdbId) return null;
      try {
        const data = await api.get<MovieProvidersResponse>(`/trackers/movies/${tmdbId}/providers`);
        return data || null;
      } catch {
        return null;
      }
    },
    enabled: enabled && !!tmdbId,
    staleTime: 1000 * 60 * 60 * 24, // 24 ore
    refetchOnWindowFocus: false,
  });
};

export const useUpcomingMovies = (startDate?: string, endDate?: string) => {
  return useQuery<UpcomingMovie[]>({
    queryKey: movieKeys.upcoming(startDate, endDate),
    queryFn: async () => {
      const params: Record<string, string> = {};
      if (startDate) params.start_date = startDate;
      if (endDate) params.end_date = endDate;
      const data = await api.get<UpcomingMovie[]>('/trackers/movies/upcoming', { params });
      return data || [];
    },
    staleTime: FIFTEEN_MINUTES_MS,
    refetchOnWindowFocus: false,
  });
};

export const useMovieDashboardStats = () => {
  return useQuery<MovieDashboardStats>({
    queryKey: movieKeys.stats(),
    queryFn: async ({ signal }) => {
      const data = await api.get<MovieDashboardStats>('/trackers/movies/stats', { signal });
      return data as MovieDashboardStats;
    },
    staleTime: FIFTEEN_MINUTES_MS,
    refetchOnWindowFocus: false,
  });
};

export const getMovieFullStatsQueryOptions = (period?: {
  startDate?: string | null;
  endDate?: string | null;
}) => {
  const startDate = period?.startDate ?? null;
  const endDate = period?.endDate ?? null;
  return {
    queryKey: movieKeys.fullStats(startDate, endDate),
    queryFn: async ({ signal }: { signal?: AbortSignal } = {}): Promise<MovieFullStats> => {
      const params: Record<string, string> = {};
      if (startDate) params.start_date = startDate;
      if (endDate) params.end_date = endDate;
      const data = await api.get<MovieFullStats>('/trackers/movies/full-stats', {
        params,
        signal,
      });
      return data as MovieFullStats;
    },
    staleTime: FIFTEEN_MINUTES_MS,
    refetchOnWindowFocus: false,
  };
};

export const useMovieFullStats = (
  period?: { startDate?: string | null; endDate?: string | null },
  options?: { enabled?: boolean }
) => {
  return useQuery<MovieFullStats>({
    ...getMovieFullStatsQueryOptions(period),
    enabled: options?.enabled ?? true,
  });
};

export const WATCH_CALENDAR_REQUEST_TIMEOUT_MS = 12000;
export const MOVIE_COLLECTIONS_SUMMARY_STALE_TIME = 1000 * 60 * 60 * 24; // 24 ore

export const getMovieWatchCalendarQueryOptions = (startDate: string, endDate: string) => ({
  queryKey: movieKeys.watchCalendar(startDate, endDate),
  queryFn: async ({ signal }: { signal?: AbortSignal } = {}): Promise<MovieWatchCalendarItem[]> => {
    const data = await api.get<MovieWatchCalendarItem[]>('/trackers/movies/watch-calendar', {
      params: { start_date: startDate, end_date: endDate },
      signal,
      timeout: WATCH_CALENDAR_REQUEST_TIMEOUT_MS,
    });
    return data || [];
  },
  staleTime: Infinity,
  gcTime: Infinity,
  refetchOnWindowFocus: false,
});

export const useMovieWatchCalendarQuery = (
  startDate: string,
  endDate: string,
  enabled: boolean = true
) => {
  return useQuery<MovieWatchCalendarItem[]>({
    ...getMovieWatchCalendarQueryOptions(startDate, endDate),
    placeholderData: keepPreviousData,
    enabled: enabled && Boolean(startDate) && Boolean(endDate),
  });
};

export const getMovieCollectionsSummaryQueryOptions = () => ({
  queryKey: movieKeys.collectionsSummary(),
  queryFn: async ({
    signal,
  }: { signal?: AbortSignal } = {}): Promise<MovieCollectionsSummaryMap> => {
    try {
      const data = await api.get<MovieCollectionsSummaryMap>(
        '/trackers/movies/collections-summary',
        {
          signal,
          timeout: 15000,
        }
      );
      return data || {};
    } catch (err: unknown) {
      // Compatibilità deploy sfalsati (APK nuovo su backend precedente senza /collections-summary)
      const msg = err instanceof Error ? err.message : String(err);
      if (msg.includes('404') || msg.includes('422')) {
        return {};
      }
      throw err;
    }
  },
  staleTime: MOVIE_COLLECTIONS_SUMMARY_STALE_TIME,
  refetchOnWindowFocus: false,
  retry: 0,
});

export const useMovieCollectionsSummary = (enabled: boolean = true) => {
  return useQuery<MovieCollectionsSummaryMap>({
    ...getMovieCollectionsSummaryQueryOptions(),
    enabled,
  });
};

export const MOVIE_EXTRAS_STALE_TIME = 1000 * 60 * 60 * 12; // 12 ore

export const getMovieExtrasQueryOptions = (tmdbId: number) => ({
  queryKey: movieKeys.extras(tmdbId),
  queryFn: async ({ signal }: { signal?: AbortSignal } = {}): Promise<MovieExtras> => {
    if (!tmdbId) {
      return { cast: [], recommendations: [], collection: null };
    }
    const data = await api.get<MovieExtras>(`/trackers/movies/${tmdbId}/extras`, { signal });
    return data as MovieExtras;
  },
  staleTime: MOVIE_EXTRAS_STALE_TIME,
  refetchOnWindowFocus: false,
});

export const useMovieExtras = (tmdbId?: number, enabled: boolean = true) => {
  return useQuery<MovieExtras>({
    ...getMovieExtrasQueryOptions(tmdbId ?? 0),
    enabled: enabled && !!tmdbId,
  });
};

export const useMovieDetail = (tmdbId?: number, enabled: boolean = true) => {
  return useQuery<MovieDetail | null>({
    queryKey: movieKeys.detail(tmdbId),
    queryFn: async ({ signal }) => {
      if (!tmdbId) return null;
      const data = await api.get<MovieDetail>(`/trackers/movies/${tmdbId}`, { signal });
      return data || null;
    },
    enabled: enabled && !!tmdbId && tmdbId > 0,
    staleTime: FIFTEEN_MINUTES_MS,
    gcTime: SEVEN_DAYS_MS,
    networkMode: 'offlineFirst',
    refetchOnWindowFocus: false,
  });
};

export const useFriendsMovieReviews = (tmdbId?: number, enabled: boolean = true) => {
  return useQuery<FriendMovieLog[]>({
    queryKey: movieKeys.friendsReviews(tmdbId),
    queryFn: async ({ signal }) => {
      if (!tmdbId) return [];
      const data = await api.get<FriendMovieLog[]>(`/trackers/movies/${tmdbId}/friends-reviews`, {
        signal,
      });
      return (data || []) as FriendMovieLog[];
    },
    enabled: enabled && !!tmdbId,
    refetchOnWindowFocus: false,
  });
};

export const useMovieQuotes = () => {
  return useQuery<MovieQuote[]>({
    queryKey: movieKeys.quotes(),
    queryFn: async ({ signal }) => {
      const data = await api.get<MovieQuote[]>('/trackers/movies/quotes', { signal });
      return data || [];
    },
    staleTime: FIFTEEN_MINUTES_MS,
    refetchOnWindowFocus: false,
  });
};

export const useTagGroupedReviews = (tagId?: number | null, enabled: boolean = true) => {
  return useQuery<MediaTagGroupedReviewsPayload>({
    queryKey: movieKeys.tagReviews(tagId),
    queryFn: async ({ signal }) => {
      const data = await api.get<MediaTagGroupedReviewsPayload>(`/trackers/tags/${tagId}/reviews`, {
        signal,
      });
      return (
        data || {
          tag_id: tagId ?? 0,
          movie_groups: [],
          series_groups: [],
          total_reviews_count: 0,
        }
      );
    },
    enabled: enabled && typeof tagId === 'number' && tagId > 0,
    staleTime: 1000 * 60 * 5,
    refetchOnWindowFocus: false,
  });
};
