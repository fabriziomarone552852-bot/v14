// src/mobile/components/trackers/shared/lists/MobileTrackerPersonalListsModal.tsx
import React from 'react';
import type { MediaList, SeriesDetailTarget, SeriesSummary, TrackerMediaType } from '@/types/trackers';
import type { Movie, MovieDetailTarget } from '@/types/movies';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { useBackHandler } from '@/utils/backButtonManager';
import ConfirmDialog from '@/components/shared/dialog/ConfirmDialog';
import { MobileTrackerCatalogHeader } from '../catalog';
import { MobileSeriesCatalogGrid } from '../../series/MobileSeriesCatalogGrid';
import { MobileMovieCatalogGrid } from '../../movies/MobileMovieCatalogGrid';
import { MobileTrackerListOverviewCard } from './MobileTrackerListOverviewCard';
import { MobileTrackerSortFilterModal } from './MobileTrackerSortFilterModal';
import { MobileTrackerCreateListModal } from './MobileTrackerCreateListModal';
import {
  MobileTrackerPersonalListsHeaderActions,
  getPersonalListsHeaderTitle,
} from './MobileTrackerPersonalListsHeaderActions';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import { useMobileTrackerPersonalListsLogic } from './hooks/useMobileTrackerPersonalListsLogic';
import { MobileFullscreenModalShell } from '@/mobile/components/common/MobileFullscreenModalShell';

export interface MobileTrackerPersonalListsModalProps {
  isOpen: boolean;
  onClose: () => void;
  mediaType: TrackerMediaType;
  myLists: MediaList[];
  series?: SeriesSummary[];
  movies?: Movie[];
  onOpenSeriesDetail?: (series: SeriesDetailTarget) => void;
  onOpenMovieDetail?: (movie: MovieDetailTarget) => void;
  initialSelectedList?: MediaList | null;
}

export const MobileTrackerPersonalListsModal: React.FC<
  MobileTrackerPersonalListsModalProps
