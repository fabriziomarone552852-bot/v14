import { afterEach, describe, expect, it, vi } from 'vitest';
import { QueryClient, type InfiniteData } from '@tanstack/react-query';
import axios from 'axios';
import {
  applyCanonicalEpisodeMutationSuccess,
  beginSeriesEpisodeMutation,
  reconcileInterruptedSeriesBurstsOnStartup,
  rollbackSeriesEpisodeMutation,
} from './seriesCacheUpdates';
import {
  PERSISTENT_DIRTY_SERIES_KEY,
  readInterruptedSeriesBurstsPersistent,
} from './seriesEpisodeQueue';
import { seriesKeys } from '@/hooks/queries/seriesKeys';
import { useOutboxStore } from '@/offline/outboxStore';
import { useNetworkStore } from '@/offline/networkManager';
import { processOutboxQueue } from '@/offline/syncEngine';
import type {
  DiaryEpisodeCard,
  DiaryHistoryPage,
  SeriesSummary,
  TMDBSeries,
  UpcomingEpisode,
} from '@/types/trackers';

function makeSummary(tmdbId: number, overrides: Partial<SeriesSummary> = {}): SeriesSummary {
  return {
    id: tmdbId,
    tmdb_id: tmdbId,
    title: `Serie ${tmdbId}`,
    status: 'watching',
    added_at: '2026-12-01T10:00:00Z',
    episodes_total: 4,
    episodes_aired: 4,
    episodes_watched: 0,
    watched_minutes: 0,
    last_watched_at: null,
    next_episode_to_watch: {
      id: tmdbId * 10 + 1,
      series_tmdb_id: tmdbId,
      season_number: 1,
      episode_number: 1,
      title: 'Ep 1',
      air_date: '2026-11-01',
      is_watched: false,
      watch_count: 0,
    },
    ...overrides,
  };
}

function makeDetail(tmdbId: number): TMDBSeries {
  return {
    tmdb_id: tmdbId,
    title: `Serie ${tmdbId}`,
    tmdb_status: 'Returning Series',
    episodes: [1, 2, 3, 4].map((num) => ({
      id: tmdbId * 10 + num,
      series_tmdb_id: tmdbId,
      season_number: 1,
      episode_number: num,
      title: `Ep ${num}`,
      air_date: '2026-11-01',
      is_watched: false,
      watch_count: 0,
      logs: [],
    })),
  };
}

