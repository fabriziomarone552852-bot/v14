// src/hooks/mutations/seriesEpisodeQueue.ts
import type { QueryClient } from '@tanstack/react-query';

export const EPISODE_WATCH_MUTATION_KEY = ['trackers', 'episodeWatch'] as const;
export const PERSISTENT_DIRTY_SERIES_KEY = 'vita_series_pending_reconcile_v1';

interface SeriesMutationBurstState {
  pending: number;
  hadMultipleInBurst: boolean;
  dirtyAfterError: boolean;
  needsFinalReconcile: boolean;
  episodePending: Map<number, number>;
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

export function readInterruptedSeriesBurstsPersistent(): number[] {
  try {
    if (typeof localStorage === 'undefined') return [];
    const raw = localStorage.getItem(PERSISTENT_DIRTY_SERIES_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((id): id is number => typeof id === 'number' && Number.isFinite(id) && id > 0);
  } catch {
    return [];
  }
}

export function markSeriesBurstDirtyPersistent(seriesTmdbId: number): void {
  if (!seriesTmdbId || seriesTmdbId <= 0) return;
  try {
    if (typeof localStorage === 'undefined') return;
    const current = new Set(readInterruptedSeriesBurstsPersistent());
    if (current.has(seriesTmdbId)) return;
    current.add(seriesTmdbId);
    localStorage.setItem(PERSISTENT_DIRTY_SERIES_KEY, JSON.stringify(Array.from(current)));
  } catch {
    // Storage non disponibile (es. modalita' privata / SSR)
  }
}

export function clearSeriesBurstDirtyPersistent(seriesTmdbId: number): void {
  if (!seriesTmdbId || seriesTmdbId <= 0) return;
  try {
    if (typeof localStorage === 'undefined') return;
    const current = new Set(readInterruptedSeriesBurstsPersistent());
    if (!current.has(seriesTmdbId)) return;
    current.delete(seriesTmdbId);
    if (current.size === 0) {
      localStorage.removeItem(PERSISTENT_DIRTY_SERIES_KEY);
    } else {
      localStorage.setItem(PERSISTENT_DIRTY_SERIES_KEY, JSON.stringify(Array.from(current)));
    }
  } catch {
    // ignore
  }
}

export function clearAllInterruptedSeriesBurstsPersistent(): void {
  try {
    if (typeof localStorage === 'undefined') return;
    localStorage.removeItem(PERSISTENT_DIRTY_SERIES_KEY);
  } catch {
    // ignore
  }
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
  seriesTmdbId: number | undefined,
  episodeIds?: ReadonlyArray<number>,
  options?: { requiresFinalReconcile?: boolean }
): boolean {
  if (!seriesTmdbId || seriesTmdbId <= 0) return false;
  const map = getSeriesBurstMap(queryClient);
  const prev = map.get(seriesTmdbId);
  const nextPending = (prev?.pending ?? 0) + 1;
  const episodePending = new Map<number, number>(prev?.episodePending ?? []);

  if (episodeIds) {
    for (const epId of episodeIds) {
      if (typeof epId === 'number' && epId > 0) {
        episodePending.set(epId, (episodePending.get(epId) ?? 0) + 1);
      }
    }
  }

  map.set(seriesTmdbId, {
    pending: nextPending,
    hadMultipleInBurst: Boolean(prev?.hadMultipleInBurst) || nextPending > 1,
    dirtyAfterError: Boolean(prev?.dirtyAfterError),
    needsFinalReconcile:
      Boolean(prev?.needsFinalReconcile) || Boolean(options?.requiresFinalReconcile),
    episodePending,
  });

  if (nextPending === 1) {
    markSeriesBurstDirtyPersistent(seriesTmdbId);
  }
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
        | { seriesTmdbId?: number; tmdb_id?: number; items?: Array<{ seriesTmdbId?: number }> }
        | number
        | undefined;
      if (typeof vars === 'number') return vars === seriesTmdbId;
      if (vars?.seriesTmdbId === seriesTmdbId || vars?.tmdb_id === seriesTmdbId) return true;
      if (Array.isArray(vars?.items)) {
        return vars.items.some((it) => it.seriesTmdbId === seriesTmdbId);
      }
      return false;
    },
  });
  return Math.max(fromTracker, fromMutationCache);
}

