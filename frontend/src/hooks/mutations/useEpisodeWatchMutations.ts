// src/hooks/mutations/useEpisodeWatchMutations.ts
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import type {
  EpisodeMutationResponse,
  MarkAllWatchedResponse,
  SeriesSummary,
  TMDBEpisode,
  TMDBSeries,
} from '@/types/trackers';
import { seriesKeys } from '@/hooks/queries/seriesKeys';
import {
  EPISODE_WATCH_MUTATION_KEY,
  applyCanonicalEpisodeMutationSuccess,
  beginSeriesEpisodeMutation,
  enqueueSeriesEpisodeRequest,
  resetAndInvalidateSeriesBulk,
  resolveSeriesTmdbIdFromCaches,
  rollbackSeriesEpisodeMutation,
  type EpisodeWatchDelta,
  type SeriesEpisodeMutationContext,
} from './seriesCacheUpdates';

export type { EpisodeWatchDelta } from './seriesCacheUpdates';

const BATCH_CONCURRENCY = 6;

const executeRawEpisodeWatch = async ({
  episode_id,
  watched,
  is_historic = false,
}: EpisodeWatchDelta): Promise<EpisodeMutationResponse | null> => {
  if (watched) {
    const url = is_historic
      ? `/trackers/episodes/${episode_id}/watched?is_historic=true`
      : `/trackers/episodes/${episode_id}/watched`;
    return await api.post<EpisodeMutationResponse>(url);
  }
  return await api.delete<EpisodeMutationResponse>(`/trackers/episodes/${episode_id}/watched`);
};

