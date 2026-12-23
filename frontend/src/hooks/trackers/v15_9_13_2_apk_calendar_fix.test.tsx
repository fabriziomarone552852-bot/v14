import { renderToStaticMarkup } from 'react-dom/server';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import {
  QueryClient,
  QueryClientProvider,
  QueryObserver,
  keepPreviousData,
  onlineManager,
} from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { movieKeys } from '@/hooks/queries/movieKeys';
import { seriesKeys } from '@/hooks/queries/seriesKeys';
import {
  getMovieCollectionsSummaryQueryOptions,
  getMovieFullStatsQueryOptions,
  getMovieWatchCalendarQueryOptions,
} from '@/hooks/queries/useMovieQueries';
import {
  getFullSeriesStatsQueryOptions,
  getSeriesWatchCalendarQueryOptions,
} from '@/hooks/queries/useTrackersQueries';
import {
  getAdjacentPrefetchMonths,
  getCalendarMonthBounds,
} from '@/hooks/trackers/watchCalendarPrefetchUtils';
import {
  computeWatchCalendarLoadGuardState,
  executeWatchCalendarRetry,
} from '@/hooks/trackers/useWatchCalendarLoadGuard';
import { FranchiseTrackerList } from '@/components/trackers/shared/stats/FranchiseTrackerList';
import { MobileMovieStatsModal } from '@/mobile/components/trackers/movies/stats/MobileMovieStatsModal';
import { MobileMovieStatsCalendarModal } from '@/mobile/components/trackers/movies/stats/MobileMovieStatsCalendarModal';
import { MobileSeriesStatsModal } from '@/mobile/components/trackers/series/stats/MobileSeriesStatsModal';
import { MobileSeriesStatsCalendarModal } from '@/mobile/components/trackers/series/stats/MobileSeriesStatsCalendarModal';
import { MobileTrackerStatsCalendarModal } from '@/mobile/components/trackers/shared/stats/MobileTrackerStatsCalendarModal';
import { MovieCalendarStatsView } from '@/components/trackers/movies/stats/MovieCalendarStatsView';
import { SeriesCalendarStatsView } from '@/components/trackers/series/stats/SeriesCalendarStatsView';
import type { Movie, MovieFullStats, MovieWatchCalendarItem } from '@/types/movies';
import type { TVFullStats, WatchCalendarApiItem } from '@/types/trackers';

/**
 * Simula il pool HTTP/1.1 di Android System WebView verso il proxy locale Tailscale
 * (`http://127.0.0.1:8088`): massimo 6 connessioni TCP concorrenti per origine, coda FIFO
 * per tutte le richieste eccedenti e supporto reale ad `AbortSignal`.
 */
function createSixSocketOriginTransport(
  handler: (url: string, config?: { params?: Record<string, string>; signal?: AbortSignal }) => Promise<unknown>
) {
  const MAX_SOCKETS = 6;
  let activeSockets = 0;
  let peakSockets = 0;
  const requestedUrls: string[] = [];

  type QueuedJob = {
    url: string;
    config?: { params?: Record<string, string>; signal?: AbortSignal };
    resolve: (val: unknown) => void;
    reject: (err: unknown) => void;
  };
  const pendingQueue: QueuedJob[] = [];

  const pump = () => {
    while (activeSockets < MAX_SOCKETS && pendingQueue.length > 0) {
      const job = pendingQueue.shift()!;
      if (job.config?.signal?.aborted) {
        job.reject(new Error('CanceledError'));
        continue;
      }
      activeSockets += 1;
      if (activeSockets > peakSockets) peakSockets = activeSockets;

      let finished = false;
      const onAbort = () => {
        if (finished) return;
        finished = true;
        activeSockets -= 1;
        job.reject(new Error('CanceledError'));
        pump();
      };
      job.config?.signal?.addEventListener('abort', onAbort, { once: true });

      handler(job.url, job.config)
        .then((res) => {
          if (finished) return;
          finished = true;
          job.config?.signal?.removeEventListener('abort', onAbort);
          activeSockets -= 1;
          job.resolve(res);
          pump();
        })
        .catch((err) => {
          if (finished) return;
          finished = true;
          job.config?.signal?.removeEventListener('abort', onAbort);
          activeSockets -= 1;
          job.reject(err);
          pump();
        });
    }
  };

  const getFn = (
    url: string,
    config?: { params?: Record<string, string>; signal?: AbortSignal }
  ): Promise<unknown> => {
    requestedUrls.push(url);
    return new Promise((resolve, reject) => {
      pendingQueue.push({ url, config, resolve, reject });
      pump();
    });
  };

  return {
    getFn,
    requestedUrls,
    getActiveSockets: () => activeSockets,
    getPeakSockets: () => peakSockets,
    getQueuedCount: () => pendingQueue.length,
  };
}

