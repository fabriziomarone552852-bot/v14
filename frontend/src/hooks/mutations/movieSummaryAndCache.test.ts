// src/hooks/mutations/movieSummaryAndCache.test.ts
import { describe, expect, it, vi, afterEach } from 'vitest';
import { QueryClient } from '@tanstack/react-query';
import type { PersistedQuery } from '@tanstack/react-query-persist-client';
import { movieKeys } from '@/hooks/queries/movieKeys';
import {
  applyCanonicalMovieResponse,
  invalidateMovieDerivedStats,
  toMovieSummary,
} from './movieCacheUpdates';
import {
  collectMovieTagIds,
  extractUsedMovieTagOptions,
} from '@/hooks/trackers/useMediaTagGroupedReviews';
import { matchesMoviePlatformFilter } from '@/utils/platformFilterUtils';
import { calculateMovieRating } from '@/utils/ratingUtils';
import { compareMoviesByLastReviewDesc } from '@/utils/trackerReviewSortUtils';
import { matchesPeopleCreditsFilter } from '@/utils/trackerPeopleUtils';
import {
  PER_QUERY_IDB_PREFIX,
  createPerQueryIndexedDBPersister,
  evictPersistedMovieDetails,
  flushAllPendingPersisterWrites,
  shouldPersistQuery,
  unregisterTestPersisterStorages,
  type PersisterKvAdapter,
} from '@/offline/indexedDbPersister';
import type { MovieDetail, MovieSummary } from '@/types/movies';

function makeFullMoviesFixture(): MovieDetail[] {
  return [
    {
      id: 1,
      tmdb_id: 603,
      title: 'Matrix',
      original_title: 'The Matrix',
      overview: 'Trama estesa Matrix',
      poster_path: '/matrix.jpg',
      backdrop_path: '/matrix_bg.jpg',
      genres: 'Azione, Fantascienza',
      runtime: 136,
      release_date: '1999-03-31',
      italy_release_date: '1999-05-07',
      collection_id: 2344,
      collection_name: 'Matrix - Collezione',
      watch_providers: [{ provider_id: 8, provider_name: 'Netflix', logo_path: '/nf.png' }],
      credits_summary: [
        { id: 6384, name: 'Keanu Reeves', role: 'Neo', department: 'Acting', profile_path: '/kr.jpg' },
        { id: 9340, name: 'Lana Wachowski', role: 'Director', department: 'Directing', profile_path: '/lw.jpg' },
      ],
      status: 'watched',
      is_rewatching: false,
      obtained_at: '2026-11-10T10:00:00Z',
      is_obtained: true,
      added_at: '2026-01-01T10:00:00Z',
      updated_at: '2026-12-01T10:00:00Z',
      watch_count: 2,
      my_rating: 8.5, // avg of 9 and 8
      my_last_watched_at: '2026-12-01T21:00:00Z',
      logs: [
        {
          id: 11,
          user_id: 1,
          movie_tmdb_id: 603,
          rating: 8,
          notes: 'Rivisto in 4K',
          review_visibility: 'friends_only',
          viewing_platform_name: 'Blu-ray 4K',
          watched_at: '2026-12-01T21:00:00Z',
          created_at: '2026-12-01T21:00:00Z',
          updated_at: '2026-12-01T21:00:00Z',
          comments: [],
          tags: [{ id: 50, category_name: 'Cyberpunk', colore: '#00ff88' }],
        },
        {
          id: 10,
          user_id: 1,
          movie_tmdb_id: 603,
          rating: 9,
          notes: 'Prima visione',
          review_visibility: 'friends_only',
          viewing_platform_name: 'Cinema Arcadia',
          watched_at: '2025-05-10T20:00:00Z',
          created_at: '2025-05-10T20:00:00Z',
          updated_at: '2025-05-10T20:00:00Z',
          comments: [],
          tags: [
            { id: 50, category_name: 'Cyberpunk', colore: '#00ff88' },
            { id: 51, category_name: 'Cult', colore: '#ff0055' },
          ],
        },
      ],
      quotes: [
        {
          id: 99,
          user_id: 1,
          movie_tmdb_id: 603,
          quote_text: 'Cucchiaio non esiste',
          created_at: '2026-12-01T21:05:00Z',
        },
      ],
    },
    {
      id: 2,
      tmdb_id: 157336,
      title: 'Interstellar',
      original_title: 'Interstellar',
      overview: 'Trama Interstellar',
      poster_path: '/inter.jpg',
      genres: 'Dramma, Fantascienza',
      runtime: 169,
      release_date: '2014-11-05',
      watch_providers: [{ provider_id: 119, provider_name: 'Amazon Prime Video', logo_path: '/pv.png' }],
      credits_summary: [
        { id: 10297, name: 'Matthew McConaughey', role: 'Cooper', department: 'Acting' },
        { id: 525, name: 'Christopher Nolan', role: 'Director', department: 'Directing' },
      ],
      status: 'to_watch',
      is_rewatching: false,
      obtained_at: null,
      added_at: '2026-11-20T18:00:00Z',
      updated_at: '2026-11-20T18:00:00Z',
      watch_count: 0,
      my_rating: null,
      my_last_watched_at: null,
      logs: [],
      quotes: [],
    },
  ];
}

