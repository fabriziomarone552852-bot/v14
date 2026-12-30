import { useQuery, useInfiniteQuery, keepPreviousData } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import type {
  TMDBSeries,
  SeriesSummary,
  DiaryEpisodeCard,
  DiaryHistoryPage,
  WatchCalendarApiItem,
  TMDBPaginatedSearch,
  FriendSeriesLog,
  FriendSeasonLog,
  FriendEpisodeLog,
  SeriesCastMember,
  SeriesRecommendation,
  SeriesSeasonInfo,
  MediaList,
  TVDashboardStats,
  TVFullStats,
  SeriesQuote,
  UpcomingEpisode,
} from '@/types/trackers';
import { seriesKeys } from './seriesKeys';

const FIFTEEN_MINUTES_MS = 1000 * 60 * 15;
const SEVEN_DAYS_MS = 1000 * 60 * 60 * 24 * 7;

export const useSeriesSummary = () => {
  return useQuery<SeriesSummary[]>({
    queryKey: seriesKeys.summary(),
    queryFn: async () => {
      const data = await api.get<SeriesSummary[]>('/trackers/series/summary');
      return data || [];
    },
    staleTime: FIFTEEN_MINUTES_MS,
    refetchOnWindowFocus: false,
  });
};

export const useSeriesDetail = (tmdbId?: number, enabled: boolean = true) => {
  return useQuery<TMDBSeries | null>({
    queryKey: seriesKeys.detail(tmdbId),
    queryFn: async () => {
      if (!tmdbId) return null;
      // Nota: NESSUN catch { return null } — se siamo offline o il NAS non è raggiungibile,
      // il throw consente a TanStack Query di preservare gli episodi ripristinati da IndexedDB!
      const res = await api.get<TMDBSeries>(`/trackers/series/${tmdbId}/preview`);
      return res || null;
    },
    enabled: enabled && Boolean(tmdbId && tmdbId > 0),
    staleTime: FIFTEEN_MINUTES_MS,
    gcTime: SEVEN_DAYS_MS,
    networkMode: 'offlineFirst',
    refetchOnWindowFocus: false,
    refetchInterval: (query) => {
      const data = query.state.data;
      if (data && (!data.episodes || data.episodes.length === 0) && (data.total_episodes ?? 0) > 0) {
        return 2000;
      }
      return false;
    },
  });
};

export const useDiaryNext = (enabled: boolean = true) => {
  return useQuery<DiaryEpisodeCard[]>({
    queryKey: seriesKeys.diaryNext(),
    queryFn: async () => {
      const data = await api.get<DiaryEpisodeCard[]>('/trackers/diary/next');
      return data || [];
    },
    enabled,
    staleTime: FIFTEEN_MINUTES_MS,
    refetchOnWindowFocus: false,
  });
};

export const useDiaryHistory = (enabled: boolean = true) => {
  return useInfiniteQuery<DiaryHistoryPage>({
    queryKey: seriesKeys.diaryHistory(),
    queryFn: async ({ pageParam }) => {
      const cursor = typeof pageParam === 'string' && pageParam.length > 0 ? pageParam : undefined;
      const limit = cursor ? 50 : 30;
      const params: Record<string, string | number> = { limit };
      if (cursor) params.cursor = cursor;
      const data = await api.get<DiaryHistoryPage>('/trackers/diary/history', { params });
      return data || { items: [], next_cursor: null };
    },
    initialPageParam: '',
    getNextPageParam: (lastPage) => lastPage?.next_cursor || undefined,
    enabled,
    staleTime: FIFTEEN_MINUTES_MS,
    refetchOnWindowFocus: false,
  });
};

export const SERIES_WATCH_CALENDAR_TIMEOUT_MS = 12000;

export const getSeriesWatchCalendarQueryOptions = (startDate: string, endDate: string) => ({
  queryKey: seriesKeys.watchCalendar(startDate, endDate),
  queryFn: async ({ signal }: { signal?: AbortSignal } = {}): Promise<WatchCalendarApiItem[]> => {
    const data = await api.get<WatchCalendarApiItem[]>('/trackers/series/watch-calendar', {
      params: { start_date: startDate, end_date: endDate },
      signal,
      timeout: SERIES_WATCH_CALENDAR_TIMEOUT_MS,
    });
    return data || [];
  },
  staleTime: Infinity,
  gcTime: Infinity,
  refetchOnWindowFocus: false,
});

export const useSeriesWatchCalendarQuery = (
  startDate: string,
  endDate: string,
  enabled: boolean = true
) => {
  return useQuery<WatchCalendarApiItem[]>({
    ...getSeriesWatchCalendarQueryOptions(startDate, endDate),
    placeholderData: keepPreviousData,
    enabled: enabled && Boolean(startDate && endDate),
  });
};

export const useTVPlatforms = () => {
  return useQuery<{id: number, name: string}[]>({
    queryKey: ['trackers', 'platforms'],
    queryFn: async () => {
      const data = await api.get<{id: number, name: string}[]>('/trackers/platforms');
      return data as {id: number, name: string}[];
    },
  });
};

