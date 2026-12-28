// src/mobile/components/trackers/movies/MobileMovieSearchModal.tsx
import React from 'react';
import type {
  Movie,
  MovieFilters,
  TMDBPaginatedMovieSearch,
  MovieDetailTarget,
} from '@/types/movies';
import type { MediaList } from '@/types/trackers';
import { MobileMovieSearchResults } from './MobileMovieSearchResults';
import { MobileMovieFilterOptions } from './MobileMovieFilterOptions';
import { MobileTrackerSearchHeader } from '../shared/MobileTrackerSearchHeader';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import { useMobileMovieSearchModalLogic } from './useMobileMovieSearchModalLogic';
import { MobileFullscreenModalShell } from '@/mobile/components/common/MobileFullscreenModalShell';

export interface MobileMovieSearchModalProps {
  isOpen: boolean;
  onClose: () => void;
  filters: MovieFilters;
  onFilterChange: (newFilters: MovieFilters) => void;
  onReset: () => void;
  hasActiveFilters: boolean;
  movies: Movie[];
  myLists?: MediaList[];
  debouncedQuery: string;
  setDebouncedQuery: (q: string) => void;
  searchResults?: TMDBPaginatedMovieSearch | null;
  discoverData?: TMDBPaginatedMovieSearch | null;
  isSearchLoading: boolean;
  isDiscoverLoading: boolean;
  onCardClick: (movie: MovieDetailTarget) => void;
  onAddClick: (tmdbId: number, e: React.MouseEvent) => void;
  onToggleTrack?: (tmdbId: number, isTracked: boolean, e: React.MouseEvent) => void;
  hasMoreResults?: boolean;
  isFetchingMore?: boolean;
  onFetchMore?: () => void;
}

export const MobileMovieSearchModal: React.FC<MobileMovieSearchModalProps> = ({
  isOpen,
  onClose,
  filters,
  onFilterChange,
  onReset,
  hasActiveFilters,
  movies,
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
    availablePlatforms,
    availableSagas,
    availableTags,
    ratingOptions,
    obtainedOptions,
    sortOptions,
    handleFieldChange,
    toggleRating,
  } = useMobileMovieSearchModalLogic({
    isOpen,
    onClose,
    filters,
    onFilterChange,
    onReset,
    movies,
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
        backTitle="Torna indietro"
        autoFocus={viewMode === 'filters'}
      />

      <div className="flex-1 min-h-0 flex flex-col max-w-lg mx-auto w-full px-safe-x overflow-hidden">
        {viewMode === 'results' ? (
          <div
            onScroll={handleScroll}
            className={`flex-1 min-h-0 overflow-y-auto p-3 ${scrollbarClass}`}
          >
            <MobileMovieSearchResults
              isSearching={isSearching}
              results={results}
              movies={movies}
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
          <MobileMovieFilterOptions
            filters={draftFilters}
            hasActiveFilters={hasActiveDraftFilters}
            myLists={myLists}
            availableGenres={availableGenres}
            availablePlatforms={availablePlatforms}
            availableSagas={availableSagas}
            availableTags={availableTags}
            ratingOptions={ratingOptions}
            obtainedOptions={obtainedOptions}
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

export default MobileMovieSearchModal;