function decrementEpisodePendingMap(
  episodePending: Map<number, number>,
  episodeIds?: ReadonlyArray<number>
): number {
  let maxRemainingForTarget = 0;
  if (!episodeIds) return 0;
  for (const epId of episodeIds) {
    if (typeof epId !== 'number' || epId <= 0) continue;
    const prevCount = episodePending.get(epId) ?? 0;
    const nextCount = Math.max(0, prevCount - 1);
    if (nextCount === 0) {
      episodePending.delete(epId);
    } else {
      episodePending.set(epId, nextCount);
      if (nextCount > maxRemainingForTarget) {
        maxRemainingForTarget = nextCount;
      }
    }
  }
  return maxRemainingForTarget;
}

/**
 * Chiude una mutazione riuscita per la serie:
 * - finche' `remainingPending > 0`, NON avvia mai alcun ricaricamento intermedio;
 * - se `episodePendingAfter > 0`, impedisce a una risposta obsoleta dello stesso episodio
 *   di sovrascrivere lo stato ottimistico piu' recente (zero lampeggio);
 * - allo svuotamento completo (`remainingPending === 0`), richiede UNO e UN SOLO
 *   ricaricamento finale se il burst era bulk/batch, non canonico o sporcato da un errore.
 */
export function completeSeriesPendingOnSuccess(
  queryClient: QueryClient,
  seriesTmdbId: number | undefined,
  wasTracked: boolean,
  hasValidCanonicalResponse: boolean,
  episodeIds?: ReadonlyArray<number>,
  options?: { requiresFinalReconcile?: boolean; isOfflineQueued?: boolean }
): {
  pendingBefore: number;
  remainingPending: number;
  episodePendingAfter: number;
  wasDirtyAfterError: boolean;
  shouldRefetchAfterDirtyDrain: boolean;
} {
  if (!seriesTmdbId || seriesTmdbId <= 0) {
    return {
      pendingBefore: 0,
      remainingPending: 0,
      episodePendingAfter: 0,
      wasDirtyAfterError: false,
      shouldRefetchAfterDirtyDrain: false,
    };
  }
  const pendingBefore = countPendingEpisodeMutationsForSeries(queryClient, seriesTmdbId);
  const map = getSeriesBurstMap(queryClient);
  const prev = map.get(seriesTmdbId);
  const wasDirty = Boolean(prev?.dirtyAfterError);
  const needsFinal =
    Boolean(prev?.needsFinalReconcile) || Boolean(options?.requiresFinalReconcile);

  if (!wasTracked || !prev) {
    return {
      pendingBefore,
      remainingPending: Math.max(0, pendingBefore - 1),
      episodePendingAfter: 0,
      wasDirtyAfterError: wasDirty,
      shouldRefetchAfterDirtyDrain: false,
    };
  }

  const episodePending = new Map<number, number>(prev.episodePending);
  const episodePendingAfter = decrementEpisodePendingMap(episodePending, episodeIds);
  const nextPending = Math.max(0, prev.pending - 1);

  if (nextPending === 0) {
    map.delete(seriesTmdbId);
    clearSeriesBurstDirtyPersistent(seriesTmdbId);
    const isOffline = Boolean(options?.isOfflineQueued);
    const shouldReconcileOnce = !isOffline && (wasDirty || needsFinal || !hasValidCanonicalResponse);
    return {
      pendingBefore,
      remainingPending: 0,
      episodePendingAfter: 0,
      wasDirtyAfterError: wasDirty,
      shouldRefetchAfterDirtyDrain: shouldReconcileOnce,
    };
  }

  map.set(seriesTmdbId, {
    pending: nextPending,
    hadMultipleInBurst: prev.hadMultipleInBurst,
    dirtyAfterError: prev.dirtyAfterError,
    needsFinalReconcile: needsFinal,
    episodePending,
  });
  return {
    pendingBefore,
    remainingPending: nextPending,
    episodePendingAfter,
    wasDirtyAfterError: wasDirty,
    shouldRefetchAfterDirtyDrain: false,
  };
}

