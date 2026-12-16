// src/hooks/mutations/seriesEpisodeQueue.ts
import type { QueryClient } from '@tanstack/react-query';

export const EPISODE_WATCH_MUTATION_KEY = ['trackers', 'episodeWatch'] as const;

interface SeriesMutationBurstState {
  pending: number;
  hadMultipleInBurst: boolean;
  dirtyAfterError: boolean;
}

// Code FIFO HTTP separate per singola serie (`series-episode-${seriesTmdbId}`)
const seriesRequestQueues = new Map<number, Promise<void>>();

// Stato mutazioni attive per QueryClient -> singola serie (zero leak tra istanze o test)
const burstStateByClient = new WeakMap<QueryClient, Map<number, SeriesMutationBurstState>>();

function getSeriesBurstMap(queryClient: QueryClient): Map<number, SeriesMutationBurstState> {
  let map = burstStateByClient.get(queryClient);
  if (!map) {
    map = new Map<number, SeriesMutationBurstState>();
    burstStateByClient.set(queryClient, map);
  }
  return map;
}

/**
 * Accoda le richieste HTTP di mutazione episodio in ordine FIFO per singola serie:
 * spunte sulla stessa serie viaggiano in fila (zero risposte fuori ordine), mentre
 * spunte su Serie A e Serie B viaggiano in parallelo senza attendersi a vicenda.
 *
 * La promise tracciata in mappa cattura internamente eventuali errori per evitare
 * `UnhandledPromiseRejection` e rimuove la chiave quando la coda della serie è vuota.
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

  const tracked: Promise<void> = nextPromise
    .catch(() => undefined)
    .then(() => {
      if (seriesRequestQueues.get(seriesTmdbId) === tracked) {
        seriesRequestQueues.delete(seriesTmdbId);
      }
    });
  seriesRequestQueues.set(seriesTmdbId, tracked);
  return nextPromise;
}

export function hasSeriesRequestQueueEntry(seriesTmdbId: number): boolean {
  return seriesRequestQueues.has(seriesTmdbId);
}

export function incrementSeriesPending(
  queryClient: QueryClient,
  seriesTmdbId: number | undefined
): boolean {
  if (!seriesTmdbId || seriesTmdbId <= 0) return false;
  const map = getSeriesBurstMap(queryClient);
  const prev = map.get(seriesTmdbId);
  const nextPending = (prev?.pending ?? 0) + 1;
  map.set(seriesTmdbId, {
    pending: nextPending,
    hadMultipleInBurst: Boolean(prev?.hadMultipleInBurst) || nextPending > 1,
    dirtyAfterError: Boolean(prev?.dirtyAfterError),
  });
  return true;
}

export function countPendingEpisodeMutationsForSeries(
  queryClient: QueryClient,
  seriesTmdbId: number
): number {
  const fromTracker = getSeriesBurstMap(queryClient).get(seriesTmdbId)?.pending ?? 0;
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

/**
 * Chiude una mutazione riuscita per la serie:
 * - se era l'ultima in coda e ha una risposta canonica valida, pulisce lo stato del burst;
 * - se invece la coda si svuota senza risposta canonica (es. batch/offline) dopo un errore,
 *   segnala `shouldRefetchAfterDirtyDrain`.
 */
export function completeSeriesPendingOnSuccess(
  queryClient: QueryClient,
  seriesTmdbId: number | undefined,
  wasTracked: boolean,
  hasValidCanonicalResponse: boolean
): {
  pendingBefore: number;
  wasDirtyAfterError: boolean;
  shouldRefetchAfterDirtyDrain: boolean;
} {
  if (!seriesTmdbId || seriesTmdbId <= 0) {
    return {
      pendingBefore: 0,
      wasDirtyAfterError: false,
      shouldRefetchAfterDirtyDrain: false,
    };
  }
  const pendingBefore = countPendingEpisodeMutationsForSeries(queryClient, seriesTmdbId);
  const map = getSeriesBurstMap(queryClient);
  const prev = map.get(seriesTmdbId);
  const wasDirty = Boolean(prev?.dirtyAfterError);

  if (!wasTracked || !prev) {
    return {
      pendingBefore,
      wasDirtyAfterError: wasDirty,
      shouldRefetchAfterDirtyDrain: false,
    };
  }

  const nextPending = Math.max(0, prev.pending - 1);
  if (nextPending === 0) {
    map.delete(seriesTmdbId);
    return {
      pendingBefore,
      wasDirtyAfterError: wasDirty,
      shouldRefetchAfterDirtyDrain: wasDirty && !hasValidCanonicalResponse,
    };
  }

  map.set(seriesTmdbId, {
    pending: nextPending,
    hadMultipleInBurst: prev.hadMultipleInBurst,
    dirtyAfterError: prev.dirtyAfterError,
  });
  return {
    pendingBefore,
    wasDirtyAfterError: wasDirty,
    shouldRefetchAfterDirtyDrain: false,
  };
}

/**
 * Chiude una mutazione fallita per la serie secondo la regola semplice:
 * - se era l'unica mutazione in corso sulla serie (`!hadMultipleInBurst && pendingBefore <= 1`),
 *   autorizza il ripristino diretto dello snapshot (`shouldRestoreSnapshot = true`);
 * - se c'erano altre mutazioni in coda sulla stessa serie, NON ripristina lo snapshot
 *   (per non cancellare le spunte successive), marca `dirtyAfterError = true` e, quando
 *   la coda si svuota (`nextPending === 0`), richiede il refetch di `summary` + `diaryNext`
 *   + `detail(seriesTmdbId)` se presente.
 */
export function completeSeriesPendingOnError(
  queryClient: QueryClient,
  seriesTmdbId: number | undefined,
  wasTracked: boolean
): {
  shouldRestoreSnapshot: boolean;
  shouldRefetchOnDrain: boolean;
} {
  if (!seriesTmdbId || seriesTmdbId <= 0) {
    return { shouldRestoreSnapshot: true, shouldRefetchOnDrain: false };
  }

  const pendingBefore = countPendingEpisodeMutationsForSeries(queryClient, seriesTmdbId);
  const map = getSeriesBurstMap(queryClient);
  const prev = map.get(seriesTmdbId);

  if (!wasTracked || !prev) {
    const onlyOne = pendingBefore <= 1;
    return { shouldRestoreSnapshot: onlyOne, shouldRefetchOnDrain: !onlyOne && pendingBefore === 0 };
  }

  const nextPending = Math.max(0, prev.pending - 1);
  const isSingleIsolatedMutation = !prev.hadMultipleInBurst && pendingBefore <= 1;

  if (isSingleIsolatedMutation) {
    map.delete(seriesTmdbId);
    return { shouldRestoreSnapshot: true, shouldRefetchOnDrain: false };
  }

  if (nextPending === 0) {
    map.delete(seriesTmdbId);
    return { shouldRestoreSnapshot: false, shouldRefetchOnDrain: true };
  }

  map.set(seriesTmdbId, {
    pending: nextPending,
    hadMultipleInBurst: true,
    dirtyAfterError: true,
  });
  return { shouldRestoreSnapshot: false, shouldRefetchOnDrain: false };
}
