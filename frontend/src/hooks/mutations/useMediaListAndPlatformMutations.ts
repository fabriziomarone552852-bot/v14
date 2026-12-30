// src/hooks/mutations/useMediaListAndPlatformMutations.ts
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { seriesKeys } from '@/hooks/queries/seriesKeys';
import type { MediaList, MediaListItem, GenericSuccessResponse } from '@/types/trackers';

interface PlatformItem {
  id: number;
  name: string;
}

interface AddToListVariables {
  list_id: number;
  payload: {
    series_tmdb_id?: number;
    movie_tmdb_id?: number;
    book_id?: number;
    book_work_id?: number;
    media_type?: 'tv' | 'movie' | 'book';
  };
}

interface RemoveFromListVariables {
  list_id: number;
  item_id: number;
}

interface UpdateListVariables {
  list_id: number;
  payload: { name?: string; description?: string; visibility?: string };
}

const LISTS_QUERY_KEY = ['trackers', 'lists'] as const;

// Contatore condiviso per evitare che un invalidateQueries intermedio sovrascriva rimozioni/aggiunte consecutive in volo
let activeListMutationsCount = 0;

/**
 * Hook dedicato alle liste personali (Film/Serie TV) e alle piattaforme streaming personalizzate.
 */
export const useMediaListAndPlatformMutations = () => {
  const queryClient = useQueryClient();

  const beginOptimisticListMutation = () => {
    activeListMutationsCount += 1;
    void queryClient.cancelQueries({ queryKey: LISTS_QUERY_KEY });
  };

  const settleOptimisticListMutation = () => {
    activeListMutationsCount = Math.max(0, activeListMutationsCount - 1);
    if (activeListMutationsCount === 0) {
      queryClient.invalidateQueries({ queryKey: LISTS_QUERY_KEY });
    }
  };

  const createListMutation = useMutation({
    mutationFn: async (payload: { name: string; description?: string; visibility?: string }) => {
      return await api.post<MediaList>('/trackers/lists', payload);
    },
    onSuccess: (createdList) => {
      if (createdList) {
        queryClient.setQueryData<MediaList[]>(LISTS_QUERY_KEY, (old) => {
          if (!old) return [createdList];
          if (old.some((l) => l.id === createdList.id)) return old;
          return [createdList, ...old];
        });
      }
      queryClient.invalidateQueries({ queryKey: LISTS_QUERY_KEY });
    },
  });

  const addToListMutation = useMutation({
    mutationFn: async ({ list_id, payload }: AddToListVariables) => {
      return await api.post<MediaListItem>(`/trackers/lists/${list_id}/items`, payload);
    },
    onMutate: ({ list_id, payload }) => {
      beginOptimisticListMutation();
      const tempItemId = -Date.now() - Math.floor(Math.random() * 1000);
      const optimisticItem: MediaListItem = {
        id: tempItemId,
        list_id,
        series_tmdb_id: payload.series_tmdb_id ?? null,
        movie_tmdb_id: payload.movie_tmdb_id ?? null,
        book_id: payload.book_id ?? null,
        book_work_id: payload.book_work_id ?? null,
        media_type:
          payload.media_type ??
          (payload.book_work_id || payload.book_id ? 'book' : payload.movie_tmdb_id ? 'movie' : 'tv'),
        sort_order: 0,
        added_at: new Date().toISOString(),
      };

      let addedOptimistically = false;
      queryClient.setQueryData<MediaList[]>(LISTS_QUERY_KEY, (old) => {
        if (!old) return old;
        return old.map((list) => {
          if (list.id !== list_id) return list;
          const alreadyExists = (list.items || []).some(
            (it) =>
              (payload.series_tmdb_id && it.series_tmdb_id === payload.series_tmdb_id) ||
              (payload.movie_tmdb_id && it.movie_tmdb_id === payload.movie_tmdb_id) ||
              (payload.book_work_id && (it.book_work_id === payload.book_work_id || it.book_id === payload.book_work_id)) ||
              (payload.book_id && it.book_id === payload.book_id)
          );
          if (alreadyExists) return list;
          addedOptimistically = true;
          return {
            ...list,
            items: [...(list.items || []), optimisticItem],
          };
        });
      });

      return { list_id, tempItemId, addedOptimistically };
    },
    onSuccess: (createdItem, { list_id }, context) => {
      if (!createdItem) return;
      queryClient.setQueryData<MediaList[]>(LISTS_QUERY_KEY, (old) => {
        if (!old) return old;
        return old.map((list) => {
          if (list.id !== list_id) return list;
          const items = list.items || [];
          const hasTemp = context?.tempItemId && items.some((it) => it.id === context.tempItemId);
          if (hasTemp) {
            return {
              ...list,
              items: items.map((it) => (it.id === context.tempItemId ? createdItem : it)),
            };
          }
          if (items.some((it) => it.id === createdItem.id)) return list;
          return { ...list, items: [...items, createdItem] };
        });
      });
    },
    onError: (_err, { list_id }, context) => {
      if (context?.addedOptimistically) {
        queryClient.setQueryData<MediaList[]>(LISTS_QUERY_KEY, (old) => {
          if (!old) return old;
          return old.map((list) =>
            list.id === list_id
              ? { ...list, items: (list.items || []).filter((it) => it.id !== context.tempItemId) }
              : list
          );
        });
      }
      showTrackerToast('Impossibile aggiungere l\'elemento alla lista', 'warning');
    },
    onSettled: () => {
      settleOptimisticListMutation();
    },
  });

  const removeFromListMutation = useMutation({
    mutationFn: async ({ list_id, item_id }: RemoveFromListVariables) => {
      return await api.delete<GenericSuccessResponse | void>(
        `/trackers/lists/${list_id}/items/${item_id}`
      );
    },
    onMutate: ({ list_id, item_id }) => {
      beginOptimisticListMutation();
      const currentLists = queryClient.getQueryData<MediaList[]>(LISTS_QUERY_KEY);
      const removedItem =
        currentLists
          ?.find((list) => list.id === list_id)
          ?.items?.find((it) => it.id === item_id) ?? null;

      queryClient.setQueryData<MediaList[]>(LISTS_QUERY_KEY, (old) => {
        if (!old) return old;
        return old.map((list) =>
          list.id === list_id
            ? { ...list, items: (list.items || []).filter((it) => it.id !== item_id) }
            : list
        );
      });

      return { list_id, removedItem };
    },
    onError: (_err, { list_id }, context) => {
      const itemToRestore = context?.removedItem;
      if (itemToRestore) {
        queryClient.setQueryData<MediaList[]>(LISTS_QUERY_KEY, (old) => {
          if (!old) return old;
          return old.map((list) => {
            if (list.id !== list_id) return list;
            const exists = (list.items || []).some((it) => it.id === itemToRestore.id);
            if (exists) return list;
            return {
              ...list,
              items: [...(list.items || []), itemToRestore],
            };
          });
        });
      }
      showTrackerToast('Impossibile rimuovere l\'elemento dalla lista', 'warning');
    },
    onSettled: () => {
      settleOptimisticListMutation();
    },
  });

  const updateListMutation = useMutation({
    mutationFn: async ({ list_id, payload }: UpdateListVariables) => {
      return await api.patch<MediaList>(`/trackers/lists/${list_id}`, payload);
    },
    onMutate: ({ list_id, payload }) => {
      beginOptimisticListMutation();
      const currentLists = queryClient.getQueryData<MediaList[]>(LISTS_QUERY_KEY);
      const targetList = currentLists?.find((list) => list.id === list_id);
      const previousFields = targetList
        ? {
            name: targetList.name,
            description: targetList.description,
            visibility: targetList.visibility,
          }
        : null;

      queryClient.setQueryData<MediaList[]>(LISTS_QUERY_KEY, (old) => {
        if (!old) return old;
        return old.map((list) => {
          if (list.id !== list_id) return list;
          return {
            ...list,
            name: payload.name ?? list.name,
            description: payload.description !== undefined ? payload.description : list.description,
            visibility: payload.visibility ?? list.visibility,
          };
        });
      });

      return { list_id, previousFields };
    },
    onError: (_err, { list_id }, context) => {
      const prevFields = context?.previousFields;
      if (prevFields) {
        queryClient.setQueryData<MediaList[]>(LISTS_QUERY_KEY, (old) => {
          if (!old) return old;
          return old.map((list) =>
            list.id === list_id ? { ...list, ...prevFields } : list
          );
        });
      }
      showTrackerToast('Impossibile aggiornare la lista', 'warning');
    },
    onSettled: () => {
      settleOptimisticListMutation();
    },
  });

  const deleteListMutation = useMutation({
    mutationFn: async (list_id: number) => {
      await api.delete<GenericSuccessResponse | void>(`/trackers/lists/${list_id}`);
    },
    onMutate: (list_id) => {
      beginOptimisticListMutation();
      const currentLists = queryClient.getQueryData<MediaList[]>(LISTS_QUERY_KEY);
      const deletedIndex = currentLists?.findIndex((l) => l.id === list_id) ?? -1;
      const deletedList =
        deletedIndex >= 0 && currentLists ? currentLists[deletedIndex] : null;

      queryClient.setQueryData<MediaList[]>(LISTS_QUERY_KEY, (old) => {
        if (!old) return old;
        return old.filter((l) => l.id !== list_id);
      });

      return { deletedList, deletedIndex };
    },
    onError: (_err, _listId, context) => {
      const listToRestore = context?.deletedList;
      if (listToRestore) {
        queryClient.setQueryData<MediaList[]>(LISTS_QUERY_KEY, (old) => {
          if (!old) return [listToRestore];
          if (old.some((l) => l.id === listToRestore.id)) return old;
          const next = [...old];
          const insertIdx =
            context.deletedIndex >= 0 && context.deletedIndex <= next.length
              ? context.deletedIndex
              : next.length;
          next.splice(insertIdx, 0, listToRestore);
          return next;
        });
      }
      showTrackerToast('Impossibile eliminare la lista', 'warning');
    },
    onSettled: () => {
      settleOptimisticListMutation();
    },
  });

  const createPlatformMutation = useMutation({
    mutationFn: async (name: string) => {
      return await api.post<PlatformItem>('/trackers/platforms', { name });
    },
    onMutate: async (name: string) => {
      await queryClient.cancelQueries({ queryKey: ['trackers', 'platforms'] });
      const previousPlatforms = queryClient.getQueryData<PlatformItem[]>(['trackers', 'platforms']);
      if (previousPlatforms) {
        queryClient.setQueryData<PlatformItem[]>(['trackers', 'platforms'], (old) => {
          if (!old) return [{ id: Date.now(), name }];
          if (old.some((p) => p.name.toLowerCase() === name.toLowerCase())) return old;
          return [...old, { id: Date.now(), name }];
        });
      }
      return { previousPlatforms };
    },
    onError: (_err, _name, context) => {
      if (context?.previousPlatforms) {
        queryClient.setQueryData(['trackers', 'platforms'], context.previousPlatforms);
      }
      showTrackerToast('Impossibile salvare la nuova piattaforma', 'warning');
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ['trackers', 'platforms'] });
      void queryClient.invalidateQueries({ queryKey: seriesKeys.summary() });
    },
  });

  const renamePlatformMutation = useMutation({
    mutationFn: async ({ platform_id, name }: { platform_id: number; name: string }) => {
      return await api.patch<GenericSuccessResponse | void>(`/trackers/platforms/${platform_id}`, {
        name,
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['trackers', 'platforms'] });
      void queryClient.invalidateQueries({ queryKey: seriesKeys.summary() });
      void queryClient.invalidateQueries({
        queryKey: seriesKeys.detailsRoot,
        refetchType: 'active',
      });
    },
  });

  const deletePlatformMutation = useMutation({
    mutationFn: async (platform_id: number) => {
      return await api.delete<GenericSuccessResponse | void>(`/trackers/platforms/${platform_id}`);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['trackers', 'platforms'] });
      void queryClient.invalidateQueries({ queryKey: seriesKeys.summary() });
      void queryClient.invalidateQueries({
        queryKey: seriesKeys.detailsRoot,
        refetchType: 'active',
      });
    },
  });

  return {
    createList: createListMutation.mutate,
    createListAsync: createListMutation.mutateAsync,
    isCreatingList: createListMutation.isPending,
    updateList: updateListMutation.mutate,
    updateListAsync: updateListMutation.mutateAsync,
    isUpdatingList: updateListMutation.isPending,
    deleteList: deleteListMutation.mutate,
    deleteListAsync: deleteListMutation.mutateAsync,
    isDeletingList: deleteListMutation.isPending,
    addToList: addToListMutation.mutate,
    addToListAsync: addToListMutation.mutateAsync,
    isAddingToList: addToListMutation.isPending,
    removeFromList: removeFromListMutation.mutate,
    removeFromListAsync: removeFromListMutation.mutateAsync,
    isRemovingFromList: removeFromListMutation.isPending,
    createPlatform: createPlatformMutation.mutate,
    createPlatformAsync: createPlatformMutation.mutateAsync,
    renamePlatform: renamePlatformMutation.mutate,
    deletePlatform: deletePlatformMutation.mutate,
  };
};
