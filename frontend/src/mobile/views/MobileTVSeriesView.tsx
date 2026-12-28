// src/mobile/views/MobileTVSeriesView.tsx
import React, { useState, useCallback, useMemo } from 'react';
import PageLoadingState from '@/components/shared/feedback/PageLoadingState';
import PageErrorState from '@/components/shared/feedback/PageErrorState';
import { useTVSeriesPageLogic } from '@/hooks/trackers/useTVSeriesPageLogic';
import { getFullSeriesStatsQueryOptions } from '@/hooks/queries/useTrackersQueries';
import { useIdlePrefetchTrackerFullStats } from '@/hooks/trackers/useIdlePrefetchTrackerFullStats';
import { DEFAULT_SERIES_FILTERS } from '@/hooks/trackers/useMediaFilterOptions';
import MobileTVEpisodesTimeline from '../components/trackers/series/MobileTVEpisodesTimeline';
import MobileTVSeriesDashboardSlide from '../components/trackers/series/MobileTVSeriesDashboardSlide';
import MobileTVSeriesDiarySlide, {
  type DiaryDetailOrigin,
} from '../components/trackers/series/MobileTVSeriesDiarySlide';
import { MobileTVSeriesViewModals } from '../components/trackers/series/MobileTVSeriesViewModals';
import { useDiaryReenterAnchorTrigger } from '../components/trackers/series/diary/hooks/useDiaryReenterAnchorTrigger';
import type {
  SeriesSummary,
  UpcomingEpisode,
  TMDBEpisode,
  SeriesDetailTarget,
} from '@/types/trackers';
import { MobileTrackerPaginationDots } from '../components/trackers/shared';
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
    handleTouchCancel,
  } = useMobileHorizontalSlidePages<0 | 1 | 2>({
    pageCount: 3,
    initialPage: 1,
    circular: true,
  });

  const { reenterTrigger, markDetailOpenOrigin } = useDiaryReenterAnchorTrigger({
    activePageIndex,
    detailModalOpen,
    anyOtherModalOpen:
      statsModalOpen ||
      isFilterModalOpen ||
      isCatalogModalOpen ||
      isPersonalListsModalOpen ||
      isRandomModalOpen,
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
    (s: SeriesDetailTarget, ep: TMDBEpisode, origin?: DiaryDetailOrigin) => {
      markDetailOpenOrigin(origin);
      openSeriesDetail(s, 'seasons', ep, undefined, undefined, {
        isStandaloneEpisode: true,
      });
    },
    [markDetailOpenOrigin, openSeriesDetail]
  );

  const handleOpenDiarySeriesDetail = useCallback(
    (s: SeriesDetailTarget, origin?: DiaryDetailOrigin) => {
      markDetailOpenOrigin(origin);
      openSeriesDetail(s);
    },
    [markDetailOpenOrigin, openSeriesDetail]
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
      onTouchCancel={handleTouchCancel}
    >
      <div className="flex-1 min-h-0 w-full max-w-lg mx-auto flex flex-col pl-[calc(var(--vita-safe-left)+8px)] pr-[calc(var(--vita-safe-right)+8px)]">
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
            reenterTrigger={reenterTrigger}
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
      </div>

      <MobileTrackerPaginationDots
        activePageIndex={activePageIndex}
        onSelectPage={setActivePageIndex}
      />

      <MobileTVSeriesViewModals
        series={series}
        safeSeries={safeSeries}
        myLists={myLists}
        isRandomModalOpen={isRandomModalOpen}
        onCloseRandom={() => setRandomModalOpen(false)}
        detailModalOpen={detailModalOpen}
        detailModalSeries={detailModalSeries}
        detailModalTab={detailModalTab}
        detailModalEpisode={detailModalEpisode}
        detailModalSeasonNumber={detailModalSeasonNumber}
        detailModalReviewLogId={detailModalReviewLogId}
        isStandaloneEpisode={isStandaloneEpisode}
        onCloseDetail={closeSeriesDetail}
        onOpenSeriesDetail={(target) => openSeriesDetail(target)}
        onToggleTrack={handleToggleTrack}
        onGenreClick={handleMobileGenreClick}
        onPlatformClick={handleMobilePlatformClick}
        statsModalOpen={statsModalOpen}
        onCloseStats={handleCloseStats}
        isFilterModalOpen={isFilterModalOpen}
        onCloseFilter={() => setIsFilterModalOpen(false)}
        filters={filters}
        onFilterChange={handleFilterChange}
        onResetFilters={handleResetFilters}
        hasActiveFilters={hasActiveFilters}
        debouncedQuery={debouncedQuery}
        setDebouncedQuery={setDebouncedQuery}
        searchResults={searchResults}
        discoverData={discoverData}
        isSearchLoading={isSearchLoading}
        isDiscoverLoading={isDiscoverLoading}
        onAddClick={handleAdd}
        hasMoreResults={hasMoreResults}
        isFetchingMore={isFetchingMore}
        onFetchMore={fetchMoreResults}
        isCatalogModalOpen={isCatalogModalOpen}
        onCloseCatalog={handleCloseCatalog}
        isPersonalListsModalOpen={isPersonalListsModalOpen}
        onClosePersonalLists={handleClosePersonalLists}
        onOpenDiarySeriesDetail={handleOpenDiarySeriesDetail}
      />
    </div>
  );
};

export default MobileTVSeriesView;
