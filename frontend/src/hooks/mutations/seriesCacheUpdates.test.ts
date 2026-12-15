import { describe, expect, it } from 'vitest';
import { QueryClient, type InfiniteData } from '@tanstack/react-query';
import parityFixture from './__fixtures__/series_diary_parity_cases.json';
import { computeSeriesProgressPure } from './seriesProgressUtils';
import {
  applyCanonicalEpisodeMutationSuccess,
  beginSeriesEpisodeMutation,
  enqueueSeriesEpisodeRequest,
  rollbackSeriesEpisodeMutation,
} from './seriesCacheUpdates';
import { seriesKeys } from '@/hooks/queries/seriesKeys';
import {
  sortDiaryWatchedHistory,
  type WatchedHistoryItem,
} from '@/mobile/components/trackers/series/diary/diarySortUtils';
import type {
  DiaryEpisodeCard,
  DiaryHistoryPage,
  EpisodeMutationResponse,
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
    episodes_total: 3,
    episodes_aired: 3,
    episodes_watched: 1,
    watched_minutes: 45,
    last_watched_at: '2026-12-10T20:00:00Z',
    next_episode_to_watch: {
      id: tmdbId * 10 + 2,
      series_tmdb_id: tmdbId,
      season_number: 1,
      episode_number: 2,
      title: 'Ep 2',
      air_date: '2026-11-08',
      is_watched: false,
      watch_count: 0,
    },
    ...overrides,
  };
}

function makeDiaryCard(tmdbId: number, epId: number, epNum: number, remainingAfter: number): DiaryEpisodeCard {
  return {
    section: 'next',
    series: {
      id: tmdbId,
      tmdb_id: tmdbId,
      title: `Serie ${tmdbId}`,
      status: 'watching',
    },
    episode: {
      id: epId,
      series_tmdb_id: tmdbId,
      season_number: 1,
      episode_number: epNum,
      title: `Ep ${epNum}`,
      air_date: '2026-11-08',
      watch_count: 0,
      is_watched: false,
    },
    remaining_after: remainingAfter,
    last_activity_at: '2026-12-10T20:00:00Z',
    is_new_release: false,
  };
}

describe('Shared JSON Parity Fixture (Python <-> TypeScript)', () => {
  it('matches Python compute_series_progress on all series_progress_cases', () => {
    const refNow = parityFixture.reference_now_utc;

    for (const c of parityFixture.series_progress_cases) {
      const res = computeSeriesProgressPure(
        {
          tmdb_id: c.series.tmdb_id,
          tmdb_status: c.series.tmdb_status,
          first_air_date: c.series.first_air_date,
          tracking_status: c.series.tracking_status,
          is_rewatching: c.series.is_rewatching,
          added_at: c.series.added_at,
          updated_at: c.series.updated_at,
        },
        c.episodes,
        refNow
      );

      expect(res.status, c.name).toBe(c.expected.status);
      expect(res.episodes_total, c.name).toBe(c.expected.episodes_total);
      expect(res.episodes_aired, c.name).toBe(c.expected.episodes_aired);
      expect(res.episodes_watched, c.name).toBe(c.expected.episodes_watched);
      expect(res.watched_minutes, c.name).toBe(c.expected.watched_minutes);
      expect(res.last_watched_at, c.name).toBe(c.expected.last_watched_at);
      expect(res.next_episode_id, c.name).toBe(c.expected.next_episode_id);

      if (c.expected.diary === null) {
        expect(res.diary, c.name).toBeNull();
      } else {
        expect(res.diary, c.name).not.toBeNull();
        expect(res.diary?.section, c.name).toBe(c.expected.diary.section);
        expect(res.diary?.episode_id, c.name).toBe(c.expected.diary.episode_id);
        expect(res.diary?.remaining_after, c.name).toBe(c.expected.diary.remaining_after);
        expect(res.diary?.is_new_release, c.name).toBe(c.expected.diary.is_new_release);
      }
    }
  });

  it('matches Python display rank ordering on giant_day_ordering_case + deduplicates logId', () => {
    const gcase = parityFixture.giant_day_ordering_case;
    const rawItems: WatchedHistoryItem[] = gcase.items.map((it) => ({
      logId: it.log_id,
      watchedAt: it.watched_at,
      watchedDateStr: '',
      series: {
        id: it.series_tmdb_id,
        tmdb_id: it.series_tmdb_id,
        title: `Serie ${it.series_tmdb_id}`,
        status: 'watching',
      },
      episode: {
        id: it.log_id * 10,
        series_tmdb_id: it.series_tmdb_id,
        season_number: it.season_number,
        episode_number: it.episode_number,
        watch_count: 1,
        is_watched: true,
      },
    }));

    // Aggiungiamo anche un duplicato per verificare la deduplicazione automatica per logId
    const withDuplicate = [...rawItems, rawItems[2]];
    const sorted = sortDiaryWatchedHistory(withDuplicate);
    expect(sorted.map((x) => x.logId)).toEqual(gcase.expected_ordered_log_ids);
  });
});