function makeApkQueryClient(retry: number | boolean = 1): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        networkMode: 'offlineFirst',
        staleTime: 1000 * 60 * 5,
        gcTime: 1000 * 60 * 60 * 24 * 7,
        retry,
      },
    },
  });
}

function build24SagaMovies(): Movie[] {
  return Array.from({ length: 24 }, (_, idx) => ({
    id: idx + 1,
    tmdb_id: 1000 + idx,
    title: `Film Saga ${idx + 1}`,
    status: idx % 2 === 0 ? 'watched' : 'to_watch',
    is_rewatching: false,
    is_obtained: false,
    watch_count: idx % 2 === 0 ? 1 : 0,
    collection_id: 500 + idx,
    collection_name: `Collezione ${idx + 1}`,
    collection_poster_path: `/coll-${idx + 1}.jpg`,
    poster_path: `/movie-${idx + 1}.jpg`,
  }));
}

function makeMinimalMovieStats(): MovieFullStats {
  return {
    general_stats: {
      movies_last_month: 2,
      movies_last_year: 20,
      hours_last_month: 4,
      hours_last_year: 40,
      minutes_last_month: 240,
      minutes_last_year: 2400,
      movies_watched_total: 12,
      movies_to_watch_total: 12,
    },
    total_watch_time: { days: 1, hours: 16, minutes: 0, total_minutes: 2400 },
    completion_rate: { watched: 12, to_watch: 12, percentage: 50 },
    watchlist_forecast: { estimated_date: '2027-03-01' },
    viewing_habits: { by_day: { Sabato: 5 }, by_hour: { Sera: 12 } },
    personal_records: { max_movies_in_day: '2', max_movies_day: '2026-12-10' },
    ratings_distribution: [],
    ratings_by_genre: [],
    top_10_movies: [],
    most_rewatched: [],
    rewatch_comparison: { first_watch_hours: 36, rewatch_hours: 4 },
    guilty_pleasures: [],
    platform_distribution: [],
    genres_distribution: [],
    genres_in_list_distribution: [],
    time_trend: {},
    is_period_filtered: false,
  };
}

function makeMinimalSeriesStats(): TVFullStats {
  return {
    general_stats: {
      episodes_last_month: 8,
      episodes_last_year: 90,
      series_completed_last_month: 1,
      series_completed_last_year: 4,
      series_watching_last_month: 2,
      series_watching_last_year: 3,
      series_to_watch_last_month: 1,
      series_to_watch_last_year: 2,
      series_dropped_last_month: 0,
      series_dropped_last_year: 0,
    },
    total_watch_time: { days: 3, hours: 2, minutes: 0 },
    completion_rate: { completed: 4, dropped: 0, percentage: 100 },
    watchlist_forecast: { estimated_date: '2027-05-01', remaining_minutes: 600, daily_pace: 20 },
    viewing_habits: { by_day: { Dom: 60 }, by_day_episodes: { Dom: 2 } },
    personal_records: { max_episodes_in_day: 5, max_episodes_day: '2026-12-12' },
    time_trend: {},
    genres_distribution: [],
    genres_completed_distribution: [],
    platform_distribution: [],
    series_ratings_distribution: [],
    episode_ratings_distribution: [],
    ratings_by_genre: [],
    top_10_series: [],
    satisfaction_index: [],
    most_rewatched: [],
    most_rewatched_episodes: [],
    guilty_pleasures: [],
    rewatch_comparison: { first_watch_hours: 70, rewatch_hours: 4 },
    graveyard: [],
    is_period_filtered: false,
  };
}

