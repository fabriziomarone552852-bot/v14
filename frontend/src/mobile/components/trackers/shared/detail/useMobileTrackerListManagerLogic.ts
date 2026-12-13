// src/mobile/components/trackers/shared/detail/useMobileTrackerListManagerLogic.ts
import { useState, useEffect } from 'react';
import { useMediaLists } from '@/hooks/queries/useTrackersQueries';
import { useTrackersMutations } from '@/hooks/mutations/useTrackersMutations';
import { useBackHandler } from '@/utils/backButtonManager';
import { logger } from '@/utils/logger';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';

export type TrackerListPrivacy = 'private' | 'friends' | 'public';

interface UseMobileTrackerListManagerLogicProps {
  isOpen: boolean;
  onClose: () => void;
  seriesId?: number;
  movieId?: number;
  bookId?: number;
}

export function useMobileTrackerListManagerLogic({
  isOpen,
  onClose,
  seriesId,
  movieId,
  bookId,
}: UseMobileTrackerListManagerLogicProps) {
  const [newListName, setNewListName] = useState('');
  const [listPrivacy, setListPrivacy] = useState<TrackerListPrivacy>('private');
  const [isCreatingSectionOpen, setIsCreatingSectionOpen] = useState(false);
  const [isPrivacyModalOpen, setIsPrivacyModalOpen] = useState(false);
  const [selectedListIds, setSelectedListIds] = useState<number[]>([]);
  const [isSaving, setIsSaving] = useState(false);

  const { data: mediaLists = [] } = useMediaLists();
  const { createListAsync, addToList, removeFromList } = useTrackersMutations();

  useBackHandler(
    isOpen && !isSaving,
    () => {
      if (isCreatingSectionOpen) {
        setIsCreatingSectionOpen(false);
        setNewListName('');
        return true;
      }
      onClose();
      return true;
    },
    10
  );

  const isMatch = (it: { series_tmdb_id?: number | null; movie_tmdb_id?: number | null; book_id?: number | null }) =>
    Boolean(
      (seriesId && it.series_tmdb_id === seriesId) ||
        (movieId && it.movie_tmdb_id === movieId) ||
        (bookId && it.book_id === bookId)
    );

  const getItemPayload = () => {
    if (bookId) {
      return { book_id: bookId, media_type: 'book' as const };
    }
    if (movieId) {
      return { movie_tmdb_id: movieId, media_type: 'movie' as const };
    }
    return { series_tmdb_id: seriesId!, media_type: 'tv' as const };
  };

  useEffect(() => {
    if (isOpen && (seriesId || movieId || bookId) && mediaLists.length > 0) {
      const initialIds = mediaLists
        .filter((l) => l.items?.some(isMatch))
        .map((l) => l.id);
      setSelectedListIds(initialIds);
    }
  }, [isOpen, seriesId, movieId, bookId, mediaLists]);

  const handleToggleList = (listId: number) => {
    setSelectedListIds((prev) =>
      prev.includes(listId) ? prev.filter((id) => id !== listId) : [...prev, listId]
    );
  };

  const handleSaveAll = async () => {
    if (!seriesId && !movieId && !bookId) {
      onClose();
      return;
    }

    try {
      const trimmedName = newListName.trim();
      const targetPayload = getItemPayload();

      // Le modifiche su liste esistenti partono subito in modalità ottimistica (0ms)
      for (const list of mediaLists) {
        const wasInList = list.items?.some(isMatch);
        const isNowSelected = selectedListIds.includes(list.id);

        if (!wasInList && isNowSelected) {
          addToList({
            list_id: list.id,
            payload: targetPayload,
          });
        } else if (wasInList && !isNowSelected) {
          const item = list.items?.find(isMatch);
          if (item) {
            removeFromList({
              list_id: list.id,
              item_id: item.id,
            });
          }
        }
      }

      if (trimmedName) {
        setIsSaving(true);
        const newList = await createListAsync({
          name: trimmedName,
          visibility: listPrivacy,
        });
        if (newList?.id) {
          addToList({
            list_id: newList.id,
            payload: targetPayload,
          });
        }
      }

      setNewListName('');
      setIsCreatingSectionOpen(false);
      setIsPrivacyModalOpen(false);
      showTrackerToast('Liste aggiornate con successo', 'success');
      onClose();
    } catch (error) {
      logger.error('Errore durante il salvataggio delle liste:', error);
      showTrackerToast('Si è verificato un errore durante il salvataggio.', 'warning');
    } finally {
      setIsSaving(false);
    }
  };

  return {
    mediaLists,
    newListName,
    setNewListName,
    listPrivacy,
    setListPrivacy,
    isCreatingSectionOpen,
    setIsCreatingSectionOpen,
    isPrivacyModalOpen,
    setIsPrivacyModalOpen,
    selectedListIds,
    isSaving,
    handleToggleList,
    handleSaveAll,
  };
}
