// src/offline/persisterDetailLru.ts
import type { AsyncStorage, PersistedQuery } from '@tanstack/react-query-persist-client';

export interface PersisterKvAdapter {
  get: <T>(key: string) => Promise<T | undefined>;
  set: (key: string, value: PersistedQuery) => Promise<void>;
  del: (key: string) => Promise<void>;
  entries: () => Promise<Array<[string, PersistedQuery]>>;
}

export interface ManagedPerKeyStorage extends AsyncStorage<PersistedQuery> {
  flushAllNow: () => Promise<void>;
  entries: () => Promise<Array<[string, PersistedQuery]>>;
}

export const PER_QUERY_IDB_PREFIX = 'vita_rq_v15';
export const SERIES_DETAIL_KEY_SUBSTRING = '"series-detail"';
export const MOVIE_DETAIL_KEY_SUBSTRING = '"movie-detail"';
export const BOOK_DETAIL_KEY_SUBSTRING = '"book-detail"';
export const MAX_PERSISTED_SERIES_DETAILS = 25;
export const MAX_PERSISTED_MOVIE_DETAILS = 25;
export const MAX_PERSISTED_BOOK_DETAILS = 25;

async function pruneDetailLruBySubstring(
  kv: PersisterKvAdapter,
  substring: string,
  maxItems: number
): Promise<void> {
  try {
    const stored = await kv.entries();
    const detailEntries = stored.filter(
      ([k]) =>
        typeof k === 'string' &&
        k.startsWith(`${PER_QUERY_IDB_PREFIX}-`) &&
        k.includes(substring)
    );
    if (detailEntries.length <= maxItems) return;

    detailEntries.sort(
      (a, b) => (b[1]?.state?.dataUpdatedAt ?? 0) - (a[1]?.state?.dataUpdatedAt ?? 0)
    );
    const toEvict = detailEntries.slice(maxItems);
    for (const [evictKey] of toEvict) {
      await kv.del(evictKey);
    }
  } catch {
    // Best-effort LRU pruning
  }
}

export async function pruneSeriesDetailLru(kv: PersisterKvAdapter): Promise<void> {
  await pruneDetailLruBySubstring(kv, SERIES_DETAIL_KEY_SUBSTRING, MAX_PERSISTED_SERIES_DETAILS);
}

export async function pruneMovieDetailLru(kv: PersisterKvAdapter): Promise<void> {
  await pruneDetailLruBySubstring(kv, MOVIE_DETAIL_KEY_SUBSTRING, MAX_PERSISTED_MOVIE_DETAILS);
}

export async function pruneBookDetailLru(kv: PersisterKvAdapter): Promise<void> {
  await pruneDetailLruBySubstring(kv, BOOK_DETAIL_KEY_SUBSTRING, MAX_PERSISTED_BOOK_DETAILS);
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

function persistedMovieDetailMatchesEviction(
  persisted: PersistedQuery | undefined,
  tmdbIdSet: Set<number>,
  evictAll: boolean
): boolean {
  if (evictAll) return true;
  const qk = persisted?.queryKey;
  if (Array.isArray(qk) && qk[0] === 'trackers' && qk[1] === 'movie-detail') {
    const keyTmdbId = Number(qk[2]);
    if (Number.isFinite(keyTmdbId) && tmdbIdSet.has(keyTmdbId)) {
      return true;
    }
  }

  const data = persisted?.state?.data as
    | {
        tmdb_id?: number;
        logs?: Array<{ id?: number }>;
        quotes?: Array<{ id?: number }>;
      }
    | undefined;
  if (!data) return false;
  if (typeof data.tmdb_id === 'number' && tmdbIdSet.has(data.tmdb_id)) return true;
  if (data.logs?.some((l) => typeof l.id === 'number' && l.id < 0)) return true;
  if (data.quotes?.some((q) => typeof q.id === 'number' && q.id < 0)) return true;
  return false;
}

export async function evictSeriesDetailsFromStorages(
  storages: ReadonlyArray<ManagedPerKeyStorage>,
  options?: {
    seriesTmdbIds?: ReadonlyArray<number>;
    episodeIds?: ReadonlyArray<number>;
  }
): Promise<void> {
  const tmdbIdSet = new Set<number>(options?.seriesTmdbIds ?? []);
  const episodeIdSet = new Set<number>(options?.episodeIds ?? []);
  const evictAll =
    options === undefined || (tmdbIdSet.size === 0 && episodeIdSet.size === 0);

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

export async function evictMovieDetailsFromStorages(
  storages: ReadonlyArray<ManagedPerKeyStorage>,
  options?: {
    movieTmdbIds?: ReadonlyArray<number>;
  }
): Promise<void> {
  const tmdbIdSet = new Set<number>(options?.movieTmdbIds ?? []);
  const evictAll = options === undefined || tmdbIdSet.size === 0;

  for (const storage of storages) {
    const allEntries = await storage.entries();
    for (const [key, persisted] of allEntries) {
      if (
        typeof key === 'string' &&
        key.startsWith(`${PER_QUERY_IDB_PREFIX}-`) &&
        key.includes(MOVIE_DETAIL_KEY_SUBSTRING) &&
        persistedMovieDetailMatchesEviction(persisted, tmdbIdSet, evictAll)
      ) {
        await storage.removeItem(key);
      }
    }
  }
}

function persistedBookDetailMatchesEviction(
  persisted: PersistedQuery | undefined,
  workIdSet: Set<number>,
  evictAll: boolean
): boolean {
  if (evictAll) return true;
  const qk = persisted?.queryKey;
  if (Array.isArray(qk) && qk[0] === 'trackers' && qk[1] === 'book-detail') {
    const keyWorkId = Number(qk[2]);
    if (Number.isFinite(keyWorkId) && workIdSet.has(keyWorkId)) {
      return true;
    }
  }
  const data = persisted?.state?.data as { work_id?: number } | undefined;
  if (data && typeof data.work_id === 'number' && workIdSet.has(data.work_id)) {
    return true;
  }
  return false;
}

export async function evictBookDetailsFromStorages(
  storages: ReadonlyArray<ManagedPerKeyStorage>,
  options?: {
    workIds?: ReadonlyArray<number>;
  }
): Promise<void> {
  const workIdSet = new Set<number>(options?.workIds ?? []);
  const evictAll = options === undefined || workIdSet.size === 0;

  for (const storage of storages) {
    const allEntries = await storage.entries();
    for (const [key, persisted] of allEntries) {
      if (
        typeof key === 'string' &&
        key.startsWith(`${PER_QUERY_IDB_PREFIX}-`) &&
        key.includes(BOOK_DETAIL_KEY_SUBSTRING) &&
        persistedBookDetailMatchesEviction(persisted, workIdSet, evictAll)
      ) {
        await storage.removeItem(key);
      }
    }
  }
}

export async function clearPersistedEntriesFromStoragesAndKv(
  storages: ReadonlyArray<ManagedPerKeyStorage>,
  kv: PersisterKvAdapter,
  outboxKey: string,
  legacyCacheKey: string
): Promise<void> {
  for (const storage of storages) {
    const storageEntries = await storage.entries();
    for (const [k] of storageEntries) {
      if (k !== outboxKey && k.startsWith(`${PER_QUERY_IDB_PREFIX}-`)) {
        await storage.removeItem(k);
      }
    }
  }
  const allEntries = await kv.entries();
  for (const [k] of allEntries) {
    if (
      k !== outboxKey &&
      (k.startsWith(`${PER_QUERY_IDB_PREFIX}-`) || k === legacyCacheKey)
    ) {
      await kv.del(k);
    }
  }
}
