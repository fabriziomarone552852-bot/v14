// src/hooks/mutations/useMovieLogMutations.ts
import { useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import type { Movie, UserMovieLog } from '@/types/movies';
import type { TrackerReviewTagItem } from '@/types/trackers';

export interface MovieLogMutationPayload {
  rating?: number | null;
  notes?: string | null;
  review_visibility?: string;
  viewing_platform_id?: number | null;
  viewing_platform_name?: string | null;
  watched_at?: string | null;
  tag_ids?: number[];
}

interface CachedTagCategory {
  id: number;
  category_name: string;
  colore: string | null;
}

const resolveOptimisticTags = (
  queryClient: QueryClient,
  tagIds?: number[]
): TrackerReviewTagItem[] | undefined => {
  if (tagIds === undefined) return undefined;
  const cachedCategories =
    queryClient.getQueryData<CachedTagCategory[]>(['categories']) || [];
  return tagIds
    .map((id) => cachedCategories.find((c) => c.id === id))
    .filter((c): c is CachedTagCategory => Boolean(c));
};

const upsertMovieInListCache = (queryClient: QueryClient, updatedMovie?: Movie | null) => {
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

const invalidateMovieLogQueries = (queryClient: QueryClient, tmdbId?: number) => {
  if (tmdbId) {
    queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', tmdbId] });
  }
  queryClient.invalidateQueries({ queryKey: ['trackers', 'movies'] });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'stats'] });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'full-stats'] });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'upcoming'] });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'platforms'] });
};

const sortLogsByWatchedDesc = (logs: UserMovieLog[]): UserMovieLog[] =>
  [...logs].sort((a, b) => {
    const aHas = Boolean(a.watched_at);
    const bHas = Boolean(b.watched_at);
    if (aHas && bHas) {
      const diff = new Date(b.watched_at!).getTime() - new Date(a.watched_at!).getTime();
      if (diff !== 0) return diff;
    } else if (aHas !== bHas) {
      return bHas ? 1 : -1;
    }
    return (b.id || 0) - (a.id || 0);
  });

const recomputeMovieAggregates = (movie: Movie, nextLogs: UserMovieLog[]): Movie => {
  const ordered = sortLogsByWatchedDesc(nextLogs);
  const nextRating =
    ordered.find((l) => l.rating !== null && l.rating !== undefined)?.rating ?? null;
  const nextLastWatched = ordered.find((l) => Boolean(l.watched_at))?.watched_at ?? null;

  return {
    ...movie,
    status: ordered.length > 0 ? 'watched' : 'to_watch',
    watch_count: ordered.length,
    my_rating: nextRating,
    my_last_watched_at: nextLastWatched,
    logs: ordered,
  };
};

/**
 * Hook dedicato alle mutazioni CRUD sulle recensioni/log dei Film (aggiunta, modifica, eliminazione)
 * con aggiornamento ottimistico istantaneo (0ms) e conservazione esplicita di `watched_at: null`.
 */
