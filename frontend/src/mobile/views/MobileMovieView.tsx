// src/mobile/views/MobileMovieView.tsx
import React, { useState, useCallback, useMemo } from 'react';
import PageLoadingState from '@/components/shared/feedback/PageLoadingState';
import PageErrorState from '@/components/shared/feedback/PageErrorState';
import { useMoviePageLogic } from '@/hooks/trackers/useMoviePageLogic';
import { getMovieFullStatsQueryOptions } from '@/hooks/queries/useMovieQueries';
import { useIdlePrefetchTrackerFullStats } from '@/hooks/trackers/useIdlePrefetchTrackerFullStats';
import { DEFAULT_MOVIE_FILTERS } from '@/hooks/trackers/useMovieFilterOptions';
import RandomTrackerModal from '@/components/trackers/shared/RandomTrackerModal';
import { MobileMovieDetailModal } from '../components/trackers/movies/detail';
import { MobileMovieStatsModal } from '../components/trackers/movies/stats';
import { MobileMovieSearchModal } from '../components/trackers/movies/MobileMovieSearchModal';
import { MobileMovieCatalogModal } from '../components/trackers/movies/MobileMovieCatalogModal';
import { MobileMovieDashboardSlide } from '../components/trackers/movies/MobileMovieDashboardSlide';
import { MobileMovieUpcomingSlide } from '../components/trackers/movies/MobileMovieUpcomingSlide';
import {
  MobileTrackerPaginationDots,
  MobileTrackerPersonalListsModal,
} from '../components/trackers/shared';
import { useTrackerHeader } from '@/context/TrackerHeaderContext';
import { useMobileHorizontalSlidePages } from '../hooks/useMobileHorizontalSlidePages';
import type { Movie } from '@/types/movies';

const EMPTY_MOVIES: Movie[] = [];
const getGeneralMovieFullStatsOptions = () => getMovieFullStatsQueryOptions();

