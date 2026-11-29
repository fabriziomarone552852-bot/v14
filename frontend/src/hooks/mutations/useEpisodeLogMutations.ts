// src/hooks/mutations/useEpisodeLogMutations.ts
import { useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import type {
  TVSeries,
  TMDBSeries,
  TMDBEpisode,
  UserEpisodeLog,
  UpcomingEpisode,
  GenericSuccessResponse,
} from '@/types/trackers';
import { computeSeriesStatusFromEpisodes, getRegularEpisodes } from '@/utils/seriesStatusUtils';

export interface EpisodeLogMutationPayload {
  rating?: number | null;
  notes?: string;
  review_visibility?: string;
  watched_at?: string | null;
  viewing_platform_name?: string | null;
}

interface AddEpisodeLogOptimisticContext {
  previousSeriesQueries: [readonly unknown[], TVSeries[] | undefined][];
  previousDetailQueries: [readonly unknown[], TMDBSeries | undefined][];
  previousUpcomingQueries: [readonly unknown[], UpcomingEpisode[] | undefined][];
}

const BARE_ISO_DATE_REGEX = /^\d{4}-\d{2}-\d{2}$/;

const normalizeOptimisticWatchedAt = (raw?: string | null): string | null => {
  if (!raw) return null;
  if (BARE_ISO_DATE_REGEX.test(raw)) {
    return `${raw}T00:00:00.000Z`;
  }
  return raw;
};

const appendOptimisticLogToEpisode = (
  ep: TMDBEpisode,
  payload: EpisodeLogMutationPayload
): TMDBEpisode => {
  const optimisticLog: UserEpisodeLog = {
    id: -Date.now(),
    user_id: 0,
    episode_id: ep.id,
    rating: payload.rating ?? null,
    notes: payload.notes || null,
    review_visibility: payload.review_visibility || 'friends_only',
    viewing_platform_name: payload.viewing_platform_name ?? null,
    watched_at: normalizeOptimisticWatchedAt(payload.watched_at),
    comments: [],
    created_at: new Date().toISOString(),
  };
  const nextCount = (ep.watch_count || 0) + 1;
  return {
    ...ep,
    watch_count: nextCount,
    is_watched: true,
    logs: [optimisticLog, ...(ep.logs || [])],
  };
};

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
        const updatedEpisodes = s.episodes.map((ep) =>
          ep.id === updatedEp.id ? { ...ep, ...updatedEp } : ep
        );
        const nextStatus =
          s.status === 'dropped' || getRegularEpisodes(updatedEpisodes).length === 0
            ? s.status
            : computeSeriesStatusFromEpisodes(updatedEpisodes);
        return {
          ...s,
          status: nextStatus,
          episodes: updatedEpisodes,
        };
      });
    });

    const isWatchedNow = (updatedEp.watch_count || 0) > 0;
    queryClient.setQueriesData<UpcomingEpisode[]>({ queryKey: ['trackers', 'upcoming'] }, (old) => {
      if (!Array.isArray(old)) return old;
      return old.map((ep) =>
        ep.episode_id === updatedEp.id ? { ...ep, is_watched: isWatchedNow } : ep
      );
    });
  }

  queryClient.invalidateQueries({ queryKey: ['trackers', 'series'] });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'series', 'detail'] });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'series', 'stats'] });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'series', 'full-stats'] });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'upcoming'] });
};

/**
 * Hook dedicato alle recensioni/log e note dei singoli episodi (con 0ms Optimistic UI su creazione log).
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
    onMutate: ({ episode_id, payload }): AddEpisodeLogOptimisticContext => {
      const previousSeriesQueries = queryClient.getQueriesData<TVSeries[]>({
        queryKey: ['trackers', 'series'],
        exact: true,
      });
      const previousDetailQueries = queryClient.getQueriesData<TMDBSeries>({
        queryKey: ['trackers', 'series', 'detail'],
      });
      const previousUpcomingQueries = queryClient.getQueriesData<UpcomingEpisode[]>({
        queryKey: ['trackers', 'upcoming'],
      });

      queryClient.setQueriesData<TMDBSeries>(
        { queryKey: ['trackers', 'series', 'detail'] },
        (old) => {
          if (!old?.episodes?.some((ep) => ep.id === episode_id)) return old;
          return {
            ...old,
            episodes: old.episodes.map((ep) =>
              ep.id === episode_id ? appendOptimisticLogToEpisode(ep, payload) : ep
            ),
          };
        }
      );

      queryClient.setQueriesData<TVSeries[]>(
        { queryKey: ['trackers', 'series'], exact: true },
        (old) => {
          if (!Array.isArray(old)) return old;
          return old.map((s) => {
            if (!s.episodes?.some((ep) => ep.id === episode_id)) return s;
            const updatedEpisodes = s.episodes.map((ep) =>
              ep.id === episode_id ? appendOptimisticLogToEpisode(ep, payload) : ep
            );
            const nextStatus =
              s.status === 'dropped' || getRegularEpisodes(updatedEpisodes).length === 0
                ? s.status
                : computeSeriesStatusFromEpisodes(updatedEpisodes);
            return {
              ...s,
              status: nextStatus,
              episodes: updatedEpisodes,
            };
          });
        }
      );

      queryClient.setQueriesData<UpcomingEpisode[]>(
        { queryKey: ['trackers', 'upcoming'] },
        (old) => {
          if (!Array.isArray(old)) return old;
          return old.map((ep) =>
            ep.episode_id === episode_id ? { ...ep, is_watched: true } : ep
          );
        }
      );

      void queryClient.cancelQueries({ queryKey: ['trackers', 'series'], exact: true });
      void queryClient.cancelQueries({ queryKey: ['trackers', 'series', 'detail'] });
      void queryClient.cancelQueries({ queryKey: ['trackers', 'upcoming'] });

      return { previousSeriesQueries, previousDetailQueries, previousUpcomingQueries };
    },
    onSuccess: (updatedEp) => {
      syncUpdatedEpisodeToCaches(queryClient, updatedEp);
    },
    onError: (_err, _vars, context) => {
      context?.previousSeriesQueries.forEach(([key, data]) => queryClient.setQueryData(key, data));
      context?.previousDetailQueries.forEach(([key, data]) => queryClient.setQueryData(key, data));
      context?.previousUpcomingQueries.forEach(([key, data]) =>
        queryClient.setQueryData(key, data)
      );
      showTrackerToast("Impossibile salvare la visione dell'episodio", 'warning');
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
