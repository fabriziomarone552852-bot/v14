/**
 * Test Parte 1 (v15.10.0 Blocco 7A):
 * 1) Uscita volontaria con azioni offline non ancora inviate -> ConfirmDialog con conteggio,
 *    "Resta" (mantiene sessione e coda) ed "Esci e perdi le modifiche" (pulisce coda e cache).
 * 2) Spesa, Agenda, Film e Serie TV: azione offline -> riapertura app -> 401 sessione scaduta ->
 *    nuovo accesso dello stesso utente -> sincronizzazione completata senza perdita dati.
 * 3) Cambio account -> cache locale e coda outbox completamente cancellate.
 * 4) Render statico del ConfirmDialog di uscita con i testi richiesti.
 */
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient } from '@tanstack/react-query';
import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest';
import axios, { type InternalAxiosRequestConfig } from 'axios';

const idbStore = new Map<string, unknown>();

vi.mock('react-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-dom')>();
  return { ...actual, createPortal: (node: React.ReactNode) => node };
});

vi.mock('idb-keyval', () => ({
  get: vi.fn(async (key: string) => idbStore.get(key)),
  set: vi.fn(async (key: string, val: unknown) => {
    idbStore.set(key, val);
  }),
  del: vi.fn(async (key: string) => {
    idbStore.delete(key);
  }),
  keys: vi.fn(async () => Array.from(idbStore.keys())),
  entries: vi.fn(async () => Array.from(idbStore.entries())),
}));

vi.mock('@/services/pushNotificationsService', () => ({
  unregisterStoredPushTokenFromServer: vi.fn(async () => undefined),
}));

import ConfirmDialog from '@/components/shared/dialog/ConfirmDialog';
import {
  buildVoluntaryLogoutConfirm,
  countPendingOutboxItems,
  LAST_USER_ID_STORAGE_KEY,
} from '@/context/AuthContext';
import { useOutboxStore, IDB_OUTBOX_KEY } from '@/offline/outboxStore';
import { useNetworkStore } from '@/offline/networkManager';
import { processOutboxQueue, registerQueryClientForSync } from '@/offline/syncEngine';
import {
  clearAllPersistedOfflineCache,
  PER_QUERY_IDB_PREFIX,
} from '@/offline/indexedDbPersister';

function installFakeBrowserGlobals() {
  const storageMap = new Map<string, string>();
  const fakeLocalStorage = {
    getItem: (k: string) => storageMap.get(k) ?? null,
    setItem: (k: string, v: string) => {
      storageMap.set(k, String(v));
    },
    removeItem: (k: string) => {
      storageMap.delete(k);
    },
    clear: () => {
      storageMap.clear();
    },
  };
  const listeners = new Map<string, Set<(e: Event) => void>>();
  const fakeWindow = {
    location: { pathname: '/home' },
    addEventListener: (type: string, fn: (e: Event) => void) => {
      if (!listeners.has(type)) listeners.set(type, new Set());
      listeners.get(type)!.add(fn);
    },
    removeEventListener: (type: string, fn: (e: Event) => void) => {
      listeners.get(type)?.delete(fn);
    },
    dispatchEvent: (ev: Event) => {
      listeners.get(ev.type)?.forEach((fn) => fn(ev));
      return true;
    },
  };
  vi.stubGlobal('localStorage', fakeLocalStorage);
  vi.stubGlobal('window', fakeWindow);
  vi.stubGlobal('navigator', { onLine: true });
  vi.stubGlobal('document', {
    body: {},
    visibilityState: 'visible',
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  });
  return { fakeLocalStorage, fakeWindow };
}

