import fs from 'node:fs';
import path from 'node:path';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryObserver, onlineManager } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '@/api/apiService';
import YearSyncLoadOverlay from '@/components/year/YearSyncLoadOverlay';
import {
  computeWatchCalendarLoadGuardState,
  executeWatchCalendarRetry,
} from '@/hooks/trackers/useWatchCalendarLoadGuard';
import {
  getYearSyncLoadIssueMessage,
  getYearSyncQueryOptions,
  prefetchAdjacentYears,
  resolveVisibleYearData,
  type SyncYearApiPayload,
} from '@/hooks/useAgendaYear';

function makeTestQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });
}

function makeYearApiPayload(year: number, goalText: string): SyncYearApiPayload {
  return {
    year,
    entries: [
      {
        id: year * 10 + 1,
        user_id: 4,
        year,
        yearly_type: 'OY',
        yearly_field: goalText,
      },
    ],
    bingo: [
      { id: year * 10 + 2, user_id: 4, year, testo: `Bingo ${year}`, posizione: 2, done: false },
      { id: year * 10 + 1, user_id: 4, year, testo: `Bingo Primo ${year}`, posizione: 0, done: true },
    ],
    events: [],
    tasks: [],
    daily_entries: [
      {
        id: year * 10 + 5,
        user_id: 4,
        data_riferimento: `${year}-05-10`,
        tipo: 'PX',
        testo: '4',
      },
    ],
    habits: [],
  };
}

