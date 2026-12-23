// src/hooks/mutations/useMovieWatchMutations.ts
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { movieKeys } from '@/hooks/queries/movieKeys';
import type { MovieDetail, MovieSummary, UserMovieLog } from '@/types/movies';
import {
  applyCanonicalMovieResponse,
  invalidateMovieDerivedStats,
  recomputeMovieDetailAggregates,
  sortMovieLogsNewestFirst,
  toMovieSummary,
} from './movieCacheUpdates';

export type MarkMovieWatchedArgs = number | { tmdb_id: number; is_historic?: boolean };

export interface UnwatchMovieArgs {
  tmdb_id: number;
  reset_all?: boolean;
}

interface WatchMutationContext {
  tmdbId: number;
  hadDetail: boolean;
  previousSummary?: MovieSummary[];
  previousDetail?: MovieDetail | null;
}

/**
 * Hook dedicato alle mutazioni rapide di visione dei Film (segna visto, storico, -1 visione, azzera)
 * con aggiornamento ottimistico istantaneo (0ms), risposte canoniche a `0 GET` su `summary` + `movie-detail`
 * (senza coda FIFO) e rollback sicuro su errore.
 */
export const useMovieWatchMutations = () => {
  const queryClient = useQueryClient();

  const markMovieWatchedMutation = useMutation<
    MovieDetail | null,
    Error,
    MarkMovieWatchedArgs,
    WatchMutationContext
  >({
    mutationFn: async (args) => {
      const tmdbId = typeof args === 'number' ? args : args.tmdb_id;
      const isHistoric = typeof args === 'number' ? false : Boolean(args.is_historic);
      const url = isHistoric
        ? `/trackers/movies/${tmdbId}/watched-all?is_historic=true`
        : `/trackers/movies/${tmdbId}/watched-all`;
      return await api.post<MovieDetail>(url, {});
    },
    onMutate: async (args) => {
      const tmdbId = typeof args === 'number' ? args : args.tmdb_id;
      const isHistoric = typeof args === 'number' ? false : Boolean(args.is_historic);

      await Promise.all([
        queryClient.cancelQueries({ queryKey: movieKeys.summary() }),
        queryClient.cancelQueries({ queryKey: movieKeys.detail(tmdbId) }),
      ]);

      const previousSummary = queryClient.getQueryData<MovieSummary[]>(movieKeys.summary());
      const detailKey = movieKeys.detail(tmdbId);
      const hadDetail = queryClient.getQueryState(detailKey) !== undefined;
      const previousDetail = queryClient.getQueryData<MovieDetail | null>(detailKey);
      const nowIso = new Date().toISOString();

      const optimisticLog: UserMovieLog = {
        id: -Date.now(),
        user_id: 0,
        movie_tmdb_id: tmdbId,
        rating: null,
        notes: null,
        review_visibility: 'friends_only',
        viewing_platform_id: null,
        viewing_platform_name: null,
        watched_at: isHistoric ? null : nowIso,
        created_at: nowIso,
        updated_at: nowIso,
        comments: [],
        tags: [],
      };

      let nextDetailComputed: MovieDetail | null = null;
      if (previousDetail) {
        const existingLogs = previousDetail.logs || [];
        const nextLogs = isHistoric
          ? [...existingLogs, optimisticLog]
          : [optimisticLog, ...existingLogs];
        nextDetailComputed = recomputeMovieDetailAggregates(previousDetail, nextLogs);
        queryClient.setQueryData<MovieDetail | null>(detailKey, nextDetailComputed);
      }

      if (previousSummary) {
        queryClient.setQueryData<MovieSummary[]>(movieKeys.summary(), (old) => {
          if (!old) return old;
          return old.map((m) => {
            if (m.tmdb_id !== tmdbId) return m;
            if (nextDetailComputed) {
              return toMovieSummary(nextDetailComputed, m);
            }
            const nextCount = (m.watch_count || 0) + 1;
            return {
              ...m,
              status: 'watched',
              watch_count: nextCount,
              reviews_count: nextCount,
              my_last_watched_at: isHistoric ? m.my_last_watched_at : nowIso,
            };
          });
        });
      }

      return { tmdbId, hadDetail, previousSummary, previousDetail };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousSummary !== undefined) {
        queryClient.setQueryData(movieKeys.summary(), context.previousSummary);
      }
      if (context?.hadDetail) {
        queryClient.setQueryData(movieKeys.detail(context.tmdbId), context.previousDetail ?? null);
      }
      showTrackerToast('Impossibile aggiornare la visione del film', 'warning');
    },
    onSuccess: (updatedMovie) => {
      applyCanonicalMovieResponse(queryClient, updatedMovie);
      invalidateMovieDerivedStats(queryClient);
    },
  });

  const unwatchMovieMutation = useMutation<
    MovieDetail | null,
    Error,
    UnwatchMovieArgs,
    WatchMutationContext
  >({
    mutationFn: async ({ tmdb_id, reset_all = false }) => {
      const url = reset_all
        ? `/trackers/movies/${tmdb_id}/watched?reset_all=true`
        : `/trackers/movies/${tmdb_id}/watched`;
      return await api.delete<MovieDetail>(url);
    },
    onMutate: async ({ tmdb_id, reset_all = false }) => {
      await Promise.all([
        queryClient.cancelQueries({ queryKey: movieKeys.summary() }),
        queryClient.cancelQueries({ queryKey: movieKeys.detail(tmdb_id) }),
      ]);

      const previousSummary = queryClient.getQueryData<MovieSummary[]>(movieKeys.summary());
      const detailKey = movieKeys.detail(tmdb_id);
      const hadDetail = queryClient.getQueryState(detailKey) !== undefined;
      const previousDetail = queryClient.getQueryData<MovieDetail | null>(detailKey);

      let nextDetailComputed: MovieDetail | null = null;
      if (previousDetail) {
        const sortedLogs = sortMovieLogsNewestFirst(previousDetail.logs || []);
        const remainingLogs = reset_all || sortedLogs.length <= 1 ? [] : sortedLogs.slice(1);
        nextDetailComputed = recomputeMovieDetailAggregates(previousDetail, remainingLogs);
        queryClient.setQueryData<MovieDetail | null>(detailKey, nextDetailComputed);
      }

      if (previousSummary) {
        queryClient.setQueryData<MovieSummary[]>(movieKeys.summary(), (old) => {
          if (!old) return old;
          return old.map((m) => {
            if (m.tmdb_id !== tmdb_id) return m;
            if (nextDetailComputed) {
              return toMovieSummary(nextDetailComputed, m);
            }
            const currentCount = m.watch_count || 0;
            if (reset_all || currentCount <= 1) {
              return {
                ...m,
                status: 'to_watch',
                watch_count: 0,
                reviews_count: 0,
                my_rating: null,
                my_last_watched_at: null,
                viewing_platforms: [],
                review_tags: [],
              };
            }
            const nextCount = Math.max(0, currentCount - 1);
            return {
              ...m,
              status: 'watched',
              watch_count: nextCount,
              reviews_count: nextCount,
            };
          });
        });
      }

      return { tmdbId: tmdb_id, hadDetail, previousSummary, previousDetail };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousSummary !== undefined) {
        queryClient.setQueryData(movieKeys.summary(), context.previousSummary);
      }
      if (context?.hadDetail) {
        queryClient.setQueryData(movieKeys.detail(context.tmdbId), context.previousDetail ?? null);
      }
      showTrackerToast('Impossibile aggiornare le visioni del film', 'warning');
    },
    onSuccess: (updatedMovie) => {
      applyCanonicalMovieResponse(queryClient, updatedMovie);
      invalidateMovieDerivedStats(queryClient, { includeTags: true });
    },
  });

  return {
    markMovieWatchedMutation,
    unwatchMovieMutation,
  };
};
