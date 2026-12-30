// src/offline/indexedDbPersister.ts
import { get, set, del, entries as idbEntries } from 'idb-keyval';
import type { Query, QueryClient } from '@tanstack/react-query';
import {
  experimental_createQueryPersister,
  type PersistedQuery,
} from '@tanstack/react-query-persist-client';
import { IDB_OUTBOX_KEY } from './outboxStore';
import {
  BOOK_DETAIL_KEY_SUBSTRING,
  MOVIE_DETAIL_KEY_SUBSTRING,
  PER_QUERY_IDB_PREFIX,
  SERIES_DETAIL_KEY_SUBSTRING,
  clearPersistedEntriesFromStoragesAndKv,
  evictBookDetailsFromStorages,
  evictMovieDetailsFromStorages,
  evictSeriesDetailsFromStorages,
  pruneBookDetailLru,
  pruneMovieDetailLru,
  pruneSeriesDetailLru,
  type ManagedPerKeyStorage,
  type PersisterKvAdapter,
} from './persisterDetailLru';

export { PER_QUERY_IDB_PREFIX };
export type { PersisterKvAdapter };

export const LEGACY_IDB_QUERY_CACHE_KEY = 'SMART_AGENDA_QUERY_CACHE_V14';
export const QUERY_CACHE_BUSTER = 'v15.9.17';

const LEGACY_FULL_SERIES_PER_QUERY_KEY = `${PER_QUERY_IDB_PREFIX}-["trackers","series"]`;
const LEGACY_FULL_MOVIES_PER_QUERY_KEY = `${PER_QUERY_IDB_PREFIX}-["trackers","movies"]`;
const LEGACY_FULL_BOOKS_PER_QUERY_KEY = `${PER_QUERY_IDB_PREFIX}-["trackers","books"]`;
const LEGACY_BOOKS_OLD_DETAIL_PREFIX = `${PER_QUERY_IDB_PREFIX}-["trackers","books","detail"`;
const LEGACY_SHOPPING_ALL_BATCHES_KEY = `${PER_QUERY_IDB_PREFIX}-["shopping","batches","all"]`;
const SHOPPING_BATCHES_KEY_PREFIX = `${PER_QUERY_IDB_PREFIX}-["shopping","batches"`;

const PERSIST_DEBOUNCE_MS = 2500;
const SEVEN_DAYS_MS = 1000 * 60 * 60 * 24 * 7;

const defaultIdbKvAdapter: PersisterKvAdapter = {
  get: <T>(key: string) => get<T>(key),
  set: (key: string, value: PersistedQuery) => set(key, value),
  del: (key: string) => del(key),
  entries: () => idbEntries<string, PersistedQuery>(),
};

const activeStorages = new Set<ManagedPerKeyStorage>();

const VOLATILE_ROOT_KEYS = new Set<string>([
  'systemBroadcast',
  'interactions',
  'weather',
  'admin',
]);

const VOLATILE_TRACKER_SEGMENTS = new Set<string>([
  'search',
  'search-local',
  'search-complete',
  'preview',
  'discover',
  'extras',
  'providers',
  'friends-reviews',
  'friends-section',
  'friends-section-detail',
  'cinema',
  'people',
  'detail',
  'tag-reviews',
  'full-stats',
  'watch-calendar',
  'reading-calendar',
  'collections-summary',
  'google-overview',
  'similar-live',
  'recommendations',
]);

export function shouldPersistQueryKey(key: unknown): boolean {
  if (!Array.isArray(key) || key.length === 0) return false;

  const root = String(key[0]);
  if (VOLATILE_ROOT_KEYS.has(root)) return false;

  if (root === 'shopping') {
    const sub = key.length > 1 ? String(key[1]) : '';
    if (sub === 'batches' || sub === 'admin') {
      return false;
    }
  }

  if (root === 'trackers') {
    for (let i = 1; i < key.length; i += 1) {
      if (VOLATILE_TRACKER_SEGMENTS.has(String(key[i]))) {
        return false;
      }
    }
  }

  return true;
}

