import { afterEach, describe, expect, it, vi } from 'vitest';
import { QueryClient, type InfiniteData } from '@tanstack/react-query';
import type { PersistedQuery } from '@tanstack/react-query-persist-client';
import axios from 'axios';
import {
  applyCanonicalEpisodeMutationSuccess,
  beginSeriesEpisodeMutation,
  enqueueSeriesEpisodeRequest,
  hasSeriesRequestQueueEntry,
  rollbackSeriesEpisodeMutation,
} from './seriesCacheUpdates';
import { seriesKeys } from '@/hooks/queries/seriesKeys';
import {
  attachOptimisticQueryPersistence,
  createPerQueryIndexedDBPersister,
  flushAllPendingPersisterWrites,
  unregisterTestPersisterStorages,
  type PersisterKvAdapter,
} from '@/offline/indexedDbPersister';
import { useOutboxStore } from '@/offline/outboxStore';
import { useNetworkStore } from '@/offline/networkManager';
import { processOutboxQueue } from '@/offline/syncEngine';
import type {
  DiaryEpisodeCard,
  DiaryHistoryPage,
  SeriesSummary,
  TMDBSeries,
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

function createInMemoryKvAdapter(backingMap: Map<string, PersistedQuery>): PersisterKvAdapter {
  return {
    get: async <T>(key: string) => backingMap.get(key) as T | undefined,
    set: async (key: string, value: PersistedQuery) => {
      backingMap.set(key, value);
    },
    del: async (key: string) => {
      backingMap.delete(key);
    },
    entries: async () => Array.from(backingMap.entries()),
  };
}

afterEach(() => {
  vi.restoreAllMocks();
  unregisterTestPersisterStorages();
});

describe('v15.9.9.1 edge cases (a), (b), (c)', () => {
  it('(a) does NOT rollback subsequent queued taps on error, and refetches summary + diaryNext + detail when queue drains without a valid canonical response', () => {
    const qc = new QueryClient();
    qc.setQueryData<SeriesSummary[]>(seriesKeys.summary(), [makeSummary(100)]);
    qc.setQueryData<TMDBSeries>(seriesKeys.detail(100), makeDetail(100));
    qc.setQueryData<DiaryEpisodeCard[]>(seriesKeys.diaryNext(), [makeDiaryCard(100, 1, 3)]);
    qc.setQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory(), {
      pageParams: [''],
      pages: [{ items: [], next_cursor: null }],
    });

    const invalidateSpy = vi.spyOn(qc, 'invalidateQueries');

    // 3 rapid taps on Series 100
    const ctx1 = beginSeriesEpisodeMutation(qc, { seriesTmdbId: 100, episodeId: 1001, kind: 'watch' });
    const ctx2 = beginSeriesEpisodeMutation(qc, { seriesTmdbId: 100, episodeId: 1002, kind: 'watch' });
    const ctx3 = beginSeriesEpisodeMutation(qc, { seriesTmdbId: 100, episodeId: 1003, kind: 'watch' });

    expect(qc.getQueryData<SeriesSummary[]>(seriesKeys.summary())?.[0].episodes_watched).toBe(3);

    // Tap #1 FAILS while Tap #2 and Tap #3 are still queued:
    // v15.9.19 Precisazione 1: rollback chirurgico della SOLA spunta fallita (1001),
    // Tap #2 e Tap #3 restano intatti e NESSUN refetch intermedio finche' la coda non si svuota!
    rollbackSeriesEpisodeMutation(qc, ctx1);
    expect(qc.getQueryData<SeriesSummary[]>(seriesKeys.summary())?.[0].episodes_watched).toBe(2);
    const detailAfterErr1 = qc.getQueryData<TMDBSeries>(seriesKeys.detail(100));
    expect(detailAfterErr1?.episodes?.find((e) => e.id === 1001)?.is_watched).toBe(false);
    expect(detailAfterErr1?.episodes?.find((e) => e.id === 1002)?.is_watched).toBe(true);
    expect(detailAfterErr1?.episodes?.find((e) => e.id === 1003)?.is_watched).toBe(true);
    expect(invalidateSpy).not.toHaveBeenCalled();

    // Tap #2 SUCCEEDS while Tap #3 is still pending (pendingBefore = 2 > 1 -> skips canonical summary)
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

    // Tap #3 (the LAST in queue!) FAILS -> queue drains with NO valid final canonical response after error!
    invalidateSpy.mockClear();
    rollbackSeriesEpisodeMutation(qc, ctx3);

    const invalidatedKeys = invalidateSpy.mock.calls.map((call) => call[0]?.queryKey);
    expect(invalidatedKeys).toContainEqual(seriesKeys.summary());
    expect(invalidatedKeys).toContainEqual(seriesKeys.diaryNext());
    expect(invalidatedKeys).toContainEqual(seriesKeys.detail(100));
  });

  it('(b) continues per-series FIFO queue after a failed request, emits no unhandled rejection, and removes map entry when empty', async () => {
    const order: string[] = [];

    const p1 = enqueueSeriesEpisodeRequest(555, async () => {
      order.push('req1-start');
      await new Promise((r) => setTimeout(r, 10));
      order.push('req1-fail');
      throw new Error('HTTP 500 on req1');
    });

    const p2 = enqueueSeriesEpisodeRequest(555, async () => {
      order.push('req2-start');
      await new Promise((r) => setTimeout(r, 5));
      order.push('req2-ok');
      return 'OK-2';
    });

    expect(hasSeriesRequestQueueEntry(555)).toBe(true);

    await expect(p1).rejects.toThrow('HTTP 500 on req1');
    await expect(p2).resolves.toBe('OK-2');
    expect(order).toEqual(['req1-start', 'req1-fail', 'req2-start', 'req2-ok']);

    // Flush microtasks for cleanup `.then()`
    await Promise.resolve();
    await Promise.resolve();
    expect(hasSeriesRequestQueueEntry(555)).toBe(false);

    // Also verify when the LAST request in the queue rejects -> still cleaned up & no unhandled rejection
    const p3 = enqueueSeriesEpisodeRequest(555, async () => {
      throw new Error('HTTP 502 on last');
    });
    expect(hasSeriesRequestQueueEntry(555)).toBe(true);
    await expect(p3).rejects.toThrow('HTTP 502 on last');
    await Promise.resolve();
    await Promise.resolve();
    expect(hasSeriesRequestQueueEntry(555)).toBe(false);
  });

  it('(c) syncEngine invalidates all touched inactive series-detail caches without eager refetch and evicts persisted negative tempLogIds across simulated restart', async () => {
    const sharedStorageMap = new Map<string, PersistedQuery>();
    const kvAdapter = createInMemoryKvAdapter(sharedStorageMap);
    const persister1 = createPerQueryIndexedDBPersister('v15.9.9.1-test', kvAdapter);

    const qc1 = new QueryClient({
      defaultOptions: {
        queries: {
          staleTime: 1000 * 60 * 15,
          gcTime: 1000 * 60 * 60 * 24 * 7,
          persister: persister1.persisterFn,
        },
      },
    });
    const unsubscribe1 = attachOptimisticQueryPersistence(qc1, persister1);

    // Seed summary + CLOSED (inactive) detail caches for Series 100 and Series 200 + untouched Series 300
    qc1.setQueryData<SeriesSummary[]>(seriesKeys.summary(), [
      makeSummary(100),
      makeSummary(200),
      makeSummary(300),
    ]);
    qc1.setQueryData<TMDBSeries>(seriesKeys.detail(100), makeDetail(100));
    qc1.setQueryData<TMDBSeries>(seriesKeys.detail(200), makeDetail(200));
    qc1.setQueryData<TMDBSeries>(seriesKeys.detail(300), makeDetail(300));

    // Offline taps on Series 100 (ep 1001) and Series 200 (ep 2001) -> creates negative tempLogIds in detail caches
    const ctxA = beginSeriesEpisodeMutation(qc1, {
      seriesTmdbId: 100,
      episodeId: 1001,
      kind: 'watch',
    });
    applyCanonicalEpisodeMutationSuccess(qc1, ctxA, {
      id: 1001,
      series_tmdb_id: 100,
      season_number: 1,
      episode_number: 1,
      _offlineQueued: true,
    });

    const ctxB = beginSeriesEpisodeMutation(qc1, {
      seriesTmdbId: 200,
      episodeId: 2001,
      kind: 'watch',
    });
    applyCanonicalEpisodeMutationSuccess(qc1, ctxB, {
      id: 2001,
      series_tmdb_id: 200,
      season_number: 1,
      episode_number: 1,
      _offlineQueued: true,
    });

    // Flush debounced writes so IndexedDB (sharedStorageMap) holds both detail caches WITH negative tempLogIds
    await flushAllPendingPersisterWrites();
    const persistedKeysBefore = Array.from(sharedStorageMap.keys());
    expect(persistedKeysBefore.some((k) => k.includes('100'))).toBe(true);
    expect(persistedKeysBefore.some((k) => k.includes('200'))).toBe(true);

    // Prepare Outbox with the 2 offline episode watch requests (Series 100 and Series 200)
    useOutboxStore.setState({
      isInitialized: true,
      items: [
        {
          id: 'outbox_a',
          timestamp: Date.now() - 100,
          url: '/trackers/episodes/1001/watched',
          method: 'POST',
          status: 'pending',
          retryCount: 0,
          entityName: 'Episodio',
          summary: 'Visione ep 1001',
        },
        {
          id: 'outbox_b',
          timestamp: Date.now() - 50,
          url: '/trackers/episodes/2001/watched',
          method: 'POST',
          status: 'pending',
          retryCount: 0,
          entityName: 'Episodio',
          summary: 'Visione ep 2001',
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
    const axiosMock = vi.spyOn(axios, 'request');
    // processOutboxQueue invokes `axios({ ... })` default export; mock via global adapter on axios.defaults
    const originalAdapter = axios.defaults.adapter;
    const syncedUrls: string[] = [];
    axios.defaults.adapter = async (config) => {
      syncedUrls.push(String(config.url));
      return {
        data: { ok: true },
        status: 200,
        statusText: 'OK',
        headers: {},
        config,
      };
    };

    try {
      const res = await processOutboxQueue(qc1);
      expect(res).toEqual({ processed: 2, succeeded: 2, failed: 0 });
      expect(syncedUrls).toHaveLength(2);
    } finally {
      axios.defaults.adapter = originalAdapter;
      axiosMock.mockRestore();
    }

    // Both closed series-detail caches (100 and 200) are marked invalidated in RAM, with fetchStatus === 'idle' (no eager refetch!)
    expect(qc1.getQueryState(seriesKeys.detail(100))?.isInvalidated).toBe(true);
    expect(qc1.getQueryState(seriesKeys.detail(200))?.isInvalidated).toBe(true);
    expect(qc1.getQueryState(seriesKeys.detail(100))?.fetchStatus).toBe('idle');
    expect(qc1.getQueryState(seriesKeys.detail(200))?.fetchStatus).toBe('idle');
    // Untouched Series 300 was NOT evicted or invalidated!
    expect(qc1.getQueryState(seriesKeys.detail(300))?.isInvalidated).toBe(false);

    unsubscribe1();

    // SIMULATE COLD APP RESTART: brand-new QueryClient reading the SAME persisted storage!
    const persister2 = createPerQueryIndexedDBPersister('v15.9.9.1-test', kvAdapter);
    const qc2 = new QueryClient({
      defaultOptions: {
        queries: {
          staleTime: 1000 * 60 * 15,
          gcTime: 1000 * 60 * 60 * 24 * 7,
          persister: persister2.persisterFn,
        },
      },
    });

    let networkFetch100 = 0;
    let networkFetch200 = 0;
    const fresh100 = await qc2.fetchQuery<TMDBSeries>({
      queryKey: seriesKeys.detail(100),
      queryFn: async () => {
        networkFetch100 += 1;
        const clean = makeDetail(100);
        clean.episodes![0] = {
          ...clean.episodes![0],
          is_watched: true,
          watch_count: 1,
          logs: [{ id: 8801, user_id: 1, episode_id: 1001, watched_at: '2026-12-16T10:00:00Z' }],
        };
        return clean;
      },
    });
    const fresh200 = await qc2.fetchQuery<TMDBSeries>({
      queryKey: seriesKeys.detail(200),
      queryFn: async () => {
        networkFetch200 += 1;
        const clean = makeDetail(200);
        clean.episodes![0] = {
          ...clean.episodes![0],
          is_watched: true,
          watch_count: 1,
          logs: [{ id: 8802, user_id: 1, episode_id: 2001, watched_at: '2026-12-16T10:00:00Z' }],
        };
        return clean;
      },
    });

    // Persisted entries for 100 & 200 were evicted, so fresh server fetch ran and ZERO negative tempLogIds exist!
    expect(networkFetch100).toBe(1);
    expect(networkFetch200).toBe(1);
    const allLogIds100 = (fresh100.episodes ?? []).flatMap((e) => (e.logs ?? []).map((l) => l.id));
    const allLogIds200 = (fresh200.episodes ?? []).flatMap((e) => (e.logs ?? []).map((l) => l.id));
    expect(allLogIds100).toEqual([8801]);
    expect(allLogIds200).toEqual([8802]);
    expect(allLogIds100.every((id) => id > 0)).toBe(true);
    expect(allLogIds200.every((id) => id > 0)).toBe(true);
  });
});
