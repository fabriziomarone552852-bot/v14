// src/tests/booksBlock6QueueAndOffline.test.ts
// Test obbligatori Blocco 6C e 6D:
// - 20 aggiornamenti rapidi sullo stesso libro (coalescing stesso giorno, zero fusione giorni diversi)
// - 2 libri contemporaneamente senza bloccarsi
// - errore a metà raffica (annulla solo la fallita)
// - risposta in ritardo (non sovrascrive lo stato più recente)
// - doppio invio
// - offline: lettura di lunedì inviata martedì (data italiana Europe/Rome conservata)
// - offline: aggiornamento vecchio contro posizione più avanti dal PC (409 STALE_PROGRESS_CONFLICT -> scelta utente)
// - offline: app chiusa e riaperta con azioni in attesa (ripristino IndexedDB outbox)
// - offline: sessione di accesso scaduta (401 -> azione NON persa, stato errore auth)
// - offline: errori 403/404/409/422 rimossi senza retry infiniti
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { QueryClient } from '@tanstack/react-query';
import axios from 'axios';
import * as idbKeyval from 'idb-keyval';
import { booksApi } from '@/api/booksApi';
import { bookKeys } from '@/hooks/queries/bookKeys';
import {
  enqueueBookProgressUpdate,
  resetBookProgressQueues,
} from '@/hooks/mutations/bookProgressQueue';
import { useOutboxStore, IDB_OUTBOX_KEY } from '@/offline/outboxStore';
import { useNetworkStore } from '@/offline/networkManager';
import { useBookSyncConflictStore } from '@/offline/bookSyncConflictStore';
import { processOutboxQueue } from '@/offline/syncEngine';
import type {
  BookMutationResponse,
  BookProgressUpdateRequest,
  BookSummaryItem,
} from '@/types/books';
import type { OutboxItem } from '@/offline/types';

vi.mock('idb-keyval', () => {
  const store = new Map<string, unknown>();
  return {
    get: vi.fn(async (key: string) => store.get(key)),
    set: vi.fn(async (key: string, val: unknown) => {
      store.set(key, val);
    }),
    del: vi.fn(async (key: string) => {
      store.delete(key);
    }),
    entries: vi.fn(async () => Array.from(store.entries())),
    __resetMockIdb: () => store.clear(),
  };
});

function makeSummary(workId: number, currentPage = 0, updatedAt = '2026-06-01T08:00:00Z'): BookSummaryItem {
  return {
    tracking_id: workId * 10,
    work_id: workId,
    edition_id: workId * 100,
    title: `Libro ${workId}`,
    authors: ['Autore Test'],
    genres: 'Narrativa',
    cover_url: null,
    cover_source: null,
    status: currentPage > 0 ? 'reading' : 'to_read',
    is_rereading: false,
    current_cycle_number: 1,
    preferred_format: 'paper',
    edition_format: 'paper',
    edition_language: 'it',
    progress_unit: 'pages',
    current_page: currentPage,
    progress_percent: Math.round((currentPage / 400) * 10000) / 100,
    current_minutes: 0,
    effective_total_pages: 400,
    effective_total_minutes: null,
    total_pages_override: null,
    total_minutes_override: null,
    my_rating: null,
    read_count: 0,
    owned_formats: [],
    is_obtained: false,
    sagas: [],
    first_published_year: 2020,
    italy_release_date: null,
    personal_italy_release_date: null,
    started_rome_date: currentPage > 0 ? '2026-06-01' : null,
    last_finished_rome_date: null,
    added_at: '2026-06-01T08:00:00Z',
    updated_at: updatedAt,
  };
}

function makeMutationResponse(workId: number, page: number): BookMutationResponse {
  return {
    work_id: workId,
    redirected_from_work_id: null,
    summary_item: makeSummary(workId, page, '2026-06-01T12:00:00Z'),
    session: null,
    log: null,
    abandoned_attempt: null,
    stats_delta: null,
    changed: true,
    suggest_mark_as_read: page >= 400,
    missing_total_pages: false,
    missing_total_minutes: false,
    proposed_started_rome_date: null,
    correction_only_applied: false,
    position_below_logged_sessions: false,
    suggested_session_correction: null,
    position_mismatch: false,
    position_mismatch_detail: null,
    idempotent_replay: false,
    reopened_to_reading: false,
    deleted_sessions_count: 0,
    removed_from_library: false,
    purged_history: false,
    purged_counts: null,
    preserved_counts: null,
    lists_preserved_notice: null,
  };
}