/**
 * Chiude una mutazione fallita per la serie (`v15.9.19` Precisazione 1):
 * - se era l'unica operazione isolata, ripristina lo snapshot completo (`shouldRestoreSnapshot`);
 * - se era dentro una raffica, autorizza il rollback chirurgico della SOLA spunta fallita
 *   (se `episodePendingAfter === 0`), marca la serie come sporca e richiede UNO e UN SOLO
 *   ricaricamento finale al termine dell'ultima operazione in coda (`nextPending === 0`).
 */
export function completeSeriesPendingOnError(
  queryClient: QueryClient,
  seriesTmdbId: number | undefined,
  wasTracked: boolean,
  episodeIds?: ReadonlyArray<number>
): {
  shouldRestoreSnapshot: boolean;
  shouldSurgicalRollbackEpisode: boolean;
  shouldRefetchOnDrain: boolean;
  remainingPending: number;
  episodePendingAfter: number;
} {
  if (!seriesTmdbId || seriesTmdbId <= 0) {
    return {
      shouldRestoreSnapshot: true,
      shouldSurgicalRollbackEpisode: false,
      shouldRefetchOnDrain: false,
      remainingPending: 0,
      episodePendingAfter: 0,
    };
  }

  const pendingBefore = countPendingEpisodeMutationsForSeries(queryClient, seriesTmdbId);
  const map = getSeriesBurstMap(queryClient);
  const prev = map.get(seriesTmdbId);

  if (!wasTracked || !prev) {
    const onlyOne = pendingBefore <= 1;
    return {
      shouldRestoreSnapshot: onlyOne,
      shouldSurgicalRollbackEpisode: !onlyOne,
      shouldRefetchOnDrain: !onlyOne && pendingBefore === 0,
      remainingPending: Math.max(0, pendingBefore - 1),
      episodePendingAfter: 0,
    };
  }

  const episodePending = new Map<number, number>(prev.episodePending);
  const episodePendingAfter = decrementEpisodePendingMap(episodePending, episodeIds);
  const nextPending = Math.max(0, prev.pending - 1);
  const isSingleIsolatedMutation = !prev.hadMultipleInBurst && pendingBefore <= 1;

  if (isSingleIsolatedMutation) {
    map.delete(seriesTmdbId);
    clearSeriesBurstDirtyPersistent(seriesTmdbId);
    return {
      shouldRestoreSnapshot: true,
      shouldSurgicalRollbackEpisode: false,
      shouldRefetchOnDrain: false,
      remainingPending: 0,
      episodePendingAfter: 0,
    };
  }

  if (nextPending === 0) {
    map.delete(seriesTmdbId);
    clearSeriesBurstDirtyPersistent(seriesTmdbId);
    return {
      shouldRestoreSnapshot: false,
      shouldSurgicalRollbackEpisode: episodePendingAfter === 0,
      shouldRefetchOnDrain: true,
      remainingPending: 0,
      episodePendingAfter,
    };
  }

  map.set(seriesTmdbId, {
    pending: nextPending,
    hadMultipleInBurst: true,
    dirtyAfterError: true,
    needsFinalReconcile: true,
    episodePending,
  });
  return {
    shouldRestoreSnapshot: false,
    shouldSurgicalRollbackEpisode: episodePendingAfter === 0,
    shouldRefetchOnDrain: false,
    remainingPending: nextPending,
    episodePendingAfter,
  };
}
