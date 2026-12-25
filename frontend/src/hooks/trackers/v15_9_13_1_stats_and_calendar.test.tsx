import { renderToStaticMarkup } from 'react-dom/server';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import {
  QueryClient,
  QueryClientProvider,
  QueryObserver,
  keepPreviousData,
  type Query,
} from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { shouldPersistQuery } from '@/offline/indexedDbPersister';
import {
  getFullSeriesStatsQueryOptions,
  getSeriesWatchCalendarQueryOptions,
} from '@/hooks/queries/useTrackersQueries';
import {
  getMovieFullStatsQueryOptions,
  getMovieWatchCalendarQueryOptions,
} from '@/hooks/queries/useMovieQueries';
import {
  getAdjacentPrefetchMonths,
  getCalendarMonthBounds,
  resolveDisplayedCalendarMonth,
} from '@/hooks/trackers/watchCalendarPrefetchUtils';
import { MobileSeriesStatsModal } from '@/mobile/components/trackers/series/stats/MobileSeriesStatsModal';
import { MobileSeriesStatsOverviewSection } from '@/mobile/components/trackers/series/stats/MobileSeriesStatsOverviewSection';
import { MobileSeriesStatsHabitsSection } from '@/mobile/components/trackers/series/stats/MobileSeriesStatsHabitsSection';
import { MobileMovieStatsHabitsSection } from '@/mobile/components/trackers/movies/stats/MobileMovieStatsHabitsSection';
import { MobileMovieStatsCalendarModal } from '@/mobile/components/trackers/movies/stats/MobileMovieStatsCalendarModal';
import { MobileSeriesStatsCalendarModal } from '@/mobile/components/trackers/series/stats/MobileSeriesStatsCalendarModal';
import { MovieCalendarStatsView } from '@/components/trackers/movies/stats/MovieCalendarStatsView';
import { SeriesCalendarStatsView } from '@/components/trackers/series/stats/SeriesCalendarStatsView';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import type { TVFullStats, WatchCalendarApiItem } from '@/types/trackers';
import type { MovieFullStats } from '@/types/movies';

function makeTestQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });
}

function buildMockSeriesFullStats(graveyardCount = 0): TVFullStats {
  const currentYear = new Date().getFullYear().toString();
  return {
    general_stats: {
      episodes_last_month: 12,
      episodes_last_year: 54,
      series_completed_last_month: 1,
      series_completed_last_year: 5,
      series_watching_last_month: 2,
      series_watching_last_year: 4,
      series_to_watch_last_month: 1,
      series_to_watch_last_year: 3,
      series_dropped_last_month: 0,
      series_dropped_last_year: graveyardCount,
    },
    total_watch_time: { days: 2, hours: 5, minutes: 20 },
    completion_rate: { completed: 5, dropped: graveyardCount, percentage: 80 },
    watchlist_forecast: {
      estimated_date: '2027-04-15',
      remaining_minutes: 900,
      daily_pace: 12,
    },
    viewing_habits: {
      by_day: { Lun: 90 },
      by_day_episodes: { Lun: 2 },
    },
    personal_records: {
      max_episodes_in_day: 9,
      max_episodes_day: '2026-12-08',
    },
    time_trend: {
      [currentYear]: [
        { period: 'Gen', hours: 10, episodes: 20 },
        { period: 'Dic', hours: 18, episodes: 34 },
      ],
    },
    genres_distribution: [{ genre: 'Drama', count: 10, percentage: 50 }],
    genres_completed_distribution: [],
    platform_distribution: [{ platform: 'Netflix', percentage: 100 }],
    series_ratings_distribution: [],
    episode_ratings_distribution: [],
    ratings_by_genre: [],
    top_10_series: [{ title: 'The Office', rating: 4.5 }],
    satisfaction_index: [],
    most_rewatched: [],
    most_rewatched_episodes: [],
    guilty_pleasures: [],
    rewatch_comparison: { first_watch_hours: 35, rewatch_hours: 5 },
    graveyard: Array.from({ length: graveyardCount }, (_, idx) => ({
      title: `Serie Abbandonata ${idx + 1}`,
      abandoned_date: '2026-11-20',
    })),
    is_period_filtered: false,
  };
}

