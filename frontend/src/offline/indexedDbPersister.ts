// src/offline/indexedDbPersister.ts
import { get, set, del, entries as idbEntries } from 'idb-keyval';
import type { Query, QueryClient } from '@tanstack/react-query';
import {
  experimental_createQueryPersister,
  type AsyncStorage,
  type PersistedQuery,
} from '@tanstack/react-query-persist-client';

export const LEGACY_IDB_QUERY_CACHE_KEY = 'SMART_AGENDA_QUERY_CACHE_V14';
export const PER_QUERY_IDB_PREFIX = 'vita_rq_v15';
export const QUERY_CACHE_BUSTER = 'v15.9.9.1';

const LEGACY_FULL_SERIES_PER_QUERY_KEY = `${PER_QUERY_IDB_PREFIX}-["trackers","series"]`;
const SERIES_DETAIL_KEY_SUBSTRING = '"series-detail"';
const MAX_PERSISTED_SERIES_DETAILS = 25;

const PERSIST_DEBOUNCE_MS = 2500;
const SEVEN_DAYS_MS = 1000 * 60 * 60 * 24 * 7;

export interface PersisterKvAdapter {
  get: <T>(key: string) => Promise<T | undefined>;
  set: (key: string, value: PersistedQuery) => Promise<void>;
  del: (key: string) => Promise<void>;
  entries: () => Promise<Array<[string, PersistedQuery]>>;
}

const defaultIdbKvAdapter: PersisterKvAdapter = {
  get: <T>(key: string) => get<T>(key),
  set: (key: string, value: PersistedQuery) => set(key, value),
  del: (key: string) => del(key),
  entries: () => idbEntries<string, PersistedQuery>(),
};

interface ManagedPerKeyStorage extends AsyncStorage<PersistedQuery> {
  flushAllNow: () => Promise<void>;
  entries: () => Promise<Array<[string, PersistedQuery]>>;
}

const activeStorages = new Set<ManagedPerKeyStorage>();

const VOLATILE_ROOT_KEYS = new Set<string>([
  'systemBroadcast',
  'interactions',
  'weather',
  'admin',
]);

const VOLATILE_TRACKER_SEGMENTS = new Set<string>([
  'search',
  'discover',
  'extras',
  'providers',
  'friends-reviews',
  'cinema',
  'people',
  'detail',
]);

export function shouldPersistQuery(query: Query): boolean {
  if (query.state.status !== 'success') return false;

  const key = query.queryKey;
  if (!Array.isArray(key) || key.length === 0) return false;

  const root = String(key[0]);
  if (VOLATILE_ROOT_KEYS.has(root)) return false;

  if (root === 'trackers') {
    for (let i = 1; i < key.length; i += 1) {
      if (VOLATILE_TRACKER_SEGMENTS.has(String(key[i]))) {
        return false;
      }
    }
  }

  return true;
}

function scheduleIdleWrite(task: () => void): void {
  if (typeof window !== 'undefined' && 'requestIdleCallback' in window) {
    const idleWindow = window as Window & {
      requestIdleCallback: (cb: () => void, opts?: { timeout: number }) => number;
    };
    idleWindow.requestIdleCallback(task, { timeout: 2000 });
    return;
  }
  setTimeout(task, 0);
}