describe('seriesCacheUpdates multi-cache optimistic engine', () => {
  it('updates summary, detail, diaryNext and diaryHistory with detail in cache + handles last episode completion', () => {
    const qc = new QueryClient();
    qc.setQueryData<SeriesSummary[]>(seriesKeys.summary(), [
      makeSummary(100, { episodes_total: 2, episodes_aired: 2, episodes_watched: 1 }),
    ]);
    qc.setQueryData<TMDBSeries>(seriesKeys.detail(100), {
      tmdb_id: 100,
      title: 'Serie 100',
      tmdb_status: 'Ended',
      episodes: [
        {
          id: 1001,
          series_tmdb_id: 100,
          season_number: 1,
          episode_number: 1,
          air_date: '2026-11-01',
          is_watched: true,
          watch_count: 1,
          logs: [{ id: 1, user_id: 1, episode_id: 1001, watched_at: '2026-12-10T20:00:00Z' }],
        },
        {
          id: 1002,
          series_tmdb_id: 100,
          season_number: 1,
          episode_number: 2,
          air_date: '2026-11-08',
          is_watched: false,
          watch_count: 0,
          logs: [],
        },
      ],
    });
    qc.setQueryData<DiaryEpisodeCard[]>(seriesKeys.diaryNext(), [
      makeDiaryCard(100, 1002, 2, 0),
    ]);
    qc.setQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory(), {
      pageParams: [''],
      pages: [{ items: [], next_cursor: null }],
    });

    const ctx = beginSeriesEpisodeMutation(qc, {
      seriesTmdbId: 100,
      episodeId: 1002,
      kind: 'watch',
      watchedAt: '2026-12-15T20:00:00Z',
    });

    // Optimistically completed immediately (0ms): status = watched, removed from diaryNext, added to diaryHistory
    expect(qc.getQueryData<SeriesSummary[]>(seriesKeys.summary())?.[0].status).toBe('watched');
    expect(qc.getQueryData<DiaryEpisodeCard[]>(seriesKeys.diaryNext())).toHaveLength(0);
    expect(
      qc.getQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory())?.pages[0].items
    ).toHaveLength(1);

    // Rollback on error restores all 4 caches cleanly
    rollbackSeriesEpisodeMutation(qc, ctx);
    expect(qc.getQueryData<SeriesSummary[]>(seriesKeys.summary())?.[0].status).toBe('watching');
    expect(qc.getQueryData<DiaryEpisodeCard[]>(seriesKeys.diaryNext())).toHaveLength(1);
    expect(
      qc.getQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory())?.pages[0].items
    ).toHaveLength(0);
  });

  it('handles parallel mutations on DIFFERENT series (Series A then Series B) so A is never discarded while B is pending', async () => {
    const qc = new QueryClient();
    qc.setQueryData<SeriesSummary[]>(seriesKeys.summary(), [makeSummary(100), makeSummary(200)]);
    qc.setQueryData<DiaryEpisodeCard[]>(seriesKeys.diaryNext(), [
      makeDiaryCard(100, 1002, 2, 1),
      makeDiaryCard(200, 2002, 2, 1),
    ]);
    qc.setQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory(), {
      pageParams: [''],
      pages: [{ items: [], next_cursor: null }],
    });

    // Neither 100 nor 200 has `series-detail` in cache -> both put a placeholder in diaryNext
    const ctxA = beginSeriesEpisodeMutation(qc, {
      seriesTmdbId: 100,
      episodeId: 1002,
      kind: 'watch',
    });
    const ctxB = beginSeriesEpisodeMutation(qc, {
      seriesTmdbId: 200,
      episodeId: 2002,
      kind: 'watch',
    });

    // Verify per-series request queues run IN PARALLEL for Series 100 and Series 200
    const order: string[] = [];
    const pA = enqueueSeriesEpisodeRequest(100, async () => {
      order.push('start-A');
      await new Promise((r) => setTimeout(r, 5));
      order.push('end-A');
      return 'A';
    });
    const pB = enqueueSeriesEpisodeRequest(200, async () => {
      order.push('start-B');
      await new Promise((r) => setTimeout(r, 20));
      order.push('end-B');
      return 'B';
    });
    expect(order).toEqual([]);
    await pA;
    // start-B began BEFORE end-A -> Series 100 and Series 200 ran concurrently!
    expect(order).toEqual(['start-A', 'start-B', 'end-A']);

    // Server responds for Series A WHILE Series B is STILL in flight!
    const serverRespA: EpisodeMutationResponse = {
      id: 1002,
      series_tmdb_id: 100,
      season_number: 1,
      episode_number: 2,
      is_watched: true,
      watch_count: 1,
      series_summary: makeSummary(100, { episodes_watched: 2 }),
      diary_entry: makeDiaryCard(100, 1003, 3, 0),
      history_entry: {
        log_id: 9001,
        watched_at: '2026-12-15T20:00:00Z',
        series: { id: 100, tmdb_id: 100, title: 'Serie 100', status: 'watching' },
        episode: {
          id: 1002,
          series_tmdb_id: 100,
          season_number: 1,
          episode_number: 2,
          watch_count: 1,
          is_watched: true,
        },
      },
    };
    applyCanonicalEpisodeMutationSuccess(qc, ctxA, serverRespA);

    await pB;
    const serverRespB: EpisodeMutationResponse = {
      id: 2002,
      series_tmdb_id: 200,
      season_number: 1,
      episode_number: 2,
      is_watched: true,
      watch_count: 1,
      series_summary: makeSummary(200, { episodes_watched: 2 }),
      diary_entry: makeDiaryCard(200, 2003, 3, 0),
      history_entry: {
        log_id: 9002,
        watched_at: '2026-12-15T20:01:00Z',
        series: { id: 200, tmdb_id: 200, title: 'Serie 200', status: 'watching' },
        episode: {
          id: 2002,
          series_tmdb_id: 200,
          season_number: 1,
          episode_number: 2,
          watch_count: 1,
          is_watched: true,
        },
      },
    };
    applyCanonicalEpisodeMutationSuccess(qc, ctxB, serverRespB);

    // BOTH Series A and Series B received their canonical next episode (no leftover placeholder!)
    const finalDiary = qc.getQueryData<DiaryEpisodeCard[]>(seriesKeys.diaryNext()) || [];
    const cardA = finalDiary.find((c) => c.series.tmdb_id === 100);
    const cardB = finalDiary.find((c) => c.series.tmdb_id === 200);
    expect(cardA?.episode.id).toBe(1003);
    expect(cardA?.episode.title).toBe('Ep 3');
    expect(cardB?.episode.id).toBe(2003);
    expect(cardB?.episode.title).toBe('Ep 3');
  });

  it('serializes 3 rapid taps on the SAME series in FIFO order without intermediate summary flicker, plus handles unwatch and _offlineQueued', async () => {
    const qc = new QueryClient();
    qc.setQueryData<SeriesSummary[]>(seriesKeys.summary(), [
      makeSummary(100, { episodes_total: 4, episodes_aired: 4, episodes_watched: 0, status: 'to_watch' }),
    ]);
    qc.setQueryData<DiaryEpisodeCard[]>(seriesKeys.diaryNext(), [
      makeDiaryCard(100, 1001, 1, 3),
    ]);
    qc.setQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory(), {
      pageParams: [''],
      pages: [{ items: [], next_cursor: null }],
    });

    const ctx1 = beginSeriesEpisodeMutation(qc, { seriesTmdbId: 100, episodeId: 1001, kind: 'watch' });
    const ctx2 = beginSeriesEpisodeMutation(qc, { seriesTmdbId: 100, episodeId: 1002, kind: 'watch' });
    const ctx3 = beginSeriesEpisodeMutation(qc, { seriesTmdbId: 100, episodeId: 1003, kind: 'watch' });

    // Optimistic count is already 3
    expect(qc.getQueryData<SeriesSummary[]>(seriesKeys.summary())?.[0].episodes_watched).toBe(3);

    // FIFO HTTP queue on same series runs 1 -> 2 -> 3 sequentially
    const execSeq: number[] = [];
    await Promise.all([
      enqueueSeriesEpisodeRequest(100, async () => {
        await new Promise((r) => setTimeout(r, 15));
        execSeq.push(1);
      }),
      enqueueSeriesEpisodeRequest(100, async () => {
        execSeq.push(2);
      }),
      enqueueSeriesEpisodeRequest(100, async () => {
        execSeq.push(3);
      }),
    ]);
    expect(execSeq).toEqual([1, 2, 3]);

    // Intermediate response 1 arrives (episodes_watched: 1) -> reconciles log 1, does NOT overwrite summary back to 1!
    applyCanonicalEpisodeMutationSuccess(qc, ctx1, {
      id: 1001,
      series_tmdb_id: 100,
      season_number: 1,
      episode_number: 1,
      is_watched: true,
      watch_count: 1,
      series_summary: makeSummary(100, { episodes_watched: 1 }),
      diary_entry: makeDiaryCard(100, 1002, 2, 2),
      history_entry: {
        log_id: 701,
        watched_at: '2026-12-15T20:01:00Z',
        series: { id: 100, tmdb_id: 100, title: 'Serie 100', status: 'watching' },
        episode: { id: 1001, series_tmdb_id: 100, season_number: 1, episode_number: 1, watch_count: 1, is_watched: true },
      },
    });
    expect(qc.getQueryData<SeriesSummary[]>(seriesKeys.summary())?.[0].episodes_watched).toBe(3);

    // Intermediate response 2 arrives -> reconciles log 2
    applyCanonicalEpisodeMutationSuccess(qc, ctx2, {
      id: 1002,
      series_tmdb_id: 100,
      season_number: 1,
      episode_number: 2,
      is_watched: true,
      watch_count: 1,
      series_summary: makeSummary(100, { episodes_watched: 2 }),
      diary_entry: makeDiaryCard(100, 1003, 3, 1),
      history_entry: {
        log_id: 702,
        watched_at: '2026-12-15T20:02:00Z',
        series: { id: 100, tmdb_id: 100, title: 'Serie 100', status: 'watching' },
        episode: { id: 1002, series_tmdb_id: 100, season_number: 1, episode_number: 2, watch_count: 1, is_watched: true },
      },
    });

    // Final response 3 arrives (0 pending left for series 100!) -> applies canonical summary + diary_entry (ep 1004)!
    applyCanonicalEpisodeMutationSuccess(qc, ctx3, {
      id: 1003,
      series_tmdb_id: 100,
      season_number: 1,
      episode_number: 3,
      is_watched: true,
      watch_count: 1,
      series_summary: makeSummary(100, { episodes_watched: 3 }),
      diary_entry: makeDiaryCard(100, 1004, 4, 0),
      history_entry: {
        log_id: 703,
        watched_at: '2026-12-15T20:03:00Z',
        series: { id: 100, tmdb_id: 100, title: 'Serie 100', status: 'watching' },
        episode: { id: 1003, series_tmdb_id: 100, season_number: 1, episode_number: 3, watch_count: 1, is_watched: true },
      },
    });

    const histIds =
      qc.getQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory())?.pages[0].items.map(
        (x) => x.log_id
      ) || [];
    expect(histIds).toEqual([701, 702, 703]);
    expect(qc.getQueryData<DiaryEpisodeCard[]>(seriesKeys.diaryNext())?.[0].episode.id).toBe(1004);

    // Unwatch removes log 703
    const ctxUnwatch = beginSeriesEpisodeMutation(qc, {
      seriesTmdbId: 100,
      logId: 703,
      kind: 'unwatch',
    });
    applyCanonicalEpisodeMutationSuccess(qc, ctxUnwatch, {
      id: 1003,
      series_tmdb_id: 100,
      season_number: 1,
      episode_number: 3,
      is_watched: false,
      watch_count: 0,
      removed_log_id: 703,
      series_summary: makeSummary(100, { episodes_watched: 2 }),
      diary_entry: makeDiaryCard(100, 1003, 3, 1),
    });
    expect(
      qc.getQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory())?.pages[0].items.map(
        (x) => x.log_id
      )
    ).toEqual([701, 702]);

    // Offline queued response preserves optimistic state untouched
    const ctxOffline = beginSeriesEpisodeMutation(qc, {
      seriesTmdbId: 100,
      episodeId: 1003,
      kind: 'watch',
    });
    applyCanonicalEpisodeMutationSuccess(qc, ctxOffline, {
      id: 1003,
      series_tmdb_id: 100,
      season_number: 1,
      episode_number: 3,
      _offlineQueued: true,
    });
    expect(qc.getQueryData<SeriesSummary[]>(seriesKeys.summary())?.[0].episodes_watched).toBe(3);
  });
});
