// src/hooks/mutations/useMediaListAndPlatformMutations.ts
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import type { MediaList, MediaListItem, GenericSuccessResponse } from '@/types/trackers';

interface PlatformItem {
  id: number;
  name: string;
}

/**
 * Hook dedicato alle liste personali (Film/Serie TV) e alle piattaforme streaming personalizzate.
 */
export const useMediaListAndPlatformMutations = () => {
  const queryClient = useQueryClient();

  const createListMutation = useMutation({
    mutationFn: async (payload: { name: string; description?: string; visibility?: string }) => {
      return await api.post<MediaList>('/trackers/lists', payload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'lists'] });
    },
  });

  const addToListMutation = useMutation({
    mutationFn: async ({
      list_id,
      payload,
    }: {
      list_id: number;
      payload: {
        series_tmdb_id?: number;
        movie_tmdb_id?: number;
        media_type?: 'tv' | 'movie';
      };
    }) => {
      return await api.post<MediaListItem>(`/trackers/lists/${list_id}/items`, payload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'lists'] });
    },
  });

  const removeFromListMutation = useMutation({
    mutationFn: async ({ list_id, item_id }: { list_id: number; item_id: number }) => {
      return await api.delete<GenericSuccessResponse | void>(
        `/trackers/lists/${list_id}/items/${item_id}`
      );
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'lists'] });
    },
  });

  const updateListMutation = useMutation({
    mutationFn: async ({
      list_id,
      payload,
    }: {
      list_id: number;
      payload: { name?: string; description?: string; visibility?: string };
    }) => {
      return await api.patch<MediaList>(`/trackers/lists/${list_id}`, payload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'lists'] });
    },
  });

  const deleteListMutation = useMutation({
    mutationFn: async (list_id: number) => {
      await api.delete<GenericSuccessResponse | void>(`/trackers/lists/${list_id}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'lists'] });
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
      queryClient.invalidateQueries({ queryKey: ['trackers', 'platforms'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'series'] });
    },
  });

  const renamePlatformMutation = useMutation({
    mutationFn: async ({ platform_id, name }: { platform_id: number; name: string }) => {
      return await api.patch<GenericSuccessResponse | void>(`/trackers/platforms/${platform_id}`, {
        name,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'platforms'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'series'] });
    },
  });

  const deletePlatformMutation = useMutation({
    mutationFn: async (platform_id: number) => {
      return await api.delete<GenericSuccessResponse | void>(`/trackers/platforms/${platform_id}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'platforms'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'series'] });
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
