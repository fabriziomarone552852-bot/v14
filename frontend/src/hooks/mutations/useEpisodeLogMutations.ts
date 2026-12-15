// src/hooks/mutations/useEpisodeLogMutations.ts
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import type { EpisodeMutationResponse } from '@/types/trackers';
import {
  EPISODE_WATCH_MUTATION_KEY,
  applyCanonicalEpisodeMutationSuccess,
  beginSeriesEpisodeMutation,
  enqueueSeriesEpisodeRequest,
  resolveSeriesTmdbIdFromCaches,
  rollbackSeriesEpisodeMutation,
  type SeriesEpisodeMutationContext,
} from './seriesCacheUpdates';

export interface EpisodeLogMutationPayload {
  rating?: number | null;
  notes?: string;
  review_visibility?: string;
  watched_at?: string | null;
  viewing_platform_name?: string | null;
}

export interface AddEpisodeLogVariables {
  episode_id: number;
  seriesTmdbId?: number;
  payload: EpisodeLogMutationPayload;
}

export interface UpdateEpisodeLogVariables {
  log_id: number;
  seriesTmdbId?: number;
  payload: EpisodeLogMutationPayload;
}

export type DeleteEpisodeLogVariables =
  | number
  | {
      log_id: number;
      seriesTmdbId?: number;
    };

/**
 * Hook dedicato alle recensioni/log e note dei singoli episodi (0ms Optimistic UI + coda FIFO per serie).
 */
export const useEpisodeLogMutations = () => {
  const queryClient = useQueryClient();

  const addEpisodeLogMutation = useMutation<
    EpisodeMutationResponse | null,
    Error,
    AddEpisodeLogVariables,
    SeriesEpisodeMutationContext
  >({
    mutationKey: EPISODE_WATCH_MUTATION_KEY,
    mutationFn: async ({ episode_id, seriesTmdbId, payload }) => {
      const resolvedTmdbId = resolveSeriesTmdbIdFromCaches(queryClient, {
        seriesTmdbId,
        episodeId: episode_id,
      });
      return await enqueueSeriesEpisodeRequest(resolvedTmdbId, () =>
        api.post<EpisodeMutationResponse>(`/trackers/episodes/${episode_id}/logs`, payload)
      );
    },
    onMutate: ({ episode_id, seriesTmdbId, payload }) =>
      beginSeriesEpisodeMutation(queryClient, {
        seriesTmdbId,
        episodeId: episode_id,
        kind: 'watch',
        watchedAt: payload.watched_at,
        rating: payload.rating,
        notes: payload.notes,
        reviewVisibility: payload.review_visibility,
        viewingPlatformName: payload.viewing_platform_name,
      }),
    onSuccess: (response, _vars, context) => {
      applyCanonicalEpisodeMutationSuccess(queryClient, context, response);
    },
    onError: (_err, _vars, context) => {
      rollbackSeriesEpisodeMutation(queryClient, context);
      showTrackerToast("Impossibile salvare la visione dell'episodio", 'warning');
    },
  });

  const updateEpisodeLogMutation = useMutation<
    EpisodeMutationResponse | null,
    Error,
    UpdateEpisodeLogVariables
  >({
    mutationKey: EPISODE_WATCH_MUTATION_KEY,
    mutationFn: async ({ log_id, seriesTmdbId, payload }) => {
      const resolvedTmdbId = resolveSeriesTmdbIdFromCaches(queryClient, {
        seriesTmdbId,
        logId: log_id,
      });
      return await enqueueSeriesEpisodeRequest(resolvedTmdbId, () =>
        api.patch<EpisodeMutationResponse>(`/trackers/episodes/logs/${log_id}`, payload)
      );
    },
    onSuccess: (response) => {
      applyCanonicalEpisodeMutationSuccess(queryClient, undefined, response);
    },
    onError: () => {
      showTrackerToast("Impossibile aggiornare la recensione dell'episodio", 'warning');
    },
  });

  const deleteEpisodeLogMutation = useMutation<
    EpisodeMutationResponse | null,
    Error,
    DeleteEpisodeLogVariables,
    SeriesEpisodeMutationContext
  >({
    mutationKey: EPISODE_WATCH_MUTATION_KEY,
    mutationFn: async (vars) => {
      const logId = typeof vars === 'number' ? vars : vars.log_id;
      const explicitTmdbId = typeof vars === 'number' ? undefined : vars.seriesTmdbId;
      const resolvedTmdbId = resolveSeriesTmdbIdFromCaches(queryClient, {
        seriesTmdbId: explicitTmdbId,
        logId,
      });
      return await enqueueSeriesEpisodeRequest(resolvedTmdbId, () =>
        api.delete<EpisodeMutationResponse>(`/trackers/episodes/logs/${logId}`)
      );
    },
    onMutate: (vars) => {
      const logId = typeof vars === 'number' ? vars : vars.log_id;
      const explicitTmdbId = typeof vars === 'number' ? undefined : vars.seriesTmdbId;
      return beginSeriesEpisodeMutation(queryClient, {
        seriesTmdbId: explicitTmdbId,
        logId,
        kind: 'unwatch',
      });
    },
    onSuccess: (response, _vars, context) => {
      applyCanonicalEpisodeMutationSuccess(queryClient, context, response);
    },
    onError: (_err, _vars, context) => {
      rollbackSeriesEpisodeMutation(queryClient, context);
      showTrackerToast("Impossibile eliminare la visione dell'episodio", 'warning');
    },
  });

  const updateEpisodeNotesMutation = useMutation<
    EpisodeMutationResponse | null,
    Error,
    {
      episode_id: number;
      seriesTmdbId?: number;
      payload: { rating?: number; notes?: string; review_visibility?: string; watched_at?: string };
    }
  >({
    mutationKey: EPISODE_WATCH_MUTATION_KEY,
    mutationFn: async ({ episode_id, seriesTmdbId, payload }) => {
      const resolvedTmdbId = resolveSeriesTmdbIdFromCaches(queryClient, {
        seriesTmdbId,
        episodeId: episode_id,
      });
      return await enqueueSeriesEpisodeRequest(resolvedTmdbId, () =>
        api.patch<EpisodeMutationResponse>(`/trackers/episodes/${episode_id}`, payload)
      );
    },
    onSuccess: (response) => {
      applyCanonicalEpisodeMutationSuccess(queryClient, undefined, response);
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