export const MobileMovieView: React.FC = () => {
  const {
    movies,
    isLoading,
    isError,
    handleRetry,
    goalPercent,
    currentMovies,
    goal,
    setStatsModalOpen,
    statsModalOpen,
    setRandomModalOpen,
    isRandomModalOpen,
    openMovieDetail,
    detailModalOpen,
    setDetailModalOpen,
    detailModalMovie,
    detailModalTab,
    detailModalReviewLogId,
    myQuotes,
    filters,
    searchQuery,
    hasActiveFilters,
    handleFilterChange,
    handleResetFilters,
    debouncedQuery,
    setDebouncedQuery,
    isSearchLoading,
    isDiscoverLoading,
    searchResults,
    discoverData,
    handleAdd,
    isFilterModalOpen,
    setIsFilterModalOpen,
    myLists,
    handleToggleTrack,
    hasMoreResults,
    isFetchingMore,
    fetchMoreResults,
  } = useMoviePageLogic({ computeFilteredList: false });

  const [isCatalogModalOpen, setIsCatalogModalOpen] = useState(false);
  const [isPersonalListsModalOpen, setIsPersonalListsModalOpen] = useState(false);

  const handleMobileGenreClick = useCallback(
    (genreName: string) => {
      handleFilterChange({
        ...DEFAULT_MOVIE_FILTERS,
        genres: { include: [genreName], exclude: [], mode: 'OR' },
        globalSearch: true,
      });
      setDebouncedQuery('');
      setDetailModalOpen(false);
      setIsCatalogModalOpen(false);
      setIsPersonalListsModalOpen(false);
      setIsFilterModalOpen(true);
    },
    [handleFilterChange, setDebouncedQuery, setDetailModalOpen, setIsFilterModalOpen]
  );

  const handleMobilePlatformClick = useCallback(
    (platformName: string) => {
      handleFilterChange({
        ...DEFAULT_MOVIE_FILTERS,
        platforms: [platformName],
        globalSearch: true,
      });
      setDebouncedQuery('');
      setDetailModalOpen(false);
      setIsCatalogModalOpen(false);
      setIsPersonalListsModalOpen(false);
      setIsFilterModalOpen(true);
    },
    [handleFilterChange, setDebouncedQuery, setDetailModalOpen, setIsFilterModalOpen]
  );

  const handleOpenSearch = useCallback(() => {
    setIsCatalogModalOpen(false);
    setIsPersonalListsModalOpen(false);
    setIsFilterModalOpen(true);
  }, [setIsFilterModalOpen]);

  const handleOpenRandom = useCallback(() => {
    setRandomModalOpen(true);
  }, [setRandomModalOpen]);

  useTrackerHeader({
    onOpenSearch: handleOpenSearch,
    onOpenRandom: handleOpenRandom,
    hasActiveFilters: hasActiveFilters || Boolean(searchQuery) || Boolean(debouncedQuery),
  });

  // Paginazione circolare a 2 slide: 0 = Al Cinema & Prossime Uscite, 1 = Dashboard
  const {
    activePageIndex,
    setActivePageIndex,
    getSlideClass,
    handleTouchStart,
    handleTouchEnd,
    handleTouchCancel,
  } = useMobileHorizontalSlidePages<0 | 1>({
    pageCount: 2,
    initialPage: 0,
    circular: true,
  });

  useIdlePrefetchTrackerFullStats(
    activePageIndex === 1,
    !isLoading && !isError,
    getGeneralMovieFullStatsOptions
  );

  const handleOpenStats = useCallback(() => setStatsModalOpen(true), [setStatsModalOpen]);
  const handleCloseStats = useCallback(() => setStatsModalOpen(false), [setStatsModalOpen]);
  const handleOpenCatalog = useCallback(() => setIsCatalogModalOpen(true), []);
  const handleCloseCatalog = useCallback(() => setIsCatalogModalOpen(false), []);
  const handleOpenPersonalLists = useCallback(() => setIsPersonalListsModalOpen(true), []);
  const handleClosePersonalLists = useCallback(() => setIsPersonalListsModalOpen(false), []);

  const { lastAdded, lastObtained, lastWatched } = useMemo(() => {
    const list = movies ?? EMPTY_MOVIES;
    const watchedMovies: Movie[] = [];
    const toWatchMovies: Movie[] = [];
    const obtainedMovies: Movie[] = [];

    for (const m of list) {
      if (m.status === 'watched') watchedMovies.push(m);
      else if (m.status === 'to_watch') toWatchMovies.push(m);
      if (m.obtained_at) obtainedMovies.push(m);
    }

    const pickLatestBy = (source: Movie[], getTime: (m: Movie) => number): Movie | null => {
      if (source.length === 0) return null;
      let best = source[0];
      let bestTime = getTime(best);
      for (let i = 1; i < source.length; i++) {
        const t = getTime(source[i]);
        if (t > bestTime) {
          best = source[i];
          bestTime = t;
        }
      }
      return best;
    };

    const getAddedTime = (m: Movie): number =>
      new Date(m.added_at || m.updated_at || 0).getTime();

    const nextLastAdded =
      toWatchMovies.length > 0
        ? pickLatestBy(toWatchMovies, getAddedTime)
        : pickLatestBy(list, getAddedTime);

    const nextLastObtained = pickLatestBy(obtainedMovies, (m) =>
      new Date(m.obtained_at || 0).getTime()
    );

    let nextLastWatched: Movie | null = null;
    if (watchedMovies.length > 0) {
      nextLastWatched = watchedMovies[0];
      for (let i = 1; i < watchedMovies.length; i++) {
        const candidate = watchedMovies[i];
        const candHasDate = Boolean(candidate.my_last_watched_at);
        const bestHasDate = Boolean(nextLastWatched.my_last_watched_at);
        if (candHasDate !== bestHasDate) {
          if (candHasDate) nextLastWatched = candidate;
          continue;
        }
        const candTime = new Date(
          candidate.my_last_watched_at || candidate.updated_at || 0
        ).getTime();
        const bestTime = new Date(
          nextLastWatched.my_last_watched_at || nextLastWatched.updated_at || 0
        ).getTime();
        if (candTime > bestTime) {
          nextLastWatched = candidate;
        }
      }
    }

    return {
      lastAdded: nextLastAdded,
      lastObtained: nextLastObtained,
      lastWatched: nextLastWatched,
    };
  }, [movies]);

  if (isLoading) {
    return <PageLoadingState messages={['Caricamento Film Mobile...']} />;
  }

  if (isError) {
    return (
      <PageErrorState message="Errore nel caricamento dei film." onRetry={handleRetry} />
    );
  }

  const safeMovies = movies ?? EMPTY_MOVIES;

  return (
    <div
      className="h-full w-full flex flex-col justify-between overflow-hidden animate-fadeIn relative select-none"
      onTouchStart={handleTouchStart}
      onTouchEnd={handleTouchEnd}
      onTouchCancel={handleTouchCancel}
    >
      <div className="flex-1 min-h-0 w-full max-w-lg mx-auto flex flex-col pl-[calc(var(--vita-safe-left)+8px)] pr-[calc(var(--vita-safe-right)+8px)]">
      <div className="flex-1 min-h-0 relative overflow-hidden">
        {/* PAGINA 0: AL CINEMA & PROSSIME USCITE */}
        <MobileMovieUpcomingSlide
          className={getSlideClass(0)}
          activePageIndex={activePageIndex}
          movies={movies}
          onOpenMovieDetail={openMovieDetail}
        />

        {/* PAGINA 1: DASHBOARD, OBIETTIVO, CATALOGO & LISTE */}
        <MobileMovieDashboardSlide
          className={getSlideClass(1)}
          activePageIndex={activePageIndex}
          goalPercent={goalPercent}
          currentMovies={currentMovies}
          goal={goal}
          lastAdded={lastAdded}
          lastWatched={lastWatched}
          lastObtained={lastObtained}
          myQuotes={myQuotes}
          movies={movies}
          myLists={myLists}
          onOpenMovieDetail={openMovieDetail}
          onOpenStats={handleOpenStats}
          onOpenCatalog={handleOpenCatalog}
          onOpenPersonalLists={handleOpenPersonalLists}
        />
      </div>
      </div>

      <MobileTrackerPaginationDots
        activePageIndex={activePageIndex}
        onSelectPage={(idx: number) => setActivePageIndex(idx as 0 | 1)}
        labels={['Al Cinema & Uscite', 'Dashboard']}
      />

      {detailModalOpen && detailModalMovie && (
        <MobileMovieDetailModal
          isOpen={detailModalOpen}
          onClose={() => setDetailModalOpen(false)}
          movie={detailModalMovie}
          initialTab={detailModalTab}
          initialReviewLogId={detailModalReviewLogId}
          onToggleTrack={handleToggleTrack}
          onSelectRecommendation={(rec) => openMovieDetail(rec)}
          onGenreClick={handleMobileGenreClick}
          onPlatformClick={handleMobilePlatformClick}
          zIndexClass="z-[10030]"
        />
      )}

      {statsModalOpen && (
        <MobileMovieStatsModal
          isOpen={statsModalOpen}
          onClose={handleCloseStats}
        />
      )}

      {/* Mantenuto montato per preservare filtri/tab a costo 0 quando chiuso (enabled = isOpen) */}
      <MobileMovieCatalogModal
        isOpen={isCatalogModalOpen}
        onClose={handleCloseCatalog}
        movies={safeMovies}
        myLists={myLists}
        onOpenMovieDetail={openMovieDetail}
      />

      {isPersonalListsModalOpen && (
        <MobileTrackerPersonalListsModal
          isOpen={isPersonalListsModalOpen}
          onClose={handleClosePersonalLists}
          mediaType="movie"
          myLists={myLists || []}
          movies={safeMovies}
          onOpenMovieDetail={openMovieDetail}
        />
      )}

      {isFilterModalOpen && (
        <MobileMovieSearchModal
          isOpen={isFilterModalOpen}
          onClose={() => setIsFilterModalOpen(false)}
          filters={filters}
          onFilterChange={handleFilterChange}
          onReset={handleResetFilters}
          hasActiveFilters={hasActiveFilters}
          movies={safeMovies}
          myLists={myLists}
          debouncedQuery={debouncedQuery}
          setDebouncedQuery={setDebouncedQuery}
          searchResults={searchResults}
          discoverData={discoverData}
          isSearchLoading={isSearchLoading}
          isDiscoverLoading={isDiscoverLoading}
          onCardClick={(target) => openMovieDetail(target)}
          onAddClick={handleAdd}
          onToggleTrack={(tmdbId, isTracked) => handleToggleTrack(tmdbId, isTracked)}
          hasMoreResults={hasMoreResults}
          isFetchingMore={isFetchingMore}
          onFetchMore={fetchMoreResults}
        />
      )}

      {isRandomModalOpen && (
        <RandomTrackerModal
          isOpen={isRandomModalOpen}
          onClose={() => setRandomModalOpen(false)}
          items={safeMovies}
          onItemClick={(movieItem) => {
            setRandomModalOpen(false);
            openMovieDetail(movieItem as Movie);
          }}
          modalTitle="Cosa guardare oggi?"
          emptyMessage="Nessun film salvato nella libreria."
          noUnstartedMessage="Non hai nessun film da iniziare nella lista!"
          fullScreen={true}
        />
      )}
    </div>
  );
};

export default MobileMovieView;
