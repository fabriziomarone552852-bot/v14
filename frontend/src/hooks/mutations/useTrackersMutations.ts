// src/hooks/mutations/useTrackersMutations.ts
import { useMutation, useQueryClient, type InfiniteData } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { useSeasonLogMutations } from './useSeasonLogMutations';
import { useEpisodeWatchMutations } from './useEpisodeWatchMutations';
import { useEpisodeLogMutations } from './useEpisodeLogMutations';
import { useSeriesQuoteMutations } from './useSeriesQuoteMutations';
import { useMediaListAndPlatformMutations } from './useMediaListAndPlatformMutations';
import { seriesKeys } from '@/hooks/queries/seriesKeys';
import { resetAndInvalidateSeriesBulk } from './seriesCacheUpdates';
import type {
  DiaryEpisodeCard,
  DiaryHistoryPage,
  GenericSuccessResponse,
  SeriesLogMutationPayload,
  SeriesSummary,
  TVSeries,
  UpcomingEpisode,
} from '@/types/trackers';

let activeSeriesDeleteCount = 0;

const mergeSeriesLogIntoSummary = (
  old: SeriesSummary[] | undefined,
  response: { data?: TVSeries } | TVSeries | null
): SeriesSummary[] | undefined => {
  if (!old || !response) return old;
  const seriesData =
    'data' in response && response.data ? response.data : (response as TVSeries);
  if (!seriesData?.tmdb_id) return old;
  return old.map((s) =>
    s.tmdb_id === seriesData.tmdb_id
      ? {
          ...s,
          logs: seriesData.logs ?? s.logs,
          updated_at: seriesData.updated_at ?? s.updated_at,
        }
      : s
  );
};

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
      void queryClient.invalidateQueries({ queryKey: seriesKeys.summary() });
      void queryClient.invalidateQueries({ queryKey: seriesKeys.diaryNext() });
      void queryClient.invalidateQueries({ queryKey: seriesKeys.stats() });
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
      queryClient.setQueryData<SeriesSummary[]>(seriesKeys.summary(), (old) => {
        if (!old) return old;
        return old.map((s) =>
          s.tmdb_id === id
            ? {
                ...s,
                status: data?.status ?? updates.status ?? s.status,
                is_rewatching:
                  data?.is_rewatching ?? updates.is_rewatching ?? s.is_rewatching,
                custom_poster_path:
                  data?.custom_poster_path ??
                  updates.custom_poster_path ??
                  s.custom_poster_path,
                custom_backdrop_path:
                  data?.custom_backdrop_path ??
                  updates.custom_backdrop_path ??
                  s.custom_backdrop_path,
                poster_path: data?.poster_path ?? s.poster_path,
                backdrop_path: data?.backdrop_path ?? s.backdrop_path,
                updated_at: data?.updated_at ?? s.updated_at,
              }
            : s
        );
      });
      void queryClient.invalidateQueries({ queryKey: seriesKeys.summary() });
      void queryClient.invalidateQueries({ queryKey: seriesKeys.diaryNext() });
      void queryClient.invalidateQueries({ queryKey: seriesKeys.detail(id) });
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
    onSuccess: (response, { tmdb_id }) => {
      queryClient.setQueryData<SeriesSummary[]>(seriesKeys.summary(), (old) =>
        mergeSeriesLogIntoSummary(old, response)
      );
      void queryClient.invalidateQueries({ queryKey: seriesKeys.summary() });
      void queryClient.invalidateQueries({ queryKey: seriesKeys.detail(tmdb_id) });
      void queryClient.invalidateQueries({
        queryKey: seriesKeys.watchCalendarAll(),
        refetchType: 'none',
      });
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
      queryClient.setQueryData<SeriesSummary[]>(seriesKeys.summary(), (old) =>
        mergeSeriesLogIntoSummary(old, response)
      );
      const seriesData =
        response && 'data' in response && response.data
          ? response.data
          : (response as TVSeries | null);
      void queryClient.invalidateQueries({ queryKey: seriesKeys.summary() });
      if (seriesData?.tmdb_id) {
        void queryClient.invalidateQueries({ queryKey: seriesKeys.detail(seriesData.tmdb_id) });
      }
      void queryClient.invalidateQueries({
        queryKey: seriesKeys.watchCalendarAll(),
        refetchType: 'none',
      });
    },
  });

  const deleteSeriesLogMutation = useMutation({
    mutationFn: async (log_id: number) => {
      return await api.delete<TVSeries | GenericSuccessResponse | void>(
        `/trackers/series/logs/${log_id}`
      );
    },
    onSuccess: (response) => {
      void queryClient.invalidateQueries({ queryKey: seriesKeys.summary() });
      if (response && typeof response === 'object' && 'tmdb_id' in response) {
        void queryClient.invalidateQueries({
          queryKey: seriesKeys.detail((response as TVSeries).tmdb_id),
        });
      } else {
        void queryClient.invalidateQueries({
          queryKey: seriesKeys.detailsRoot,
          refetchType: 'active',
        });
      }
      void queryClient.invalidateQueries({
        queryKey: seriesKeys.watchCalendarAll(),
        refetchType: 'none',
      });
    },
  });

  const deleteSeriesMutation = useMutation({
    mutationFn: async (tmdbId: number) => {
      await api.delete<GenericSuccessResponse | void>(`/trackers/series/${tmdbId}`);
    },
    onMutate: (tmdbId: number) => {
      activeSeriesDeleteCount += 1;
      void queryClient.cancelQueries({ queryKey: seriesKeys.summary(), exact: true });
      void queryClient.cancelQueries({ queryKey: seriesKeys.diaryNext(), exact: true });
      void queryClient.cancelQueries({ queryKey: ['trackers', 'upcoming'] });

      const currentSeries = queryClient.getQueryData<SeriesSummary[]>(seriesKeys.summary());
      const deletedIndex = currentSeries?.findIndex((s) => s.tmdb_id === tmdbId) ?? -1;
      const deletedSeries =
        deletedIndex >= 0 && currentSeries ? currentSeries[deletedIndex] : null;
      const previousDiaryNext = queryClient.getQueryData<DiaryEpisodeCard[]>(
        seriesKeys.diaryNext()
      );
      const previousDiaryHistory = queryClient.getQueryData<InfiniteData<DiaryHistoryPage>>(
        seriesKeys.diaryHistory()
      );

      queryClient.setQueryData<SeriesSummary[]>(seriesKeys.summary(), (old) =>
        old ? old.filter((s) => s.tmdb_id !== tmdbId) : old
      );
      queryClient.setQueryData<DiaryEpisodeCard[]>(seriesKeys.diaryNext(), (old) =>
        old ? old.filter((c) => c.series.tmdb_id !== tmdbId) : old
      );
      queryClient.setQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory(), (old) =>
        old
          ? {
              pageParams: old.pageParams,
              pages: old.pages.map((p) => ({
                ...p,
                items: p.items.filter((it) => it.series.tmdb_id !== tmdbId),
              })),
            }
          : old
      );
      queryClient.removeQueries({ queryKey: seriesKeys.detail(tmdbId), exact: true });
      queryClient.setQueriesData<UpcomingEpisode[]>(
        { queryKey: ['trackers', 'upcoming'] },
        (old) => (old ? old.filter((ep) => ep.series_tmdb_id !== tmdbId) : old)
      );

      return { deletedSeries, deletedIndex, previousDiaryNext, previousDiaryHistory };
    },
    onError: (_err, _tmdbId, context) => {
      const seriesToRestore = context?.deletedSeries;
      if (seriesToRestore) {
        queryClient.setQueryData<SeriesSummary[]>(seriesKeys.summary(), (old) => {
          if (!old) return [seriesToRestore];
          if (old.some((s) => s.tmdb_id === seriesToRestore.tmdb_id)) return old;
          const next = [...old];
          const insertIdx =
            context.deletedIndex >= 0 && context.deletedIndex <= next.length
              ? context.deletedIndex
              : next.length;
          next.splice(insertIdx, 0, seriesToRestore);
          return next;
        });
      }
      if (context?.previousDiaryNext !== undefined) {
        queryClient.setQueryData(seriesKeys.diaryNext(), context.previousDiaryNext);
      }
      if (context?.previousDiaryHistory !== undefined) {
        queryClient.setQueryData(seriesKeys.diaryHistory(), context.previousDiaryHistory);
      }
      showTrackerToast('Impossibile rimuovere la serie TV dal catalogo', 'warning');
    },
    onSettled: (_res, _err, tmdbId) => {
      activeSeriesDeleteCount = Math.max(0, activeSeriesDeleteCount - 1);
      if (activeSeriesDeleteCount === 0) {
        resetAndInvalidateSeriesBulk(queryClient, tmdbId);
        void queryClient.invalidateQueries({ queryKey: ['trackers', 'quotes'] });
      }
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
