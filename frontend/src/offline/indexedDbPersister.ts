// src/offline/indexedDbPersister.ts
import { get, set, del } from 'idb-keyval';
import type { Query } from '@tanstack/react-query';
import type { PersistedClient, Persister } from '@tanstack/react-query-persist-client';

export const IDB_QUERY_CACHE_KEY = 'SMART_AGENDA_QUERY_CACHE_V14';

const PERSIST_DEBOUNCE_MS = 2500;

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

/**
 * Determina quali query React Query meritano di essere persistite su IndexedDB.
 * Esclude polling frequenti (es. broadcast 15s, notifiche live) e ricerche online volatili,
 * evitando riscritture continue dell'intera cache su smartphone.
 */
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

function buildPersistedSignature(persistedClient: PersistedClient): string {
  const queries = persistedClient.clientState?.queries;
  if (!Array.isArray(queries) || queries.length === 0) {
    return 'empty';
  }
  return queries
    .map((q) => `${q.queryHash}:${q.state.dataUpdatedAt}`)
    .sort()
    .join('|');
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

/**
 * Crea un persister asincrono basato su IndexedDB (idb-keyval)
 * con deduplicazione per firma, debounce e scrittura in idle per non bloccare il thread UI mobile.
 */
export function createIndexedDBPersister(idbKey = IDB_QUERY_CACHE_KEY): Persister {
  let lastSavedSignature = '';
  let pendingClient: PersistedClient | null = null;
  let pendingSignature = '';
  let debounceTimer: ReturnType<typeof setTimeout> | null = null;
  let isWriting = false;

  const flushNow = async (useIdle: boolean): Promise<void> => {
    if (debounceTimer !== null) {
      clearTimeout(debounceTimer);
      debounceTimer = null;
    }
    if (!pendingClient || isWriting) return;

    const clientToSave = pendingClient;
    const signatureToSave = pendingSignature;
    pendingClient = null;

    if (signatureToSave === lastSavedSignature) return;

    const executeWrite = async (): Promise<void> => {
      isWriting = true;
      try {
        await set(idbKey, clientToSave);
        lastSavedSignature = signatureToSave;
      } catch (err) {
        console.warn('[OfflinePersister] Impossibile salvare la cache su IndexedDB:', err);
      } finally {
        isWriting = false;
        if (pendingClient && pendingSignature !== lastSavedSignature) {
          void flushNow(true);
        }
      }
    };

    if (useIdle) {
      scheduleIdleWrite(() => {
        void executeWrite();
      });
    } else {
      await executeWrite();
    }
  };

  if (typeof window !== 'undefined' && typeof document !== 'undefined') {
    const handleBackgroundFlush = () => {
      if (document.visibilityState === 'hidden') {
        void flushNow(false);
      }
    };
    document.addEventListener('visibilitychange', handleBackgroundFlush);
    window.addEventListener('pagehide', () => {
      void flushNow(false);
    });
  }

  return {
    persistClient: async (persistedClient: PersistedClient) => {
      const nextSignature = buildPersistedSignature(persistedClient);
      if (nextSignature === lastSavedSignature && pendingClient === null) {
        return;
      }

      pendingClient = persistedClient;
      pendingSignature = nextSignature;

      if (debounceTimer !== null) {
        clearTimeout(debounceTimer);
      }
      debounceTimer = setTimeout(() => {
        void flushNow(true);
      }, PERSIST_DEBOUNCE_MS);
    },
    restoreClient: async (): Promise<PersistedClient | undefined> => {
      try {
        const data = await get<PersistedClient>(idbKey);
        if (data) {
          lastSavedSignature = buildPersistedSignature(data);
        }
        return data;
      } catch (err) {
        console.warn('[OfflinePersister] Impossibile ripristinare la cache da IndexedDB:', err);
        return undefined;
      }
    },
    removeClient: async () => {
      if (debounceTimer !== null) {
        clearTimeout(debounceTimer);
        debounceTimer = null;
      }
      pendingClient = null;
      pendingSignature = '';
      lastSavedSignature = '';
      try {
        await del(idbKey);
      } catch (err) {
        console.warn('[OfflinePersister] Impossibile eliminare la cache da IndexedDB:', err);
      }
    },
  };
}