describe('v15.9.13 MovieSummary parity, canonical 0-GET cache & 7d LRU offline persistence', () => {
  afterEach(() => {
    unregisterTestPersisterStorages();
  });

  it('preserves 1:1 parity on rating average, platforms, people, tags, and review sort without logs/overview', () => {
    const fullMovies = makeFullMoviesFixture();
    const summaries: MovieSummary[] = fullMovies.map((m) => toMovieSummary(m));

    for (let i = 0; i < fullMovies.length; i += 1) {
      const full = fullMovies[i];
      const sum = summaries[i];
      expect('logs' in sum).toBe(false);
      expect('quotes' in sum).toBe(false);
      expect('overview' in sum).toBe(false);

      // Average star rating (8 + 9)/2 = 8.5 DB -> 4.25 stars
      expect(calculateMovieRating(sum)).toBeCloseTo(calculateMovieRating(full), 5);

      // Platform filter: both TMDB provider and custom log viewing platforms
      expect(matchesMoviePlatformFilter(sum, ['Netflix'])).toBe(
        matchesMoviePlatformFilter(full, ['Netflix'])
      );
      expect(matchesMoviePlatformFilter(sum, ['Blu-ray 4K'])).toBe(
        matchesMoviePlatformFilter(full, ['Blu-ray 4K'])
      );
      expect(matchesMoviePlatformFilter(sum, ['Cinema Arcadia'])).toBe(
        matchesMoviePlatformFilter(full, ['Cinema Arcadia'])
      );
      expect(matchesMoviePlatformFilter(sum, ['Disney Plus'])).toBe(
        matchesMoviePlatformFilter(full, ['Disney Plus'])
      );

      // People filter (compact {id, name} vs full MediaCreditMember)
      expect(matchesPeopleCreditsFilter(sum.credits_summary, null, 'id:6384|Keanu Reeves', 'AND')).toBe(
        matchesPeopleCreditsFilter(full.credits_summary, null, 'id:6384|Keanu Reeves', 'AND')
      );
      expect(matchesPeopleCreditsFilter(sum.credits_summary, null, 'Christopher Nolan', 'OR')).toBe(
        matchesPeopleCreditsFilter(full.credits_summary, null, 'Christopher Nolan', 'OR')
      );

      // Review tags & tag counts
      expect(collectMovieTagIds(sum).sort()).toEqual(collectMovieTagIds(full).sort());
    }

    expect(summaries[0].review_tags).toEqual([
      { id: 51, category_name: 'Cult', colore: '#ff0055', count: 1 },
      { id: 50, category_name: 'Cyberpunk', colore: '#00ff88', count: 2 },
    ]);
    expect(extractUsedMovieTagOptions(summaries)).toEqual(extractUsedMovieTagOptions(fullMovies));

    // Sort comparator parity
    const sortedFull = [...fullMovies].sort((a, b) => compareMoviesByLastReviewDesc(a, b));
    const sortedSum = [...summaries].sort((a, b) => compareMoviesByLastReviewDesc(a, b));
    expect(sortedSum.map((m) => m.tmdb_id)).toEqual(sortedFull.map((m) => m.tmdb_id));
  });

  it('applies canonical movie response to summary + movie-detail with 0 GET refetches on catalog/detail', () => {
    const qc = new QueryClient();
    const initialFull = makeFullMoviesFixture();
    qc.setQueryData(
      movieKeys.summary(),
      initialFull.map((m) => toMovieSummary(m))
    );

    const invalidateSpy = vi.spyOn(qc, 'invalidateQueries');

    // Simulate canonical response after marking Interstellar watched (POST /watched-all)
    const updatedInterstellar: MovieDetail = {
      ...initialFull[1],
      status: 'watched',
      watch_count: 1,
      my_last_watched_at: '2026-12-23T10:00:00Z',
      logs: [
        {
          id: 500,
          user_id: 1,
          movie_tmdb_id: 157336,
          rating: 10,
          notes: 'Capolavoro sci-fi',
          review_visibility: 'friends_only',
          viewing_platform_name: 'IMAX Melzo',
          watched_at: '2026-12-23T10:00:00Z',
          created_at: '2026-12-23T10:00:00Z',
          updated_at: '2026-12-23T10:00:00Z',
          comments: [],
          tags: [],
        },
      ],
      quotes: [],
    };

    applyCanonicalMovieResponse(qc, updatedInterstellar);
    invalidateMovieDerivedStats(qc);

    // Detail cache updated with full logs
    const cachedDetail = qc.getQueryData<MovieDetail>(movieKeys.detail(157336));
    expect(cachedDetail?.status).toBe('watched');
    expect(cachedDetail?.logs).toHaveLength(1);

    // Summary cache updated with 1:1 fields (no logs/overview)
    const cachedSummaries = qc.getQueryData<MovieSummary[]>(movieKeys.summary())!;
    const sumInter = cachedSummaries.find((m) => m.tmdb_id === 157336)!;
    expect(sumInter.status).toBe('watched');
    expect(sumInter.watch_count).toBe(1);
    expect(sumInter.my_rating).toBe(10);
    expect(sumInter.viewing_platforms).toEqual(['IMAX Melzo']);
    expect('logs' in sumInter).toBe(false);

    // Zero invalidations on summary or movie-detail!
    const invalidatedKeys = invalidateSpy.mock.calls.map((c) => JSON.stringify(c[0]?.queryKey));
    expect(invalidatedKeys).not.toContain(JSON.stringify(movieKeys.summary()));
    expect(invalidatedKeys).not.toContain(JSON.stringify(movieKeys.detail(157336)));
    expect(invalidatedKeys).not.toContain(JSON.stringify(movieKeys.catalogRoot));

    // Offline queued stub must NOT overwrite optimistic cache
    applyCanonicalMovieResponse(qc, { _offlineQueued: true } as unknown as MovieDetail);
    expect(qc.getQueryData<MovieDetail>(movieKeys.detail(157336))?.logs).toHaveLength(1);
  });

  it('persists movie-detail with 25-entry LRU cap and evicts targeted or negative-tempId entries', async () => {
    const store = new Map<string, PersistedQuery>();
    const kv: PersisterKvAdapter = {
      get: async <T>(k: string) => store.get(k) as T | undefined,
      set: async (k, v) => {
        store.set(k, v);
      },
      del: async (k) => {
        store.delete(k);
      },
      entries: async () => Array.from(store.entries()),
    };

    const qc = new QueryClient({
      defaultOptions: { queries: { gcTime: 1000 * 60 * 60 * 24 * 7 } },
    });
    const persister = createPerQueryIndexedDBPersister('v15.9.13-test', kv);

    // Persist 28 distinct movie-detail queries -> LRU must prune down to 25 newest
    for (let i = 1; i <= 28; i += 1) {
      const key = movieKeys.detail(1000 + i);
      qc.setQueryData(key, {
        id: i,
        tmdb_id: 1000 + i,
        title: `Movie ${i}`,
        status: 'watched',
        is_rewatching: false,
        watch_count: 1,
        logs: [{ id: i === 28 ? -999 : i }],
        quotes: [],
      });
      const q = qc.getQueryCache().find({ queryKey: key })!;
      expect(shouldPersistQuery(q)).toBe(true);
      // Monotonic timestamp so 1001..1003 are oldest
      q.state.dataUpdatedAt = 1_700_000_000_000 + i * 1000;
      await persister.persistQuery(q);
    }

    // Tag-reviews on-demand query must NOT be persisted to IndexedDB
    qc.setQueryData(movieKeys.tagReviews(7), { tag_id: 7, movie_groups: [], series_groups: [], total_reviews_count: 0 });
    const tagQ = qc.getQueryCache().find({ queryKey: movieKeys.tagReviews(7) })!;
    expect(shouldPersistQuery(tagQ)).toBe(false);

    await flushAllPendingPersisterWrites();
    await new Promise((r) => setTimeout(r, 30));

    const movieDetailKeysAfterPrune = Array.from(store.keys()).filter(
      (k) => k.startsWith(`${PER_QUERY_IDB_PREFIX}-`) && k.includes('"movie-detail"')
    );
    expect(movieDetailKeysAfterPrune.length).toBe(25);
    expect(movieDetailKeysAfterPrune.some((k) => k.includes('1001'))).toBe(false);
    expect(movieDetailKeysAfterPrune.some((k) => k.includes('1002'))).toBe(false);
    expect(movieDetailKeysAfterPrune.some((k) => k.includes('1003'))).toBe(false);
    expect(movieDetailKeysAfterPrune.some((k) => k.includes('1027'))).toBe(true);
    expect(movieDetailKeysAfterPrune.some((k) => k.includes('1028'))).toBe(true);

    // Evict movie 1027 explicitly; movie 1028 has a negative temp log id (-999) so it must ALSO be evicted!
    await evictPersistedMovieDetails({ movieTmdbIds: [1027] });
    const keysAfterEvict = Array.from(store.keys()).filter((k) => k.includes('"movie-detail"'));
    expect(keysAfterEvict.some((k) => k.includes('1027'))).toBe(false);
    expect(keysAfterEvict.some((k) => k.includes('1028'))).toBe(false);
    expect(keysAfterEvict.length).toBe(23);
  });
});