describe('v15.9.13.2 — Fix Blocco Calendario Film su APK Android & Guardia Riprova', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    onlineManager.setOnline(true);
    if (typeof globalThis.window === 'undefined') {
      (globalThis as unknown as { window: { innerWidth: number } }).window = { innerWidth: 390 };
    }
  });

  afterEach(() => {
    onlineManager.setOnline(true);
  });

  it('Sequenza 1 (Calendario Film aperto per primo su APK a 6 socket): 0 chiamate /extras, watch-calendar non resta mai bloccato dietro le 24 saghe', async () => {
    const qc = makeApkQueryClient();
    const now = new Date();
    const bounds = getCalendarMonthBounds(now.getFullYear(), now.getMonth());
    const movies24 = build24SagaMovies();

    qc.setQueryData(movieKeys.summary(), movies24);
    qc.setQueryData(getMovieFullStatsQueryOptions().queryKey, makeMinimalMovieStats());

    let releaseCollectionsSummary!: () => void;
    const transport = createSixSocketOriginTransport(async (url, config) => {
      if (url === '/trackers/movies/collections-summary') {
        // Anche se TMDB impiega secondi al primo avvio per calcolare le saghe, occupa 1 SOLO socket su 6!
        await new Promise<void>((res) => {
          releaseCollectionsSummary = res;
        });
        return {
          '500': { collection_id: 500, part_ids: [1000, 9999], poster_path: '/coll-1.jpg' },
        };
      }
      if (url === '/trackers/movies/watch-calendar') {
        const start = config?.params?.start_date ?? bounds.startStr;
        return [
          {
            log_id: 1,
            date_str: start.slice(0, 8) + '14',
            movie_tmdb_id: 1000,
            movie_title: 'La Compagnia dell\'Anello',
            poster_path: '/lotr.jpg',
            watched_at: `${start.slice(0, 8)}14T21:00:00Z`,
            rating: 9,
          },
        ] satisfies MovieWatchCalendarItem[];
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    vi.spyOn(api, 'get').mockImplementation(
      transport.getFn as unknown as typeof api.get
    );

    // 1. Apertura Statistiche Film (Panoramica + FranchiseTrackerList con 24 saghe)
    const statsHtml = renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <MobileMovieStatsModal isOpen={true} onClose={() => undefined} />
      </QueryClientProvider>
    );
    expect(statsHtml).toContain('Saghe &amp; Collezioni');

    const collectionsObserver = new QueryObserver(qc, getMovieCollectionsSummaryQueryOptions());
    const unsubCollections = collectionsObserver.subscribe(() => undefined);

    // Verifica cruciale: NESSUNA raffica di 24 `/extras`, solo 1 chiamata `/collections-summary` (5 socket liberi su 6!)
    expect(transport.requestedUrls.filter((u) => u.includes('/extras'))).toHaveLength(0);
    expect(transport.requestedUrls).toEqual(['/trackers/movies/collections-summary']);
    expect(transport.getActiveSockets()).toBe(1);
    expect(transport.getQueuedCount()).toBe(0);

    // 2. Apertura immediata Calendario Film MENTRE `/collections-summary` è ancora in corso
    const movieCalObserver = new QueryObserver<MovieWatchCalendarItem[]>(qc, {
      ...getMovieWatchCalendarQueryOptions(bounds.startStr, bounds.endStr),
      placeholderData: keepPreviousData,
    });
    const unsubMovieCal = movieCalObserver.subscribe(() => undefined);

    await vi.waitFor(() => {
      expect(movieCalObserver.getCurrentResult().isSuccess).toBe(true);
    });

    // Il mese corrente si è caricato SUBITO senza attendere `collections-summary`!
    for (const neighbor of getAdjacentPrefetchMonths(now.getFullYear(), now.getMonth(), now)) {
      await qc.prefetchQuery(
        getMovieWatchCalendarQueryOptions(neighbor.startStr, neighbor.endStr)
      );
    }

    const calHtml = renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <MobileMovieStatsCalendarModal isOpen={true} onClose={() => undefined} />
      </QueryClientProvider>
    );
    expect(calHtml).not.toContain('Caricamento...');
    expect(calHtml).toContain('1 film');
    expect(calHtml).toContain('La Compagnia dell&#x27;Anello');

    // Sblocca `/collections-summary` e verifica il calcolo `1/2` in `FranchiseTrackerList`
    releaseCollectionsSummary();
    await vi.waitFor(() => {
      expect(collectionsObserver.getCurrentResult().isSuccess).toBe(true);
    });
    const franchiseHtml = renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <FranchiseTrackerList movies={movies24} />
      </QueryClientProvider>
    );
    expect(franchiseHtml).toContain('1/2');

    unsubMovieCal();
    unsubCollections();
  });

  it('Sequenza 2 (Calendario Serie TV aperto per primo, poi Calendario Film): entrambi caricano immediatamente senza interferenze', async () => {
    const qc = makeApkQueryClient();
    const now = new Date();
    const bounds = getCalendarMonthBounds(now.getFullYear(), now.getMonth());
    const movies24 = build24SagaMovies();

    qc.setQueryData(movieKeys.summary(), movies24);
    qc.setQueryData(getFullSeriesStatsQueryOptions().queryKey, makeMinimalSeriesStats());
    qc.setQueryData(getMovieFullStatsQueryOptions().queryKey, makeMinimalMovieStats());

    const transport = createSixSocketOriginTransport(async (url, config) => {
      const start = config?.params?.start_date ?? bounds.startStr;
      if (url === '/trackers/series/watch-calendar') {
        return [
          {
            date_str: start.slice(0, 8) + '10',
            series_id: 1,
            series_tmdb_id: 2316,
            series_title: 'The Office',
            poster_path: '/office.jpg',
            episode_id: 501,
            season_number: 2,
            episode_number: 1,
            episode_title: 'The Dundies',
            watched_at: `${start.slice(0, 8)}10T20:30:00Z`,
          },
        ] satisfies WatchCalendarApiItem[];
      }
      if (url === '/trackers/movies/watch-calendar') {
        return [
          {
            log_id: 9,
            date_str: start.slice(0, 8) + '18',
            movie_tmdb_id: 1000,
            movie_title: 'Interstellar',
            poster_path: '/interstellar.jpg',
            watched_at: `${start.slice(0, 8)}18T21:15:00Z`,
          },
        ] satisfies MovieWatchCalendarItem[];
      }
      if (url === '/trackers/movies/collections-summary') {
        return {};
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    vi.spyOn(api, 'get').mockImplementation(
      transport.getFn as unknown as typeof api.get
    );

    // 1. Apertura Statistiche Serie TV -> Calendario Serie TV per primo
    renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <MobileSeriesStatsModal isOpen={true} onClose={() => undefined} />
      </QueryClientProvider>
    );
    const seriesCalObs = new QueryObserver<WatchCalendarApiItem[]>(qc, {
      ...getSeriesWatchCalendarQueryOptions(bounds.startStr, bounds.endStr),
      placeholderData: keepPreviousData,
    });
    const unsubSeries = seriesCalObs.subscribe(() => undefined);

    await vi.waitFor(() => {
      expect(seriesCalObs.getCurrentResult().isSuccess).toBe(true);
    });

    const seriesCalHtml = renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <MobileSeriesStatsCalendarModal isOpen={true} onClose={() => undefined} />
      </QueryClientProvider>
    );
    expect(seriesCalHtml).not.toContain('Caricamento...');
    expect(seriesCalHtml).toContain('1 ep');
    expect(seriesCalHtml).toContain('The Office');

    // 2. Passaggio a Statistiche Film -> Calendario Film
    const movieCalObs = new QueryObserver<MovieWatchCalendarItem[]>(qc, {
      ...getMovieWatchCalendarQueryOptions(bounds.startStr, bounds.endStr),
      placeholderData: keepPreviousData,
    });
    const unsubMovies = movieCalObs.subscribe(() => undefined);

    await vi.waitFor(() => {
      expect(movieCalObs.getCurrentResult().isSuccess).toBe(true);
    });

    const movieCalHtml = renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <MobileMovieStatsCalendarModal isOpen={true} onClose={() => undefined} />
      </QueryClientProvider>
    );
    expect(movieCalHtml).not.toContain('Caricamento...');
    expect(movieCalHtml).toContain('1 film');
    expect(movieCalHtml).toContain('Interstellar');
    expect(transport.getPeakSockets()).toBeLessThanOrEqual(6);

    unsubSeries();
    unsubMovies();
  });

  it('non lascia MAI "Caricamento..." per sempre: copre errore, query in pausa su Capacitor e timeout con recupero tramite "Riprova"', async () => {
    const now = new Date();
    const bounds = getCalendarMonthBounds(now.getFullYear(), now.getMonth());

    // --- CASO A: Timeout di caricamento lento + AbortSignal cancellato al tap su "Riprova" ---
    const timeoutGuard = computeWatchCalendarLoadGuardState({
      enabled: true,
      isPending: true,
      isPlaceholderData: false,
      isError: false,
      isPaused: false,
      isTimedOut: true,
    });
    expect(timeoutGuard.isLoading).toBe(false);
    expect(timeoutGuard.hasLoadIssue).toBe(true);
    expect(timeoutGuard.loadIssueReason).toBe('timeout');

    const mobileTimeoutHtml = renderToStaticMarkup(
      <MobileTrackerStatsCalendarModal
        isOpen={true}
        onClose={() => undefined}
        subtitle="Visioni Film"
        year={bounds.year}
        month={bounds.month}
        monthName="dicembre"
        weeks={[[1, 2, 3, 4, 5, 6, 7]]}
        daysMap={{}}
        totalCount={0}
        unitLabel="film"
        isLoading={timeoutGuard.isLoading}
        hasLoadIssue={timeoutGuard.hasLoadIssue}
        loadIssueMessage={timeoutGuard.loadIssueMessage}
        onRetryMonth={() => undefined}
        goToPrevMonth={() => undefined}
        goToNextMonth={() => undefined}
        goToToday={() => undefined}
      />
    );
    expect(mobileTimeoutHtml).not.toContain('Caricamento...');
    expect(mobileTimeoutHtml).not.toContain('0 film');
    expect(mobileTimeoutHtml).toContain('mobile-calendar-load-issue');
    expect(mobileTimeoutHtml).toContain('mobile-calendar-retry-btn');
    expect(mobileTimeoutHtml).toContain('Riprova');

    // Verifica reale dell'annullamento socket bloccato (`AbortSignal`) e ricaricamento al click su "Riprova"
    const qcHung = makeApkQueryClient(false);
    let firstAttemptSignal: AbortSignal | undefined;
    let callNum = 0;

    vi.spyOn(api, 'get').mockImplementation((_url: string, config?: unknown) => {
      callNum += 1;
      const sig = (config as { signal?: AbortSignal } | undefined)?.signal;
      if (callNum === 1) {
        firstAttemptSignal = sig;
        // Richiesta bloccata per sempre finché non viene abortita da "Riprova"
        return new Promise<MovieWatchCalendarItem[]>((_res, rej) => {
          sig?.addEventListener('abort', () => rej(new Error('CanceledError')), { once: true });
        });
      }
      return Promise.resolve<MovieWatchCalendarItem[]>([
        {
          log_id: 77,
          date_str: `${bounds.startStr.slice(0, 8)}05`,
          movie_tmdb_id: 42949,
          movie_title: 'Arthur e la guerra dei due mondi',
          poster_path: '/arthur.jpg',
          watched_at: `${bounds.startStr.slice(0, 8)}05T20:00:00Z`,
        },
      ]);
    });

    const hungKey = movieKeys.watchCalendar(bounds.startStr, bounds.endStr);
    const hungObs = new QueryObserver<MovieWatchCalendarItem[]>(
      qcHung,
      getMovieWatchCalendarQueryOptions(bounds.startStr, bounds.endStr)
    );
    const unsubHung = hungObs.subscribe(() => undefined);
    expect(hungObs.getCurrentResult().isFetching).toBe(true);
    expect(firstAttemptSignal?.aborted).toBe(false);

    // L'utente tocca "Riprova": abortisce il socket bloccato e scarica i dati freschi
    await executeWatchCalendarRetry(qcHung, hungKey, hungObs.refetch);
    expect(firstAttemptSignal?.aborted).toBe(true);
    await vi.waitFor(() => {
      expect(hungObs.getCurrentResult().isSuccess).toBe(true);
    });
    expect(hungObs.getCurrentResult().data).toHaveLength(1);
    unsubHung();

    // --- CASO B: Query in pausa (`fetchStatus === 'paused'` su Capacitor dopo calo temporaneo di rete) ---
    const qcPaused = makeApkQueryClient(1);
    qcPaused.setDefaultOptions({
      queries: {
        ...qcPaused.getDefaultOptions().queries,
        retry: 1,
        retryDelay: 20,
      },
    });
    let netAttempt = 0;
    vi.spyOn(api, 'get').mockImplementation(() => {
      netAttempt += 1;
      if (netAttempt === 1) {
        onlineManager.setOnline(false);
        return Promise.reject(new Error('ERR_NETWORK'));
      }
      return Promise.resolve<WatchCalendarApiItem[]>([]);
    });

    const pausedKey = seriesKeys.watchCalendar(bounds.startStr, bounds.endStr);
    const pausedObs = new QueryObserver<WatchCalendarApiItem[]>(
      qcPaused,
      getSeriesWatchCalendarQueryOptions(bounds.startStr, bounds.endStr)
    );
    const unsubPaused = pausedObs.subscribe(() => undefined);

    await vi.waitFor(() => {
      expect(pausedObs.getCurrentResult().fetchStatus).toBe('paused');
    });

    const pausedSnap = pausedObs.getCurrentResult();
    const pausedGuard = computeWatchCalendarLoadGuardState({
      enabled: true,
      isPending: pausedSnap.isPending,
      isPlaceholderData: pausedSnap.isPlaceholderData,
      isError: pausedSnap.isError,
      isPaused: pausedSnap.isPaused || pausedSnap.fetchStatus === 'paused',
      isTimedOut: false,
    });
    expect(pausedGuard.isLoading).toBe(false);
    expect(pausedGuard.hasLoadIssue).toBe(true);
    expect(pausedGuard.loadIssueReason).toBe('paused');

    // Tap su "Riprova": riallinea `onlineManager` e completa il fetch
    await executeWatchCalendarRetry(qcPaused, pausedKey, pausedObs.refetch);
    await vi.waitFor(() => {
      expect(pausedObs.getCurrentResult().isSuccess).toBe(true);
    });
    unsubPaused();

    // --- CASO C: Errore definitivo (`isError === true`) su Mobile e Desktop (mai falso "0 film"/"0 episodi") ---
    const qcErr = makeApkQueryClient(false);
    qcErr.setDefaultOptions({
      queries: {
        ...qcErr.getDefaultOptions().queries,
        retry: false,
        retryOnMount: false,
      },
    });
    vi.spyOn(api, 'get').mockRejectedValue(new Error('HTTP 503'));
    await expect(
      qcErr.fetchQuery(getMovieWatchCalendarQueryOptions(bounds.startStr, bounds.endStr))
    ).rejects.toThrow();
    await expect(
      qcErr.fetchQuery(getSeriesWatchCalendarQueryOptions(bounds.startStr, bounds.endStr))
    ).rejects.toThrow();

    const errHtml = renderToStaticMarkup(
      <QueryClientProvider client={qcErr}>
        <MobileMovieStatsCalendarModal isOpen={true} onClose={() => undefined} />
        <MovieCalendarStatsView />
        <SeriesCalendarStatsView />
      </QueryClientProvider>
    );
    expect(errHtml).not.toContain('Caricamento...');
    expect(errHtml).not.toContain('0 film');
    expect(errHtml).not.toContain('0 episodi');
    expect(errHtml).toContain('mobile-calendar-retry-btn');
    expect(errHtml).toContain('desktop-calendar-retry-btn');
    expect(errHtml).toContain('Impossibile caricare le visioni del mese.');
  });
});