function createDebouncedPerKeyIdbStorage(
  kv: PersisterKvAdapter = defaultIdbKvAdapter
): ManagedPerKeyStorage {
  const pendingValues = new Map<string, PersistedQuery>();
  const pendingTimers = new Map<string, ReturnType<typeof setTimeout>>();
  const lastStoredUpdatedAt = new Map<string, number>();

  const writeKeyNow = async (key: string, useIdle: boolean): Promise<void> => {
    const timer = pendingTimers.get(key);
    if (timer !== undefined) {
      clearTimeout(timer);
      pendingTimers.delete(key);
    }

    const value = pendingValues.get(key);
    if (value === undefined) return;
    pendingValues.delete(key);

    const nextUpdatedAt = value.state?.dataUpdatedAt ?? 0;
    if (nextUpdatedAt > 0 && lastStoredUpdatedAt.get(key) === nextUpdatedAt) {
      return;
    }

    const run = async (): Promise<void> => {
      try {
        await kv.set(key, value);
        if (nextUpdatedAt > 0) {
          lastStoredUpdatedAt.set(key, nextUpdatedAt);
        }
        if (key.includes(SERIES_DETAIL_KEY_SUBSTRING)) {
          scheduleIdleWrite(() => {
            void pruneSeriesDetailLru(kv);
          });
        }
      } catch (err) {
        console.warn('[OfflinePersister] Impossibile salvare la chiave su IndexedDB:', key, err);
      }
    };

    if (useIdle) {
      scheduleIdleWrite(() => {
        void run();
      });
    } else {
      await run();
    }
  };

  const flushAllNow = async (): Promise<void> => {
    // Attende il microtask `await serialize(...)` di eventuali `persistQuery` appena emessi
    await Promise.resolve();
    const keys = Array.from(pendingValues.keys());
    await Promise.all(keys.map((key) => writeKeyNow(key, false)));
  };

  const flushAllPendingSync = (): void => {
    void flushAllNow();
  };

  if (typeof window !== 'undefined' && typeof document !== 'undefined') {
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'hidden') {
        flushAllPendingSync();
      }
    });
    window.addEventListener('pagehide', flushAllPendingSync);
  }

  const storage: ManagedPerKeyStorage = {
    getItem: async (key: string): Promise<PersistedQuery | undefined> => {
      const buffered = pendingValues.get(key);
      if (buffered !== undefined) return buffered;
      try {
        const restored = await kv.get<PersistedQuery>(key);
        const restoredUpdatedAt = restored?.state?.dataUpdatedAt ?? 0;
        if (restoredUpdatedAt > 0) {
          lastStoredUpdatedAt.set(key, restoredUpdatedAt);
        }
        return restored;
      } catch (err) {
        console.warn('[OfflinePersister] Impossibile leggere la chiave da IndexedDB:', key, err);
        return undefined;
      }
    },
    setItem: (key: string, value: PersistedQuery): void => {
      const nextUpdatedAt = value.state?.dataUpdatedAt ?? 0;
      if (
        nextUpdatedAt > 0 &&
        lastStoredUpdatedAt.get(key) === nextUpdatedAt &&
        !pendingValues.has(key)
      ) {
        return;
      }
      pendingValues.set(key, value);
      const existingTimer = pendingTimers.get(key);
      if (existingTimer !== undefined) {
        clearTimeout(existingTimer);
      }
      const nextTimer = setTimeout(() => {
        void writeKeyNow(key, true);
      }, PERSIST_DEBOUNCE_MS);
      pendingTimers.set(key, nextTimer);
    },
    removeItem: async (key: string): Promise<void> => {
      const existingTimer = pendingTimers.get(key);
      if (existingTimer !== undefined) {
        clearTimeout(existingTimer);
        pendingTimers.delete(key);
      }
      pendingValues.delete(key);
      lastStoredUpdatedAt.delete(key);
      try {
        await kv.del(key);
      } catch (err) {
        console.warn('[OfflinePersister] Impossibile rimuovere la chiave da IndexedDB:', key, err);
      }
    },
    entries: async (): Promise<Array<[string, PersistedQuery]>> => {
      try {
        const stored = await kv.entries();
        const merged = new Map<string, PersistedQuery>(stored);
        for (const [k, v] of pendingValues.entries()) {
          merged.set(k, v);
        }
        return Array.from(merged.entries());
      } catch (err) {
        console.warn('[OfflinePersister] Impossibile elencare le chiavi IndexedDB:', err);
        return [];
      }
    },
    flushAllNow,
  };

  activeStorages.add(storage);
  return storage;
}

export async function flushAllPendingPersisterWrites(): Promise<void> {
  await Promise.all(Array.from(activeStorages).map((s) => s.flushAllNow()));
}

function persistedSeriesDetailMatchesEviction(
  persisted: PersistedQuery | undefined,
  tmdbIdSet: Set<number>,
  episodeIdSet: Set<number>,
  evictAll: boolean
): boolean {
  if (evictAll) return true;
  const qk = persisted?.queryKey;
  if (Array.isArray(qk) && qk[0] === 'trackers' && qk[1] === 'series-detail') {
    const keyTmdbId = Number(qk[2]);
    if (Number.isFinite(keyTmdbId) && tmdbIdSet.has(keyTmdbId)) {
      return true;
    }
  }

  const data = persisted?.state?.data as
    | {
        tmdb_id?: number;
        episodes?: Array<{ id?: number; logs?: Array<{ id?: number }> }>;
      }
    | undefined;
  if (!data) return false;
  if (typeof data.tmdb_id === 'number' && tmdbIdSet.has(data.tmdb_id)) return true;

  for (const ep of data.episodes ?? []) {
    if (typeof ep.id === 'number' && episodeIdSet.has(ep.id)) return true;
    if (ep.logs?.some((l) => typeof l.id === 'number' && l.id < 0)) return true;
  }
  return false;
}

/**
 * Rimuove da IndexedDB (e dai buffer di debounce in attesa) le chiavi `series-detail`
 * coinvolte in un sync offline o in un'azione bulk, così un riavvio dell'app non
 * ripristina mai copie stantie contenenti `tempLogId` negativi.
 */
