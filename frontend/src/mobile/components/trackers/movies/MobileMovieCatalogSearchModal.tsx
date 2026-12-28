// src/mobile/components/trackers/movies/MobileMovieCatalogSearchModal.tsx
import React, { useRef, useEffect } from 'react';
import type { Movie, MovieFilters } from '@/types/movies';
import type { MediaList } from '@/types/trackers';
import { useMovieFilterOptions } from '@/hooks/trackers/useMovieFilterOptions';
import { useBackHandler } from '@/utils/backButtonManager';
import { MobileMovieFilterOptions } from './MobileMovieFilterOptions';
import { MobileTrackerSearchHeader } from '../shared/MobileTrackerSearchHeader';
import { MobileFullscreenModalShell } from '@/mobile/components/common/MobileFullscreenModalShell';

export interface MobileMovieCatalogSearchModalProps {
  isOpen: boolean;
  onClose: () => void;
  filters: MovieFilters;
  onFilterChange: (newFilters: MovieFilters) => void;
  onReset: () => void;
  hasActiveFilters: boolean;
  movies: Movie[];
  myLists?: MediaList[];
}

export const MobileMovieCatalogSearchModal: React.FC<MobileMovieCatalogSearchModalProps> = ({
  isOpen,
  onClose,
  filters,
  onFilterChange,
  onReset,
  hasActiveFilters,
  movies,
  myLists,
}) => {
  const inputRef = useRef<HTMLInputElement>(null);

  useBackHandler(
    isOpen,
    () => {
      onClose();
      return true;
    },
    10
  );

  useEffect(() => {
    if (!isOpen) return undefined;
    const rafId = requestAnimationFrame(() => {
      inputRef.current?.focus();
    });
    const timer = setTimeout(() => {
      inputRef.current?.focus();
    }, 60);
    return () => {
      cancelAnimationFrame(rafId);
      clearTimeout(timer);
    };
  }, [isOpen]);

  const {
    availableGenres,
    availablePlatforms,
    availableSagas,
    availableTags,
    ratingOptions,
    obtainedOptions,
    sortOptions,
    handleFieldChange,
    toggleRating,
  } = useMovieFilterOptions({
    movies,
    filters: { ...filters, globalSearch: false },
    onFilterChange: (newFilters) => onFilterChange({ ...newFilters, globalSearch: false }),
  });

  if (!isOpen) return null;

  return (
    <MobileFullscreenModalShell
      zIndexClass="z-[10035]"
      backgroundClassName="bg-gray-50"
      topSafeArea="child"
      bottomSafeArea="child"
      horizontalSafeArea="child"
      className="select-none"
    >
      <MobileTrackerSearchHeader
        inputRef={inputRef}
        keyword={filters.keyword || ''}
        onKeywordChange={(val) => handleFieldChange('keyword', val)}
        onExecuteSearch={() => {
          inputRef.current?.blur();
          onClose();
        }}
        onBack={onClose}
        onClearAll={() => {
          onReset();
          inputRef.current?.focus();
        }}
        placeholder="Cerca per titolo nei tuoi film..."
        isClearHighlighted={hasActiveFilters || Boolean(filters.keyword)}
        backTitle="Torna al catalogo"
        autoFocus={true}
      />

      <div className="flex-1 min-h-0 flex flex-col max-w-lg mx-auto w-full px-safe-x overflow-hidden">
        <MobileMovieFilterOptions
          filters={filters}
          hasActiveFilters={hasActiveFilters}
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
          onExecuteSearch={onClose}
          sectionTitle="Filtri del tuo Catalogo"
          actionButtonLabel="Mostra Film Filtrati"
          isGlobalSearch={false}
        />
      </div>
    </MobileFullscreenModalShell>
  );
};

export default MobileMovieCatalogSearchModal;
