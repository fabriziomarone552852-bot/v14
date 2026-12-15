// src/hooks/mutations/useSeasonLogMutations.ts
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import type {
  TVSeries,
  TMDBSeries,
  UserSeasonLog,
  SeasonLogMutationPayload,
} from '@/types/trackers';
import { seriesKeys } from '@/hooks/queries/seriesKeys';

type SeasonCacheSnapshot = {
  previousDetailQueries: [readonly unknown[], TMDBSeries | null | undefined][];
};

const extractSeriesPayload = (
  response: { data?: TVSeries } | TVSeries | null | undefined
): TVSeries | null => {
  if (!response) return null;
  if ('data' in response && response.data) return response.data;
  if ('tmdb_id' in response) return response as TVSeries;
  return null;
};

export const useSeasonLogMutations = () => {
  const queryClient = useQueryClient();

  const snapshotDetailCaches = async (): Promise<SeasonCacheSnapshot> => {
    await queryClient.cancelQueries({ queryKey: seriesKeys.detailsRoot });
    const previousDetailQueries = queryClient.getQueriesData<TMDBSeries | null>({
      queryKey: seriesKeys.detailsRoot,
    });
    return { previousDetailQueries };
  };

  const restoreDetailCaches = (context?: SeasonCacheSnapshot) => {
    if (!context) return;
    context.previousDetailQueries.forEach(([key, data]) => queryClient.setQueryData(key, data));
  };

  const patchSeasonLogsInDetail = (
    updater: (logs: UserSeasonLog[], tmdbId?: number) => UserSeasonLog[],
    targetTmdbId?: number
  ) => {
    queryClient.setQueriesData<TMDBSeries | null>({ queryKey: seriesKeys.detailsRoot }, (old) => {
      if (!old) return old;
      if (targetTmdbId !== undefined && old.tmdb_id !== targetTmdbId) return old;
      return {
        ...old,
        season_logs: updater(old.season_logs || [], old.tmdb_id),
      };
    });
  };

  const applyServerSeriesResponse = (response: { data?: TVSeries } | TVSeries | null | undefined) => {
    const seriesData = extractSeriesPayload(response);
    if (!seriesData) return;

    queryClient.setQueryData<TMDBSeries | null>(seriesKeys.detail(seriesData.tmdb_id), (old) =>
      old ? { ...old, ...seriesData } : seriesData
    );
  };

  const addSeasonLogMutation = useMutation({
    mutationFn: async ({
      tmdb_id,
      season_number,
      payload,
    }: {
      tmdb_id: number;
      season_number: number;
      payload: SeasonLogMutationPayload;
    }) => {
      return await api.post<{ data?: TVSeries } | TVSeries>(
        `/trackers/series/${tmdb_id}/seasons/${season_number}/logs`,
        payload
      );
    },
    onMutate: async ({ tmdb_id, season_number, payload }) => {
      const snapshot = await snapshotDetailCaches();
      const nowIso = new Date().toISOString();
      const optimisticLog: UserSeasonLog = {
        id: -Date.now(),
        user_id: 0,
        series_tmdb_id: tmdb_id,
        season_number,
        rating: payload.rating ?? null,
        notes: payload.notes ?? null,
        review_visibility: payload.review_visibility || 'friends_only',
        watched_at: payload.watched_at ?? null,
        created_at: nowIso,
        updated_at: nowIso,
        comments: [],
      };
      patchSeasonLogsInDetail((logs) => [optimisticLog, ...logs], tmdb_id);
      return snapshot;
    },
    onError: (_err, _vars, context) => {
      restoreDetailCaches(context);
      showTrackerToast('Impossibile salvare la recensione della stagione. Riprova.', 'warning');
    },
    onSuccess: (response) => {
      applyServerSeriesResponse(response);
    },
    onSettled: (_res, _err, vars) => {
      void queryClient.invalidateQueries({ queryKey: seriesKeys.detail(vars.tmdb_id) });
    },
  });

  const updateSeasonLogMutation = useMutation({
    mutationFn: async ({
      log_id,
      payload,
    }: {
      log_id: number;
      payload: SeasonLogMutationPayload;
    }) => {
      return await api.patch<{ data?: TVSeries } | TVSeries>(
        `/trackers/series/season-logs/${log_id}`,
        payload
      );
    },
    onMutate: async ({ log_id, payload }) => {
      const snapshot = await snapshotDetailCaches();
      const nowIso = new Date().toISOString();
      patchSeasonLogsInDetail((logs) =>
        logs.map((l) =>
          l.id === log_id
            ? {
                ...l,
                rating: payload.rating !== undefined ? payload.rating : l.rating,
                notes: payload.notes !== undefined ? payload.notes : l.notes,
                review_visibility: payload.review_visibility ?? l.review_visibility,
                watched_at: payload.watched_at !== undefined ? payload.watched_at : l.watched_at,
                updated_at: nowIso,
              }
            : l
        )
      );
      return snapshot;
    },
    onError: (_err, _vars, context) => {
      restoreDetailCaches(context);
      showTrackerToast('Impossibile aggiornare la recensione della stagione. Riprova.', 'warning');
    },
    onSuccess: (response) => {
      applyServerSeriesResponse(response);
    },
    onSettled: (response) => {
      const seriesData = extractSeriesPayload(response);
      if (seriesData) {
        void queryClient.invalidateQueries({ queryKey: seriesKeys.detail(seriesData.tmdb_id) });
      } else {
        void queryClient.invalidateQueries({
          queryKey: seriesKeys.detailsRoot,
          refetchType: 'active',
        });
      }
    },
  });

  const deleteSeasonLogMutation = useMutation({
    mutationFn: async (log_id: number) => {
      return await api.delete<{ data?: TVSeries } | TVSeries>(
        `/trackers/series/season-logs/${log_id}`
      );
    },
    onMutate: async (log_id) => {
      const snapshot = await snapshotDetailCaches();
      patchSeasonLogsInDetail((logs) => logs.filter((l) => l.id !== log_id));
      return snapshot;
    },
    onError: (_err, _vars, context) => {
      restoreDetailCaches(context);
      showTrackerToast('Impossibile eliminare la recensione della stagione. Riprova.', 'warning');
    },
    onSuccess: (response) => {
      applyServerSeriesResponse(response);
    },
    onSettled: (response) => {
      const seriesData = extractSeriesPayload(response);
      if (seriesData) {
        void queryClient.invalidateQueries({ queryKey: seriesKeys.detail(seriesData.tmdb_id) });
      } else {
        void queryClient.invalidateQueries({
          queryKey: seriesKeys.detailsRoot,
          refetchType: 'active',
        });
      }
    },
  });

  return {
    addSeasonLog: addSeasonLogMutation.mutate,
    isAddingSeasonLog: addSeasonLogMutation.isPending,
    updateSeasonLog: updateSeasonLogMutation.mutate,
    isUpdatingSeasonLog: updateSeasonLogMutation.isPending,
    deleteSeasonLog: deleteSeasonLogMutation.mutate,
    isDeletingSeasonLog: deleteSeasonLogMutation.isPending,
  };
};
