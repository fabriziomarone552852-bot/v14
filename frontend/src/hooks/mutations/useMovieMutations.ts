// src/hooks/mutations/useMovieMutations.ts
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { movieKeys } from '@/hooks/queries/movieKeys';
import { evictPersistedMovieDetails } from '@/offline/indexedDbPersister';
import { useMovieWatchMutations } from './useMovieWatchMutations';
import { useMovieLogMutations } from './useMovieLogMutations';
import {
  applyCanonicalMovieResponse,
  findCachedMovieDetailByQuoteId,
  invalidateMovieDerivedStats,
  isOfflineQueuedMovieResponse,
} from './movieCacheUpdates';
import type {
  Movie,
  MovieDetail,
  MovieQuote,
  MovieSummary,
} from '@/types/movies';

export const useMovieMutations = () => {
  const queryClient = useQueryClient();
  const { markMovieWatchedMutation, unwatchMovieMutation } = useMovieWatchMutations();
  const { addMovieLogMutation, updateMovieLogMutation, deleteMovieLogMutation } =
    useMovieLogMutations();

  // 1. Aggiunta Film alla libreria (0ms optimistic + risposta canonica 0 GET)
  const addMovieMutation = useMutation({
    mutationFn: async ({
      tmdb_id,
      status = 'to_watch',
    }: {
      tmdb_id: number;
      status?: string;
      movieDetails?: Partial<Movie>;
    }) => {
      return await api.post<MovieDetail>('/trackers/movies', { tmdb_id, status });
    },
    onMutate: async ({ tmdb_id, status = 'to_watch', movieDetails }) => {
      await queryClient.cancelQueries({ queryKey: movieKeys.summary() });
      const previousMovies = queryClient.getQueryData<MovieSummary[]>(movieKeys.summary());
      const nowIso = new Date().toISOString();

      queryClient.setQueryData<MovieSummary[]>(movieKeys.summary(), (old = []) => {
        const match = old.find((m) => m.tmdb_id === tmdb_id);
        if (match) {
          return old.map((m) =>
            m.tmdb_id === tmdb_id ? { ...m, status: status ?? m.status } : m
          );
        }

        const optimisticMovie: MovieSummary = {
          id: -Math.floor(Math.random() * 100000) - 1,
          tmdb_id,
          movie_tmdb_id: tmdb_id,
          title: movieDetails?.title || 'Film aggiunto',
          original_title: movieDetails?.original_title || null,
          poster_path: movieDetails?.poster_path || null,
          backdrop_path: movieDetails?.backdrop_path || null,
          status,
          is_rewatching: false,
          watch_count: status === 'watched' ? 1 : 0,
          reviews_count: status === 'watched' ? 1 : 0,
          my_last_watched_at: status === 'watched' ? nowIso : null,
          added_at: nowIso,
          updated_at: nowIso,
          viewing_platforms: [],
          review_tags: [],
          ...movieDetails,
        };

        return [optimisticMovie, ...old];
      });

      return { previousMovies };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousMovies !== undefined) {
        queryClient.setQueryData(movieKeys.summary(), context.previousMovies);
      }
    },
    onSuccess: (savedMovie) => {
      applyCanonicalMovieResponse(queryClient, savedMovie);
      invalidateMovieDerivedStats(queryClient);
    },
  });

  // 2. Aggiornamento stato film (status, poster, rewatch, obtained_at) -> 0ms + risposta canonica 0 GET
  const updateMovieMutation = useMutation({
    mutationFn: async ({
      tmdb_id,
      updates,
    }: {
      tmdb_id: number;
      updates: {
        status?: string;
        is_rewatching?: boolean;
        custom_poster_path?: string;
        custom_backdrop_path?: string;
        obtained_at?: string | null;
        is_obtained?: boolean;
      };
    }) => {
      return await api.patch<MovieDetail>(`/trackers/movies/${tmdb_id}`, updates);
    },
    onMutate: async ({ tmdb_id, updates }) => {
      await Promise.all([
        queryClient.cancelQueries({ queryKey: movieKeys.summary() }),
        queryClient.cancelQueries({ queryKey: movieKeys.detail(tmdb_id) }),
      ]);
      const previousMovies = queryClient.getQueryData<MovieSummary[]>(movieKeys.summary());
      const detailKey = movieKeys.detail(tmdb_id);
      const hadDetail = queryClient.getQueryState(detailKey) !== undefined;
      const previousDetail = queryClient.getQueryData<MovieDetail | null>(detailKey);

      const applyPatch = <T extends MovieSummary>(item: T): T => {
        const updated: T = { ...item, ...updates };
        if ('obtained_at' in updates) {
          updated.is_obtained = Boolean(updates.obtained_at);
        } else if (updates.is_obtained !== undefined) {
          updated.is_obtained = updates.is_obtained;
          updated.obtained_at = updates.is_obtained ? new Date().toISOString() : null;
        }
        return updated;
      };

      if (previousMovies) {
        queryClient.setQueryData<MovieSummary[]>(movieKeys.summary(), (old) =>
          old ? old.map((m) => (m.tmdb_id === tmdb_id ? applyPatch(m) : m)) : old
        );
      }
      if (previousDetail) {
        queryClient.setQueryData<MovieDetail | null>(detailKey, applyPatch(previousDetail));
      }

      return { tmdb_id, hadDetail, previousMovies, previousDetail };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousMovies !== undefined) {
        queryClient.setQueryData(movieKeys.summary(), context.previousMovies);
      }
      if (context?.hadDetail) {
        queryClient.setQueryData(movieKeys.detail(context.tmdb_id), context.previousDetail ?? null);
      }
    },
    onSuccess: (updatedMovie) => {
      applyCanonicalMovieResponse(queryClient, updatedMovie);
      invalidateMovieDerivedStats(queryClient);
    },
  });

  // 3. Rimozione film dalla libreria
  const deleteMovieMutation = useMutation({
    mutationFn: async (tmdb_id: number) => {
      return await api.delete<void>(`/trackers/movies/${tmdb_id}`);
    },
    onMutate: async (tmdb_id) => {
      await Promise.all([
        queryClient.cancelQueries({ queryKey: movieKeys.summary() }),
        queryClient.cancelQueries({ queryKey: movieKeys.detail(tmdb_id) }),
      ]);
      const previousMovies = queryClient.getQueryData<MovieSummary[]>(movieKeys.summary());
      const detailKey = movieKeys.detail(tmdb_id);
      const hadDetail = queryClient.getQueryState(detailKey) !== undefined;
      const previousDetail = queryClient.getQueryData<MovieDetail | null>(detailKey);

      if (previousMovies) {
        queryClient.setQueryData<MovieSummary[]>(movieKeys.summary(), (old) =>
          old ? old.filter((m) => m.tmdb_id !== tmdb_id) : old
        );
      }
      queryClient.removeQueries({ queryKey: detailKey });

      return { tmdb_id, hadDetail, previousMovies, previousDetail };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousMovies !== undefined) {
        queryClient.setQueryData(movieKeys.summary(), context.previousMovies);
      }
      if (context?.hadDetail) {
        queryClient.setQueryData(movieKeys.detail(context.tmdb_id), context.previousDetail ?? null);
      }
    },
    onSuccess: (_res, tmdb_id) => {
      void evictPersistedMovieDetails({ movieTmdbIds: [tmdb_id] });
      invalidateMovieDerivedStats(queryClient, { includeTags: true });
    },
  });

  // 4. Citazioni Film (vivono in `movie-detail` e `movies/quotes`, zero refetch del catalogo!)
  const addMovieQuoteMutation = useMutation({
    mutationFn: async ({ tmdb_id, quote_text }: { tmdb_id: number; quote_text: string }) => {
      return await api.post<MovieQuote>(`/trackers/movies/${tmdb_id}/quotes`, { quote_text });
    },
    onMutate: async ({ tmdb_id, quote_text }) => {
      const detailKey = movieKeys.detail(tmdb_id);
      await queryClient.cancelQueries({ queryKey: detailKey });
      const hadDetail = queryClient.getQueryState(detailKey) !== undefined;
      const previousDetail = queryClient.getQueryData<MovieDetail | null>(detailKey);
      const tempId = -Date.now();

      if (previousDetail) {
        const fakeQuote: MovieQuote = {
          id: tempId,
          user_id: 0,
          movie_tmdb_id: tmdb_id,
          quote_text,
          created_at: new Date().toISOString(),
        };
        const nextDetail: MovieDetail = {
          ...previousDetail,
          quotes: [fakeQuote, ...(previousDetail.quotes || [])],
        };
        queryClient.setQueryData<MovieDetail | null>(detailKey, () => nextDetail);
      }
      return { tmdb_id, tempId, hadDetail, previousDetail };
    },
    onError: (_err, _vars, context) => {
      if (context?.hadDetail) {
        queryClient.setQueryData(movieKeys.detail(context.tmdb_id), context.previousDetail ?? null);
      }
    },
    onSuccess: (savedQuote, vars, context) => {
      if (savedQuote && !isOfflineQueuedMovieResponse(savedQuote)) {
        const detailKey = movieKeys.detail(vars.tmdb_id);
        queryClient.setQueryData<MovieDetail | null>(detailKey, (old) => {
          if (!old) return old;
          const quotes = old.quotes || [];
          const hasTemp = context?.tempId && quotes.some((q) => q.id === context.tempId);
          return {
            ...old,
            quotes: hasTemp
              ? quotes.map((q) => (q.id === context.tempId ? savedQuote : q))
              : [savedQuote, ...quotes],
          };
        });
      }
      void queryClient.invalidateQueries({ queryKey: movieKeys.quotes(), refetchType: 'active' });
    },
  });

  const updateMovieQuoteMutation = useMutation({
    mutationFn: async ({ quote_id, quote_text }: { quote_id: number; quote_text: string }) => {
      return await api.patch<MovieQuote>(`/trackers/movies/quotes/${quote_id}`, { quote_text });
    },
    onMutate: async ({ quote_id, quote_text }) => {
      const targetDetail = findCachedMovieDetailByQuoteId(queryClient, quote_id);
      const tmdbId = targetDetail?.tmdb_id;
      if (!tmdbId) return { tmdbId: undefined, hadDetail: false, previousDetail: undefined };

      const detailKey = movieKeys.detail(tmdbId);
      await queryClient.cancelQueries({ queryKey: detailKey });
      const previousDetail = queryClient.getQueryData<MovieDetail | null>(detailKey);
      if (previousDetail) {
        const nextDetail: MovieDetail = {
          ...previousDetail,
          quotes: (previousDetail.quotes || []).map((q) =>
            q.id === quote_id ? { ...q, quote_text } : q
          ),
        };
        queryClient.setQueryData<MovieDetail | null>(detailKey, () => nextDetail);
      }
      return { tmdbId, hadDetail: true, previousDetail };
    },
    onError: (_err, _vars, context) => {
      if (context?.hadDetail && context.tmdbId) {
        queryClient.setQueryData(movieKeys.detail(context.tmdbId), context.previousDetail ?? null);
      }
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: movieKeys.quotes(), refetchType: 'active' });
    },
  });

  const deleteMovieQuoteMutation = useMutation({
    mutationFn: async (quote_id: number) => {
      return await api.delete<void>(`/trackers/movies/quotes/${quote_id}`);
    },
    onMutate: async (quote_id) => {
      const targetDetail = findCachedMovieDetailByQuoteId(queryClient, quote_id);
      const tmdbId = targetDetail?.tmdb_id;
      if (!tmdbId) return { tmdbId: undefined, hadDetail: false, previousDetail: undefined };

      const detailKey = movieKeys.detail(tmdbId);
      await queryClient.cancelQueries({ queryKey: detailKey });
      const previousDetail = queryClient.getQueryData<MovieDetail | null>(detailKey);
      if (previousDetail) {
        const nextDetail: MovieDetail = {
          ...previousDetail,
          quotes: (previousDetail.quotes || []).filter((q) => q.id !== quote_id),
        };
        queryClient.setQueryData<MovieDetail | null>(detailKey, () => nextDetail);
      }
      return { tmdbId, hadDetail: true, previousDetail };
    },
    onError: (_err, _vars, context) => {
      if (context?.hadDetail && context.tmdbId) {
        queryClient.setQueryData(movieKeys.detail(context.tmdbId), context.previousDetail ?? null);
      }
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: movieKeys.quotes(), refetchType: 'active' });
    },
  });

  return {
    addMovieMutation,
    updateMovieMutation,
    deleteMovieMutation,
    addMovieLogMutation,
    updateMovieLogMutation,
    deleteMovieLogMutation,
    markMovieWatchedMutation,
    unwatchMovieMutation,
    addMovieQuoteMutation,
    updateMovieQuoteMutation,
    deleteMovieQuoteMutation,
  };
};