describe('v15.9.17 Blocco C (PERF-004) — /sync/year 1 GET, Cambio Anno Rapido, Overlay & Riprova', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    onlineManager.setOnline(true);
  });

  afterEach(() => {
    onlineManager.setOnline(true);
  });

  it('rimuove useYearAgendaData.ts inutilizzato ed esegue 1 sola GET /sync/year?year=YYYY con prefetch differito entro 6 connessioni APK', async () => {
    const legacyHookPath = path.resolve(
      __dirname,
      'useYearAgendaData.ts'
    );
    expect(fs.existsSync(legacyHookPath)).toBe(false);

    const requestedUrls: string[] = [];
    let activeRequests = 0;
    let peakConcurrentRequests = 0;

    vi.spyOn(api, 'get').mockImplementation((async (endpoint: string) => {
      requestedUrls.push(endpoint);
      activeRequests += 1;
      peakConcurrentRequests = Math.max(peakConcurrentRequests, activeRequests);
      await new Promise((r) => setTimeout(r, 15));
      activeRequests -= 1;
      const m = endpoint.match(/year=(\d+)/);
      const yr = m ? Number(m[1]) : 2026;
      return makeYearApiPayload(yr, `Obiettivo ${yr}`);
    }) as typeof api.get);

    const qc = makeTestQueryClient();
    const obs = new QueryObserver(qc, getYearSyncQueryOptions(2026));
    const unsub = obs.subscribe(() => {});

    // All'apertura parte UNA sola GET (/sync/year?year=2026), mai 6 o 18 GET!
    expect(requestedUrls).toEqual(['/sync/year?year=2026']);

    await vi.waitFor(() => {
      expect(obs.getCurrentResult().isSuccess).toBe(true);
    });

    const data2026 = obs.getCurrentResult().data!;
    expect(data2026.year).toBe(2026);
    expect(data2026.entries[0].yearly_field).toBe('Obiettivo 2026');
    expect(data2026.bingo.map((b) => b.testo)).toEqual(['Bingo Primo 2026', 'Bingo 2026']);
    expect(data2026.dailyEntries).toHaveLength(1);

    // Solo DOPO isSuccess parte il prefetch di year + 1 e year - 1
    prefetchAdjacentYears(qc, 2026);
    await vi.waitFor(() => {
      expect(qc.getQueryData(['yearSync', 2027])).toBeTruthy();
      expect(qc.getQueryData(['yearSync', 2025])).toBeTruthy();
    });

    expect(requestedUrls).toEqual([
      '/sync/year?year=2026',
      '/sync/year?year=2027',
      '/sync/year?year=2025',
    ]);
    expect(peakConcurrentRequests).toBeLessThanOrEqual(2);
    unsub();
  });

  it('passando velocemente da un anno all’altro (2026 -> 2025 -> 2024 -> 2023) annulla le richieste intermedie via AbortSignal e mostra solo i dati dell’anno finale anche con risposte fuori ordine', async () => {
    const pendingMap = new Map<
      number,
      { resolve: (v: SyncYearApiPayload) => void; signal?: AbortSignal }
    >();

    vi.spyOn(api, 'get').mockImplementation(((endpoint: string, options?: { signal?: AbortSignal }) => {
      const m = endpoint.match(/year=(\d+)/);
      const yr = m ? Number(m[1]) : 2026;
      if (yr === 2026) {
        return Promise.resolve(makeYearApiPayload(2026, 'Obiettivo 2026'));
      }
      return new Promise<SyncYearApiPayload>((resolve) => {
        pendingMap.set(yr, { resolve, signal: options?.signal });
      });
    }) as typeof api.get);

    const qc = makeTestQueryClient();
    const obs = new QueryObserver(qc, getYearSyncQueryOptions(2026));
    const unsub = obs.subscribe(() => {});

    await vi.waitFor(() => {
      expect(obs.getCurrentResult().data?.year).toBe(2026);
    });

    // Cambio rapido dell'anno selezionato: 2026 -> 2025 -> 2024 -> 2023
    obs.setOptions(getYearSyncQueryOptions(2025));
    obs.setOptions(getYearSyncQueryOptions(2024));
    obs.setOptions(getYearSyncQueryOptions(2023));

    // Le chiamate intermedie (2025 e 2024) vengono annullate automaticamente tramite AbortSignal
    expect(pendingMap.get(2025)?.signal?.aborted).toBe(true);
    expect(pendingMap.get(2024)?.signal?.aborted).toBe(true);
    expect(pendingMap.get(2023)?.signal?.aborted).toBe(false);

    // Mentre il 2023 carica: nessun dato del 2026 viene mostrato sul 2023 e l'overlay mostra il cerchio di caricamento
    const whileLoading = obs.getCurrentResult();
    expect(resolveVisibleYearData(whileLoading.data, 2023)).toBeUndefined();
    const guardLoading = computeWatchCalendarLoadGuardState({
      enabled: true,
      isPending: whileLoading.isPending,
      isPlaceholderData: false,
      isError: whileLoading.isError,
      isPaused: whileLoading.fetchStatus === 'paused',
      isTimedOut: false,
    });
    expect(guardLoading.isLoading).toBe(true);
    const loadingHtml = renderToStaticMarkup(
      <YearSyncLoadOverlay
        isLoading={guardLoading.isLoading}
        hasLoadIssue={guardLoading.hasLoadIssue}
        loadIssueMessage={getYearSyncLoadIssueMessage(guardLoading.loadIssueReason)}
        onRetry={() => {}}
        testIdPrefix="desktop-year"
      />
    );
    expect(loadingHtml).toContain('desktop-year-loading-overlay');

    // Arriva il 2023 e subito dopo (fuori ordine) risolve anche la vecchia promise del 2024
    pendingMap.get(2023)?.resolve(makeYearApiPayload(2023, 'Obiettivo Finale 2023'));
    await vi.waitFor(() => {
      expect(obs.getCurrentResult().data?.year).toBe(2023);
    });
    pendingMap.get(2024)?.resolve(makeYearApiPayload(2024, 'Obiettivo Tardivo 2024'));

    // A schermo resta saldamente il 2023 con i suoi dati
    const finalVisible = resolveVisibleYearData(obs.getCurrentResult().data, 2023);
    expect(finalVisible?.year).toBe(2023);
    expect(finalVisible?.entries[0].yearly_field).toBe('Obiettivo Finale 2023');
    unsub();
  });

  it('mostra l’overlay "Riprova" su errore, pausa offline o timeout, e ricarica l’anno selezionato al clic', async () => {
    let shouldFail = true;
    vi.spyOn(api, 'get').mockImplementation(((endpoint: string) => {
      const m = endpoint.match(/year=(\d+)/);
      const yr = m ? Number(m[1]) : 2025;
      if (shouldFail) {
        return Promise.reject(new Error('Server temporaneamente assente'));
      }
      return Promise.resolve(makeYearApiPayload(yr, `Obiettivo Recuperato ${yr}`));
    }) as typeof api.get);

    const qc = makeTestQueryClient();
    const opts = getYearSyncQueryOptions(2025);
    const obs = new QueryObserver(qc, opts);
    const unsub = obs.subscribe(() => {});

    await vi.waitFor(() => {
      expect(obs.getCurrentResult().isError).toBe(true);
    });

    const errRes = obs.getCurrentResult();
    const guardError = computeWatchCalendarLoadGuardState({
      enabled: true,
      isPending: errRes.isPending,
      isPlaceholderData: false,
      isError: errRes.isError,
      isPaused: errRes.fetchStatus === 'paused',
      isTimedOut: false,
    });
    expect(guardError.isLoading).toBe(false);
    expect(guardError.hasLoadIssue).toBe(true);

    const errHtml = renderToStaticMarkup(
      <YearSyncLoadOverlay
        isLoading={guardError.isLoading}
        hasLoadIssue={guardError.hasLoadIssue}
        loadIssueMessage={getYearSyncLoadIssueMessage(guardError.loadIssueReason)}
        onRetry={() => {}}
        testIdPrefix="mobile-year"
      />
    );
    expect(errHtml).toContain('mobile-year-load-issue');
    expect(errHtml).toContain('mobile-year-retry-btn');
    expect(errHtml).toContain('Riprova');

    // Anche in stato paused (APK offline) o timeout spegne lo spinner ed espone "Riprova"
    for (const simulated of [
      { isPaused: true, isTimedOut: false, expectedReason: 'paused' as const },
      { isPaused: false, isTimedOut: true, expectedReason: 'timeout' as const },
    ]) {
      const g = computeWatchCalendarLoadGuardState({
        enabled: true,
        isPending: true,
        isPlaceholderData: false,
        isError: false,
        isPaused: simulated.isPaused,
        isTimedOut: simulated.isTimedOut,
      });
      expect(g.isLoading).toBe(false);
      expect(g.hasLoadIssue).toBe(true);
      expect(g.loadIssueReason).toBe(simulated.expectedReason);
      expect(getYearSyncLoadIssueMessage(g.loadIssueReason)).toBeTruthy();
    }

    // Il server torna disponibile e l'utente tocca "Riprova"
    shouldFail = false;
    await executeWatchCalendarRetry(qc, opts.queryKey, obs.refetch);

    await vi.waitFor(() => {
      expect(obs.getCurrentResult().isSuccess).toBe(true);
    });
    expect(obs.getCurrentResult().data?.entries[0].yearly_field).toBe('Obiettivo Recuperato 2025');
    unsub();
  });
});
