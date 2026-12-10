// src/hooks/mutations/useMovieMutations.ts
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { useMovieWatchMutations } from './useMovieWatchMutations';
import { useMovieLogMutations } from './useMovieLogMutations';
import type {
  Movie,
  MovieQuote,
} from '@/types/movies';

export const useMovieMutations = () => {
  const queryClient = useQueryClient();
  const { markMovieWatchedMutation, unwatchMovieMutation } = useMovieWatchMutations();
  const { addMovieLogMutation, updateMovieLogMutation, deleteMovieLogMutation } =
    useMovieLogMutations();

  // 1. Aggiunta Film alla libreria
  const addMovieMutation = useMutation({
    mutationFn: async ({
      tmdb_id,
      status = 'to_watch',
    }: {
      tmdb_id: number;
      status?: string;
      movieDetails?: Partial<Movie>;
    }) => {
      return await api.post<Movie>('/trackers/movies', { tmdb_id, status });
    },
    onMutate: async ({ tmdb_id, status = 'to_watch', movieDetails }) => {
      await queryClient.cancelQueries({ queryKey: ['trackers', 'movies'] });
      const previousMovies = queryClient.getQueryData<Movie[]>(['trackers', 'movies']);

      // Aggiornamento ottimistico a 0ms (sia se esiste già che se è un film nuovo)
      queryClient.setQueryData<Movie[]>(['trackers', 'movies'], (old = []) => {
        const match = old.find((m) => m.tmdb_id === tmdb_id);
        if (match) {
          return old.map((m) =>
            m.tmdb_id === tmdb_id ? { ...m, status: status ?? m.status } : m
          );
        }

        // Nuovo film aggiunto alla libreria: inserimento ottimistico immediato a 0ms in RAM
        const optimisticMovie: Movie = {
          id: -Math.floor(Math.random() * 100000),
          tmdb_id,
          movie_tmdb_id: tmdb_id,
          title: movieDetails?.title || 'Film aggiunto',
          original_title: movieDetails?.original_title || '',
          overview: movieDetails?.overview || '',
          poster_path: movieDetails?.poster_path || '',
          backdrop_path: movieDetails?.backdrop_path || '',
          status,
          is_rewatching: false,
          watch_count: 0,
          added_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          logs: [],
          quotes: [],
          ...movieDetails,
        };

        return [optimisticMovie, ...old];
      });

      return { previousMovies };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousMovies) {
        queryClient.setQueryData(['trackers', 'movies'], context.previousMovies);
      }
    },
    onSuccess: (savedMovie) => {
      queryClient.setQueryData<Movie[]>(['trackers', 'movies'], (old) => {
        if (!old) return savedMovie ? [savedMovie] : [];
        if (!savedMovie) return old;
        const exists = old.some((m) => m.tmdb_id === savedMovie.tmdb_id);
        if (exists) {
          return old.map((m) => (m.tmdb_id === savedMovie.tmdb_id ? savedMovie : m));
        }
        return [savedMovie, ...old];
      });
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'stats'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'full-stats'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'upcoming'] });
    },
  });

  // 2. Aggiornamento stato film (status, poster, rewatch)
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
      return await api.patch<Movie>(`/trackers/movies/${tmdb_id}`, updates);
    },
    onMutate: async ({ tmdb_id, updates }) => {
      await queryClient.cancelQueries({ queryKey: ['trackers', 'movies'] });
      const previousMovies = queryClient.getQueryData<Movie[]>(['trackers', 'movies']);

      if (previousMovies) {
        queryClient.setQueryData<Movie[]>(['trackers', 'movies'], (old) => {
          if (!old) return old;
          return old.map((m) => {
            if (m.tmdb_id !== tmdb_id) return m;
            const updated = { ...m, ...updates };
            if ('obtained_at' in updates) {
              updated.is_obtained = Boolean(updates.obtained_at);
            } else if (updates.is_obtained !== undefined) {
              updated.is_obtained = updates.is_obtained;
              updated.obtained_at = updates.is_obtained ? new Date().toISOString() : null;
            }
            return updated;
          });
        });
      }

      return { previousMovies };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousMovies) {
        queryClient.setQueryData(['trackers', 'movies'], context.previousMovies);
      }
    },
    onSettled: (data) => {
      if (data?.tmdb_id) {
        queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', data.tmdb_id] });
      }
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'stats'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'full-stats'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'upcoming'] });
    },
  });

  // 3. Rimozione film dalla libreria
  const deleteMovieMutation = useMutation({
    mutationFn: async (tmdb_id: number) => {
      return await api.delete<void>(`/trackers/movies/${tmdb_id}`);
    },
    onMutate: async (tmdb_id) => {
      await queryClient.cancelQueries({ queryKey: ['trackers', 'movies'] });
      const previousMovies = queryClient.getQueryData<Movie[]>(['trackers', 'movies']);

      if (previousMovies) {
        queryClient.setQueryData<Movie[]>(['trackers', 'movies'], (old) => {
          if (!old) return old;
          return old.filter((m) => m.tmdb_id !== tmdb_id);
        });
      }

      return { previousMovies };
    },
    onError: (_err, _vars, context) => {
      if (context?.previousMovies) {
        queryClient.setQueryData(['trackers', 'movies'], context.previousMovies);
      }
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'stats'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'full-stats'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'upcoming'] });
    },
  });

  // 4. Citazioni
  const addMovieQuoteMutation = useMutation({
    mutationFn: async ({ tmdb_id, quote_text }: { tmdb_id: number; quote_text: string }) => {
      return await api.post<MovieQuote>(`/trackers/movies/${tmdb_id}/quotes`, { quote_text });
    },
    onMutate: async ({ tmdb_id, quote_text }) => {
      await queryClient.cancelQueries({ queryKey: ['trackers', 'movies'] });
      const previousMovies = queryClient.getQueryData<Movie[]>(['trackers', 'movies']);
      if (previousMovies) {
        queryClient.setQueryData<Movie[]>(['trackers', 'movies'], (old) => {
          if (!old) return old;
          return old.map((m) => {
            if (m.tmdb_id !== tmdb_id) return m;
            const fakeQuote: MovieQuote = {
              id: Date.now(),
              user_id: 0,
              movie_tmdb_id: tmdb_id,
              quote_text,
              created_at: new Date().toISOString(),
            };
            return {
              ...m,
              quotes: [fakeQuote, ...(m.quotes || [])],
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
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'quotes'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies'] });
    },
  });

  const updateMovieQuoteMutation = useMutation({
    mutationFn: async ({ quote_id, quote_text }: { quote_id: number; quote_text: string }) => {
      return await api.patch<MovieQuote>(`/trackers/movies/quotes/${quote_id}`, { quote_text });
    },
    onMutate: async ({ quote_id, quote_text }) => {
      await queryClient.cancelQueries({ queryKey: ['trackers', 'movies'] });
      const previousMovies = queryClient.getQueryData<Movie[]>(['trackers', 'movies']);
      if (previousMovies) {
        queryClient.setQueryData<Movie[]>(['trackers', 'movies'], (old) => {
          if (!old) return old;
          return old.map((m) => {
            if (!m.quotes?.some((q) => q.id === quote_id)) return m;
            return {
              ...m,
              quotes: m.quotes.map((q) => (q.id === quote_id ? { ...q, quote_text } : q)),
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
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'quotes'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies'] });
    },
  });

  const deleteMovieQuoteMutation = useMutation({
    mutationFn: async (quote_id: number) => {
      return await api.delete<void>(`/trackers/movies/quotes/${quote_id}`);
    },
    onMutate: async (quote_id) => {
      await queryClient.cancelQueries({ queryKey: ['trackers', 'movies'] });
      const previousMovies = queryClient.getQueryData<Movie[]>(['trackers', 'movies']);
      if (previousMovies) {
        queryClient.setQueryData<Movie[]>(['trackers', 'movies'], (old) => {
          if (!old) return old;
          return old.map((m) => {
            if (!m.quotes?.some((q) => q.id === quote_id)) return m;
            return {
              ...m,
              quotes: m.quotes.filter((q) => q.id !== quote_id),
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
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies', 'quotes'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'movies'] });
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
