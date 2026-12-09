// src/hooks/mutations/useMovieWatchMutations.ts
import { useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import type { Movie, UserMovieLog } from '@/types/movies';

export type MarkMovieWatchedArgs = number | { tmdb_id: number; is_historic?: boolean };

export interface UnwatchMovieArgs {
  tmdb_id: number;
  reset_all?: boolean;
}

const upsertMovieInCache = (queryClient: QueryClient, updatedMovie?: Movie | null) => {
  if (!updatedMovie) return;
  queryClient.setQueryData<Movie[]>(['trackers', 'movies'], (old) => {
    if (!old) return [updatedMovie];
    const exists = old.some((m) => m.tmdb_id === updatedMovie.tmdb_id);
    if (exists) {
      return old.map((m) => (m.tmdb_id === updatedMovie.tmdb_id ? updatedMovie : m));
    }
    return [updatedMovie, ...old];
  });
};

const invalidateMovieWatchQueries = (queryClient: QueryClient, tmdbId?: number) => {
  if (tmdbId) {
    queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', tmdbId] });
  }
  queryClient.invalidateQueries({ queryKey: ['trackers', 'movies'] });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'stats'] });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'full-stats'] });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'upcoming'] });
};

/**
 * Confronta due log secondo l'ordinamento backend (watched_at DESC NULLS LAST, created_at DESC, id DESC).
 */
const sortMovieLogsNewestFirst = (logs: UserMovieLog[]): UserMovieLog[] =>
  [...logs].sort((a, b) => {
    const aHasDate = Boolean(a.watched_at);
    const bHasDate = Boolean(b.watched_at);
    if (aHasDate && bHasDate) {
      const diff = new Date(b.watched_at!).getTime() - new Date(a.watched_at!).getTime();
      if (diff !== 0) return diff;
    } else if (aHasDate !== bHasDate) {
      return bHasDate ? 1 : -1;
    }
    const createdDiff =
      new Date(b.created_at || 0).getTime() - new Date(a.created_at || 0).getTime();
    if (createdDiff !== 0) return createdDiff;
    return (b.id || 0) - (a.id || 0);
  });

/**
 * Hook dedicato alle mutazioni rapide di visione dei Film (segna visto, storico, -1 visione, azzera)
 * con aggiornamento ottimistico istantaneo (0ms) e rollback sicuro su errore.
 */
export const useMovieWatchMutations = () => {
  const queryClient = useQueryClient();

  const markMovieWatchedMutation = useMutation({
    mutationFn: async (args: MarkMovieWatchedArgs) => {
      const tmdbId = typeof args === 'number' ? args : args.tmdb_id;
      const isHistoric = typeof args === 'number' ? false : Boolean(args.is_historic);
      const url = isHistoric
        ? `/trackers/movies/${tmdbId}/watched-all?is_historic=true`
        : `/trackers/movies/${tmdbId}/watched-all`;
      return await api.post<Movie>(url, {});
    },
    onMutate: async (args) => {
      const tmdbId = typeof args === 'number' ? args : args.tmdb_id;
      const isHistoric = typeof args === 'number' ? false : Boolean(args.is_historic);

      await queryClient.cancelQueries({ queryKey: ['trackers', 'movies'] });
      const previousMovies = queryClient.getQueryData<Movie[]>(['trackers', 'movies']);
      const nowIso = new Date().toISOString();

      if (previousMovies) {
        queryClient.setQueryData<Movie[]>(['trackers', 'movies'], (old) => {
          if (!old) return old;
          return old.map((m) => {
            if (m.tmdb_id !== tmdbId) return m;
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
            const existingLogs = m.logs || [];
            const nextLogs = isHistoric
              ? [...existingLogs, optimisticLog]
              : [optimisticLog, ...existingLogs];
            return {
              ...m,
              status: 'watched',
              watch_count: (m.watch_count || 0) + 1,
              my_last_watched_at: isHistoric ? m.my_last_watched_at : nowIso,
              logs: nextLogs,
            };
          });
        });
      }

      return { previousMovies };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousMovies) {
        queryClient.setQueryData(['trackers', 'movies'], context.previousMovies);
      }
      showTrackerToast('Impossibile aggiornare la visione del film', 'warning');
    },
    onSuccess: (updatedMovie) => {
      upsertMovieInCache(queryClient, updatedMovie);
    },
    onSettled: (data, _err, vars) => {
      const tmdbId = data?.tmdb_id ?? (typeof vars === 'number' ? vars : vars.tmdb_id);
      invalidateMovieWatchQueries(queryClient, tmdbId);
    },
  });

  const unwatchMovieMutation = useMutation({
    mutationFn: async ({ tmdb_id, reset_all = false }: UnwatchMovieArgs) => {
      const url = reset_all
        ? `/trackers/movies/${tmdb_id}/watched?reset_all=true`
        : `/trackers/movies/${tmdb_id}/watched`;
      return await api.delete<Movie>(url);
    },
    onMutate: async ({ tmdb_id, reset_all = false }) => {
      await queryClient.cancelQueries({ queryKey: ['trackers', 'movies'] });
      const previousMovies = queryClient.getQueryData<Movie[]>(['trackers', 'movies']);

      if (previousMovies) {
        queryClient.setQueryData<Movie[]>(['trackers', 'movies'], (old) => {
          if (!old) return old;
          return old.map((m) => {
            if (m.tmdb_id !== tmdb_id) return m;
            const currentCount = m.watch_count || m.logs?.length || 0;

            if (reset_all || currentCount <= 1) {
              return {
                ...m,
                status: 'to_watch',
                watch_count: 0,
                my_rating: null,
                my_last_watched_at: null,
                logs: [],
              };
            }

            const sortedLogs = sortMovieLogsNewestFirst(m.logs || []);
            const remainingLogs = sortedLogs.slice(1);
            const nextCount = Math.max(0, currentCount - 1);
            const nextLastWatched = remainingLogs.find((l) => Boolean(l.watched_at))?.watched_at ?? null;
            const nextRating = remainingLogs.find((l) => l.rating !== null && l.rating !== undefined)?.rating ?? null;

            return {
              ...m,
              status: nextCount > 0 ? 'watched' : 'to_watch',
              watch_count: nextCount,
              my_last_watched_at: nextLastWatched,
              my_rating: nextRating,
              logs: remainingLogs,
            };
          });
        });
      }

      return { previousMovies };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousMovies) {
        queryClient.setQueryData(['trackers', 'movies'], context.previousMovies);
      }
      showTrackerToast('Impossibile aggiornare le visioni del film', 'warning');
    },
    onSuccess: (updatedMovie) => {
      upsertMovieInCache(queryClient, updatedMovie);
    },
    onSettled: (data, _err, vars) => {
      invalidateMovieWatchQueries(queryClient, data?.tmdb_id ?? vars.tmdb_id);
    },
  });

  return {
    markMovieWatchedMutation,
    unwatchMovieMutation,
  };
};
