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
}

export function useMobileTrackerListManagerLogic({
  isOpen,
  onClose,
  seriesId,
  movieId,
}: UseMobileTrackerListManagerLogicProps) {
  const [newListName, setNewListName] = useState('');
  const [listPrivacy, setListPrivacy] = useState<TrackerListPrivacy>('private');
  const [isCreatingSectionOpen, setIsCreatingSectionOpen] = useState(false);
  const [isPrivacyModalOpen, setIsPrivacyModalOpen] = useState(false);
  const [selectedListIds, setSelectedListIds] = useState<number[]>([]);
  const [isSaving, setIsSaving] = useState(false);

  const { data: mediaLists = [] } = useMediaLists();
  const { createListAsync, addToListAsync, removeFromListAsync } = useTrackersMutations();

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

  const isMatch = (it: { series_tmdb_id?: number | null; movie_tmdb_id?: number | null }) =>
    Boolean(
      (seriesId && it.series_tmdb_id === seriesId) ||
        (movieId && it.movie_tmdb_id === movieId)
    );

  const getItemPayload = () => {
    if (movieId) {
      return { movie_tmdb_id: movieId, media_type: 'movie' as const };
    }
    return { series_tmdb_id: seriesId!, media_type: 'tv' as const };
  };

  useEffect(() => {
    if (isOpen && (seriesId || movieId) && mediaLists.length > 0) {
      const initialIds = mediaLists
        .filter((l) => l.items?.some(isMatch))
        .map((l) => l.id);
      setSelectedListIds(initialIds);
    }
  }, [isOpen, seriesId, movieId, mediaLists]);

  const handleToggleList = (listId: number) => {
    setSelectedListIds((prev) =>
      prev.includes(listId) ? prev.filter((id) => id !== listId) : [...prev, listId]
    );
  };

  const handleSaveAll = async () => {
    if (!seriesId && !movieId) {
      onClose();
      return;
    }

    try {
      setIsSaving(true);
      const promises: Promise<unknown>[] = [];

      const trimmedName = newListName.trim();
      if (trimmedName) {
        const newList = await createListAsync({
          name: trimmedName,
          visibility: listPrivacy,
        });
        if (newList?.id) {
          promises.push(
            addToListAsync({
              list_id: newList.id,
              payload: getItemPayload(),
            })
          );
        }
      }

      for (const list of mediaLists) {
        const wasInList = list.items?.some(isMatch);
        const isNowSelected = selectedListIds.includes(list.id);

        if (!wasInList && isNowSelected) {
          promises.push(
            addToListAsync({
              list_id: list.id,
              payload: getItemPayload(),
            })
          );
        } else if (wasInList && !isNowSelected) {
          const item = list.items?.find(isMatch);
          if (item) {
            promises.push(
              removeFromListAsync({
                list_id: list.id,
                item_id: item.id,
              })
            );
          }
        }
      }

      if (promises.length > 0) {
        await Promise.all(promises);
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
