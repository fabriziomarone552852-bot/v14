// src/mobile/components/trackers/series/MobileTVSeriesSearchModal.tsx
import React from 'react';
import type {
  SeriesDetailTarget,
  SeriesSummary,
  MediaList,
  TMDBPaginatedSearch,
} from '@/types/trackers';
import type { MediaFilterState } from '@/hooks/trackers/useMediaFilterOptions';
import { MobileTVSeriesSearchResults } from './MobileTVSeriesSearchResults';
import { MobileTVSeriesFilterOptions } from './MobileTVSeriesFilterOptions';
import { MobileTrackerSearchHeader } from '../shared/MobileTrackerSearchHeader';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import { useMobileTVSeriesSearchModalLogic } from './useMobileTVSeriesSearchModalLogic';
import { MobileFullscreenModalShell } from '@/mobile/components/common/MobileFullscreenModalShell';

export interface MobileTVSeriesSearchModalProps {
  isOpen: boolean;
  onClose: () => void;
  filters: MediaFilterState;
  onFilterChange: (newFilters: MediaFilterState) => void;
  onReset: () => void;
  hasActiveFilters: boolean;
  series: SeriesSummary[];
  myLists?: MediaList[];
  debouncedQuery: string;
  setDebouncedQuery: (q: string) => void;
  searchResults?: TMDBPaginatedSearch | null;
  discoverData?: TMDBPaginatedSearch | null;
  isSearchLoading: boolean;
  isDiscoverLoading: boolean;
  onCardClick: (mockSeries: SeriesDetailTarget) => void;
  onAddClick: (tmdbId: number, e: React.MouseEvent) => void;
  onToggleTrack?: (tmdbId: number, isTracked: boolean, e: React.MouseEvent) => void;
  hasMoreResults?: boolean;
  isFetchingMore?: boolean;
  onFetchMore?: () => void;
}

export const MobileTVSeriesSearchModal: React.FC<MobileTVSeriesSearchModalProps> = ({
  isOpen,
  onClose,
  filters,
  onFilterChange,
  onReset,
  hasActiveFilters,
  series,
  myLists,
  debouncedQuery,
  setDebouncedQuery,
  searchResults,
  discoverData,
  isSearchLoading,
  isDiscoverLoading,
  onCardClick,
  onAddClick,
  onToggleTrack,
  hasMoreResults = false,
  isFetchingMore = false,
  onFetchMore,
}) => {
  const { handleScroll, scrollbarClass } = useFadeScrollbar();

  const {
    inputRef,
    viewMode,
    setViewMode,
    draftFilters,
    isSearching,
    results,
    isLocalResultsMode,
    hasActiveDraftFilters,
    activeFilterLabel,
    emptyMessage,
    handleBack,
    handleExecuteSearch,
    handleKeywordChange,
    handleClearAll,
    availableGenres,
    availableNetworks,
    availableTags,
    ratingOptions,
    tmdbStatusOptions,
    sortOptions,
    handleFieldChange,
    toggleRating,
  } = useMobileTVSeriesSearchModalLogic({
    isOpen,
    onClose,
    filters,
    onFilterChange,
    onReset,
    series,
    myLists,
    debouncedQuery,
    setDebouncedQuery,
    searchResults,
    discoverData,
    isSearchLoading,
    isDiscoverLoading,
  });

  if (!isOpen) return null;

  return (
    <MobileFullscreenModalShell
      zIndexClass="z-[9990]"
      backgroundClassName="bg-gray-50"
      topSafeArea="child"
      bottomSafeArea={viewMode === 'results' ? 'shell' : 'child'}
      horizontalSafeArea="child"
      className="select-none"
    >
      <MobileTrackerSearchHeader
        inputRef={inputRef}
        keyword={draftFilters.keyword || ''}
        onKeywordChange={handleKeywordChange}
        onInputActivate={() => {
          if (viewMode === 'results') {
            setViewMode('filters');
          }
        }}
        onExecuteSearch={() => handleExecuteSearch()}
        onBack={handleBack}
        onClearAll={handleClearAll}
        placeholder={
          activeFilterLabel ? `${activeFilterLabel}...` : 'Cerca su TMDB e premi Invio...'
        }
        isClearHighlighted={
          hasActiveDraftFilters ||
          hasActiveFilters ||
          Boolean(draftFilters.keyword) ||
          Boolean(debouncedQuery)
        }
        backTitle="Torna alla libreria"
        autoFocus={viewMode === 'filters'}
      />

      <div className="flex-1 min-h-0 flex flex-col max-w-lg mx-auto w-full px-safe-x overflow-hidden">
        {viewMode === 'results' ? (
          <div
            onScroll={handleScroll}
            className={`flex-1 min-h-0 overflow-y-auto p-3 ${scrollbarClass}`}
          >
            <MobileTVSeriesSearchResults
              isSearching={isSearching}
              results={results}
              series={series}
              onCardClick={onCardClick}
              onAddClick={onAddClick}
              onToggleTrack={onToggleTrack}
              emptyMessage={emptyMessage}
              hasMoreResults={!isLocalResultsMode && hasMoreResults}
              isFetchingMore={!isLocalResultsMode && isFetchingMore}
              onFetchMore={!isLocalResultsMode ? onFetchMore : undefined}
            />
          </div>
        ) : (
          <MobileTVSeriesFilterOptions
            filters={draftFilters}
            hasActiveFilters={hasActiveDraftFilters}
            myLists={myLists}
            availableGenres={availableGenres}
            availableNetworks={availableNetworks}
            availableTags={availableTags}
            ratingOptions={ratingOptions}
            tmdbStatusOptions={tmdbStatusOptions}
            sortOptions={sortOptions}
            handleFieldChange={handleFieldChange}
            toggleRating={toggleRating}
            onExecuteSearch={() => handleExecuteSearch()}
            isGlobalSearch={true}
          />
        )}
      </div>
    </MobileFullscreenModalShell>
  );
};

export default MobileTVSeriesSearchModal;
