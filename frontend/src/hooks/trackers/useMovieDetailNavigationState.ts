// src/hooks/trackers/useMovieDetailNavigationState.ts
import { useState, useEffect, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  type Movie,
  type MovieDetailTarget,
  extractMovieTmdbId,
} from '@/types/movies';
import { useMovieUrlParams, type MovieDetailTabType } from './useMovieUrlParams';

/**
 * Gestisce lo stato di apertura/navigazione della modale dettaglio Film,
 * i parametri URL deep-link (notifiche/condivisioni) e l'allineamento live con la cache `movies`.
 */
export const useMovieDetailNavigationState = (movies: Movie[] | undefined) => {
  const [searchParams] = useSearchParams();

  const tmdbIdParam = searchParams.get('tmdb_id');
  const openReviewParam = searchParams.get('open_review') === 'true';
  const openReviewLogIdParam = searchParams.get('open_review_log_id');

  const [detailModalOpen, setDetailModalOpen] = useState(() => Boolean(tmdbIdParam));
  const [detailModalMovie, setDetailModalMovie] = useState<MovieDetailTarget | null>(() => {
    return tmdbIdParam ? ({ tmdb_id: Number(tmdbIdParam) } as MovieDetailTarget) : null;
  });
  const [detailModalTab, setDetailModalTab] = useState<MovieDetailTabType>(() => {
    if (openReviewParam) return 'review';
    return 'overview';
  });
  const [detailModalReviewLogId, setDetailModalReviewLogId] = useState<number | undefined>(() => {
    return openReviewLogIdParam ? Number(openReviewLogIdParam) : undefined;
  });

  const openMovieDetail = useCallback(
    (
      movieItem: MovieDetailTarget,
      tab: MovieDetailTabType = 'overview',
      reviewLogId?: number
    ) => {
      setDetailModalMovie(movieItem);
      setDetailModalTab(tab);
      setDetailModalReviewLogId(reviewLogId);
      setDetailModalOpen(true);
    },
    []
  );

  useMovieUrlParams(movies, detailModalOpen, openMovieDetail);

  useEffect(() => {
    if (detailModalOpen && detailModalMovie && movies) {
      const currentTmdbId = extractMovieTmdbId(detailModalMovie);
      const updatedMovie = movies.find((m) => m.tmdb_id === currentTmdbId);
      if (updatedMovie && updatedMovie !== detailModalMovie) {
        setDetailModalMovie(updatedMovie);
      }
    }
  }, [movies, detailModalOpen, detailModalMovie]);

  return {
    openMovieDetail,
    detailModalOpen,
    setDetailModalOpen,
    detailModalMovie,
    setDetailModalMovie,
    detailModalTab,
    setDetailModalTab,
    detailModalReviewLogId,
  };
};
