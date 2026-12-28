// src/hooks/queries/useCinemaQueries.ts
import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { apiClient } from '@/api/client';
import type {
  CinemaProvince,
  ProvinceCinemaData,
  MovieCinemaShowtimes,
  MovieShowtimesWithMeta,
  CinemaSchedule,
} from '@/types/cinema';

export const useCinemaProvinces = (enabled: boolean = true) => {
  return useQuery<CinemaProvince[]>({
    queryKey: ['trackers', 'movies', 'cinema', 'provinces'],
    queryFn: async ({ signal }) => {
      const data = await api.get<CinemaProvince[]>('/trackers/movies/cinema/provinces', {
        signal,
      });
      return (data || []) as CinemaProvince[];
    },
    enabled,
    staleTime: 1000 * 60 * 60 * 24, // 24 ore
    refetchOnWindowFocus: false,
  });
};

export const useProvinceCinemaData = (provinceSlug: string, enabled: boolean = true) => {
  return useQuery<ProvinceCinemaData>({
    queryKey: ['trackers', 'movies', 'cinema', 'province', provinceSlug],
    queryFn: async ({ signal }) => {
      const data = await api.get<ProvinceCinemaData>(
        `/trackers/movies/cinema/province/${encodeURIComponent(provinceSlug)}`,
        { signal }
      );
      return data as ProvinceCinemaData;
    },
    enabled: enabled && Boolean(provinceSlug),
    staleTime: 1000 * 60 * 30, // 30 minuti
    retry: 1,
    refetchOnWindowFocus: false,
  });
};

const fetchMovieShowtimesWithMeta = async (
  provinceSlug: string,
  idf: string,
  signal?: AbortSignal
): Promise<MovieShowtimesWithMeta> => {
  const response = await apiClient.get<MovieCinemaShowtimes[]>(
    `/trackers/movies/cinema/province/${encodeURIComponent(provinceSlug)}/movie/${encodeURIComponent(idf)}`,
    { signal }
  );
  const headers = response.headers || {};
  const staleRaw = String(headers['x-vita-cache-stale'] ?? '').toLowerCase();
  const fromCacheRaw = String(headers['x-vita-from-cache'] ?? '').toLowerCase();
  const cachedAtRaw = headers['x-vita-cached-at'];
  const validDateRaw = headers['x-vita-valid-date'];

  return {
    items: Array.isArray(response.data) ? response.data : [],
    fromCache: fromCacheRaw === 'true',
    stale: staleRaw === 'true',
    cachedAt: typeof cachedAtRaw === 'string' && cachedAtRaw.trim() ? cachedAtRaw : null,
    validForDate: typeof validDateRaw === 'string' && validDateRaw.trim() ? validDateRaw : null,
  };
};

export const useMovieShowtimesWithMeta = (
  provinceSlug: string,
  idf: string,
  enabled: boolean = true
) => {
  return useQuery<MovieShowtimesWithMeta>({
    queryKey: ['trackers', 'movies', 'cinema', 'showtimes-meta', provinceSlug, idf],
    queryFn: ({ signal }) => fetchMovieShowtimesWithMeta(provinceSlug, idf, signal),
    enabled: enabled && Boolean(provinceSlug) && Boolean(idf),
    staleTime: 1000 * 60 * 30,
    retry: 1,
    refetchOnWindowFocus: false,
  });
};

export const useMovieShowtimes = (
  provinceSlug: string,
  idf: string,
  enabled: boolean = true
) => {
  const metaQuery = useMovieShowtimesWithMeta(provinceSlug, idf, enabled);
  return {
    ...metaQuery,
    data: metaQuery.data?.items,
    showtimesMeta: metaQuery.data,
  };
};

export const useCinemaSchedule = (
  provinceSlug: string,
  cinemaSlug: string,
  cinemaId: string,
  enabled: boolean = true
) => {
  return useQuery<CinemaSchedule>({
    queryKey: ['trackers', 'movies', 'cinema', 'schedule', provinceSlug, cinemaSlug, cinemaId],
    queryFn: async ({ signal }) => {
      const data = await api.get<CinemaSchedule>(
        `/trackers/movies/cinema/province/${encodeURIComponent(provinceSlug)}/theater/${encodeURIComponent(cinemaSlug)}/${encodeURIComponent(cinemaId)}`,
        { signal }
      );
      return data as CinemaSchedule;
    },
    enabled: enabled && Boolean(provinceSlug) && Boolean(cinemaSlug) && Boolean(cinemaId),
    staleTime: 1000 * 60 * 30,
    retry: 1,
    refetchOnWindowFocus: false,
  });
};
