// src/hooks/mutations/episodeWatchCacheUtils.ts
import type { QueryClient } from '@tanstack/react-query';
import type {
  TVSeries,
  TMDBSeries,
  TMDBEpisode,
  UserEpisodeLog,
} from '@/types/trackers';
import { computeSeriesStatusFromEpisodes, getRegularEpisodes } from '@/utils/seriesStatusUtils';

export const EPISODE_WATCH_MUTATION_KEY = ['trackers', 'episodeWatch'] as const;

export interface EpisodeWatchDelta {
  episode_id: number;
  watched: boolean;
  is_historic?: boolean;
}

export interface EpisodeSnapshot {
  watch_count?: number;
  is_watched?: boolean;
  logs?: UserEpisodeLog[];
}

export interface EpisodeWatchContext {
  previousByEpisode: Map<number, EpisodeSnapshot>;
}

export interface MarkAllContext {
  previousSeriesQueries: [readonly unknown[], TVSeries[] | undefined][];
  previousDetailQueries: [readonly unknown[], TMDBSeries | undefined][];
}

let tempLogCounter = 0;

const buildOptimisticLog = (episodeId: number, isHistoric: boolean, nowIso: string): UserEpisodeLog => {
  tempLogCounter = (tempLogCounter + 1) % 10000;
  return {
    id: -(Date.now() * 10000 + tempLogCounter),
    user_id: 0,
    episode_id: episodeId,
    rating: null,
    notes: null,
    review_visibility: 'friends_only',
    watched_at: isHistoric ? null : nowIso,
    comments: [],
    created_at: nowIso,
  };
};

export const applyDeltasToEpisode = (
  ep: TMDBEpisode,
  deltas: EpisodeWatchDelta[],
  nowIso: string
): TMDBEpisode => {
  let nextCount = ep.watch_count || 0;
  let updatedLogs = ep.logs ? [...ep.logs] : [];

  for (const delta of deltas) {
    if (delta.watched) {
      nextCount += 1;
      updatedLogs = [buildOptimisticLog(ep.id, Boolean(delta.is_historic), nowIso), ...updatedLogs];
    } else {
      nextCount = Math.max(0, nextCount - 1);
      updatedLogs = updatedLogs.slice(1);
    }
  }

  return {
    ...ep,
    watch_count: nextCount,
    is_watched: nextCount > 0,
    logs: updatedLogs,
  };
};

/**
 * Aggiorna in modo sincrono (0ms) le cache di dettaglio serie e catalogo
 * salvando lo stato precedente per ciascun episodio toccato, così un eventuale
 * rollback non sovrascrive altre mutazioni parallele su episodi diversi.
 */
