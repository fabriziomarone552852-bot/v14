// src/hooks/mutations/useMovieLogMutations.ts
import { useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { movieKeys } from '@/hooks/queries/movieKeys';
import type { MovieDetail, MovieSummary, UserMovieLog } from '@/types/movies';
import type { TrackerReviewTagItem } from '@/types/trackers';
import {
  applyCanonicalMovieResponse,
  findCachedMovieDetailByLogId,
  invalidateMovieDerivedStats,
  recomputeMovieDetailAggregates,
  toMovieSummary,
} from './movieCacheUpdates';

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

interface LogMutationContext {
  tmdbId?: number;
  hadDetail: boolean;
  previousSummary?: MovieSummary[];
  previousDetail?: MovieDetail | null;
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

/**
 * Hook dedicato alle mutazioni CRUD sulle recensioni/log dei Film (aggiunta, modifica, eliminazione)
 * con aggiornamento ottimistico istantaneo (0ms), conservazione esplicita di `watched_at: null`
 * e applicazione canonica a `0 GET` su `summary` e `movie-detail`.
 */
export const useMovieLogMutations = () => {
  const queryClient = useQueryClient();

  const addMovieLogMutation = useMutation<
    MovieDetail | null,
    Error,
    { tmdb_id: number; payload: MovieLogMutationPayload },
    LogMutationContext
  >({
    mutationFn: async ({ tmdb_id, payload }) => {
      return await api.post<MovieDetail>(`/trackers/movies/${tmdb_id}/logs`, payload);
    },
    onMutate: async ({ tmdb_id, payload }) => {
      await Promise.all([
        queryClient.cancelQueries({ queryKey: movieKeys.summary() }),
        queryClient.cancelQueries({ queryKey: movieKeys.detail(tmdb_id) }),
      ]);

      const previousSummary = queryClient.getQueryData<MovieSummary[]>(movieKeys.summary());
      const detailKey = movieKeys.detail(tmdb_id);
      const hadDetail = queryClient.getQueryState(detailKey) !== undefined;
      const previousDetail = queryClient.getQueryData<MovieDetail | null>(detailKey);

      const optimisticTags = resolveOptimisticTags(queryClient, payload.tag_ids) ?? [];
      const nowIso = new Date().toISOString();
      const resolvedWatchedAt =
        payload.watched_at !== undefined ? payload.watched_at : nowIso;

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

      let nextDetailComputed: MovieDetail | null = null;
      if (previousDetail) {
        nextDetailComputed = recomputeMovieDetailAggregates(previousDetail, [
          fakeLog,
          ...(previousDetail.logs || []),
        ]);
        queryClient.setQueryData<MovieDetail | null>(detailKey, nextDetailComputed);
      }

      if (previousSummary) {
        queryClient.setQueryData<MovieSummary[]>(movieKeys.summary(), (old) => {
          if (!old) return old;
          return old.map((m) => {
            if (m.tmdb_id !== tmdb_id) return m;
            if (nextDetailComputed) return toMovieSummary(nextDetailComputed, m);
            const nextCount = (m.watch_count || 0) + 1;
            return {
              ...m,
              status: 'watched',
              watch_count: nextCount,
              reviews_count: nextCount,
              my_last_watched_at: resolvedWatchedAt || m.my_last_watched_at || null,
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
      if (context?.hadDetail && context.tmdbId) {
        queryClient.setQueryData(movieKeys.detail(context.tmdbId), context.previousDetail ?? null);
      }
      showTrackerToast('Impossibile salvare la recensione', 'warning');
    },
    onSuccess: (updatedMovie) => {
      applyCanonicalMovieResponse(queryClient, updatedMovie);
      invalidateMovieDerivedStats(queryClient, { includePlatforms: true, includeTags: true });
    },
  });

  const updateMovieLogMutation = useMutation<
    MovieDetail | null,
    Error,
    { log_id: number; tmdb_id?: number; payload: MovieLogMutationPayload },
    LogMutationContext
  >({
    mutationFn: async ({ log_id, payload }) => {
      if (log_id <= 0) {
        throw new Error('Attendi il salvataggio della recensione prima di modificarla.');
      }
      return await api.patch<MovieDetail>(`/trackers/movies/logs/${log_id}`, payload);
    },
    onMutate: async ({ log_id, tmdb_id, payload }) => {
      const targetDetail =
        (tmdb_id ? queryClient.getQueryData<MovieDetail | null>(movieKeys.detail(tmdb_id)) : null) ??
        findCachedMovieDetailByLogId(queryClient, log_id);
      const resolvedTmdbId = tmdb_id ?? targetDetail?.tmdb_id;

      await queryClient.cancelQueries({ queryKey: movieKeys.summary() });
      if (resolvedTmdbId) {
        await queryClient.cancelQueries({ queryKey: movieKeys.detail(resolvedTmdbId) });
      }

      const previousSummary = queryClient.getQueryData<MovieSummary[]>(movieKeys.summary());
      const hadDetail = resolvedTmdbId
        ? queryClient.getQueryState(movieKeys.detail(resolvedTmdbId)) !== undefined
        : false;
      const previousDetail = resolvedTmdbId
        ? queryClient.getQueryData<MovieDetail | null>(movieKeys.detail(resolvedTmdbId))
        : undefined;
      const optimisticTags = resolveOptimisticTags(queryClient, payload.tag_ids);

      if (resolvedTmdbId && previousDetail) {
        const nextLogs = (previousDetail.logs || []).map((l) => {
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
            watched_at: 'watched_at' in payload ? payload.watched_at : l.watched_at,
            tags: optimisticTags !== undefined ? optimisticTags : l.tags,
          };
        });
        const nextDetail = recomputeMovieDetailAggregates(previousDetail, nextLogs);
        queryClient.setQueryData<MovieDetail | null>(movieKeys.detail(resolvedTmdbId), nextDetail);

        if (previousSummary) {
          queryClient.setQueryData<MovieSummary[]>(movieKeys.summary(), (old) =>
            old ? old.map((m) => (m.tmdb_id === resolvedTmdbId ? toMovieSummary(nextDetail, m) : m)) : old
          );
        }
      }

      return { tmdbId: resolvedTmdbId, hadDetail, previousSummary, previousDetail };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousSummary !== undefined) {
        queryClient.setQueryData(movieKeys.summary(), context.previousSummary);
      }
      if (context?.hadDetail && context.tmdbId) {
        queryClient.setQueryData(movieKeys.detail(context.tmdbId), context.previousDetail ?? null);
      }
      showTrackerToast('Impossibile aggiornare la recensione', 'warning');
    },
    onSuccess: (updatedMovie) => {
      applyCanonicalMovieResponse(queryClient, updatedMovie);
      invalidateMovieDerivedStats(queryClient, { includePlatforms: true, includeTags: true });
    },
  });

  const deleteMovieLogMutation = useMutation<
    MovieDetail | null,
    Error,
    { log_id: number; tmdb_id?: number },
    LogMutationContext
  >({
    mutationFn: async ({ log_id }) => {
      if (log_id <= 0) return null;
      return await api.delete<MovieDetail>(`/trackers/movies/logs/${log_id}`);
    },
    onMutate: async ({ log_id, tmdb_id }) => {
      const targetDetail =
        (tmdb_id ? queryClient.getQueryData<MovieDetail | null>(movieKeys.detail(tmdb_id)) : null) ??
        findCachedMovieDetailByLogId(queryClient, log_id);
      const resolvedTmdbId = tmdb_id ?? targetDetail?.tmdb_id;

      await queryClient.cancelQueries({ queryKey: movieKeys.summary() });
      if (resolvedTmdbId) {
        await queryClient.cancelQueries({ queryKey: movieKeys.detail(resolvedTmdbId) });
      }

      const previousSummary = queryClient.getQueryData<MovieSummary[]>(movieKeys.summary());
      const hadDetail = resolvedTmdbId
        ? queryClient.getQueryState(movieKeys.detail(resolvedTmdbId)) !== undefined
        : false;
      const previousDetail = resolvedTmdbId
        ? queryClient.getQueryData<MovieDetail | null>(movieKeys.detail(resolvedTmdbId))
        : undefined;

      if (resolvedTmdbId && previousDetail) {
        const nextLogs = (previousDetail.logs || []).filter((l) => l.id !== log_id);
        const nextDetail = recomputeMovieDetailAggregates(previousDetail, nextLogs);
        queryClient.setQueryData<MovieDetail | null>(movieKeys.detail(resolvedTmdbId), nextDetail);

        if (previousSummary) {
          queryClient.setQueryData<MovieSummary[]>(movieKeys.summary(), (old) =>
            old ? old.map((m) => (m.tmdb_id === resolvedTmdbId ? toMovieSummary(nextDetail, m) : m)) : old
          );
        }
      }

      return { tmdbId: resolvedTmdbId, hadDetail, previousSummary, previousDetail };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousSummary !== undefined) {
        queryClient.setQueryData(movieKeys.summary(), context.previousSummary);
      }
      if (context?.hadDetail && context.tmdbId) {
        queryClient.setQueryData(movieKeys.detail(context.tmdbId), context.previousDetail ?? null);
      }
      showTrackerToast('Impossibile eliminare la recensione', 'warning');
    },
    onSuccess: (updatedMovie) => {
      applyCanonicalMovieResponse(queryClient, updatedMovie);
      invalidateMovieDerivedStats(queryClient, { includePlatforms: true, includeTags: true });
    },
  });

  return {
    addMovieLogMutation,
    updateMovieLogMutation,
    deleteMovieLogMutation,
  };
};