function buildMockMovieFullStats(): MovieFullStats {
  const currentYear = new Date().getFullYear().toString();
  return {
    general_stats: {
      movies_last_month: 3,
      movies_last_year: 27,
      hours_last_month: 6,
      hours_last_year: 54,
      minutes_last_month: 360,
      minutes_last_year: 3240,
      movies_watched_total: 27,
      movies_to_watch_total: 10,
    },
    total_watch_time: { days: 2, hours: 6, minutes: 0, total_minutes: 3240 },
    completion_rate: { watched: 27, to_watch: 10, percentage: 73 },
    watchlist_forecast: { estimated_date: '2027-02-01' },
    viewing_habits: { by_day: { Sabato: 10 }, by_hour: { Sera: 18 } },
    personal_records: { max_movies_in_day: '4', max_movies_day: '2026-08-07' },
    ratings_distribution: [],
    ratings_by_genre: [],
    top_10_movies: [],
    most_rewatched: [],
    rewatch_comparison: { first_watch_hours: 50, rewatch_hours: 4 },
    guilty_pleasures: [],
    platform_distribution: [],
    genres_distribution: [{ genre: 'Sci-Fi', count: 8, percentage: 40 }],
    genres_in_list_distribution: [{ genre: 'Sci-Fi', count: 12, percentage: 45 }],
    time_trend: {
      [currentYear]: [
        { period: 'Gen', movies: 12, hours: 24 },
        { period: 'Dic', movies: 15, hours: 30 },
      ],
    },
    is_period_filtered: false,
  };
}

