// src/mobile/components/trackers/shared/lists/hooks/useMobileTrackerPersonalListsLogic.ts
import { useState, useMemo, useEffect, useCallback } from 'react';
import type { MediaList, SeriesSummary, TrackerMediaType } from '@/types/trackers';
import type { Movie } from '@/types/movies';
import type { CatalogStatusTab } from '../../catalog';
import {
  filterListItemsByMediaType,
  getMediaListItemTargetId,
} from '@/utils/trackerListUtils';
import { useTrackersMutations } from '@/hooks/mutations/useTrackersMutations';
import {
  filterListsForTracker,
  filterAndSortTrackerLists,
  buildSelectedListSeries,
  buildSelectedListMovies,
} from './personalListsFilterUtils';

export interface UseMobileTrackerPersonalListsLogicProps {
  isOpen: boolean;
  onClose: () => void;
  mediaType: TrackerMediaType;
  myLists: MediaList[];
  series?: SeriesSummary[];
  movies?: Movie[];
  initialSelectedList?: MediaList | null;
}

export function useMobileTrackerPersonalListsLogic({
  isOpen,
  onClose,
  mediaType,
  myLists,
  series = [],
  movies = [],
  initialSelectedList,
}: UseMobileTrackerPersonalListsLogicProps) {
  const [selectedList, setSelectedList] = useState<MediaList | null>(
    initialSelectedList || null
  );
  const [statusFilter, setStatusFilter] = useState<CatalogStatusTab>('all');
  const [listSort, setListSort] = useState<string>('recent');
  const [itemSort, setItemSort] = useState<string>('last_review_desc');
  const [isSortModalOpen, setIsSortModalOpen] = useState(false);
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [listToEdit, setListToEdit] = useState<MediaList | null>(null);

  // Selezione multipla liste e titoli
  const [selectedListIds, setSelectedListIds] = useState<number[]>([]);
  const [selectedItemTmdbIds, setSelectedItemTmdbIds] = useState<number[]>([]);

  // Dialog conferma eliminazione
  const [confirmDeleteDialog, setConfirmDeleteDialog] = useState<{
    isOpen: boolean;
    type: 'lists' | 'items';
    count: number;
  }>({
    isOpen: false,
    type: 'lists',
    count: 0,
  });

  const { deleteList, removeFromList } = useTrackersMutations();

  // Inizializzazione allo stato di apertura o cambio initialSelectedList
  useEffect(() => {
    if (isOpen) {
      setSelectedList(initialSelectedList || null);
      setStatusFilter('all');
      setIsSortModalOpen(false);
      setIsCreateModalOpen(false);
      setListToEdit(null);
      setSelectedListIds([]);
      setSelectedItemTmdbIds([]);
      setConfirmDeleteDialog({ isOpen: false, type: 'lists', count: 0 });
    }
  }, [isOpen, initialSelectedList]);

  // Legge sempre la versione più aggiornata dalla cache (inclusi aggiornamenti ottimistici a 0ms)
  const activeSelectedList = useMemo(() => {
    if (!selectedList) return null;
    return myLists.find((l) => l.id === selectedList.id) || selectedList;
  }, [myLists, selectedList]);

  const toggleListSelection = useCallback((id: number) => {
    setSelectedListIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  }, []);

  const clearListSelection = useCallback(() => {
    setSelectedListIds([]);
  }, []);

  const toggleItemSelection = useCallback((tmdbId: number) => {
    setSelectedItemTmdbIds((prev) =>
      prev.includes(tmdbId) ? prev.filter((item) => item !== tmdbId) : [...prev, tmdbId]
    );
  }, []);

  const clearItemSelection = useCallback(() => {
    setSelectedItemTmdbIds([]);
  }, []);

  const openEditSelectedList = useCallback(() => {
    if (selectedListIds.length !== 1) return;
    const target = myLists.find((l) => l.id === selectedListIds[0]);
    if (target) {
      setListToEdit(target);
      setIsCreateModalOpen(true);
    }
  }, [selectedListIds, myLists]);

  const openDeleteConfirm = useCallback(
    (type: 'lists' | 'items') => {
      const count =
        type === 'lists' ? selectedListIds.length : selectedItemTmdbIds.length;
      if (count === 0) return;
      setConfirmDeleteDialog({
        isOpen: true,
        type,
        count,
      });
    },
    [selectedListIds.length, selectedItemTmdbIds.length]
  );

  const closeDeleteConfirm = useCallback(() => {
    setConfirmDeleteDialog((prev) => ({ ...prev, isOpen: false }));
  }, []);

  const executeDelete = useCallback(() => {
    if (confirmDeleteDialog.type === 'lists') {
      const idsToDelete = [...selectedListIds];
      setSelectedListIds([]);
      closeDeleteConfirm();
      idsToDelete.forEach((id) => deleteList(id));
    } else if (confirmDeleteDialog.type === 'items' && activeSelectedList) {
      const currentTypeItems = filterListItemsByMediaType(activeSelectedList, mediaType);
      const itemsToRemove = currentTypeItems.filter((it) => {
        const targetId = getMediaListItemTargetId(it, mediaType);
        return typeof targetId === 'number' && selectedItemTmdbIds.includes(targetId);
      });

      setSelectedItemTmdbIds([]);
      closeDeleteConfirm();

      itemsToRemove.forEach((item) =>
        removeFromList({ list_id: activeSelectedList.id, item_id: item.id })
      );
    }
  }, [
    confirmDeleteDialog.type,
    selectedListIds,
    selectedItemTmdbIds,
    activeSelectedList,
    mediaType,
    deleteList,
    removeFromList,
    closeDeleteConfirm,
  ]);

  const handleBack = useCallback(() => {
    if (confirmDeleteDialog.isOpen) {
      closeDeleteConfirm();
      return;
    }
    if (isCreateModalOpen) {
      setIsCreateModalOpen(false);
      setListToEdit(null);
      return;
    }
    if (isSortModalOpen) {
      setIsSortModalOpen(false);
      return;
    }
    if (selectedListIds.length > 0) {
      setSelectedListIds([]);
      return;
    }
    if (selectedItemTmdbIds.length > 0) {
      setSelectedItemTmdbIds([]);
      return;
    }
    if (activeSelectedList) {
      setSelectedList(null);
      setStatusFilter('all');
      return;
    }
    setStatusFilter('all');
    onClose();
  }, [
    confirmDeleteDialog.isOpen,
    isCreateModalOpen,
    isSortModalOpen,
    selectedListIds.length,
    selectedItemTmdbIds.length,
    activeSelectedList,
    onClose,
    closeDeleteConfirm,
  ]);

  const trackerLists = useMemo(
    () => filterListsForTracker(myLists, mediaType),
    [myLists, mediaType]
  );

  const sortedLists = useMemo(
    () =>
      filterAndSortTrackerLists({
        trackerLists,
        listSort,
        statusFilter,
        mediaType,
        movies,
        series,
      }),
    [trackerLists, listSort, statusFilter, mediaType, movies, series]
  );

  const selectedListSeries = useMemo<SeriesSummary[]>(() => {
    if (mediaType !== 'tv') return [];
    return buildSelectedListSeries({
      selectedList: activeSelectedList,
      series,
      statusFilter,
      itemSort,
    });
  }, [mediaType, activeSelectedList, series, statusFilter, itemSort]);

  const selectedListMovies = useMemo<Movie[]>(() => {
    if (mediaType !== 'movie') return [];
    return buildSelectedListMovies({
      selectedList: activeSelectedList,
      movies,
      statusFilter,
      itemSort,
    });
  }, [mediaType, activeSelectedList, movies, statusFilter, itemSort]);

  const hasActiveSortOrFilter =
    statusFilter !== 'all' ||
    (activeSelectedList ? itemSort !== 'last_review_desc' : listSort !== 'recent');

  return {
    selectedList: activeSelectedList,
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
    clearItemSelection,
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
  };
}
