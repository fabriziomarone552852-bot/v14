// src/mobile/components/trackers/movies/MobileMovieCatalogModal.tsx
import React, { useState, useMemo, useCallback } from 'react';
import type { Movie, MovieFilters, MovieDetailTarget } from '@/types/movies';
import type { MediaList } from '@/types/trackers';
import { useBackHandler } from '@/utils/backButtonManager';
import { useFilteredMovies } from '@/hooks/trackers/useFilteredMovies';
import {
  DEFAULT_MOVIE_FILTERS,
  hasActiveMovieFilters,
} from '@/hooks/trackers/useMovieFilterOptions';
import {
  MobileTrackerCatalogHeader,
  MobileTrackerCatalogEyeMenu,
  type CatalogStatusTab,
} from '../shared/catalog';
import { MobileMovieCatalogGrid } from './MobileMovieCatalogGrid';
import { MobileMovieCatalogSearchModal } from './MobileMovieCatalogSearchModal';
import { MobileFullscreenModalShell } from '@/mobile/components/common/MobileFullscreenModalShell';

export interface MobileMovieCatalogModalProps {
  isOpen: boolean;
  onClose: () => void;
  movies: Movie[];
  myLists?: MediaList[];
  onOpenMovieDetail: (movie: MovieDetailTarget) => void;
}

export const MobileMovieCatalogModal: React.FC<MobileMovieCatalogModalProps> = ({
  isOpen,
  onClose,
  movies,
  myLists,
  onOpenMovieDetail,
}) => {
  const [activeTab, setActiveTab] = useState<CatalogStatusTab>('all');
  const [isEyeMenuOpen, setIsEyeMenuOpen] = useState(false);
  const [isSearchModalOpen, setIsSearchModalOpen] = useState(false);
  const [filters, setFilters] = useState<MovieFilters>(DEFAULT_MOVIE_FILTERS);

  const hasActiveFilters = useMemo(
    () => hasActiveMovieFilters(filters, { ignoreGlobalSearch: true }),
    [filters]
  );

  const handleResetFilters = () => {
    setFilters(DEFAULT_MOVIE_FILTERS);
    setActiveTab('all');
  };

  useBackHandler(
    isOpen,
    () => {
      if (isEyeMenuOpen) {
        setIsEyeMenuOpen(false);
        return true;
      }
      onClose();
      return true;
    },
    10
  );

  const mappedMovieTab: 'all' | 'to_watch' | 'watched' =
    activeTab === 'completed'
      ? 'watched'
      : activeTab === 'to_watch'
      ? 'to_watch'
      : 'all';

  const handleSelectMovie = useCallback(
    (item: Movie) => {
      onOpenMovieDetail(item);
    },
    [onOpenMovieDetail]
  );

  // Calcola filtri/sort solo quando il modale è aperto (0ms da chiuso, preservando lo stato dei filtri)
  const filteredMovies = useFilteredMovies(movies, filters, mappedMovieTab, myLists, isOpen);

  if (!isOpen) return null;

  return (
    <MobileFullscreenModalShell
      zIndexClass="z-[10025]"
      backgroundClassName="bg-gray-50"
      topSafeArea="child"
      bottomSafeArea="shell"
      horizontalSafeArea="child"
      className="select-none"
    >
      {/* 1. HEADER: TITOLO "I tuoi film", TASTO PIATTAFORME AL CENTRO, LENTE E OCCHIO */}
      <MobileTrackerCatalogHeader
        title="I tuoi film"
        onBack={onClose}
        onOpenSearch={() => setIsSearchModalOpen(true)}
        hasActiveFilters={hasActiveFilters}
        activeTab={activeTab}
        isEyeMenuOpen={isEyeMenuOpen}
        onToggleEyeMenu={() => setIsEyeMenuOpen((prev) => !prev)}
        showPlatformsButton={true}
        searchButtonTitle="Cerca nei tuoi film"
      />

      {/* 2. MENU SPEED-DIAL STATO VISIONE FILM */}
      <MobileTrackerCatalogEyeMenu
        isOpen={isEyeMenuOpen}
        onClose={() => setIsEyeMenuOpen(false)}
        activeTab={activeTab}
        onSelectTab={(tab) => setActiveTab(tab)}
        mediaType="movies"
      />

      {/* 3. GRIGLIA A 3 COLONNE (IN LISTA / GUARDATI) */}
      <div className="flex-1 min-h-0 flex flex-col px-safe-x overflow-hidden">
        <MobileMovieCatalogGrid
          movies={filteredMovies}
          onSelectMovie={handleSelectMovie}
          hasActiveFilters={hasActiveFilters || activeTab !== 'all'}
          onResetFilters={handleResetFilters}
        />
      </div>

      {/* 4. MODALE FILTRI CATALOGO PERSONALE FILM */}
      <MobileMovieCatalogSearchModal
        isOpen={isSearchModalOpen}
        onClose={() => setIsSearchModalOpen(false)}
        filters={filters}
        onFilterChange={setFilters}
        onReset={() => setFilters(DEFAULT_MOVIE_FILTERS)}
        hasActiveFilters={hasActiveFilters}
        movies={movies}
        myLists={myLists}
      />
    </MobileFullscreenModalShell>
  );
};

export default MobileMovieCatalogModal;