describe('v15.9.13.1 — Stats Mobile Performance & Watch Calendar Prefetch', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    if (typeof globalThis.window === 'undefined') {
      (globalThis as unknown as { window: { innerWidth: number } }).window = { innerWidth: 1280 };
    }
  });

  it('excludes full-stats and watch-calendar from IndexedDB persistence while keeping catalog & details', () => {
    const fakeQuery = (queryKey: unknown[]): Query =>
      ({
        queryKey,
        state: { status: 'success' },
      }) as unknown as Query;

    expect(shouldPersistQuery(fakeQuery(['trackers', 'series', 'full-stats', null, null]))).toBe(false);
    expect(shouldPersistQuery(fakeQuery(['trackers', 'movies', 'full-stats', null, null]))).toBe(false);
    expect(
      shouldPersistQuery(fakeQuery(['trackers', 'series', 'watch-calendar', '2026-12-01', '2026-12-31']))
    ).toBe(false);
    expect(
      shouldPersistQuery(fakeQuery(['trackers', 'movies', 'watch-calendar', '2026-12-01', '2026-12-31']))
    ).toBe(false);

    expect(shouldPersistQuery(fakeQuery(['trackers', 'series', 'summary']))).toBe(true);
    expect(shouldPersistQuery(fakeQuery(['trackers', 'movies', 'summary']))).toBe(true);
    expect(shouldPersistQuery(fakeQuery(['trackers', 'series-detail', 2316]))).toBe(true);
    expect(shouldPersistQuery(fakeQuery(['trackers', 'movie-detail', 42949]))).toBe(true);
  });

  it('configures 15min staleTime on full-stats and session-wide Infinity staleTime on watch-calendar', () => {
    const sFull = getFullSeriesStatsQueryOptions();
    const mFull = getMovieFullStatsQueryOptions();
    expect(sFull.staleTime).toBe(15 * 60 * 1000);
    expect(sFull.refetchOnWindowFocus).toBe(false);
    expect(mFull.staleTime).toBe(15 * 60 * 1000);
    expect(mFull.refetchOnWindowFocus).toBe(false);

    const sCal = getSeriesWatchCalendarQueryOptions('2026-12-01', '2026-12-31');
    const mCal = getMovieWatchCalendarQueryOptions('2026-12-01', '2026-12-31');
    expect(sCal.staleTime).toBe(Infinity);
    expect(sCal.gcTime).toBe(Infinity);
    expect(mCal.staleTime).toBe(Infinity);
    expect(mCal.gcTime).toBe(Infinity);
  });

  it('derives yearly goal progress directly from full-stats time_trend without calling /stats and skips closed calendar query', () => {
    const qc = makeTestQueryClient();
    const currentYear = new Date().getFullYear();
    qc.setQueryData(['yearlyGoal', 'series', currentYear], { goal_value: 300 });
    qc.setQueryData(['yearlyGoal', 'movies', currentYear], { goal_value: 50 });

    const seriesStats = buildMockSeriesFullStats(30);
    const movieStats = buildMockMovieFullStats();
    qc.setQueryData(getFullSeriesStatsQueryOptions().queryKey, seriesStats);

    const getSpy = vi.spyOn(api, 'get');

    // 1) MobileSeriesStatsModal aperto con calendario chiuso e cache precaricata in idle dalla Dashboard:
    //    renderizza subito al 1° frame solo Panoramica (2G 5H) senza chiamare watch-calendar!
    const modalHtml = renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <MobileSeriesStatsModal isOpen={true} onClose={() => undefined} />
      </QueryClientProvider>
    );
    expect(modalHtml).toContain('2G 5H');
    expect(getSpy).not.toHaveBeenCalled();

    // 2) HabitsSection (Serie TV e Film) ricava 54 ep e 27 film da `time_trend` senza chiamare `/stats`
    const seriesHabitsHtml = renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <MobileSeriesStatsHabitsSection stats={seriesStats} />
      </QueryClientProvider>
    );
    expect(seriesHabitsHtml).toContain('Goal: 54/');

    const movieHabitsHtml = renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <MobileMovieStatsHabitsSection stats={movieStats} />
      </QueryClientProvider>
    );
    expect(movieHabitsHtml).toContain('Goal: 27/');
    expect(getSpy).not.toHaveBeenCalled();
  });

  it('limits Cimitero delle Serie to top 5 items with Mostra tutte (30) button and renders static ReadonlyStarRating', () => {
    const stats = buildMockSeriesFullStats(30);
    const html = renderToStaticMarkup(
      <>
        <MobileSeriesStatsOverviewSection stats={stats} />
        <StarRating value={4.5} readonly hideNumber />
      </>
    );

    expect(html).toContain('Serie Abbandonata 1');
    expect(html).toContain('Serie Abbandonata 5');
    expect(html).not.toContain('Serie Abbandonata 6');
    expect(html).toContain('Mostra tutte (30)');

    // ReadonlyStarRating: nessun role="slider" e nessun <linearGradient>
    expect(html).not.toContain('role="slider"');
    expect(html).not.toContain('<linearGradient');
    expect(html).toContain('inset(0 50% 0 0)');
  });

  it('computes adjacent prefetch months excluding future months', () => {
    const refDec2026 = new Date(2026, 11, 23); // Dicembre 2026

    // Sul mese corrente (Dic 2026): precarica solo Nov 2026, MAI Gen 2027 (futuro)
    const fromCurrent = getAdjacentPrefetchMonths(2026, 11, refDec2026);
    expect(fromCurrent.map((m) => m.startStr)).toEqual(['2026-11-01']);

    // Su un mese passato (Nov 2026): precarica sia Ott 2026 sia Dic 2026
    const fromPast = getAdjacentPrefetchMonths(2026, 10, refDec2026);
    expect(fromPast.map((m) => m.startStr)).toEqual(['2026-10-01', '2026-12-01']);
  });

  it('never renders "0 film" / "0 ep" / "0 episodi" while calendar data is pending, and renders 0 only after empty data arrives', () => {
    const qcPending = makeTestQueryClient();
    const pendingHtml = renderToStaticMarkup(
      <QueryClientProvider client={qcPending}>
        <MobileMovieStatsCalendarModal isOpen={true} onClose={() => undefined} />
        <MobileSeriesStatsCalendarModal isOpen={true} onClose={() => undefined} />
        <MovieCalendarStatsView />
        <SeriesCalendarStatsView />
      </QueryClientProvider>
    );

    expect(pendingHtml).toContain('mobile-calendar-grid-loading');
    expect(pendingHtml).toContain('desktop-movie-calendar-loading');
    expect(pendingHtml).toContain('desktop-series-calendar-loading');
    expect(pendingHtml).not.toContain('Caricamento...');
    expect(pendingHtml).not.toContain('0 film');
    expect(pendingHtml).not.toContain('0 ep');
    expect(pendingHtml).not.toContain('0 episodi');

    // Quando la cache contiene effettivamente `[]` (risposta arrivata vuota): mostra i contatori a 0
    const now = new Date();
    const bounds = getCalendarMonthBounds(now.getFullYear(), now.getMonth());
    const qcLoadedEmpty = makeTestQueryClient();
    qcLoadedEmpty.setQueryData(
      getMovieWatchCalendarQueryOptions(bounds.startStr, bounds.endStr).queryKey,
      []
    );
    qcLoadedEmpty.setQueryData(
      getSeriesWatchCalendarQueryOptions(bounds.startStr, bounds.endStr).queryKey,
      []
    );

    const loadedEmptyHtml = renderToStaticMarkup(
      <QueryClientProvider client={qcLoadedEmpty}>
        <MobileMovieStatsCalendarModal isOpen={true} onClose={() => undefined} />
        <MobileSeriesStatsCalendarModal isOpen={true} onClose={() => undefined} />
        <MovieCalendarStatsView />
        <SeriesCalendarStatsView />
      </QueryClientProvider>
    );
    expect(loadedEmptyHtml).not.toContain('Caricamento...');
    expect(loadedEmptyHtml).toContain('0 film');
    expect(loadedEmptyHtml).toContain('0 ep');
    expect(loadedEmptyHtml).toContain('0 episodi');
  });

  it('preserves previous month items via placeholderData while loading a new month and reuses session cache without refetching', async () => {
    const qc = makeTestQueryClient();
    let resolveAug!: (items: WatchCalendarApiItem[]) => void;
    const calls: string[] = [];

    vi.spyOn(api, 'get').mockImplementation((_url: string, config?: unknown) => {
      const start =
        (config as { params?: { start_date?: string } } | undefined)?.params?.start_date ?? '';
      calls.push(start);
      if (start === '2026-12-01') {
        return Promise.resolve<WatchCalendarApiItem[]>([
          {
            date_str: '2026-12-05',
            series_id: 1,
            series_tmdb_id: 2316,
            series_title: 'The Office',
            poster_path: '/office.jpg',
            episode_id: 101,
            season_number: 1,
            episode_number: 1,
            episode_title: 'Pilot',
            watched_at: '2026-12-05T20:00:00Z',
          },
        ]);
      }
      return new Promise<WatchCalendarApiItem[]>((res) => {
        resolveAug = res;
      });
    });

    const observer = new QueryObserver<WatchCalendarApiItem[]>(qc, {
      ...getSeriesWatchCalendarQueryOptions('2026-12-01', '2026-12-31'),
      placeholderData: keepPreviousData,
    });
    const unsub = observer.subscribe(() => undefined);

    await vi.waitFor(() => {
      expect(observer.getCurrentResult().isSuccess).toBe(true);
    });
    expect(observer.getCurrentResult().data?.[0]?.series_title).toBe('The Office');

    // Cambio su Agosto 2026 (non ancora in cache): placeholderData mantiene i dati di Dicembre!
    observer.setOptions({
      ...getSeriesWatchCalendarQueryOptions('2026-08-01', '2026-08-31'),
      placeholderData: keepPreviousData,
    });
    const duringLoad = observer.getCurrentResult();
    expect(duringLoad.isPlaceholderData).toBe(true);
    expect(duringLoad.data?.[0]?.series_title).toBe('The Office');
    expect(
      resolveDisplayedCalendarMonth(2026, 7, duringLoad.isPlaceholderData, duringLoad.data?.[0]?.date_str)
    ).toEqual({ gridYear: 2026, gridMonth: 11 });

    // Arrivo risposta Agosto 2026
    resolveAug([]);
    await vi.waitFor(() => {
      expect(observer.getCurrentResult().isPlaceholderData).toBe(false);
    });
    expect(observer.getCurrentResult().data).toEqual([]);

    // Ritorno su Dicembre 2026: servito istantaneamente dalla cache di sessione (0 nuove chiamate!)
    observer.setOptions({
      ...getSeriesWatchCalendarQueryOptions('2026-12-01', '2026-12-31'),
      placeholderData: keepPreviousData,
    });
    expect(observer.getCurrentResult().isPlaceholderData).toBe(false);
    expect(observer.getCurrentResult().data?.[0]?.series_title).toBe('The Office');
    expect(calls).toEqual(['2026-12-01', '2026-08-01']);

    unsub();
  });
});
