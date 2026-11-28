// src/hooks/mutations/useTrackersMutations.ts
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { useSeasonLogMutations } from './useSeasonLogMutations';
import { useEpisodeWatchMutations } from './useEpisodeWatchMutations';
import { useEpisodeLogMutations } from './useEpisodeLogMutations';
import { useSeriesQuoteMutations } from './useSeriesQuoteMutations';
import { useMediaListAndPlatformMutations } from './useMediaListAndPlatformMutations';
import type {
  TVSeries,
  GenericSuccessResponse,
  SeriesLogMutationPayload,
} from '@/types/trackers';

const mergeSeriesLogResponse = (
  old: TVSeries[] | undefined,
  response: { data?: TVSeries } | TVSeries | null
): TVSeries[] | undefined => {
  if (!old || !response) return old;
  const seriesData =
    'data' in response && response.data ? response.data : (response as TVSeries);
  if (!old.find((s) => s.tmdb_id === seriesData.tmdb_id)) {
    return [seriesData, ...old];
  }
  return old.map((s) => (s.tmdb_id === seriesData.tmdb_id ? seriesData : s));
};

/**
 * Facade unificato per le mutazioni dei Tracker Serie TV, liste personali e piattaforme,
 * composto da hook specializzati per dominio.
 */
export const useTrackersMutations = () => {
  const queryClient = useQueryClient();
  const seasonLogMutations = useSeasonLogMutations();
  const episodeWatchMutations = useEpisodeWatchMutations();
  const episodeLogMutations = useEpisodeLogMutations();
  const seriesQuoteMutations = useSeriesQuoteMutations();
  const listAndPlatformMutations = useMediaListAndPlatformMutations();

  const addSeriesMutation = useMutation({
    mutationFn: async (tmdb_id: number) => {
      return await api.post<TVSeries>('/trackers/series', { tmdb_id });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'series'] });
    },
  });

  const updateSeriesMutation = useMutation({
    mutationFn: async ({
      id,
      updates,
    }: {
      id: number;
      updates: {
        status?: string;
        is_rewatching?: boolean;
        rating?: number;
        custom_poster_path?: string;
        custom_backdrop_path?: string;
        notes?: string;
        review_visibility?: string;
      };
    }) => {
      return await api.patch<TVSeries>(`/trackers/series/${id}`, updates);
    },
    onSuccess: (data, { id, updates }) => {
      queryClient.setQueryData(['trackers', 'series'], (old: TVSeries[] | undefined) => {
        if (!old) return old;
        return old.map((s) => (s.tmdb_id === id ? { ...s, ...updates, ...(data || {}) } : s));
      });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'series'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'series', 'detail', id] });
    },
  });

  const addSeriesLogMutation = useMutation({
    mutationFn: async ({
      tmdb_id,
      payload,
    }: {
      tmdb_id: number;
      payload: SeriesLogMutationPayload;
    }) => {
      return await api.post<{ data?: TVSeries } | TVSeries>(
        `/trackers/series/${tmdb_id}/logs`,
        payload
      );
    },
    onSuccess: (response) => {
      queryClient.setQueryData(['trackers', 'series'], (old: TVSeries[] | undefined) =>
        mergeSeriesLogResponse(old, response)
      );
      queryClient.invalidateQueries({ queryKey: ['trackers', 'series'] });
    },
  });

  const updateSeriesLogMutation = useMutation({
    mutationFn: async ({
      log_id,
      payload,
    }: {
      log_id: number;
      payload: SeriesLogMutationPayload;
    }) => {
      return await api.patch<{ data?: TVSeries } | TVSeries>(
        `/trackers/series/logs/${log_id}`,
        payload
      );
    },
    onSuccess: (response) => {
      queryClient.setQueryData(['trackers', 'series'], (old: TVSeries[] | undefined) =>
        mergeSeriesLogResponse(old, response)
      );
      queryClient.invalidateQueries({ queryKey: ['trackers', 'series'] });
    },
  });

  const deleteSeriesLogMutation = useMutation({
    mutationFn: async (log_id: number) => {
      return await api.delete<GenericSuccessResponse | void>(`/trackers/series/logs/${log_id}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'series'] });
    },
  });

  const deleteSeriesMutation = useMutation({
    mutationFn: async (id: number) => {
      await api.delete<GenericSuccessResponse | void>(`/trackers/series/${id}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'series'] });
    },
  });

  return {
    addSeries: addSeriesMutation.mutate,
    isAddingSeries: addSeriesMutation.isPending,
    updateSeries: updateSeriesMutation.mutate,
    isUpdatingSeries: updateSeriesMutation.isPending,
    addSeriesLog: addSeriesLogMutation.mutate,
    updateSeriesLog: updateSeriesLogMutation.mutate,
    deleteSeriesLog: deleteSeriesLogMutation.mutate,
    deleteSeries: deleteSeriesMutation.mutate,
    isDeletingSeries: deleteSeriesMutation.isPending,
    ...seasonLogMutations,
    ...episodeWatchMutations,
    ...episodeLogMutations,
    ...seriesQuoteMutations,
    ...listAndPlatformMutations,
  };
};
