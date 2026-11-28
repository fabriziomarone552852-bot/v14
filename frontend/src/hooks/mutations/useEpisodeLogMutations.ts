// src/hooks/mutations/useEpisodeLogMutations.ts
import { useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import type {
  TVSeries,
  TMDBSeries,
  TMDBEpisode,
  UserEpisodeLog,
  GenericSuccessResponse,
} from '@/types/trackers';

export interface EpisodeLogMutationPayload {
  rating?: number | null;
  notes?: string;
  review_visibility?: string;
  watched_at?: string | null;
  viewing_platform_name?: string | null;
}

const syncUpdatedEpisodeToCaches = (
  queryClient: QueryClient,
  updatedEp: TMDBEpisode | null | undefined
): void => {
  if (updatedEp && updatedEp.id) {
    queryClient.setQueriesData<TMDBSeries>({ queryKey: ['trackers', 'series', 'detail'] }, (old) => {
      if (!old || !old.episodes) return old;
      return {
        ...old,
        episodes: old.episodes.map((ep) => (ep.id === updatedEp.id ? { ...ep, ...updatedEp } : ep)),
      };
    });

    queryClient.setQueriesData<TVSeries[]>({ queryKey: ['trackers', 'series'], exact: true }, (old) => {
      if (!Array.isArray(old)) return old;
      return old.map((s) => {
        if (!s.episodes || !s.episodes.some((ep) => ep.id === updatedEp.id)) return s;
        return {
          ...s,
          episodes: s.episodes.map((ep) => (ep.id === updatedEp.id ? { ...ep, ...updatedEp } : ep)),
        };
      });
    });
  }

  queryClient.invalidateQueries({ queryKey: ['trackers', 'series'] });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'series', 'detail'] });
};

/**
 * Hook dedicato alle recensioni/log e note dei singoli episodi.
 */
export const useEpisodeLogMutations = () => {
  const queryClient = useQueryClient();

  const addEpisodeLogMutation = useMutation({
    mutationFn: async ({
      episode_id,
      payload,
    }: {
      episode_id: number;
      payload: EpisodeLogMutationPayload;
    }) => {
      return await api.post<TMDBEpisode>(`/trackers/episodes/${episode_id}/logs`, payload);
    },
    onSuccess: (updatedEp) => {
      syncUpdatedEpisodeToCaches(queryClient, updatedEp);
    },
  });

  const updateEpisodeLogMutation = useMutation({
    mutationFn: async ({
      log_id,
      payload,
    }: {
      log_id: number;
      payload: EpisodeLogMutationPayload;
    }) => {
      return await api.patch<TMDBEpisode>(`/trackers/episodes/logs/${log_id}`, payload);
    },
    onSuccess: (updatedEp) => {
      syncUpdatedEpisodeToCaches(queryClient, updatedEp);
    },
  });

  const deleteEpisodeLogMutation = useMutation({
    mutationFn: async (log_id: number) => {
      return await api.delete<TMDBEpisode | GenericSuccessResponse | void>(
        `/trackers/episodes/logs/${log_id}`
      );
    },
    onSuccess: (response) => {
      const updatedEp =
        response && typeof response === 'object' && 'id' in response && 'logs' in response
          ? (response as TMDBEpisode)
          : null;
      syncUpdatedEpisodeToCaches(queryClient, updatedEp);
    },
  });

  const updateEpisodeNotesMutation = useMutation({
    mutationFn: async ({
      episode_id,
      payload,
    }: {
      episode_id: number;
      payload: { rating?: number; notes?: string; review_visibility?: string; watched_at?: string };
    }) => {
      return await api.patch<UserEpisodeLog>(`/trackers/episodes/${episode_id}`, payload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['trackers', 'series'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'series', 'detail'] });
    },
  });

  return {
    addEpisodeLog: addEpisodeLogMutation.mutate,
    isAddingEpisodeLog: addEpisodeLogMutation.isPending,
    updateEpisodeLog: updateEpisodeLogMutation.mutate,
    isUpdatingEpisodeLog: updateEpisodeLogMutation.isPending,
    deleteEpisodeLog: deleteEpisodeLogMutation.mutate,
    isDeletingEpisodeLog: deleteEpisodeLogMutation.isPending,
    updateEpisodeNotes: updateEpisodeNotesMutation.mutate,
    isUpdatingEpisodeNotes: updateEpisodeNotesMutation.isPending,
  };
};