export const useEpisodeWatchMutations = () => {
  const queryClient = useQueryClient();

  const toggleEpisodeWatchedMutation = useMutation<
    EpisodeMutationResponse | null,
    Error,
    EpisodeWatchDelta,
    SeriesEpisodeMutationContext
  >({
    mutationKey: EPISODE_WATCH_MUTATION_KEY,
    mutationFn: async (variables) => {
      const seriesTmdbId = resolveSeriesTmdbIdFromCaches(queryClient, {
        seriesTmdbId: variables.seriesTmdbId,
        episodeId: variables.episode_id,
      });
      return await enqueueSeriesEpisodeRequest(seriesTmdbId, () =>
        executeRawEpisodeWatch(variables)
      );
    },
    onMutate: (variables) =>
      beginSeriesEpisodeMutation(queryClient, {
        seriesTmdbId: variables.seriesTmdbId,
        episodeId: variables.episode_id,
        kind: variables.watched ? 'watch' : 'unwatch',
        isHistoric: variables.is_historic,
      }),
    onSuccess: (response, _variables, context) => {
      applyCanonicalEpisodeMutationSuccess(queryClient, context, response);
    },
    onError: (_err, _variables, context) => {
      rollbackSeriesEpisodeMutation(queryClient, context);
      showTrackerToast("Impossibile aggiornare la visione dell'episodio", 'warning');
    },
  });

  const batchToggleEpisodesWatchedMutation = useMutation<
    { count: number; seriesTmdbId?: number },
    Error & { failedIds?: number[] },
    { items: EpisodeWatchDelta[]; seriesTmdbId?: number },
    { contexts: SeriesEpisodeMutationContext[]; seriesTmdbId?: number }
  >({
    mutationKey: EPISODE_WATCH_MUTATION_KEY,
    mutationFn: async ({ items, seriesTmdbId: explicitTmdbId }) => {
      const resolvedTmdbId =
        explicitTmdbId ??
        (items[0]
          ? resolveSeriesTmdbIdFromCaches(queryClient, {
              seriesTmdbId: items[0].seriesTmdbId,
              episodeId: items[0].episode_id,
            })
          : undefined);

      return await enqueueSeriesEpisodeRequest(resolvedTmdbId, async () => {
        const failedIds: number[] = [];
        for (let i = 0; i < items.length; i += BATCH_CONCURRENCY) {
          const chunk = items.slice(i, i + BATCH_CONCURRENCY);
          const results = await Promise.allSettled(chunk.map(executeRawEpisodeWatch));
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
        return { count: items.length, seriesTmdbId: resolvedTmdbId };
      });
    },
    onMutate: ({ items, seriesTmdbId }) => {
      if (items.length === 0) return { contexts: [], seriesTmdbId };
      const contexts = items.map((it) =>
        beginSeriesEpisodeMutation(queryClient, {
          seriesTmdbId: it.seriesTmdbId ?? seriesTmdbId,
          episodeId: it.episode_id,
          kind: it.watched ? 'watch' : 'unwatch',
          isHistoric: it.is_historic,
        })
      );
      return {
        contexts,
        seriesTmdbId: contexts[0]?.seriesTmdbId ?? seriesTmdbId,
      };
    },
    onSuccess: (res, _vars, context) => {
      // Rilascia i contatori pendenti e riallinea con reset leggero dello storico
      context?.contexts.forEach((ctx) =>
        applyCanonicalEpisodeMutationSuccess(queryClient, ctx, undefined)
      );
      resetAndInvalidateSeriesBulk(queryClient, res.seriesTmdbId ?? context?.seriesTmdbId);
    },
    onError: (_err, _variables, context) => {
      if (context?.contexts.length) {
        // Ripristina dal primo snapshot catturato prima del batch
        for (let i = context.contexts.length - 1; i >= 0; i -= 1) {
          rollbackSeriesEpisodeMutation(queryClient, context.contexts[i]);
        }
      }
      showTrackerToast('Alcuni episodi non sono stati salvati. Riprova.', 'warning');
    },
  });

  const markAllEpisodesWatchedMutation = useMutation<
    MarkAllWatchedResponse | null,
    Error,
    number | { tmdb_id: number; is_historic?: boolean },
    {
      tmdbId: number;
      previousSummary: SeriesSummary[] | undefined;
      previousDetail: TMDBSeries | null | undefined;
    }
  >({
    mutationKey: EPISODE_WATCH_MUTATION_KEY,
    mutationFn: async (args) => {
      const id = typeof args === 'number' ? args : args.tmdb_id;
      const historic = typeof args === 'number' ? false : Boolean(args.is_historic);
      const url = historic
        ? `/trackers/series/${id}/watched-all?is_historic=true`
        : `/trackers/series/${id}/watched-all`;
      return await enqueueSeriesEpisodeRequest(id, () => api.post<MarkAllWatchedResponse>(url));
    },
    onMutate: (args) => {
      const tmdbId = typeof args === 'number' ? args : args.tmdb_id;
      const isHistoric = typeof args === 'number' ? false : Boolean(args.is_historic);
      const nowIso = new Date().toISOString();

      void queryClient.cancelQueries({ queryKey: seriesKeys.summary(), exact: true });
      void queryClient.cancelQueries({ queryKey: seriesKeys.detail(tmdbId), exact: true });

      const previousSummary = queryClient.getQueryData<SeriesSummary[]>(seriesKeys.summary());
      const previousDetail = queryClient.getQueryData<TMDBSeries | null>(seriesKeys.detail(tmdbId));

      const markUnwatchedList = (episodes?: TMDBEpisode[]) =>
        episodes?.map((ep) =>
          (ep.season_number || 0) <= 0 || (ep.watch_count || 0) > 0
            ? ep
            : {
                ...ep,
                watch_count: 1,
                is_watched: true,
                logs: [
                  {
                    id: -Date.now(),
                    user_id: 0,
                    episode_id: ep.id,
                    rating: null,
                    notes: null,
                    review_visibility: 'friends_only',
                    watched_at: isHistoric ? null : nowIso,
                    comments: [],
                    created_at: nowIso,
                  },
                ],
              }
        );

      queryClient.setQueryData<TMDBSeries | null>(seriesKeys.detail(tmdbId), (old) =>
        old ? { ...old, episodes: markUnwatchedList(old.episodes) } : old
      );

      queryClient.setQueryData<SeriesSummary[]>(seriesKeys.summary(), (old) =>
        old?.map((s) =>
          s.tmdb_id === tmdbId
            ? {
                ...s,
                status: 'watched',
                episodes_watched: s.episodes_total,
                next_episode_to_watch: null,
              }
            : s
        )
      );

      return { tmdbId, previousSummary, previousDetail };
    },
    onError: (_err, _args, context) => {
      if (context) {
        queryClient.setQueryData(seriesKeys.summary(), context.previousSummary);
        queryClient.setQueryData(seriesKeys.detail(context.tmdbId), context.previousDetail);
      }
      showTrackerToast('Impossibile segnare tutta la serie come vista', 'warning');
    },
    onSuccess: (_res, args) => {
      const tmdbId = typeof args === 'number' ? args : args.tmdb_id;
      resetAndInvalidateSeriesBulk(queryClient, tmdbId);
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