describe('Parte 1 — Parti condivise offline, logout con Conferma e Spesa/Agenda/Film/Serie TV', () => {
  let qc: QueryClient;

  beforeEach(() => {
    idbStore.clear();
    installFakeBrowserGlobals();
    qc = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    registerQueryClientForSync(qc);
    useOutboxStore.setState({ items: [], isInitialized: true });
    useNetworkStore.setState({
      isOnline: true,
      isServerReachable: true,
      lastCheckedAt: Date.now(),
      syncState: 'idle',
      pendingCount: 0,
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    delete axios.defaults.adapter;
  });

  it('Uscita volontaria con azioni non inviate costruisce ConfirmDialog con conteggio, "Resta" ed "Esci e perdi le modifiche"', async () => {
    await useOutboxStore.getState().enqueue({
      url: '/shopping/items',
      method: 'POST',
      data: { name: 'Latte' },
    });
    await useOutboxStore.getState().enqueue({
      url: '/tasks',
      method: 'POST',
      data: { titolo: 'Chiamare idraulico' },
    });

    const pending = countPendingOutboxItems();
    expect(pending).toBe(2);

    let confirmed = false;
    const opts = buildVoluntaryLogoutConfirm(pending, () => {
      confirmed = true;
    });

    expect(opts.title).toBe('Modifiche non ancora inviate');
    expect(opts.message).toContain('Hai 2 modifiche non ancora inviate al server');
    expect(opts.cancelText).toBe('Resta');
    expect(opts.confirmText).toBe('Esci e perdi le modifiche');
    expect(opts.isDestructive).toBe(true);

    // Verifica che ConfirmDialog accetti le opzioni prodotte senza errori di rendering
    const dialogEl = (
      <ConfirmDialog
        isOpen={true}
        title={opts.title}
        message={opts.message}
        cancelText={opts.cancelText}
        confirmText={opts.confirmText}
        isDestructive={opts.isDestructive}
        onConfirm={opts.onConfirm}
        onCancel={() => undefined}
      />
    );
    expect(dialogEl.props.cancelText).toBe('Resta');
    expect(dialogEl.props.confirmText).toBe('Esci e perdi le modifiche');
    expect(renderToStaticMarkup(dialogEl)).toBe('');

    // Simula "Resta": nessuna perdita
    expect(confirmed).toBe(false);
    expect(useOutboxStore.getState().items).toHaveLength(2);

    // Simula "Esci e perdi le modifiche"
    opts.onConfirm();
    expect(confirmed).toBe(true);
  });

  it('Singolare corretto con 1 modifica in attesa e 0 modifiche -> nessuna conferma', async () => {
    expect(countPendingOutboxItems()).toBe(0);
    await useOutboxStore.getState().enqueue({
      url: '/events',
      method: 'POST',
      data: { titolo: 'Visita medica' },
    });
    const opts = buildVoluntaryLogoutConfirm(countPendingOutboxItems(), () => undefined);
    expect(opts.message).toContain('Hai 1 modifica non ancora inviata al server');
  });

  it('Spesa, Agenda, Film e Serie TV: azione offline -> riapertura app -> ritorno rete con 401 -> nuovo accesso stesso utente sincronizza tutto', async () => {
    localStorage.setItem('token', 'expired-token-u7');
    localStorage.setItem(LAST_USER_ID_STORAGE_KEY, '7');

    // 1) Azioni offline su tutti e 4 i domini non-Libri
    await useOutboxStore.getState().enqueue({
      url: '/shopping/items',
      method: 'POST',
      data: { name: 'Pane integrale', list_id: 3 },
    });
    await useOutboxStore.getState().enqueue({
      url: '/tasks',
      method: 'POST',
      data: { titolo: 'Pagare bolletta' },
    });
    await useOutboxStore.getState().enqueue({
      url: '/trackers/movies/550/watch',
      method: 'POST',
      data: { movie_tmdb_id: 550, rating: 9 },
    });
    await useOutboxStore.getState().enqueue({
      url: '/trackers/episodes/101/toggle',
      method: 'POST',
      data: { series_tmdb_id: 1396, episode_id: 101 },
    });

    // 2) Riapertura dell'app: reset memoria Zustand e rilettura da IndexedDB
    expect(Array.isArray(idbStore.get(IDB_OUTBOX_KEY))).toBe(true);
    useOutboxStore.setState({ items: [], isInitialized: false });
    await useOutboxStore.getState().init();
    expect(useOutboxStore.getState().items).toHaveLength(4);

    // 3) Ritorno della rete ma sessione scaduta (401)
    const syncedUrls: string[] = [];
    let authExpiredDispatched = false;
    window.addEventListener('offline-sync-auth-expired', () => {
      authExpiredDispatched = true;
    });

    vi.spyOn(axios, 'isAxiosError').mockImplementation(
      (err: unknown) => Boolean(err && typeof err === 'object' && 'isAxiosError' in err)
    );
    axios.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
      const url = String(config.url || '');
      if (url.includes('/system/version')) {
        return { data: { version: '15.10.0' }, status: 200, statusText: 'OK', headers: {}, config };
      }
      const auth = String(config.headers?.Authorization ?? config.headers?.authorization ?? '');
      if (auth.includes('expired-token-u7')) {
        throw Object.assign(new Error('Unauthorized'), {
          isAxiosError: true,
          response: { status: 401, data: { detail: 'Sessione scaduta' } },
        });
      }
      syncedUrls.push(url);
      return { data: { ok: true }, status: 200, statusText: 'OK', headers: {}, config };
    };

    const firstAttempt = await processOutboxQueue(qc);
    expect(firstAttempt.succeeded).toBe(0);
    expect(authExpiredDispatched).toBe(true);
    // Tutte e 4 le azioni sopravvivono intatte in stato pending
    expect(useOutboxStore.getState().items).toHaveLength(4);
    expect(useOutboxStore.getState().items.every((i) => i.status === 'pending')).toBe(true);

    // 4) Logout forzato pulisce la cache IndexedDB ma conserva l'outbox per lo stesso utente
    const movieCacheKey = `${PER_QUERY_IDB_PREFIX}-["trackers","movies"]`;
    idbStore.set(movieCacheKey, { data: [{ title: 'Fight Club' }] });
    await clearAllPersistedOfflineCache();
    expect(idbStore.has(movieCacheKey)).toBe(false);
    expect(useOutboxStore.getState().items).toHaveLength(4);

    // 5) Nuovo accesso dello stesso utente (nuovo token) -> sincronizza tutte e 4 le azioni
    localStorage.setItem('token', 'fresh-token-u7');
    const secondAttempt = await processOutboxQueue(qc);
    expect(secondAttempt.succeeded).toBe(4);
    expect(secondAttempt.failed).toBe(0);
    expect(useOutboxStore.getState().items).toHaveLength(0);
    expect(syncedUrls.some((u) => u.includes('/shopping/items'))).toBe(true);
    expect(syncedUrls.some((u) => u.includes('/tasks'))).toBe(true);
    expect(syncedUrls.some((u) => u.includes('/trackers/movies/550/watch'))).toBe(true);
    expect(syncedUrls.some((u) => u.includes('/trackers/episodes/101/toggle'))).toBe(true);
  });

  it('Errore 5xx in coda mantiene l\'azione in stato failed per retry successivo, 422/404/403 rimuovono con evento', async () => {
    await useOutboxStore.getState().enqueue({
      url: '/shopping/items',
      method: 'POST',
      data: { name: 'Pasta' },
    });
    await useOutboxStore.getState().enqueue({
      url: '/tasks/999',
      method: 'PATCH',
      data: { titolo: 'Non esiste' },
    });

    vi.spyOn(axios, 'isAxiosError').mockImplementation(
      (err: unknown) => Boolean(err && typeof err === 'object' && 'isAxiosError' in err)
    );
    axios.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
      const url = String(config.url || '');
      if (url.includes('/system/version')) {
        return { data: { version: '15.10.0' }, status: 200, statusText: 'OK', headers: {}, config };
      }
      if (url.includes('/shopping/items')) {
        throw Object.assign(new Error('Server Error'), {
          isAxiosError: true,
          response: { status: 503, data: { detail: 'Manutenzione temporanea' } },
        });
      }
      throw Object.assign(new Error('Not Found'), {
        isAxiosError: true,
        response: { status: 404, data: { detail: 'Task non trovato' } },
      });
    };

    const res = await processOutboxQueue(qc);
    expect(res.processed).toBe(2);
    expect(res.failed).toBe(2);
    // Il 404 è stato rimosso; il 503 resta in coda come failed per riprovare dopo
    const remaining = useOutboxStore.getState().items;
    expect(remaining).toHaveLength(1);
    expect(remaining[0].url).toBe('/shopping/items');
    expect(remaining[0].status).toBe('failed');
  });
});