export const useMovieLogMutations = () => {
  const queryClient = useQueryClient();

  const addMovieLogMutation = useMutation({
    mutationFn: async ({
      tmdb_id,
      payload,
    }: {
      tmdb_id: number;
      payload: MovieLogMutationPayload;
    }) => {
      return await api.post<Movie>(`/trackers/movies/${tmdb_id}/logs`, payload);
    },
    onMutate: async ({ tmdb_id, payload }) => {
      await queryClient.cancelQueries({ queryKey: ['trackers', 'movies'] });
      const previousMovies = queryClient.getQueryData<Movie[]>(['trackers', 'movies']);
      const optimisticTags = resolveOptimisticTags(queryClient, payload.tag_ids) ?? [];
      const resolvedWatchedAt =
        payload.watched_at !== undefined ? payload.watched_at : new Date().toISOString();

      if (previousMovies) {
        queryClient.setQueryData<Movie[]>(['trackers', 'movies'], (old) => {
          if (!old) return old;
          return old.map((m) => {
            if (m.tmdb_id !== tmdb_id) return m;
            const nowIso = new Date().toISOString();
            const fakeLog: UserMovieLog = {
              id: -Date.now(),
              user_id: 0,
              movie_tmdb_id: tmdb_id,
              rating: payload.rating,
              notes: payload.notes,
              review_visibility: payload.review_visibility || 'friends_only',
              viewing_platform_id: payload.viewing_platform_id,
              viewing_platform_name: payload.viewing_platform_name,
              watched_at: resolvedWatchedAt,
              created_at: nowIso,
              updated_at: nowIso,
              comments: [],
              tags: optimisticTags,
            };
            return recomputeMovieAggregates(m, [fakeLog, ...(m.logs || [])]);
          });
        });
      }

      return { previousMovies };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousMovies) {
        queryClient.setQueryData(['trackers', 'movies'], context.previousMovies);
      }
      showTrackerToast('Impossibile salvare la recensione', 'warning');
    },
    onSuccess: (updatedMovie) => {
      upsertMovieInListCache(queryClient, updatedMovie);
    },
    onSettled: (data) => {
      invalidateMovieLogQueries(queryClient, data?.tmdb_id);
    },
  });

  const updateMovieLogMutation = useMutation({
    mutationFn: async ({
      log_id,
      payload,
    }: {
      log_id: number;
      payload: MovieLogMutationPayload;
    }) => {
      if (log_id <= 0) {
        throw new Error('Attendi il salvataggio della recensione prima di modificarla.');
      }
      return await api.patch<Movie>(`/trackers/movies/logs/${log_id}`, payload);
    },
    onMutate: async ({ log_id, payload }) => {
      await queryClient.cancelQueries({ queryKey: ['trackers', 'movies'] });
      const previousMovies = queryClient.getQueryData<Movie[]>(['trackers', 'movies']);
      const optimisticTags = resolveOptimisticTags(queryClient, payload.tag_ids);

      if (previousMovies) {
        queryClient.setQueryData<Movie[]>(['trackers', 'movies'], (old) => {
          if (!old) return old;
          return old.map((m) => {
            if (!m.logs?.some((l) => l.id === log_id)) return m;
            const nextLogs = m.logs.map((l) => {
              if (l.id !== log_id) return l;
              return {
                ...l,
                rating: 'rating' in payload ? payload.rating : l.rating,
                notes: payload.notes !== undefined ? payload.notes : l.notes,
                review_visibility:
                  payload.review_visibility !== undefined
                    ? payload.review_visibility
                    : l.review_visibility,
                viewing_platform_name:
                  'viewing_platform_name' in payload
                    ? payload.viewing_platform_name
                    : l.viewing_platform_name,
                watched_at:
                  'watched_at' in payload ? payload.watched_at : l.watched_at,
                tags: optimisticTags !== undefined ? optimisticTags : l.tags,
              };
            });
            return recomputeMovieAggregates(m, nextLogs);
          });
        });
      }

      return { previousMovies };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousMovies) {
        queryClient.setQueryData(['trackers', 'movies'], context.previousMovies);
      }
      showTrackerToast('Impossibile aggiornare la recensione', 'warning');
    },
    onSuccess: (updatedMovie) => {
      upsertMovieInListCache(queryClient, updatedMovie);
    },
    onSettled: (data) => {
      invalidateMovieLogQueries(queryClient, data?.tmdb_id);
    },
  });

  const deleteMovieLogMutation = useMutation({
    mutationFn: async ({ log_id }: { log_id: number }) => {
      if (log_id <= 0) return null;
      return await api.delete<Movie>(`/trackers/movies/logs/${log_id}`);
    },
    onMutate: async ({ log_id }) => {
      await queryClient.cancelQueries({ queryKey: ['trackers', 'movies'] });
      const previousMovies = queryClient.getQueryData<Movie[]>(['trackers', 'movies']);

      if (previousMovies) {
        queryClient.setQueryData<Movie[]>(['trackers', 'movies'], (old) => {
          if (!old) return old;
          return old.map((m) => {
            if (!m.logs?.some((l) => l.id === log_id)) return m;
            const nextLogs = m.logs.filter((l) => l.id !== log_id);
            return recomputeMovieAggregates(m, nextLogs);
          });
        });
      }

      return { previousMovies };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousMovies) {
        queryClient.setQueryData(['trackers', 'movies'], context.previousMovies);
      }
      showTrackerToast('Impossibile eliminare la recensione', 'warning');
    },
    onSuccess: (updatedMovie) => {
      upsertMovieInListCache(queryClient, updatedMovie);
    },
    onSettled: (data) => {
      invalidateMovieLogQueries(queryClient, data?.tmdb_id);
    },
  });

  return {
    addMovieLogMutation,
    updateMovieLogMutation,
    deleteMovieLogMutation,
  };
};
