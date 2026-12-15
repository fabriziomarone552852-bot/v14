// src/hooks/mutations/seriesEpisodeQueue.ts
import type { QueryClient } from '@tanstack/react-query';

export const EPISODE_WATCH_MUTATION_KEY = ['trackers', 'episodeWatch'] as const;

// Code FIFO HTTP separate per singola serie (`series-episode-${seriesTmdbId}`)
const seriesRequestQueues = new Map<number, Promise<unknown>>();

// Contatore mutazioni attive per QueryClient -> singola serie (zero leak tra istanze o test)
const activeMutationsByClient = new WeakMap<QueryClient, Map<number, number>>();

function getSeriesCounterMap(queryClient: QueryClient): Map<number, number> {
  let map = activeMutationsByClient.get(queryClient);
  if (!map) {
    map = new Map<number, number>();
    activeMutationsByClient.set(queryClient, map);
  }
  return map;
}

/**
 * Accoda le richieste HTTP di mutazione episodio in ordine FIFO per singola serie:
 * spunte sulla stessa serie viaggiano in fila (zero risposte fuori ordine), mentre
 * spunte su Serie A e Serie B viaggiano in parallelo senza attendersi a vicenda.
 */
export function enqueueSeriesEpisodeRequest<T>(
  seriesTmdbId: number | undefined,
  fn: () => Promise<T>
): Promise<T> {
  if (!seriesTmdbId || seriesTmdbId <= 0) {
    return fn();
  }
  const previous = seriesRequestQueues.get(seriesTmdbId) ?? Promise.resolve();
  const nextPromise = previous
    .catch(() => undefined)
    .then(() => fn());

  const tracked = nextPromise.finally(() => {
    if (seriesRequestQueues.get(seriesTmdbId) === tracked) {
      seriesRequestQueues.delete(seriesTmdbId);
    }
  });
  seriesRequestQueues.set(seriesTmdbId, tracked);
  return nextPromise;
}

export function incrementSeriesPending(
  queryClient: QueryClient,
  seriesTmdbId: number | undefined
): boolean {
  if (!seriesTmdbId || seriesTmdbId <= 0) return false;
  const map = getSeriesCounterMap(queryClient);
  map.set(seriesTmdbId, (map.get(seriesTmdbId) ?? 0) + 1);
  return true;
}

export function decrementSeriesPending(
  queryClient: QueryClient,
  seriesTmdbId: number | undefined,
  wasTracked: boolean
): void {
  if (!wasTracked || !seriesTmdbId || seriesTmdbId <= 0) return;
  const map = getSeriesCounterMap(queryClient);
  const next = (map.get(seriesTmdbId) ?? 1) - 1;
  if (next <= 0) {
    map.delete(seriesTmdbId);
  } else {
    map.set(seriesTmdbId, next);
  }
}

export function countPendingEpisodeMutationsForSeries(
  queryClient: QueryClient,
  seriesTmdbId: number
): number {
  const fromTracker = getSeriesCounterMap(queryClient).get(seriesTmdbId) ?? 0;
  const fromMutationCache = queryClient.isMutating({
    mutationKey: EPISODE_WATCH_MUTATION_KEY,
    predicate: (m) => {
      const vars = m.state.variables as
        | { seriesTmdbId?: number; items?: Array<{ seriesTmdbId?: number }> }
        | undefined;
      if (vars?.seriesTmdbId === seriesTmdbId) return true;
      if (Array.isArray(vars?.items)) {
        return vars.items.some((it) => it.seriesTmdbId === seriesTmdbId);
      }
      return false;
    },
  });
  return Math.max(fromTracker, fromMutationCache);
}
