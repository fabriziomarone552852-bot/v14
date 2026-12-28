// src/mobile/components/trackers/series/MobileTVSeriesViewModals.tsx
import React from 'react';
import RandomTrackerModal from '@/components/trackers/shared/RandomTrackerModal';
import { MobileSeriesStatsModal } from './stats';
import { MobileTVSeriesDetailModal } from './detail';
import MobileTVSeriesSearchModal from './MobileTVSeriesSearchModal';
import MobileSeriesCatalogModal from './MobileSeriesCatalogModal';
import { MobileTrackerPersonalListsModal } from '../shared';
import type {
  MediaList,
  SeriesDetailTarget,
  SeriesSummary,
  TMDBEpisode,
  TMDBPaginatedSearch,
} from '@/types/trackers';
import { extractSeriesTmdbId } from '@/types/trackers';
import type { MediaFilterState } from '@/hooks/trackers/useMediaFilterOptions';
import type { TabType } from '@/components/trackers/series/detail/useSeriesDetailModalLogic';

export interface MobileTVSeriesViewModalsProps {
  series: SeriesSummary[] | undefined;
  safeSeries: SeriesSummary[];
  myLists: MediaList[] | undefined;
  isRandomModalOpen: boolean;
  onCloseRandom: () => void;
  detailModalOpen: boolean;
  detailModalSeries: SeriesDetailTarget | null;
  detailModalTab?: TabType;
  detailModalEpisode?: TMDBEpisode | null;
  detailModalSeasonNumber?: number | null;
  detailModalReviewLogId?: number;
  isStandaloneEpisode: boolean;
  onCloseDetail: () => void;
  onOpenSeriesDetail: (target: SeriesDetailTarget) => void;
  onToggleTrack: (tmdbId: number, isTracked: boolean) => void;
  onGenreClick: (genreName: string) => void;
  onPlatformClick: (platformName: string) => void;
  statsModalOpen: boolean;
  onCloseStats: () => void;
  isFilterModalOpen: boolean;
  onCloseFilter: () => void;
  filters: MediaFilterState;
  onFilterChange: (next: MediaFilterState) => void;
  onResetFilters: () => void;
  hasActiveFilters: boolean;
  debouncedQuery: string;
  setDebouncedQuery: (q: string) => void;
  searchResults?: TMDBPaginatedSearch | null;
  discoverData?: TMDBPaginatedSearch | null;
  isSearchLoading: boolean;
  isDiscoverLoading: boolean;
  onAddClick: (tmdbId: number, e: React.MouseEvent) => void;
  hasMoreResults: boolean;
  isFetchingMore: boolean;
  onFetchMore: () => void;
  isCatalogModalOpen: boolean;
  onCloseCatalog: () => void;
  isPersonalListsModalOpen: boolean;
  onClosePersonalLists: () => void;
  onOpenDiarySeriesDetail: (s: SeriesDetailTarget) => void;
}

export const MobileTVSeriesViewModals: React.FC<MobileTVSeriesViewModalsProps> = ({
  series,
  safeSeries,
  myLists,
  isRandomModalOpen,
  onCloseRandom,
  detailModalOpen,
  detailModalSeries,
  detailModalTab,
  detailModalEpisode,
  detailModalSeasonNumber,
  detailModalReviewLogId,
  isStandaloneEpisode,
  onCloseDetail,
  onOpenSeriesDetail,
  onToggleTrack,
  onGenreClick,
  onPlatformClick,
  statsModalOpen,
  onCloseStats,
  isFilterModalOpen,
  onCloseFilter,
  filters,
  onFilterChange,
  onResetFilters,
  hasActiveFilters,
  debouncedQuery,
  setDebouncedQuery,
  searchResults,
  discoverData,
  isSearchLoading,
  isDiscoverLoading,
  onAddClick,
  hasMoreResults,
  isFetchingMore,
  onFetchMore,
  isCatalogModalOpen,
  onCloseCatalog,
  isPersonalListsModalOpen,
  onClosePersonalLists,
  onOpenDiarySeriesDetail,
}) => (
  <>
    {isRandomModalOpen && (
      <RandomTrackerModal
        isOpen={isRandomModalOpen}
        onClose={onCloseRandom}
        items={safeSeries}
        onItemClick={(seriesItem) => {
          onCloseRandom();
          onOpenSeriesDetail(seriesItem as SeriesDetailTarget);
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
        onClose={onCloseDetail}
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
        onSelectRecommendation={(rec) => onOpenSeriesDetail(rec)}
        onToggleTrack={onToggleTrack}
        onGenreClick={onGenreClick}
        onPlatformClick={onPlatformClick}
        zIndexClass="z-[10030]"
      />
    )}

    {statsModalOpen && (
      <MobileSeriesStatsModal isOpen={statsModalOpen} onClose={onCloseStats} />
    )}

    {isFilterModalOpen && (
      <MobileTVSeriesSearchModal
        isOpen={isFilterModalOpen}
        onClose={onCloseFilter}
        filters={filters}
        onFilterChange={onFilterChange}
        onReset={onResetFilters}
        hasActiveFilters={hasActiveFilters}
        series={safeSeries}
        myLists={myLists}
        debouncedQuery={debouncedQuery}
        setDebouncedQuery={setDebouncedQuery}
        searchResults={searchResults}
        discoverData={discoverData}
        isSearchLoading={isSearchLoading}
        isDiscoverLoading={isDiscoverLoading}
        onCardClick={(mockSeries) => onOpenSeriesDetail(mockSeries)}
        onAddClick={onAddClick}
        onToggleTrack={(tmdbId, isTracked) => onToggleTrack(tmdbId, isTracked)}
        hasMoreResults={hasMoreResults}
        isFetchingMore={isFetchingMore}
        onFetchMore={onFetchMore}
      />
    )}

    {/* Mantenuto montato per preservare filtri/tab a costo 0 quando chiuso (enabled = isOpen) */}
    <MobileSeriesCatalogModal
      isOpen={isCatalogModalOpen}
      onClose={onCloseCatalog}
      series={safeSeries}
      myLists={myLists}
      onOpenSeriesDetail={onOpenDiarySeriesDetail}
    />

    {isPersonalListsModalOpen && (
      <MobileTrackerPersonalListsModal
        isOpen={isPersonalListsModalOpen}
        onClose={onClosePersonalLists}
        mediaType="tv"
        myLists={myLists || []}
        series={safeSeries}
        onOpenSeriesDetail={onOpenDiarySeriesDetail}
      />
    )}
  </>
);

export default MobileTVSeriesViewModals;