export const useSearchTMDBSeries = (query: string, page: number = 1, enabled: boolean = false) => {
  return useQuery<TMDBPaginatedSearch>({
    queryKey: ['trackers', 'series', 'search', query, page],
    queryFn: async () => {
      const data = await api.get<TMDBPaginatedSearch>(`/trackers/series/search`, { params: { query, page } });
      return data as TMDBPaginatedSearch;
    },
    enabled: enabled && query.length > 0,
  });
};

export interface TMDBSeriesQueryFilterParams {
  with_genres?: string;
  without_genres?: string;
  with_watch_providers?: string;
  with_status?: string;
  first_air_date_year?: string;
  with_people?: string;
  people_mode?: 'AND' | 'OR';
  sort_by?: string;
}

export const useInfiniteSearchTMDBSeries = (
  query: string,
  enabled: boolean = false,
  filterParams?: TMDBSeriesQueryFilterParams
) => {
  return useInfiniteQuery<TMDBPaginatedSearch>({
    queryKey: [
      'trackers',
      'series',
      'search',
      'infinite',
      query,
      filterParams?.with_genres || '',
      filterParams?.without_genres || '',
      filterParams?.with_watch_providers || '',
      filterParams?.with_status || '',
      filterParams?.first_air_date_year || '',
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
      if (filterParams?.with_status) params.with_status = filterParams.with_status;
      if (filterParams?.first_air_date_year) {
        params.first_air_date_year = filterParams.first_air_date_year;
      }
      if (filterParams?.with_people) {
        params.with_people = filterParams.with_people;
        if (filterParams.people_mode) params.people_mode = filterParams.people_mode;
      }
      if (filterParams?.sort_by) params.sort_by = filterParams.sort_by;

      const data = await api.get<TMDBPaginatedSearch>(`/trackers/series/search`, {
        params,
      });
      return data as TMDBPaginatedSearch;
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



export const useFriendsSeriesReviews = (tmdbId?: number, enabled: boolean = true) => {
  return useQuery<FriendSeriesLog[]>({
    queryKey: seriesKeys.friendsSeriesReviews(tmdbId),
    queryFn: async () => {
      if (!tmdbId) return [];
      const data = await api.get<FriendSeriesLog[]>(`/trackers/series/${tmdbId}/friends-reviews`);
      return data as FriendSeriesLog[];
    },
    enabled: enabled && !!tmdbId,
  });
};

export const useFriendsEpisodeReviews = (episodeId: number, enabled: boolean = true) => {
  return useQuery<FriendEpisodeLog[]>({
    queryKey: ['trackers', 'episodes', episodeId, 'friends-reviews'],
    queryFn: async () => {
      const data = await api.get<FriendEpisodeLog[]>(`/trackers/episodes/${episodeId}/friends-reviews`);
      return data as FriendEpisodeLog[];
    },
    enabled: enabled && !!episodeId,
  });
};

export const useFriendsSeasonReviews = (
  tmdbId?: number,
  seasonNumber?: number | null,
  enabled: boolean = true
) => {
  return useQuery<FriendSeasonLog[]>({
    queryKey: seriesKeys.friendsSeasonReviews(tmdbId, seasonNumber),
    queryFn: async () => {
      if (!tmdbId || seasonNumber === undefined || seasonNumber === null) return [];
      const data = await api.get<FriendSeasonLog[]>(
        `/trackers/series/${tmdbId}/seasons/${seasonNumber}/friends-reviews`
      );
      return data || [];
    },
    enabled: enabled && !!tmdbId && seasonNumber !== undefined && seasonNumber !== null,
  });
};



export const useSeriesExtras = (tmdbId: number, enabled: boolean = true) => {
  return useQuery<{
    cast: SeriesCastMember[];
    creators?: Array<{ id: number; name: string; profile_path?: string | null }>;
    recommendations: SeriesRecommendation[];
    seasons?: SeriesSeasonInfo[];
  }>({
    queryKey: seriesKeys.extras(tmdbId),
    queryFn: async () => {
      const data = await api.get<{
        cast: SeriesCastMember[];
        creators?: Array<{ id: number; name: string; profile_path?: string | null }>;
        recommendations: SeriesRecommendation[];
        seasons?: SeriesSeasonInfo[];
      }>(`/trackers/series/${tmdbId}/extras`);
      return data as {
        cast: SeriesCastMember[];
        creators?: Array<{ id: number; name: string; profile_path?: string | null }>;
        recommendations: SeriesRecommendation[];
        seasons?: SeriesSeasonInfo[];
      };
    },
    enabled: enabled && !!tmdbId,
    staleTime: 1000 * 60 * 60 * 24, // 24 hours
  });
};

export const useMediaLists = (enabled: boolean = true) => {
  return useQuery<MediaList[]>({
    queryKey: ['trackers', 'lists'],
    queryFn: async ({ signal }) => {
      const data = await api.get<MediaList[]>('/trackers/lists', { signal });
      return data || [];
    },
    enabled,
  });
};
export const useSeriesStats = () => {
  return useQuery<TVDashboardStats>({
    queryKey: seriesKeys.stats(),
    queryFn: async () => {
      const data = await api.get<TVDashboardStats>('/trackers/series/stats');
      return data as TVDashboardStats;
    },
    staleTime: FIFTEEN_MINUTES_MS,
    refetchOnWindowFocus: false,
  });
};

export const getFullSeriesStatsQueryOptions = (period?: {
  startDate?: string | null;
  endDate?: string | null;
}) => {
  const startDate = period?.startDate ?? null;
  const endDate = period?.endDate ?? null;
  return {
    queryKey: seriesKeys.fullStats(startDate, endDate),
    queryFn: async (): Promise<TVFullStats> => {
      const params: Record<string, string> = {};
      if (startDate) params.start_date = startDate;
      if (endDate) params.end_date = endDate;
      const data = await api.get<TVFullStats>('/trackers/series/full-stats', { params });
      return data as TVFullStats;
    },
    staleTime: FIFTEEN_MINUTES_MS,
    refetchOnWindowFocus: false,
  };
};

export const useFullSeriesStats = (
  period?: { startDate?: string | null; endDate?: string | null },
  options?: { enabled?: boolean }
) => {
  return useQuery<TVFullStats>({
    ...getFullSeriesStatsQueryOptions(period),
    enabled: options?.enabled ?? true,
  });
};

export const useMyQuotes = () => {
  return useQuery<SeriesQuote[]>({
    queryKey: ['trackers', 'quotes'],
    queryFn: async () => {
      const data = await api.get<SeriesQuote[]>('/trackers/quotes');
      return data || [];
    },
  });
};

export interface UpcomingEpisodesParams {
  startDate?: string;
  endDate?: string;
  beforeDate?: string;
  afterDate?: string;
  limit?: number;
}

export const fetchUpcomingEpisodes = async (
  params: UpcomingEpisodesParams = {}
): Promise<UpcomingEpisode[]> => {
  const queryParams: Record<string, string | number> = {};
  if (params.startDate) queryParams.start_date = params.startDate;
  if (params.endDate) queryParams.end_date = params.endDate;
  if (params.beforeDate) queryParams.before_date = params.beforeDate;
  if (params.afterDate) queryParams.after_date = params.afterDate;
  if (params.limit) queryParams.limit = params.limit;
  const data = await api.get<UpcomingEpisode[]>('/trackers/series/upcoming', { params: queryParams });
  return data || [];
};

export const useUpcomingEpisodes = (
  startDateOrParams?: string | UpcomingEpisodesParams,
  endDate?: string
) => {
  const paramsObj: UpcomingEpisodesParams =
    typeof startDateOrParams === 'object' && startDateOrParams !== null
      ? startDateOrParams
      : { startDate: startDateOrParams, endDate };

  return useQuery<UpcomingEpisode[]>({
    queryKey: [
      'trackers',
      'upcoming',
      paramsObj.startDate,
      paramsObj.endDate,
      paramsObj.beforeDate,
      paramsObj.afterDate,
      paramsObj.limit,
    ],
    queryFn: () => fetchUpcomingEpisodes(paramsObj),
    placeholderData: keepPreviousData,
  });
};



export const useTMDBGenres = () => {
  return useQuery<{ id: number; name: string }[]>({
    queryKey: ['tmdb', 'genres'],
    queryFn: async () => {
      const data = await api.get<{ genres: { id: number; name: string }[] }>('/trackers/tmdb/genres');
      return data?.genres || [];
    },
    staleTime: 1000 * 60 * 60 * 24, // 24 hours
  });
};

export const useTMDBProviders = () => {
  return useQuery<{ provider_id: number; provider_name: string; logo_path?: string | null; display_priority?: number; display_priorities?: Record<string, number> }[]>({
    queryKey: ['tmdb', 'providers'],
    queryFn: async () => {
      const data = await api.get<{ results: { provider_id: number; provider_name: string; logo_path?: string | null; display_priority?: number; display_priorities?: Record<string, number> }[] }>('/trackers/tmdb/providers');
      return data?.results || [];
    },
    staleTime: 1000 * 60 * 60 * 24, // 24 hours
  });
};

export const useInfiniteDiscoverTMDBSeries = (
  filterParams: TMDBSeriesQueryFilterParams,
  enabled: boolean = true
) => {
  return useInfiniteQuery<TMDBPaginatedSearch>({
    queryKey: [
      'tmdb',
      'discover',
      'infinite',
      filterParams.with_genres || '',
      filterParams.without_genres || '',
      filterParams.with_watch_providers || '',
      filterParams.with_status || '',
      filterParams.first_air_date_year || '',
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
      if (filterParams.with_status) params.with_status = filterParams.with_status;
      if (filterParams.first_air_date_year) {
        params.first_air_date_year = filterParams.first_air_date_year;
      }
      if (filterParams.with_people) {
        params.with_people = filterParams.with_people;
        if (filterParams.people_mode) params.people_mode = filterParams.people_mode;
      }
      if (filterParams.sort_by) params.sort_by = filterParams.sort_by;

      const data = await api.get<TMDBPaginatedSearch>('/trackers/tmdb/discover', { params });
      return data as TMDBPaginatedSearch;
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