export const applyEpisodesDeltaSynchronously = (
  queryClient: QueryClient,
  items: EpisodeWatchDelta[]
): Map<number, EpisodeSnapshot> => {
  const deltasByEpisode = new Map<number, EpisodeWatchDelta[]>();
  for (const item of items) {
    const existing = deltasByEpisode.get(item.episode_id);
    if (existing) {
      existing.push(item);
    } else {
      deltasByEpisode.set(item.episode_id, [item]);
    }
  }

  const previousByEpisode = new Map<number, EpisodeSnapshot>();
  const nowIso = new Date().toISOString();

  const captureSnapshot = (ep: TMDBEpisode) => {
    if (!previousByEpisode.has(ep.id)) {
      previousByEpisode.set(ep.id, {
        watch_count: ep.watch_count,
        is_watched: ep.is_watched,
        logs: ep.logs,
      });
    }
  };

  queryClient.setQueriesData<TMDBSeries>({ queryKey: ['trackers', 'series', 'detail'] }, (old) => {
    if (!old || !old.episodes) return old;
    let changed = false;
    const updatedEpisodes = old.episodes.map((ep) => {
      const deltas = deltasByEpisode.get(ep.id);
      if (!deltas) return ep;
      changed = true;
      captureSnapshot(ep);
      return applyDeltasToEpisode(ep, deltas, nowIso);
    });
    return changed ? { ...old, episodes: updatedEpisodes } : old;
  });

  queryClient.setQueriesData<TVSeries[]>({ queryKey: ['trackers', 'series'], exact: true }, (old) => {
    if (!Array.isArray(old)) return old;
    let listChanged = false;
    const updatedList = old.map((s) => {
      if (!s.episodes || !s.episodes.some((ep) => deltasByEpisode.has(ep.id))) return s;
      listChanged = true;
      const updatedEpisodes = s.episodes.map((ep) => {
        const deltas = deltasByEpisode.get(ep.id);
        if (!deltas) return ep;
        captureSnapshot(ep);
        return applyDeltasToEpisode(ep, deltas, nowIso);
      });
      const nextStatus =
        s.status === 'dropped' || getRegularEpisodes(updatedEpisodes).length === 0
          ? s.status
          : computeSeriesStatusFromEpisodes(updatedEpisodes);
      return { ...s, status: nextStatus, episodes: updatedEpisodes };
    });
    return listChanged ? updatedList : old;
  });

  void queryClient.cancelQueries({ queryKey: ['trackers', 'series'], exact: true });
  void queryClient.cancelQueries({ queryKey: ['trackers', 'series', 'detail'] });
  void queryClient.cancelQueries({ queryKey: ['trackers', 'upcoming'] });

  return previousByEpisode;
};

export const rollbackEpisodesFromSnapshot = (
  queryClient: QueryClient,
  previousByEpisode: Map<number, EpisodeSnapshot>,
  targetEpisodeIds?: Set<number>
): void => {
  if (previousByEpisode.size === 0) return;

  const shouldRestore = (epId: number) =>
    previousByEpisode.has(epId) && (!targetEpisodeIds || targetEpisodeIds.has(epId));

  queryClient.setQueriesData<TMDBSeries>({ queryKey: ['trackers', 'series', 'detail'] }, (old) => {
    if (!old || !old.episodes) return old;
    let changed = false;
    const episodes = old.episodes.map((ep) => {
      if (!shouldRestore(ep.id)) return ep;
      changed = true;
      const snap = previousByEpisode.get(ep.id)!;
      return { ...ep, watch_count: snap.watch_count, is_watched: snap.is_watched, logs: snap.logs };
    });
    return changed ? { ...old, episodes } : old;
  });

  queryClient.setQueriesData<TVSeries[]>({ queryKey: ['trackers', 'series'], exact: true }, (old) => {
    if (!Array.isArray(old)) return old;
    let listChanged = false;
    const nextList = old.map((s) => {
      if (!s.episodes || !s.episodes.some((ep) => shouldRestore(ep.id))) return s;
      listChanged = true;
      const restoredEpisodes = s.episodes.map((ep) => {
        if (!shouldRestore(ep.id)) return ep;
        const snap = previousByEpisode.get(ep.id)!;
        return { ...ep, watch_count: snap.watch_count, is_watched: snap.is_watched, logs: snap.logs };
      });
      const restoredStatus =
        s.status === 'dropped' || getRegularEpisodes(restoredEpisodes).length === 0
          ? s.status
          : computeSeriesStatusFromEpisodes(restoredEpisodes);
      return {
        ...s,
        status: restoredStatus,
        episodes: restoredEpisodes,
      };
    });
    return listChanged ? nextList : old;
  });
};

export const invalidateSeriesAfterEpisodeWatch = (queryClient: QueryClient): void => {
  // In TanStack Query v5 onSettled gira prima del dispatch finale: <= 1 significa ultima mutazione attiva
  if (queryClient.isMutating({ mutationKey: EPISODE_WATCH_MUTATION_KEY }) > 1) {
    return;
  }
  queryClient.invalidateQueries({ queryKey: ['trackers', 'series'], exact: true });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'series', 'detail'] });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'series', 'stats'] });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'series', 'full-stats'] });
  queryClient.invalidateQueries({ queryKey: ['trackers', 'upcoming'] });
};