export function shouldPersistQuery(query: Query): boolean {
  if (query.state.status !== 'success') return false;
  return shouldPersistQueryKey(query.queryKey);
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
        } else if (key.includes(MOVIE_DETAIL_KEY_SUBSTRING)) {
          scheduleIdleWrite(() => {
            void pruneMovieDetailLru(kv);
          });
        } else if (key.includes(BOOK_DETAIL_KEY_SUBSTRING)) {
          scheduleIdleWrite(() => {
            void pruneBookDetailLru(kv);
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
      // Difesa in profondità: anche se un chiamante invoca `persister.persistQuery` direttamente,
      // nessuna query vietata (Google overview, Big Book, amici, ricerca, calendario) tocca mai IndexedDB.
      if (!shouldPersistQueryKey(value?.queryKey)) {
        return;
      }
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
      if (key === IDB_OUTBOX_KEY) return;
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

function getTargetStorages(): ManagedPerKeyStorage[] {
  return activeStorages.size > 0
    ? Array.from(activeStorages)
    : [createDebouncedPerKeyIdbStorage(defaultIdbKvAdapter)];
}

export async function evictPersistedSeriesDetails(options?: {
  seriesTmdbIds?: ReadonlyArray<number>;
  episodeIds?: ReadonlyArray<number>;
}): Promise<void> {
  await evictSeriesDetailsFromStorages(getTargetStorages(), options);
}

export async function evictPersistedMovieDetails(options?: {
  movieTmdbIds?: ReadonlyArray<number>;
}): Promise<void> {
  await evictMovieDetailsFromStorages(getTargetStorages(), options);
}

export async function evictPersistedBookDetails(options?: {
  workIds?: ReadonlyArray<number>;
}): Promise<void> {
  await evictBookDetailsFromStorages(getTargetStorages(), options);
}

export async function clearAllPersistedOfflineCache(
  kv: PersisterKvAdapter = defaultIdbKvAdapter
): Promise<void> {
  try {
    await clearPersistedEntriesFromStoragesAndKv(
      Array.from(activeStorages),
      kv,
      IDB_OUTBOX_KEY,
      LEGACY_IDB_QUERY_CACHE_KEY
    );
  } catch {
    // Best-effort cleanup
  }
}

export type PerQueryIndexedDBPersister = ReturnType<
  typeof experimental_createQueryPersister<PersistedQuery>
>;

export function trimDiaryHistoryToFirstPage(persistedQuery: PersistedQuery): PersistedQuery {
  const key = persistedQuery.queryKey;
  const isFirstPageOnlyInfinite =
    Array.isArray(key) &&
    key[0] === 'trackers' &&
    ((key[1] === 'diary' && key[2] === 'history') ||
      (key[1] === 'books' && key[2] === 'sessions') ||
      (key[1] === 'books' && key[2] === 'quotes' && key[3] === 'list'));

  if (isFirstPageOnlyInfinite) {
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
              : [null],
          },
        },
      };
    }
  }
  return persistedQuery;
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

export async function cleanupLegacyMonolithicCache(
  kv: PersisterKvAdapter = defaultIdbKvAdapter
): Promise<void> {
  try {
    await kv.del(LEGACY_IDB_QUERY_CACHE_KEY);
    await kv.del(LEGACY_FULL_SERIES_PER_QUERY_KEY);
    await kv.del(LEGACY_FULL_MOVIES_PER_QUERY_KEY);
    await kv.del(LEGACY_FULL_BOOKS_PER_QUERY_KEY);
    await kv.del(LEGACY_SHOPPING_ALL_BATCHES_KEY);
    const allEntries = await kv.entries();
    for (const [k] of allEntries) {
      if (
        k !== IDB_OUTBOX_KEY &&
        (k.startsWith(SHOPPING_BATCHES_KEY_PREFIX) ||
          k.startsWith(LEGACY_BOOKS_OLD_DETAIL_PREFIX))
      ) {
        await kv.del(k);
      }
    }
    await pruneSeriesDetailLru(kv);
    await pruneMovieDetailLru(kv);
    await pruneBookDetailLru(kv);
  } catch {
    // Best-effort cleanup
  }
}
