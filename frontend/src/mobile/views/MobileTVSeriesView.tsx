// src/mobile/views/MobileTVSeriesView.tsx
import React, { useState, useCallback, useMemo } from 'react';
import PageLoadingState from '@/components/shared/feedback/PageLoadingState';
import PageErrorState from '@/components/shared/feedback/PageErrorState';
import { useTVSeriesPageLogic } from '@/hooks/trackers/useTVSeriesPageLogic';
import { getFullSeriesStatsQueryOptions } from '@/hooks/queries/useTrackersQueries';
import { useIdlePrefetchTrackerFullStats } from '@/hooks/trackers/useIdlePrefetchTrackerFullStats';
import { DEFAULT_SERIES_FILTERS } from '@/hooks/trackers/useMediaFilterOptions';
import RandomTrackerModal from '@/components/trackers/shared/RandomTrackerModal';
import { MobileSeriesStatsModal } from '../components/trackers/series/stats';
import { MobileTVSeriesDetailModal } from '../components/trackers/series/detail';
import MobileTVSeriesSearchModal from '../components/trackers/series/MobileTVSeriesSearchModal';
import MobileTVEpisodesTimeline from '../components/trackers/series/MobileTVEpisodesTimeline';
import MobileTVSeriesDashboardSlide from '../components/trackers/series/MobileTVSeriesDashboardSlide';
import MobileTVSeriesDiarySlide from '../components/trackers/series/MobileTVSeriesDiarySlide';
import MobileSeriesCatalogModal from '../components/trackers/series/MobileSeriesCatalogModal';
import type {
  SeriesSummary,
  UpcomingEpisode,
  TMDBEpisode,
  SeriesDetailTarget,
} from '@/types/trackers';
import { extractSeriesTmdbId } from '@/types/trackers';
import {
  MobileTrackerPaginationDots,
  MobileTrackerPersonalListsModal,
} from '../components/trackers/shared';
import { useTrackerHeader } from '@/context/TrackerHeaderContext';
import { useMobileHorizontalSlidePages } from '../hooks/useMobileHorizontalSlidePages';
import { getTopSeriesHighlights } from '@/utils/seriesStatusUtils';

const EMPTY_SERIES: SeriesSummary[] = [];
const getGeneralSeriesFullStatsOptions = () => getFullSeriesStatsQueryOptions();