function makeDiaryCard(tmdbId: number, epNum: number, remainingAfter: number): DiaryEpisodeCard {
  return {
    section: 'next',
    series: {
      id: tmdbId,
      tmdb_id: tmdbId,
      title: `Serie ${tmdbId}`,
      status: 'watching',
    },
    episode: {
      id: tmdbId * 10 + epNum,
      series_tmdb_id: tmdbId,
      season_number: 1,
      episode_number: epNum,
      title: `Ep ${epNum}`,
      air_date: '2026-11-01',
      watch_count: 0,
      is_watched: false,
    },
    remaining_after: remainingAfter,
    last_activity_at: '2026-12-10T20:00:00Z',
    is_new_release: false,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe('v15.9.19 Blocco 1.1 — Spunte lampeggianti, stesso episodio, rollback selettivo, offline', () => {
  it('does NOT flash detail or upcoming on rapid same-episode taps (watch -> unwatch -> watch)', () => {
    const qc = new QueryClient();
    qc.setQueryData<SeriesSummary[]>(seriesKeys.summary(), [makeSummary(100)]);
    qc.setQueryData<TMDBSeries>(seriesKeys.detail(100), makeDetail(100));
    qc.setQueryData<DiaryEpisodeCard[]>(seriesKeys.diaryNext(), [makeDiaryCard(100, 1, 3)]);
    qc.setQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory(), {
      pageParams: [''],
      pages: [{ items: [], next_cursor: null }],
    });
    qc.setQueryData<UpcomingEpisode[]>(['trackers', 'upcoming', 'all'], [
      {
        episode_id: 1001,
        series_tmdb_id: 100,
        series_title: 'Serie 100',
        season_number: 1,
        episode_number: 1,
        episode_title: 'Ep 1',
        air_date: '2026-11-01',
        is_watched: false,
      },
    ]);

    // 3 rapid taps on the SAME episode 1001: watch -> unwatch -> watch
    const ctx1 = beginSeriesEpisodeMutation(qc, { seriesTmdbId: 100, episodeId: 1001, kind: 'watch' });
    const ctx2 = beginSeriesEpisodeMutation(qc, { seriesTmdbId: 100, episodeId: 1001, kind: 'unwatch' });
    const ctx3 = beginSeriesEpisodeMutation(qc, { seriesTmdbId: 100, episodeId: 1001, kind: 'watch' });

    // Optimistic state must be watched
    expect(qc.getQueryData<TMDBSeries>(seriesKeys.detail(100))?.episodes?.[0].is_watched).toBe(true);
    expect(qc.getQueryData<UpcomingEpisode[]>(['trackers', 'upcoming', 'all'])?.[0].is_watched).toBe(true);

    // Response #1 (watch) arrives while #2 and #3 are still pending
    applyCanonicalEpisodeMutationSuccess(qc, ctx1, {
      id: 1001,
      series_tmdb_id: 100,
      season_number: 1,
      episode_number: 1,
      is_watched: true,
      watch_count: 1,
      logs: [{ id: 501, user_id: 1, episode_id: 1001, watched_at: '2026-12-28T10:00:00Z' }],
      series_summary: makeSummary(100, { episodes_watched: 1 }),
      diary_entry: makeDiaryCard(100, 2, 2),
    });

    // Response #2 (unwatch -> is_watched: false) arrives WHILE Tap #3 (watch) is STILL pending!
    // MUST NOT overwrite detail or upcoming back to false (no checkmark flash!).
    applyCanonicalEpisodeMutationSuccess(qc, ctx2, {
      id: 1001,
      series_tmdb_id: 100,
      season_number: 1,
      episode_number: 1,
      is_watched: false,
      watch_count: 0,
      logs: [],
      removed_log_id: 501,
      series_summary: makeSummary(100, { episodes_watched: 0 }),
      diary_entry: makeDiaryCard(100, 1, 3),
    });

    expect(qc.getQueryData<TMDBSeries>(seriesKeys.detail(100))?.episodes?.[0].is_watched).toBe(true);
    expect(qc.getQueryData<UpcomingEpisode[]>(['trackers', 'upcoming', 'all'])?.[0].is_watched).toBe(true);

    // Response #3 (final watch -> is_watched: true) arrives (0 pending remain)
    applyCanonicalEpisodeMutationSuccess(qc, ctx3, {
      id: 1001,
      series_tmdb_id: 100,
      season_number: 1,
      episode_number: 1,
      is_watched: true,
      watch_count: 1,
      logs: [{ id: 502, user_id: 1, episode_id: 1001, watched_at: '2026-12-28T10:00:01Z' }],
      series_summary: makeSummary(100, { episodes_watched: 1 }),
      diary_entry: makeDiaryCard(100, 2, 2),
    });

    const finalEp = qc.getQueryData<TMDBSeries>(seriesKeys.detail(100))?.episodes?.[0];
    expect(finalEp?.is_watched).toBe(true);
    expect(finalEp?.logs?.map((l) => l.id)).toEqual([502]);
  });

  it('rolls back ONLY the failed episode mid-burst and triggers ONE single reload only after the last operation', () => {
    const qc = new QueryClient();
    qc.setQueryData<SeriesSummary[]>(seriesKeys.summary(), [makeSummary(100)]);
    qc.setQueryData<TMDBSeries>(seriesKeys.detail(100), makeDetail(100));
    qc.setQueryData<DiaryEpisodeCard[]>(seriesKeys.diaryNext(), [makeDiaryCard(100, 1, 3)]);
    qc.setQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory(), {
      pageParams: [''],
      pages: [{ items: [], next_cursor: null }],
    });
    qc.setQueryData<UpcomingEpisode[]>(['trackers', 'upcoming', 'all'], [
      {
        episode_id: 1001,
        series_tmdb_id: 100,
        series_title: 'Serie 100',
        season_number: 1,
        episode_number: 1,
        episode_title: 'Ep 1',
        air_date: '2026-11-01',
        is_watched: false,
      },
      {
        episode_id: 1002,
        series_tmdb_id: 100,
        series_title: 'Serie 100',
        season_number: 1,
        episode_number: 2,
        episode_title: 'Ep 2',
        air_date: '2026-11-01',
        is_watched: false,
      },
    ]);

    const invalidateSpy = vi.spyOn(qc, 'invalidateQueries');
    const resetSpy = vi.spyOn(qc, 'resetQueries');

    const ctx1 = beginSeriesEpisodeMutation(qc, { seriesTmdbId: 100, episodeId: 1001, kind: 'watch' });
    const ctx2 = beginSeriesEpisodeMutation(qc, { seriesTmdbId: 100, episodeId: 1002, kind: 'watch' });
    const ctx3 = beginSeriesEpisodeMutation(qc, { seriesTmdbId: 100, episodeId: 1003, kind: 'watch' });

    expect(qc.getQueryData<SeriesSummary[]>(seriesKeys.summary())?.[0].episodes_watched).toBe(3);

    // Ep 1001 FAILS mid-burst -> ONLY Ep 1001 rolls back; Ep 1002 & 1003 stay watched; ZERO invalidations yet!
    rollbackSeriesEpisodeMutation(qc, ctx1);
    const detailMid = qc.getQueryData<TMDBSeries>(seriesKeys.detail(100));
    expect(detailMid?.episodes?.find((e) => e.id === 1001)?.is_watched).toBe(false);
    expect(detailMid?.episodes?.find((e) => e.id === 1002)?.is_watched).toBe(true);
    expect(detailMid?.episodes?.find((e) => e.id === 1003)?.is_watched).toBe(true);
    expect(qc.getQueryData<SeriesSummary[]>(seriesKeys.summary())?.[0].episodes_watched).toBe(2);
    expect(qc.getQueryData<UpcomingEpisode[]>(['trackers', 'upcoming', 'all'])?.find((u) => u.episode_id === 1001)?.is_watched).toBe(false);
    expect(qc.getQueryData<UpcomingEpisode[]>(['trackers', 'upcoming', 'all'])?.find((u) => u.episode_id === 1002)?.is_watched).toBe(true);
    expect(invalidateSpy).not.toHaveBeenCalled();

    // Ep 1002 succeeds (Ep 1003 still pending -> still ZERO active invalidations for summary/detail/diaryNext!)
    applyCanonicalEpisodeMutationSuccess(qc, ctx2, {
      id: 1002,
      series_tmdb_id: 100,
      season_number: 1,
      episode_number: 2,
      is_watched: true,
      watch_count: 1,
      series_summary: makeSummary(100, { episodes_watched: 1 }),
      diary_entry: makeDiaryCard(100, 1, 2),
    });
    const midActiveInvalidations = invalidateSpy.mock.calls.filter(
      (call) => call[0]?.refetchType !== 'none'
    );
    expect(midActiveInvalidations).toHaveLength(0);

    // Ep 1003 succeeds (LAST operation in burst after earlier error) -> ONE single final reconcile!
    invalidateSpy.mockClear();
    applyCanonicalEpisodeMutationSuccess(qc, ctx3, {
      id: 1003,
      series_tmdb_id: 100,
      season_number: 1,
      episode_number: 3,
      is_watched: true,
      watch_count: 1,
      series_summary: makeSummary(100, { episodes_watched: 2 }),
      diary_entry: makeDiaryCard(100, 1, 1),
    });

    const summaryInvalidations = invalidateSpy.mock.calls.filter(
      (call) => JSON.stringify(call[0]?.queryKey) === JSON.stringify(seriesKeys.summary())
    );
    const detailInvalidations = invalidateSpy.mock.calls.filter(
      (call) => JSON.stringify(call[0]?.queryKey) === JSON.stringify(seriesKeys.detail(100))
    );
    expect(summaryInvalidations).toHaveLength(1);
    expect(detailInvalidations).toHaveLength(1);
    // Never wipe diaryHistory via resetQueries
    expect(resetSpy).not.toHaveBeenCalled();
  });

  it('drains offline outbox episode burst without intermediate invalidations or diaryHistory resetQueries', async () => {
    const qc = new QueryClient();
    qc.setQueryData<SeriesSummary[]>(seriesKeys.summary(), [makeSummary(100)]);
    qc.setQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory(), {
      pageParams: [''],
      pages: [{ items: [], next_cursor: null }],
    });

    useOutboxStore.setState({
      isInitialized: true,
      items: [
        {
          id: 'ep_off_1',
          timestamp: Date.now() - 300,
          url: '/trackers/episodes/1001/watched',
          method: 'POST',
          status: 'pending',
          retryCount: 0,
          entityName: 'Episodio',
          summary: 'Ep 1001',
        },
        {
          id: 'ep_off_2',
          timestamp: Date.now() - 200,
          url: '/trackers/episodes/1002/watched',
          method: 'POST',
          status: 'pending',
          retryCount: 0,
          entityName: 'Episodio',
          summary: 'Ep 1002',
        },
        {
          id: 'ep_off_3',
          timestamp: Date.now() - 100,
          url: '/trackers/episodes/1003/watched',
          method: 'POST',
          status: 'pending',
          retryCount: 0,
          entityName: 'Episodio',
          summary: 'Ep 1003',
        },
      ],
      init: async () => {},
      dequeue: async (id: string) => {
        useOutboxStore.setState((s) => ({ items: s.items.filter((x) => x.id !== id) }));
      },
      updateItem: async (id, updates) => {
        useOutboxStore.setState((s) => ({
          items: s.items.map((x) => (x.id === id ? { ...x, ...updates } : x)),
        }));
      },
    });
    vi.spyOn(useNetworkStore.getState(), 'checkReachability').mockResolvedValue(true);

    const invalidateSpy = vi.spyOn(qc, 'invalidateQueries');
    const resetSpy = vi.spyOn(qc, 'resetQueries');
    const originalAdapter = axios.defaults.adapter;
    const midLoopInvalidationCounts: number[] = [];

    axios.defaults.adapter = async (config) => {
      midLoopInvalidationCounts.push(invalidateSpy.mock.calls.length);
      return { data: { ok: true }, status: 200, statusText: 'OK', headers: {}, config };
    };

    try {
      const res = await processOutboxQueue(qc);
      expect(res).toEqual({ processed: 3, succeeded: 3, failed: 0 });
    } finally {
      axios.defaults.adapter = originalAdapter;
    }

    // ZERO invalidations happened before requests #2 and #3 were sent!
    expect(midLoopInvalidationCounts).toEqual([0, 0, 0]);
    // Never wipe diaryHistory to undefined
    expect(resetSpy).not.toHaveBeenCalled();
  });

  it('persists interrupted series burst across simulated app kill and reconciles ONCE on startup', async () => {
    const store = new Map<string, string>();
    const origLocalStorage = (globalThis as Record<string, unknown>).localStorage;
    (globalThis as Record<string, unknown>).localStorage = {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => {
        store.set(k, v);
      },
      removeItem: (k: string) => {
        store.delete(k);
      },
    };

    try {
      const qc1 = new QueryClient();
      qc1.setQueryData<SeriesSummary[]>(seriesKeys.summary(), [makeSummary(100)]);
      qc1.setQueryData<TMDBSeries>(seriesKeys.detail(100), makeDetail(100));

      // User starts a burst (2 taps) and kills the app before responses arrive
      beginSeriesEpisodeMutation(qc1, {
        seriesTmdbId: 100,
        episodeId: 1001,
        kind: 'watch',
        requiresFinalReconcile: true,
      });
      beginSeriesEpisodeMutation(qc1, {
        seriesTmdbId: 100,
        episodeId: 1002,
        kind: 'watch',
        requiresFinalReconcile: true,
      });

      expect(readInterruptedSeriesBurstsPersistent()).toEqual([100]);
      expect(store.has(PERSISTENT_DIRTY_SERIES_KEY)).toBe(true);

      // Cold restart: new QueryClient runs startup reconcile -> invalidates Series 100 ONCE and clears storage
      const qc2 = new QueryClient();
      const invalidateSpy = vi.spyOn(qc2, 'invalidateQueries');
      const reconciled = await reconcileInterruptedSeriesBurstsOnStartup(qc2);

      expect(reconciled).toEqual([100]);
      expect(readInterruptedSeriesBurstsPersistent()).toEqual([]);
      expect(store.has(PERSISTENT_DIRTY_SERIES_KEY)).toBe(false);
      const detailInvalidations = invalidateSpy.mock.calls.filter(
        (c) => JSON.stringify(c[0]?.queryKey) === JSON.stringify(seriesKeys.detail(100))
      );
      expect(detailInvalidations).toHaveLength(1);
    } finally {
      (globalThis as Record<string, unknown>).localStorage = origLocalStorage;
    }
  });
});