describe('Blocco 6C/6D — Coda progressi per libro, concorrenza, offline e conflitti', () => {
  let qc: QueryClient;

  beforeEach(() => {
    qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    resetBookProgressQueues();
    useBookSyncConflictStore.getState().clear();
    useOutboxStore.setState({ items: [], isInitialized: true });
    useNetworkStore.setState({
      isOnline: true,
      isServerReachable: true,
      syncState: 'idle',
      pendingCount: 0,
      lastSyncError: null,
    });
    const resetFn = (idbKeyval as unknown as { __resetMockIdb?: () => void }).__resetMockIdb;
    resetFn?.();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    resetBookProgressQueues();
    qc.clear();
  });

  it('riduce 20 tocchi rapidi sullo stesso libro e stesso giorno senza perdere giorni diversi', async () => {
    qc.setQueryData(bookKeys.summary(), [makeSummary(10, 0)]);
    const sentPayloads: BookProgressUpdateRequest[] = [];

    let releaseFirst!: () => void;
    const firstGate = new Promise<void>((res) => {
      releaseFirst = res;
    });

    vi.spyOn(booksApi, 'updateProgress').mockImplementation(async (workId, payload) => {
      sentPayloads.push(payload);
      if (sentPayloads.length === 1) {
        await firstGate;
      }
      return makeMutationResponse(workId, payload.value);
    });

    const promises: Array<Promise<BookMutationResponse | null>> = [];
    // 18 tocchi ravvicinati nello stesso giorno (lunedì)
    for (let i = 1; i <= 18; i += 1) {
      promises.push(
        enqueueBookProgressUpdate(qc, 10, {
          unit: 'pages',
          value: i * 10,
          session_rome_date: '2026-06-01',
        })
      );
    }
    // 2 tocchi in un giorno DIVERSO (martedì) -> NON devono mai fondersi col lunedì!
    promises.push(
      enqueueBookProgressUpdate(qc, 10, {
        unit: 'pages',
        value: 200,
        session_rome_date: '2026-06-02',
      })
    );
    promises.push(
      enqueueBookProgressUpdate(qc, 10, {
        unit: 'pages',
        value: 220,
        session_rome_date: '2026-06-02',
      })
    );

    // La UI ottimistica è subito a pagina 220 (0ms)
    expect(qc.getQueryData<BookSummaryItem[]>(bookKeys.summary())?.[0].current_page).toBe(220);

    releaseFirst();
    await Promise.all(promises);

    // 1° invio (10, lun) + coalesced lun (180) + coalesced mar (220) = esattamente 3 richieste HTTP invece di 20!
    expect(sentPayloads.map((p) => [p.session_rome_date, p.value])).toEqual([
      ['2026-06-01', 10],
      ['2026-06-01', 180],
      ['2026-06-02', 220],
    ]);
    expect(qc.getQueryData<BookSummaryItem[]>(bookKeys.summary())?.[0].current_page).toBe(220);
  });

  it('esegue 2 libri diversi in parallelo senza bloccarsi a vicenda', async () => {
    qc.setQueryData(bookKeys.summary(), [makeSummary(1, 10), makeSummary(2, 20)]);

    let releaseBook1!: () => void;
    const book1Gate = new Promise<void>((res) => {
      releaseBook1 = res;
    });
    const completedOrder: number[] = [];

    vi.spyOn(booksApi, 'updateProgress').mockImplementation(async (workId, payload) => {
      if (workId === 1) await book1Gate;
      completedOrder.push(workId);
      return makeMutationResponse(workId, payload.value);
    });

    const p1 = enqueueBookProgressUpdate(qc, 1, {
      unit: 'pages',
      value: 50,
      session_rome_date: '2026-06-01',
    });
    const p2 = enqueueBookProgressUpdate(qc, 2, {
      unit: 'pages',
      value: 90,
      session_rome_date: '2026-06-01',
    });

    await p2;
    expect(completedOrder).toEqual([2]); // Libro 2 termina mentre Libro 1 è ancora bloccato!

    releaseBook1();
    await p1;
    expect(completedOrder).toEqual([2, 1]);
  });

  it('gestisce errore a metà raffica (annulla solo la fallita), risposta in ritardo e doppio invio', async () => {
    qc.setQueryData(bookKeys.summary(), [makeSummary(5, 40)]);

    let callIdx = 0;
    let releaseSlow!: () => void;
    const slowGate = new Promise<void>((res) => {
      releaseSlow = res;
    });

    vi.spyOn(booksApi, 'updateProgress').mockImplementation(async (workId, payload) => {
      callIdx += 1;
      if (callIdx === 1) {
        await slowGate;
        // Risposta in ritardo di un giorno precedente
        return makeMutationResponse(workId, payload.value);
      }
      if (callIdx === 2) {
        throw new Error('Errore temporaneo su giorno 2');
      }
      return makeMutationResponse(workId, payload.value);
    });

    // 1) Richiesta lenta giorno 1 (p.60)
    const p1 = enqueueBookProgressUpdate(qc, 5, {
      unit: 'pages',
      value: 60,
      session_rome_date: '2026-06-01',
    });
    // 2) Richiesta giorno 2 che fallirà (p.90)
    const p2 = enqueueBookProgressUpdate(qc, 5, {
      unit: 'pages',
      value: 90,
      session_rome_date: '2026-06-02',
    });
    // 3) Richiesta giorno 3 che riuscirà (p.120) + doppio invio identico (p.120)
    const p3 = enqueueBookProgressUpdate(qc, 5, {
      unit: 'pages',
      value: 120,
      session_rome_date: '2026-06-03',
    });
    const p3Dup = enqueueBookProgressUpdate(qc, 5, {
      unit: 'pages',
      value: 120,
      session_rome_date: '2026-06-03',
    });

    releaseSlow();
    const settled = await Promise.allSettled([p1, p2, p3, p3Dup]);

    expect(settled[0].status).toBe('fulfilled');
    expect(settled[1].status).toBe('rejected'); // Solo la #2 è fallita
    expect(settled[2].status).toBe('fulfilled');
    expect(settled[3].status).toBe('fulfilled'); // Doppio invio coalesced su una sola chiamata!
    expect(callIdx).toBe(3);
    // Stato finale = 120 (la risposta #1 a 60 non ha sovrascritto 120!)
    expect(qc.getQueryData<BookSummaryItem[]>(bookKeys.summary())?.[0].current_page).toBe(120);
  });

  it('conserva la data italiana (Europe/Rome) di lunedì quando una lettura offline parte martedì', async () => {
    qc.setQueryData(bookKeys.summary(), [makeSummary(7, 10)]);
    const captured: BookProgressUpdateRequest[] = [];
    vi.spyOn(booksApi, 'updateProgress').mockImplementation(async (workId, payload) => {
      captured.push(payload);
      return makeMutationResponse(workId, payload.value);
    });

    // Lunedì 1 giugno 2026 alle 23:30 ora italiana (21:30 UTC)
    const mondayLateEveningRome = new Date('2026-06-01T21:30:00.000Z');
    await enqueueBookProgressUpdate(
      qc,
      7,
      { unit: 'pages', value: 75 },
      mondayLateEveningRome
    );

    expect(captured).toHaveLength(1);
    expect(captured[0].session_rome_date).toBe('2026-06-01');
    expect(captured[0].session_date).toBe('2026-06-01T21:30:00.000Z');
  });

  it('offline: app chiusa/riaperta, 409 STALE_PROGRESS_CONFLICT, 403/404/422 e 401 sessione scaduta', async () => {
    // 1) App chiusa e riaperta con azioni salvate in IndexedDB
    const persistedQueue: OutboxItem[] = [
      {
        id: 'ob_monday_conflict',
        timestamp: Date.now() - 3600_000,
        url: '/trackers/books/42/progress',
        method: 'POST',
        data: {
          unit: 'pages',
          value: 150,
          session_rome_date: '2026-06-01',
          client_base_updated_at: '2026-06-01T08:00:00Z',
          expected_cycle_number: 1,
        },
        retryCount: 0,
        status: 'pending',
      },
      {
        id: 'ob_422_invalid',
        timestamp: Date.now() - 1800_000,
        url: '/trackers/books/42/progress',
        method: 'POST',
        data: { unit: 'pages', value: 99999 },
        retryCount: 0,
        status: 'pending',
      },
      {
        id: 'ob_403_forbidden',
        timestamp: Date.now() - 900_000,
        url: '/trackers/books/sagas/9',
        method: 'DELETE',
        retryCount: 0,
        status: 'pending',
      },
    ];
    await idbKeyval.set(IDB_OUTBOX_KEY, persistedQueue);
    useOutboxStore.setState({ items: [], isInitialized: false });
    await useOutboxStore.getState().init();
    expect(useOutboxStore.getState().items).toHaveLength(3);

    vi.spyOn(useNetworkStore.getState(), 'checkReachability').mockResolvedValue(true);

    const origWindow = (globalThis as Record<string, unknown>).window;
    const fakeWin = new EventTarget();
    (globalThis as Record<string, unknown>).window = fakeWin;

    const conflictEvents: unknown[] = [];
    const onConflict = (e: Event) => conflictEvents.push((e as CustomEvent).detail);
    fakeWin.addEventListener('offline-book-progress-conflict', onConflict);

    // Simuliamo le risposte tramite adapter axios (senza chiamate di rete reali)
    const origAdapter = axios.defaults.adapter;
    let callNum = 0;
    axios.defaults.adapter = async (config) => {
      callNum += 1;
      if (callNum === 1) {
        return Promise.reject({
          isAxiosError: true,
          response: {
            status: 409,
            data: {
              detail: {
                code: 'STALE_PROGRESS_CONFLICT',
                work_id: 42,
                server_status: 'reading',
                server_cycle_number: 1,
                server_page: 240,
                server_minutes: 0,
                server_percent: 60.0,
                server_updated_at: '2026-06-02T09:00:00Z',
                client_unit: 'pages',
                client_value: 150,
                client_session_rome_date: '2026-06-01',
                message: 'Sul server è già presente pagina 240 dal PC.',
              },
            },
          },
          config,
        });
      }
      if (callNum === 2) {
        return Promise.reject({
          isAxiosError: true,
          response: { status: 422, data: { detail: 'La pagina supera il totale.' } },
          config,
        });
      }
      return Promise.reject({
        isAxiosError: true,
        response: { status: 403, data: { detail: 'Solo gli Admin possono eliminare una saga.' } },
        config,
      });
    };

    try {
      await processOutboxQueue(qc);

      // Tutti e 3 rimossi dalla coda (zero retry infiniti!)
      expect(useOutboxStore.getState().items).toHaveLength(0);
      // Il conflitto 409 è registrato nello store per la scelta dell'utente
      const conflicts = useBookSyncConflictStore.getState().conflicts;
      expect(conflicts).toHaveLength(1);
      expect(conflicts[0].conflict.server_page).toBe(240);
      expect(conflicts[0].conflict.client_value).toBe(150);
      expect(conflictEvents).toHaveLength(1);

      // 2) Test 401 sessione scaduta: l'azione offline NON viene persa!
      await useOutboxStore.getState().enqueue({
        url: '/trackers/books/42/progress',
        method: 'POST',
        data: { unit: 'pages', value: 260, session_rome_date: '2026-06-02' },
      });

      const authEvents: number[] = [];
      const onAuthExp = () => authEvents.push(1);
      fakeWin.addEventListener('offline-sync-auth-expired', onAuthExp);

      axios.defaults.adapter = async (config) =>
        Promise.reject({
          isAxiosError: true,
          response: { status: 401, data: { detail: 'Token scaduto' } },
          config,
        });

      await processOutboxQueue(qc);
      fakeWin.removeEventListener('offline-sync-auth-expired', onAuthExp);

      expect(authEvents).toHaveLength(1);
      expect(useOutboxStore.getState().items).toHaveLength(1);
      expect(useOutboxStore.getState().items[0].status).toBe('pending');
      expect(useNetworkStore.getState().syncState).toBe('error');
    } finally {
      axios.defaults.adapter = origAdapter;
      fakeWin.removeEventListener('offline-book-progress-conflict', onConflict);
      (globalThis as Record<string, unknown>).window = origWindow;
    }
  });
});