export const MobileTVSeriesView: React.FC = () => {
  const {
    series,
    isLoading,
    isError,
    handleRetry,
    goalPercent,
    currentEpisodes,
    goal,
    setStatsModalOpen,
    statsModalOpen,
    setRandomModalOpen,
    isRandomModalOpen,
    openSeriesDetail,
    closeSeriesDetail,
    detailModalOpen,
    detailModalSeries,
    detailModalTab,
    detailModalEpisode,
    detailModalSeasonNumber,
    detailModalReviewLogId,
    isStandaloneEpisode,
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
  } = useTVSeriesPageLogic({ computeFilteredList: false });

  const [isCatalogModalOpen, setIsCatalogModalOpen] = useState(false);
  const [isPersonalListsModalOpen, setIsPersonalListsModalOpen] = useState(false);

  const handleMobileGenreClick = useCallback(
    (genreName: string) => {
      handleFilterChange({
        ...DEFAULT_SERIES_FILTERS,
        genres: { include: [genreName], exclude: [], mode: 'OR' },
        globalSearch: true,
      });
      setDebouncedQuery('');
      closeSeriesDetail();
      setIsCatalogModalOpen(false);
      setIsPersonalListsModalOpen(false);
      setIsFilterModalOpen(true);
    },
    [handleFilterChange, setDebouncedQuery, closeSeriesDetail, setIsFilterModalOpen]
  );

  const handleMobilePlatformClick = useCallback(
    (platformName: string) => {
      handleFilterChange({
        ...DEFAULT_SERIES_FILTERS,
        networks: [platformName],
        globalSearch: true,
      });
      setDebouncedQuery('');
      closeSeriesDetail();
      setIsCatalogModalOpen(false);
      setIsPersonalListsModalOpen(false);
      setIsFilterModalOpen(true);
    },
    [handleFilterChange, setDebouncedQuery, closeSeriesDetail, setIsFilterModalOpen]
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

  // Paginazione circolare a 3 slide: 0 = Timeline, 1 = Diario, 2 = Dashboard
  const {
    activePageIndex,
    setActivePageIndex,
    getSlideClass,
    handleTouchStart,
    handleTouchEnd,
  } = useMobileHorizontalSlidePages<0 | 1 | 2>({
    pageCount: 3,
    initialPage: 1,
    circular: true,
  });

  useIdlePrefetchTrackerFullStats(
    activePageIndex === 2,
    !isLoading && !isError,
    getGeneralSeriesFullStatsOptions
  );

  const handleOpenStats = useCallback(() => setStatsModalOpen(true), [setStatsModalOpen]);
  const handleCloseStats = useCallback(() => setStatsModalOpen(false), [setStatsModalOpen]);
  const handleOpenCatalog = useCallback(() => setIsCatalogModalOpen(true), []);
  const handleCloseCatalog = useCallback(() => setIsCatalogModalOpen(false), []);
  const handleOpenPersonalLists = useCallback(() => setIsPersonalListsModalOpen(true), []);
  const handleClosePersonalLists = useCallback(() => setIsPersonalListsModalOpen(false), []);

  const { lastAdded, lastWatched, lastCompleted } = useMemo(
    () => getTopSeriesHighlights(series),
    [series]
  );

  const handleTimelineEpisodeClick = useCallback(
    (ep: UpcomingEpisode) => {
      const match = series?.find((s) => s.tmdb_id === ep.series_tmdb_id);
      const seriesTarget: SeriesDetailTarget = match || {
        tmdb_id: ep.series_tmdb_id,
        title: ep.series_title,
        poster_path: ep.series_poster_path,
        backdrop_path: ep.series_backdrop_path,
      };

      const targetEpisode: TMDBEpisode = {
        id: ep.episode_id,
        series_tmdb_id: ep.series_tmdb_id,
        season_number: ep.season_number,
        episode_number: ep.episode_number,
        title: ep.episode_title,
        overview: ep.episode_overview,
        air_date: ep.air_date,
        still_path: ep.episode_still_path,
        is_watched: ep.is_watched,
      };

      openSeriesDetail(seriesTarget, 'seasons', targetEpisode, undefined, undefined, {
        isStandaloneEpisode: true,
      });
    },
    [series, openSeriesDetail]
  );

  const handleOpenDiaryEpisode = useCallback(
    (s: SeriesDetailTarget, ep: TMDBEpisode) => {
      openSeriesDetail(s, 'seasons', ep, undefined, undefined, {
        isStandaloneEpisode: true,
      });
    },
    [openSeriesDetail]
  );

  const handleOpenDiarySeriesDetail = useCallback(
    (s: SeriesDetailTarget) => {
      openSeriesDetail(s);
    },
    [openSeriesDetail]
  );

  const handleTimelineOpenSeriesDetail = useCallback(
    (ep: UpcomingEpisode) => {
      const match = series?.find((s) => s.tmdb_id === ep.series_tmdb_id);
      if (match) {
        openSeriesDetail(match);
      } else {
        openSeriesDetail({
          tmdb_id: ep.series_tmdb_id,
          title: ep.series_title,
          poster_path: ep.series_poster_path,
        });
      }
    },
    [series, openSeriesDetail]
  );

  if (isLoading) {
    const isOpeningReview = Boolean(
      new URLSearchParams(window.location.search).get('open_review_log_id')
    );
    return (
      <PageLoadingState
        messages={
          isOpeningReview
            ? ['Apertura recensione...', 'Recupero commenti in corso...']
            : ['Caricamento Serie TV...']
        }
      />
    );
  }

  if (isError) {
    return (
      <PageErrorState
        message="Errore nel caricamento delle Serie TV."
        onRetry={handleRetry}
      />
    );
  }

  const safeSeries = series ?? EMPTY_SERIES;

  return (
    <div
      className="h-full w-full flex flex-col justify-between overflow-hidden animate-fadeIn relative select-none"
      onTouchStart={handleTouchStart}
      onTouchEnd={handleTouchEnd}
    >
      <div className="flex-1 min-h-0 relative overflow-hidden">
        {/* PAGINA 0: TIMELINE USCITE EPISODI */}
        <div
          className={`absolute inset-0 w-full h-full flex flex-col ${getSlideClass(0)}`}
        >
          <MobileTVEpisodesTimeline
            series={series}
            activePageIndex={activePageIndex}
            onEpisodeClick={handleTimelineEpisodeClick}
            onOpenSeriesDetail={handleTimelineOpenSeriesDetail}
          />
        </div>

        {/* PAGINA 1: DIARIO EPISODI */}
        <div
          className={`absolute inset-0 w-full h-full flex flex-col ${getSlideClass(1)}`}
        >
          <MobileTVSeriesDiarySlide
            series={series}
            activePageIndex={activePageIndex}
            onOpenEpisode={handleOpenDiaryEpisode}
            onOpenSeriesDetail={handleOpenDiarySeriesDetail}
          />
        </div>

        {/* PAGINA 2: DASHBOARD & ATTIVITÀ */}
        <MobileTVSeriesDashboardSlide
          className={getSlideClass(2)}
          activePageIndex={activePageIndex}
          goalPercent={goalPercent}
          currentEpisodes={currentEpisodes}
          goal={goal}
          lastWatched={lastWatched}
          lastAdded={lastAdded}
          lastCompleted={lastCompleted}
          myQuotes={myQuotes}
          series={series}
          myLists={myLists}
          onOpenSeriesDetail={handleOpenDiarySeriesDetail}
          onOpenStats={handleOpenStats}
          onOpenCatalog={handleOpenCatalog}
          onOpenPersonalLists={handleOpenPersonalLists}
        />
      </div>

      <MobileTrackerPaginationDots
        activePageIndex={activePageIndex}
        onSelectPage={setActivePageIndex}
      />

      {isRandomModalOpen && (
        <RandomTrackerModal
          isOpen={isRandomModalOpen}
          onClose={() => setRandomModalOpen(false)}
          items={safeSeries}
          onItemClick={(seriesItem) => {
            setRandomModalOpen(false);
            openSeriesDetail(seriesItem);
          }}
          modalTitle="Cosa guardare oggi?"
          emptyMessage="Nessuna serie salvata nella libreria."
          noUnstartedMessage="Non hai nessuna serie da iniziare nella lista!"
          fullScreen={true}
        />
      )}

      {detailModalOpen && detailModalSeries && (
        <MobileTVSeriesDetailModal
          isOpen={detailModalOpen}
          onClose={closeSeriesDetail}
          series={
            (series?.find(
              (s) => s.tmdb_id === extractSeriesTmdbId(detailModalSeries)
            ) as SeriesDetailTarget) || detailModalSeries
          }
          initialTab={detailModalTab}
          initialEpisode={detailModalEpisode}
          initialSeasonNumber={detailModalSeasonNumber}
          initialReviewLogId={detailModalReviewLogId}
          isStandaloneEpisode={isStandaloneEpisode}
          onSelectRecommendation={(rec) => openSeriesDetail(rec)}
          onToggleTrack={handleToggleTrack}
          onGenreClick={handleMobileGenreClick}
          onPlatformClick={handleMobilePlatformClick}
          zIndexClass="z-[10030]"
        />
      )}

      {statsModalOpen && (
        <MobileSeriesStatsModal
          isOpen={statsModalOpen}
          onClose={handleCloseStats}
        />
      )}

      {isFilterModalOpen && (
        <MobileTVSeriesSearchModal
          isOpen={isFilterModalOpen}
          onClose={() => setIsFilterModalOpen(false)}
          filters={filters}
          onFilterChange={handleFilterChange}
          onReset={handleResetFilters}
          hasActiveFilters={hasActiveFilters}
          series={safeSeries}
          myLists={myLists}
          debouncedQuery={debouncedQuery}
          setDebouncedQuery={setDebouncedQuery}
          searchResults={searchResults}
          discoverData={discoverData}
          isSearchLoading={isSearchLoading}
          isDiscoverLoading={isDiscoverLoading}
          onCardClick={(mockSeries) => openSeriesDetail(mockSeries)}
          onAddClick={handleAdd}
          onToggleTrack={(tmdbId, isTracked) => handleToggleTrack(tmdbId, isTracked)}
          hasMoreResults={hasMoreResults}
          isFetchingMore={isFetchingMore}
          onFetchMore={fetchMoreResults}
        />
      )}

      {/* Mantenuto montato per preservare filtri/tab a costo 0 quando chiuso (enabled = isOpen) */}
      <MobileSeriesCatalogModal
        isOpen={isCatalogModalOpen}
        onClose={handleCloseCatalog}
        series={safeSeries}
        myLists={myLists}
        onOpenSeriesDetail={handleOpenDiarySeriesDetail}
      />

      {isPersonalListsModalOpen && (
        <MobileTrackerPersonalListsModal
          isOpen={isPersonalListsModalOpen}
          onClose={handleClosePersonalLists}
          mediaType="tv"
          myLists={myLists || []}
          series={safeSeries}
          onOpenSeriesDetail={handleOpenDiarySeriesDetail}
        />
      )}
    </div>
  );
};

export default MobileTVSeriesView;