export async function evictPersistedSeriesDetails(options?: {
  seriesTmdbIds?: ReadonlyArray<number>;
  episodeIds?: ReadonlyArray<number>;
}): Promise<void> {
  const tmdbIdSet = new Set<number>(options?.seriesTmdbIds ?? []);
  const episodeIdSet = new Set<number>(options?.episodeIds ?? []);
  const evictAll =
    options === undefined || (tmdbIdSet.size === 0 && episodeIdSet.size === 0);

  const storages =
    activeStorages.size > 0
      ? Array.from(activeStorages)
      : [createDebouncedPerKeyIdbStorage(defaultIdbKvAdapter)];

  for (const storage of storages) {
    const allEntries = await storage.entries();
    for (const [key, persisted] of allEntries) {
      if (
        typeof key === 'string' &&
        key.startsWith(`${PER_QUERY_IDB_PREFIX}-`) &&
        key.includes(SERIES_DETAIL_KEY_SUBSTRING) &&
        persistedSeriesDetailMatchesEviction(persisted, tmdbIdSet, episodeIdSet, evictAll)
      ) {
        await storage.removeItem(key);
      }
    }
  }
}

export type PerQueryIndexedDBPersister = ReturnType<
  typeof experimental_createQueryPersister<PersistedQuery>
>;

export function trimDiaryHistoryToFirstPage(persistedQuery: PersistedQuery): PersistedQuery {
  const key = persistedQuery.queryKey;
  if (
    Array.isArray(key) &&
    key[0] === 'trackers' &&
    key[1] === 'diary' &&
    key[2] === 'history'
  ) {
    const rawData = persistedQuery.state?.data as
      | { pages?: unknown[]; pageParams?: unknown[] }
      | undefined;
    if (rawData && Array.isArray(rawData.pages) && rawData.pages.length > 1) {
      return {
        ...persistedQuery,
        state: {
          ...persistedQuery.state,
          data: {
            ...rawData,
            pages: rawData.pages.slice(0, 1),
            pageParams: Array.isArray(rawData.pageParams)
              ? rawData.pageParams.slice(0, 1)
              : [''],
          },
        },
      };
    }
  }
  return persistedQuery;
}

async function pruneSeriesDetailLru(kv: PersisterKvAdapter = defaultIdbKvAdapter): Promise<void> {
  try {
    const stored = await kv.entries();
    const detailEntries = stored.filter(
      ([k]) =>
        typeof k === 'string' &&
        k.startsWith(`${PER_QUERY_IDB_PREFIX}-`) &&
        k.includes(SERIES_DETAIL_KEY_SUBSTRING)
    );
    if (detailEntries.length <= MAX_PERSISTED_SERIES_DETAILS) return;

    detailEntries.sort(
      (a, b) => (b[1]?.state?.dataUpdatedAt ?? 0) - (a[1]?.state?.dataUpdatedAt ?? 0)
    );
    const toEvict = detailEntries.slice(MAX_PERSISTED_SERIES_DETAILS);
    for (const [evictKey] of toEvict) {
      await kv.del(evictKey);
    }
  } catch {
    // Best-effort LRU pruning
  }
}

export function createPerQueryIndexedDBPersister(
  buster = QUERY_CACHE_BUSTER,
  kvAdapter: PersisterKvAdapter = defaultIdbKvAdapter
): PerQueryIndexedDBPersister {
  const storage = createDebouncedPerKeyIdbStorage(kvAdapter);
  return experimental_createQueryPersister<PersistedQuery>({
    storage,
    buster,
    maxAge: SEVEN_DAYS_MS,
    prefix: PER_QUERY_IDB_PREFIX,
    serialize: (persistedQuery) => trimDiaryHistoryToFirstPage(persistedQuery),
    deserialize: (cached) => cached,
    filters: {
      predicate: shouldPersistQuery,
    },
  });
}

export function unregisterTestPersisterStorages(): void {
  activeStorages.clear();
}

export function attachOptimisticQueryPersistence(
  queryClient: QueryClient,
  persister: PerQueryIndexedDBPersister
): () => void {
  const lastPersistedTimestampByHash = new Map<string, number>();

  return queryClient.getQueryCache().subscribe((event) => {
    if (event.type === 'removed') {
      lastPersistedTimestampByHash.delete(event.query.queryHash);
      return;
    }

    if (event.type !== 'updated') return;
    if (event.action.type !== 'success') return;

    const query = event.query;
    if (!shouldPersistQuery(query)) return;

    const updatedAt = query.state.dataUpdatedAt;
    if (lastPersistedTimestampByHash.get(query.queryHash) === updatedAt) {
      return;
    }

    lastPersistedTimestampByHash.set(query.queryHash, updatedAt);
    void persister.persistQuery(query);
  });
}

export async function cleanupLegacyMonolithicCache(): Promise<void> {
  try {
    await del(LEGACY_IDB_QUERY_CACHE_KEY);
    await del(LEGACY_FULL_SERIES_PER_QUERY_KEY);
    await pruneSeriesDetailLru();
  } catch {
    // Best-effort cleanup
  }
}
