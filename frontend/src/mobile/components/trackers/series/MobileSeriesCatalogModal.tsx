// src/mobile/components/trackers/MobileSeriesCatalogModal.tsx
import React, { useState, useMemo, useCallback } from 'react';
import type { SeriesSummary, SeriesDetailTarget, MediaList } from '@/types/trackers';
import { useBackHandler } from '@/utils/backButtonManager';
import {
  DEFAULT_SERIES_FILTERS,
  hasActiveSeriesFilters,
  type MediaFilterState,
} from '@/hooks/trackers/useMediaFilterOptions';
import { useFilteredTVSeries } from '@/hooks/trackers/useFilteredTVSeries';
import {
  MobileTrackerCatalogHeader,
  MobileTrackerCatalogEyeMenu,
  type CatalogStatusTab,
} from '../shared/catalog';
import { MobileSeriesCatalogGrid } from './MobileSeriesCatalogGrid';
import { MobileSeriesCatalogSearchModal } from './MobileSeriesCatalogSearchModal';
import { MobileFullscreenModalShell } from '@/mobile/components/common/MobileFullscreenModalShell';

export interface MobileSeriesCatalogModalProps {
  isOpen: boolean;
  onClose: () => void;
  series: SeriesSummary[];
  myLists?: MediaList[];
  onOpenSeriesDetail: (series: SeriesDetailTarget) => void;
}

export const MobileSeriesCatalogModal: React.FC<MobileSeriesCatalogModalProps> = ({
  isOpen,
  onClose,
  series,
  myLists,
  onOpenSeriesDetail,
}) => {
  const [activeTab, setActiveTab] = useState<CatalogStatusTab>('all');
  const [isEyeMenuOpen, setIsEyeMenuOpen] = useState(false);
  const [isSearchModalOpen, setIsSearchModalOpen] = useState(false);
  const [filters, setFilters] = useState<MediaFilterState>(DEFAULT_SERIES_FILTERS);

  const hasActiveFilters = useMemo(
    () => hasActiveSeriesFilters(filters, { ignoreGlobalSearch: true }),
    [filters]
  );

  const handleResetFilters = () => {
    setFilters(DEFAULT_SERIES_FILTERS);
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

  const handleSelectSeries = useCallback(
    (item: SeriesSummary) => {
      onOpenSeriesDetail(item);
    },
    [onOpenSeriesDetail]
  );

  // Calcola filtri/sort solo quando il modale è aperto (0ms da chiuso, preservando lo stato dei filtri)
  const filteredSeries = useFilteredTVSeries(series, filters, activeTab, myLists, isOpen);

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
      {/* 1. HEADER: TITOLO "Le tue serie", TASTO LENTE E TASTO OCCHIO */}
      <MobileTrackerCatalogHeader
        onBack={onClose}
        onOpenSearch={() => setIsSearchModalOpen(true)}
        hasActiveFilters={hasActiveFilters}
        activeTab={activeTab}
        isEyeMenuOpen={isEyeMenuOpen}
        onToggleEyeMenu={() => setIsEyeMenuOpen((prev) => !prev)}
        showPlatformsButton={true}
      />

      {/* 2. MENU SPEED-DIAL FLUTTUANTE PER STATO DI VISIONE */}
      <MobileTrackerCatalogEyeMenu
        isOpen={isEyeMenuOpen}
        onClose={() => setIsEyeMenuOpen(false)}
        activeTab={activeTab}
        onSelectTab={(tab) => setActiveTab(tab)}
      />

      {/* 3. GRIGLIA A 4 AREE (IN VISIONE, IN LISTA, IN ATTESA, COMPLETATE) */}
      <div className="flex-1 min-h-0 flex flex-col px-safe-x overflow-hidden">
        <MobileSeriesCatalogGrid
          series={filteredSeries}
          onSelectSeries={handleSelectSeries}
          hasActiveFilters={hasActiveFilters || activeTab !== 'all'}
          onResetFilters={handleResetFilters}
        />
      </div>

      {/* 4. MODALE DI RICERCA COMPLETO PER IL CATALOGO PERSONALE */}
      <MobileSeriesCatalogSearchModal
        isOpen={isSearchModalOpen}
        onClose={() => setIsSearchModalOpen(false)}
        filters={filters}
        onFilterChange={setFilters}
        onReset={() => setFilters(DEFAULT_SERIES_FILTERS)}
        hasActiveFilters={hasActiveFilters}
        series={series}
        myLists={myLists}
      />
    </MobileFullscreenModalShell>
  );
};

export default MobileSeriesCatalogModal;