> = ({
  isOpen,
  onClose,
  mediaType,
  myLists,
  series = [],
  movies = [],
  onOpenSeriesDetail,
  onOpenMovieDetail,
  initialSelectedList,
}) => {
  const {
    selectedList,
    setSelectedList,
    statusFilter,
    setStatusFilter,
    listSort,
    setListSort,
    itemSort,
    setItemSort,
    isSortModalOpen,
    setIsSortModalOpen,
    isCreateModalOpen,
    setIsCreateModalOpen,
    listToEdit,
    setListToEdit,
    selectedListIds,
    toggleListSelection,
    clearListSelection,
    selectedItemTmdbIds,
    toggleItemSelection,
    confirmDeleteDialog,
    openDeleteConfirm,
    closeDeleteConfirm,
    executeDelete,
    openEditSelectedList,
    handleBack,
    trackerLists,
    sortedLists,
    selectedListSeries,
    selectedListMovies,
    hasActiveSortOrFilter,
  } = useMobileTrackerPersonalListsLogic({
    isOpen,
    onClose,
    mediaType,
    myLists,
    series,
    movies,
    initialSelectedList,
  });

  const { handleScroll, scrollbarClass } = useFadeScrollbar();

  useBackHandler(
    isOpen,
    () => {
      handleBack();
      return true;
    },
    10
  );

  if (!isOpen) return null;

  const isMovie = mediaType === 'movie';
  const headerTitle = getPersonalListsHeaderTitle({
    isMovie,
    selectedList,
    selectedItemCount: selectedItemTmdbIds.length,
    selectedListCount: selectedListIds.length,
  });

  return (
    <MobileFullscreenModalShell
      zIndexClass="z-[10025]"
      backgroundClassName="bg-gray-50"
      topSafeArea="child"
      bottomSafeArea="shell"
      horizontalSafeArea="child"
      className="select-none"
    >
      {/* 1. HEADER */}
      <MobileTrackerCatalogHeader
        title={headerTitle}
        onBack={handleBack}
        rightActions={
          <MobileTrackerPersonalListsHeaderActions
            isMovie={isMovie}
            selectedList={selectedList}
            selectedItemCount={selectedItemTmdbIds.length}
            selectedListCount={selectedListIds.length}
            hasActiveSortOrFilter={hasActiveSortOrFilter}
            onOpenSortModal={() => setIsSortModalOpen(true)}
            onOpenCreateModal={() => {
              setListToEdit(null);
              setIsCreateModalOpen(true);
            }}
            onOpenEditSelectedList={openEditSelectedList}
            onOpenDeleteConfirm={openDeleteConfirm}
          />
        }
      />

      {/* 2. CONTENUTO CENTRALE: DETTAGLIO LISTA OPPURE PANORAMICA DELLE LISTE */}
      {selectedList ? (
        <div className="flex-1 min-h-0 flex flex-col px-safe-x overflow-hidden">
          {isMovie ? (
            <MobileMovieCatalogGrid
              movies={selectedListMovies}
              onSelectMovie={(item) => {
                onOpenMovieDetail?.(item);
              }}
              hasActiveFilters={statusFilter !== 'all'}
              onResetFilters={() => setStatusFilter('all')}
              emptyMessage="Nessun film presente in questa lista"
              resetFiltersLabel="Mostra tutti i film"
              selectedMovieTmdbIds={selectedItemTmdbIds}
              onToggleSelectMovie={toggleItemSelection}
            />
          ) : (
            <MobileSeriesCatalogGrid
              series={selectedListSeries}
              onSelectSeries={(item) => {
                onOpenSeriesDetail?.(item);
              }}
              hasActiveFilters={statusFilter !== 'all'}
              onResetFilters={() => setStatusFilter('all')}
              emptyMessage="Nessuna serie presente in questa lista"
              resetFiltersLabel="Mostra tutte le serie"
              selectedSeriesTmdbIds={selectedItemTmdbIds}
              onToggleSelectSeries={toggleItemSelection}
            />
          )}
        </div>
      ) : (
        <div
          onScroll={handleScroll}
          className={`flex-1 min-h-0 overflow-y-auto py-3 sm:py-3.5 pl-[calc(var(--vita-safe-left)+12px)] pr-[calc(var(--vita-safe-right)+12px)] space-y-3 ${scrollbarClass}`}
        >
          {sortedLists.length === 0 ? (
            <div className="h-64 flex flex-col items-center justify-center text-center p-4">
              {trackerLists.length === 0 ? (
                <>
                  <EmptyState
                    message={
                      isMovie
                        ? 'Non hai ancora nessuna lista personale con dei film.'
                        : 'Non hai ancora creato nessuna lista personale.'
                    }
                  />
                  <button
                    type="button"
                    onClick={() => {
                      setListToEdit(null);
                      setIsCreateModalOpen(true);
                    }}
                    className="mt-4 px-4 py-2 bg-blue-600 text-white text-xs font-bold rounded-xl shadow-xs cursor-pointer active:scale-95 transition-all"
                  >
                    Crea la tua prima lista
                  </button>
                </>
              ) : (
                <>
                  <EmptyState
                    message={
                      isMovie
                        ? 'Nessuna lista contiene film corrispondenti allo stato selezionato.'
                        : 'Nessuna lista contiene serie corrispondenti allo stato selezionato.'
                    }
                  />
                  <button
                    type="button"
                    onClick={() => setStatusFilter('all')}
                    className="mt-4 px-4 py-2 bg-blue-50 text-blue-600 text-xs font-bold rounded-xl shadow-2xs cursor-pointer active:scale-95 transition-all hover:bg-blue-100"
                  >
                    {isMovie ? 'Mostra tutti i film' : 'Mostra tutte le serie'}
                  </button>
                </>
              )}
            </div>
          ) : (
            sortedLists.map((list) => (
              <MobileTrackerListOverviewCard
                key={list.id}
                list={list}
                mediaType={mediaType}
                series={series}
                movies={movies}
                activeTab={statusFilter}
                onSelectList={(targetList) => {
                  setSelectedList(targetList);
                }}
                isSelected={selectedListIds.includes(list.id)}
                isSelectionActive={selectedListIds.length > 0}
                onToggleSelect={toggleListSelection}
              />
            ))
          )}
        </div>
      )}

      {/* 3. MODALE FILTRO & ORDINAMENTO */}
      <MobileTrackerSortFilterModal
        isOpen={isSortModalOpen}
        onClose={() => setIsSortModalOpen(false)}
        mediaType={mediaType}
        mode={selectedList ? 'items' : 'lists'}
        statusFilter={statusFilter}
        onSelectStatusFilter={(newStatus) => {
          setStatusFilter(newStatus);
          setIsSortModalOpen(false);
        }}
        sortOption={selectedList ? itemSort : listSort}
        onSelectSortOption={(sort) => {
          if (selectedList) {
            setItemSort(sort);
          } else {
            setListSort(sort);
          }
          setIsSortModalOpen(false);
        }}
      />

      {/* 4. MODALE CREAZIONE / MODIFICA LISTA */}
      <MobileTrackerCreateListModal
        isOpen={isCreateModalOpen}
        onClose={() => {
          setIsCreateModalOpen(false);
          setListToEdit(null);
          clearListSelection();
        }}
        mediaType={mediaType}
        series={series}
        movies={movies}
        listToEdit={listToEdit}
      />

      {/* 5. DIALOG CONFERMA ELIMINAZIONE BATCH */}
      <ConfirmDialog
        isOpen={confirmDeleteDialog.isOpen}
        title={
          confirmDeleteDialog.type === 'lists'
            ? confirmDeleteDialog.count === 1
              ? 'Elimina lista'
              : 'Elimina liste'
            : isMovie
            ? 'Rimuovi film'
            : 'Rimuovi serie'
        }
        message={
          confirmDeleteDialog.type === 'lists'
            ? confirmDeleteDialog.count === 1
              ? "Vuoi davvero eliminare questa lista? L'operazione non potrà essere annullata."
              : `Vuoi davvero eliminare le ${confirmDeleteDialog.count} liste selezionate? L'operazione non potrà essere annullata.`
            : confirmDeleteDialog.count === 1
            ? `Vuoi rimuovere ${isMovie ? 'questo film' : 'questa serie'} dalla lista?`
            : `Vuoi rimuovere ${isMovie ? 'i' : 'le'} ${confirmDeleteDialog.count} ${
                isMovie ? 'film selezionati' : 'serie selezionate'
              } da questa lista?`
        }
        confirmText={confirmDeleteDialog.type === 'lists' ? 'Elimina' : 'Rimuovi'}
        cancelText="Annulla"
        isDestructive={true}
        onConfirm={executeDelete}
        onCancel={closeDeleteConfirm}
      />
    </MobileFullscreenModalShell>
  );
};

export default MobileTrackerPersonalListsModal;
