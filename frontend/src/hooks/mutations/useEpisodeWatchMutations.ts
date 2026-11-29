// src/hooks/mutations/useEpisodeWatchMutations.ts
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import type {
  TVSeries,
  TMDBSeries,
  TMDBEpisode,
  ToggleEpisodeWatchedResponse,
  MarkAllWatchedResponse,
} from '@/types/trackers';
import {
  EPISODE_WATCH_MUTATION_KEY,
  applyDeltasToEpisode,
  applyEpisodesDeltaSynchronously,
  rollbackEpisodesFromSnapshot,
  invalidateSeriesAfterEpisodeWatch,
  type EpisodeWatchDelta,
  type EpisodeWatchContext,
  type MarkAllContext,
} from './episodeWatchCacheUtils';

export type { EpisodeWatchDelta } from './episodeWatchCacheUtils';

const BATCH_CONCURRENCY = 6;

const executeEpisodeWatchRequest = async ({
  episode_id,
  watched,
  is_historic = false,
}: EpisodeWatchDelta): Promise<ToggleEpisodeWatchedResponse | TMDBEpisode | void | null> => {
  if (watched) {
    const url = is_historic
      ? `/trackers/episodes/${episode_id}/watched?is_historic=true`
      : `/trackers/episodes/${episode_id}/watched`;
    return await api.post<ToggleEpisodeWatchedResponse | TMDBEpisode | void>(url);
  }
  return await api.delete<ToggleEpisodeWatchedResponse | TMDBEpisode | void>(
    `/trackers/episodes/${episode_id}/watched`
  );
};

/**
 * Hook dedicato alle mutazioni di visione episodi/stagioni (0ms Optimistic UI,
 * batching senza race condition tra tap rapidi e invalidazione differita).
 */
export const useEpisodeWatchMutations = () => {
  const queryClient = useQueryClient();

  const toggleEpisodeWatchedMutation = useMutation({
    mutationKey: EPISODE_WATCH_MUTATION_KEY,
    mutationFn: executeEpisodeWatchRequest,
    onMutate: (variables): EpisodeWatchContext => ({
      previousByEpisode: applyEpisodesDeltaSynchronously(queryClient, [variables]),
    }),
    onError: (_err, _variables, context) => {
      if (context?.previousByEpisode) {
        rollbackEpisodesFromSnapshot(queryClient, context.previousByEpisode);
      }
      showTrackerToast("Impossibile aggiornare la visione dell'episodio", 'warning');
    },
    onSettled: () => {
      invalidateSeriesAfterEpisodeWatch(queryClient);
    },
  });

  const batchToggleEpisodesWatchedMutation = useMutation({
    mutationKey: EPISODE_WATCH_MUTATION_KEY,
    mutationFn: async ({ items }: { items: EpisodeWatchDelta[] }) => {
      const failedIds: number[] = [];
      for (let i = 0; i < items.length; i += BATCH_CONCURRENCY) {
        const chunk = items.slice(i, i + BATCH_CONCURRENCY);
        const results = await Promise.allSettled(chunk.map(executeEpisodeWatchRequest));
        results.forEach((res, idx) => {
          if (res.status === 'rejected') {
            failedIds.push(chunk[idx].episode_id);
          }
        });
      }
      if (failedIds.length > 0) {
        const error = new Error(`Salvataggio fallito per ${failedIds.length} episodi`) as Error & {
          failedIds?: number[];
        };
        error.failedIds = failedIds;
        throw error;
      }
      return { count: items.length };
    },
    onMutate: ({ items }): EpisodeWatchContext => {
      if (items.length === 0) return { previousByEpisode: new Map() };
      return { previousByEpisode: applyEpisodesDeltaSynchronously(queryClient, items) };
    },
    onError: (err, _variables, context) => {
      if (context?.previousByEpisode) {
        const failedIds = (err as Error & { failedIds?: number[] }).failedIds;
        const targetIds = failedIds && failedIds.length > 0 ? new Set(failedIds) : undefined;
        rollbackEpisodesFromSnapshot(queryClient, context.previousByEpisode, targetIds);
      }
      showTrackerToast('Alcuni episodi non sono stati salvati. Riprova.', 'warning');
    },
    onSettled: () => {
      invalidateSeriesAfterEpisodeWatch(queryClient);
    },
  });

  const markAllEpisodesWatchedMutation = useMutation({
    mutationKey: EPISODE_WATCH_MUTATION_KEY,
    mutationFn: async (args: number | { tmdb_id: number; is_historic?: boolean }) => {
      const id = typeof args === 'number' ? args : args.tmdb_id;
      const historic = typeof args === 'number' ? false : Boolean(args.is_historic);
      const url = historic
        ? `/trackers/series/${id}/watched-all?is_historic=true`
        : `/trackers/series/${id}/watched-all`;
      return await api.post<MarkAllWatchedResponse>(url);
    },
    onMutate: (args): MarkAllContext => {
      const tmdbId = typeof args === 'number' ? args : args.tmdb_id;
      const isHistoric = typeof args === 'number' ? false : Boolean(args.is_historic);
      const nowIso = new Date().toISOString();

      const previousSeriesQueries = queryClient.getQueriesData<TVSeries[]>({
        queryKey: ['trackers', 'series'],
        exact: true,
      });
      const previousDetailQueries = queryClient.getQueriesData<TMDBSeries>({
        queryKey: ['trackers', 'series', 'detail', tmdbId],
      });

      const markUnwatchedList = (episodes?: TMDBEpisode[]) =>
        episodes?.map((ep) =>
          (ep.season_number || 0) <= 0 || (ep.watch_count || 0) > 0
            ? ep
            : applyDeltasToEpisode(
                ep,
                [{ episode_id: ep.id, watched: true, is_historic: isHistoric }],
                nowIso
              )
        );

      queryClient.setQueryData<TMDBSeries | null>(
        ['trackers', 'series', 'detail', tmdbId],
        (old) => (old ? { ...old, episodes: markUnwatchedList(old.episodes) } : old)
      );

      queryClient.setQueriesData<TVSeries[]>({ queryKey: ['trackers', 'series'], exact: true }, (old) => {
        if (!Array.isArray(old)) return old;
        return old.map((s) =>
          s.tmdb_id === tmdbId
            ? { ...s, status: 'watched', episodes: markUnwatchedList(s.episodes) }
            : s
        );
      });

      void queryClient.cancelQueries({ queryKey: ['trackers', 'series'], exact: true });
      void queryClient.cancelQueries({ queryKey: ['trackers', 'series', 'detail', tmdbId] });

      return { previousSeriesQueries, previousDetailQueries };
    },
    onError: (_err, _args, context) => {
      context?.previousSeriesQueries.forEach(([key, data]) => queryClient.setQueryData(key, data));
      context?.previousDetailQueries.forEach(([key, data]) => queryClient.setQueryData(key, data));
      showTrackerToast('Impossibile segnare tutta la serie come vista', 'warning');
    },
    onSettled: () => {
      invalidateSeriesAfterEpisodeWatch(queryClient);
    },
  });

  return {
    toggleEpisodeWatched: toggleEpisodeWatchedMutation.mutate,
    isTogglingEpisodeWatched: toggleEpisodeWatchedMutation.isPending,
    batchToggleEpisodesWatched: batchToggleEpisodesWatchedMutation.mutate,
    isBatchTogglingEpisodesWatched: batchToggleEpisodesWatchedMutation.isPending,
    markAllEpisodesWatched: markAllEpisodesWatchedMutation.mutate,
    isMarkingAllWatched: markAllEpisodesWatchedMutation.isPending,
  };
};
