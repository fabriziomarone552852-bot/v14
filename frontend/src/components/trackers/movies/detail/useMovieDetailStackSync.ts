// src/components/trackers/movies/detail/useMovieDetailStackSync.ts
import { useCallback, useLayoutEffect, useRef } from 'react';
import type { MediaCreditPerson } from '@/types/people';
import { extractMovieTmdbId, type MovieDetailTarget } from '@/types/movies';
import type { MovieDetailTabType } from '@/hooks/trackers/useMovieUrlParams';
import type {
  MovieModalUiSnapshot,
  TrackerModalSurface,
} from '@/context/TrackerModalStackContext';
import { useTrackerPersonNavigation } from '@/hooks/trackers/useTrackerPersonNavigation';

export interface UseMovieDetailStackSyncOptions {
  surface: TrackerModalSurface;
  tmdbId?: number;
  activeTab: MovieDetailTabType;
  setActiveTab: (nextTab: MovieDetailTabType) => void;
  isContentLoading: boolean;
  initialUiState?: Partial<MovieModalUiSnapshot>;
  onUiStateChange?: (patch: Partial<MovieModalUiSnapshot>) => void;
  onSelectRecommendation?: (movie: MovieDetailTarget) => void;
}

/**
 * Sincronizza scheda attiva (es. "saga") e posizione di scroll del modale film
 * con lo stack globale dei modali tracker, così che tornando indietro dal film
 * successivo venga ripristinata esattamente la scheda precedente.
 */
export function useMovieDetailStackSync({
  surface,
  tmdbId,
  activeTab,
  setActiveTab,
  isContentLoading,
  initialUiState,
  onUiStateChange,
  onSelectRecommendation,
}: UseMovieDetailStackSyncOptions) {
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const hasRestoredScrollRef = useRef(false);

  const { openPersonDetail, openMovieInStack } = useTrackerPersonNavigation({
    surface,
  });

  useLayoutEffect(() => {
    if (
      !isContentLoading &&
      !hasRestoredScrollRef.current &&
      typeof initialUiState?.scrollTop === 'number' &&
      initialUiState.scrollTop > 0 &&
      scrollContainerRef.current
    ) {
      scrollContainerRef.current.scrollTop = initialUiState.scrollTop;
      hasRestoredScrollRef.current = true;
    }
  }, [isContentLoading, initialUiState?.scrollTop]);

  const persistUiSnapshot = useCallback(() => {
    onUiStateChange?.({
      activeTab,
      scrollTop: scrollContainerRef.current?.scrollTop ?? 0,
    });
  }, [onUiStateChange, activeTab]);

  const handleTabChange = useCallback(
    (nextTab: MovieDetailTabType) => {
      setActiveTab(nextTab);
      if (scrollContainerRef.current) {
        scrollContainerRef.current.scrollTop = 0;
      }
      onUiStateChange?.({
        activeTab: nextTab,
        scrollTop: 0,
      });
    },
    [setActiveTab, onUiStateChange]
  );

  const handlePersonClick = useCallback(
    (person: MediaCreditPerson) => {
      persistUiSnapshot();
      openPersonDetail(person);
    },
    [persistUiSnapshot, openPersonDetail]
  );

  const handleSelectRelatedMovie = useCallback(
    (selected: MovieDetailTarget) => {
      const targetTmdbId = extractMovieTmdbId(selected);
      if (targetTmdbId && targetTmdbId === tmdbId) {
        return;
      }
      persistUiSnapshot();
      if (targetTmdbId) {
        openMovieInStack(targetTmdbId);
        return;
      }
      onSelectRecommendation?.(selected);
    },
    [tmdbId, persistUiSnapshot, openMovieInStack, onSelectRecommendation]
  );

  return {
    scrollContainerRef,
    handleTabChange,
    handlePersonClick,
    handleSelectRelatedMovie,
  };
}
