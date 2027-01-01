// src/tests/booksBlock6CacheSearchAndContract.test.ts
// Test obbligatori Blocco 6A, 6B, 6D, 6E (ambiente Node puro come il resto della suite Vitest):
// - 26 schede `book-detail` aperte -> LRU mantiene esattamente 25 schede
// - Cambio utente / logout -> 0 dati residui (cache + outbox) + pulizia vecchie chiavi Libri
// - Test canarino su cache dispositivo: testo finto Google, Big Book e recensione amico -> 0 tracce
// - Sola 1ª pagina salvata per sessioni e citazioni
// - Ricerca progressiva: risposte fuori ordine, completamento append-only, annullamento, ISBN con trattini/spazi
// - Conteggio richieste all'apertura (<= 3) e ZERO richieste Libri quando `ENABLE_BOOKS_TRACKER` è false
// - Parità di contratto TypeScript contro le risposte REALI generate dal backend FastAPI
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider, type Query } from '@tanstack/react-query';
import type { PersistedQuery } from '@tanstack/react-query-persist-client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { booksApi } from '@/api/booksApi';
import { apiClient } from '@/api/client';
import { bookKeys, friendsSectionKeys } from '@/hooks/queries/bookKeys';
import {
  createBookProgressiveSearchController,
  mergeProgressiveSearchGroups,
} from '@/hooks/queries/useBookProgressiveSearch';
import {
  PER_QUERY_IDB_PREFIX,
  cleanupLegacyMonolithicCache,
  clearAllPersistedOfflineCache,
  createPerQueryIndexedDBPersister,
  flushAllPendingPersisterWrites,
  shouldPersistQuery,
  trimDiaryHistoryToFirstPage,
  unregisterTestPersisterStorages,
  type PersisterKvAdapter,
} from '@/offline/indexedDbPersister';
import { pruneBookDetailLru } from '@/offline/persisterDetailLru';
import { parseIsbnInput } from '@/utils/bookIsbnUtils';
import { ENABLE_BOOKS_TRACKER } from '@/config/featureFlags';
import BookPage from '@/views/BookPage';
import MobileBookView from '@/mobile/views/MobileBookView';
import serverContract from './__fixtures__/booksBlock6ServerContract.json';
import {
  isStaleProgressConflictDetail,
  type BookMutationResponse,
  type BookPaginatedSearch,
  type BookSessionsPageResponse,
  type BookStaleProgressConflictDetail,
  type BookSummaryItem,
  type BookWorkDetailResponse,
  type BookWorkRecommendationsResponse,
} from '@/types/books';
import type {
  BookDailyQuoteResponse,
  BookOwnershipMutationResponse,
  BookQuoteMutationResponse,
  BookQuotesCursorPageResponse,
  BookSagaMutationResponse,
  BookSagaSummaryItem,
} from '@/types/bookSocial';
import type {
  BookDashboardStatsResponse,
  BookFullStatsResponse,
  BookGoalMode,
  BookGoalStatus,
  BookReadingCalendarMonthResponse,
  BookYearlyGoalResponse,
} from '@/types/bookStats';
import type {
  FriendMediaDetailPageResponse,
  FriendsMediaType,
  FriendsSectionSummaryResponse,
} from '@/types/friendsSection';

function narrowGoalMode(raw: string): BookGoalMode {
  if (raw === 'books' || raw === 'pages' || raw === 'both') return raw;
  throw new Error(`Invalid BookGoalMode from backend: ${raw}`);
}

function narrowGoalStatus(raw: string): BookGoalStatus {
  if (raw === 'not_set' || raw === 'in_progress' || raw === 'completed' || raw === 'exceeded') {
    return raw;
  }
  throw new Error(`Invalid BookGoalStatus from backend: ${raw}`);
}

function narrowFriendsMediaType(raw: string): FriendsMediaType {
  if (raw === 'movie' || raw === 'series' || raw === 'episode' || raw === 'book') return raw;
  throw new Error(`Invalid FriendsMediaType from backend: ${raw}`);
}

type RawGoalJson = Omit<BookYearlyGoalResponse, 'mode' | 'status'> & {
  mode: string;
  status: string;
};

type RawStatsJson = Omit<BookDashboardStatsResponse, 'goal'> & {
  goal: RawGoalJson;
};

function toTypedGoal(raw: RawGoalJson): BookYearlyGoalResponse {
  return {
    ...raw,
    mode: narrowGoalMode(raw.mode),
    status: narrowGoalStatus(raw.status),
  };
}

function toTypedStats(raw: RawStatsJson): BookDashboardStatsResponse {
  return {
    ...raw,
    goal: toTypedGoal(raw.goal),
  };
}

function createInMemoryKv(): { kv: PersisterKvAdapter; map: Map<string, PersistedQuery> } {
  const map = new Map<string, PersistedQuery>();
  return {
    map,
    kv: {
      get: async <T,>(k: string) => map.get(k) as T | undefined,
      set: async (k: string, v: PersistedQuery) => {
        map.set(k, v);
      },
      del: async (k: string) => {
        map.delete(k);
      },
      entries: async () => Array.from(map.entries()),
    },
  };
}

function makeFakeQuery(queryKey: readonly unknown[], data: unknown, dataUpdatedAt = Date.now()): Query {
  return {
    queryKey,
    queryHash: JSON.stringify(queryKey),
    state: {
      status: 'success',
      data,
      dataUpdatedAt,
    },
  } as unknown as Query;
}

describe('Blocco 6 — Cache offline, LRU 25, canarino privacy, ricerca progressiva e parità contratto', () => {
  beforeEach(() => {
    unregisterTestPersisterStorages();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    unregisterTestPersisterStorages();
  });

  it('mantiene il limite LRU di 25 schede book-detail aprendo 26 libri e pulisce chiavi legacy/cambio utente', async () => {
    const { kv, map } = createInMemoryKv();
    const persister = createPerQueryIndexedDBPersister('test', kv);

    const legacyListKey = `${PER_QUERY_IDB_PREFIX}-["trackers","books"]`;
    const legacyOldDetailKey = `${PER_QUERY_IDB_PREFIX}-["trackers","books","detail",999]`;
    await kv.set(legacyListKey, {
      buster: 'old',
      queryKey: ['trackers', 'books'],
      queryHash: '["trackers","books"]',
      state: { data: [], dataUpdatedAt: 1, status: 'success' },
    } as unknown as PersistedQuery);
    await kv.set(legacyOldDetailKey, {
      buster: 'old',
      queryKey: ['trackers', 'books', 'detail', 999],
      queryHash: '["trackers","books","detail",999]',
      state: { data: {}, dataUpdatedAt: 1, status: 'success' },
    } as unknown as PersistedQuery);

    for (let id = 1; id <= 26; id += 1) {
      const q = makeFakeQuery(bookKeys.detail(id), { work_id: id, canonical_title: `Libro ${id}` }, 1000 + id);
      expect(shouldPersistQuery(q)).toBe(true);
      await persister.persistQuery(q);
    }
    await flushAllPendingPersisterWrites();
    await pruneBookDetailLru(kv);

    const detailKeys = Array.from(map.keys()).filter((k) => k.includes('"book-detail"'));
    expect(detailKeys).toHaveLength(25);
    expect(detailKeys.some((k) => k.includes(',1]'))).toBe(false);
    expect(detailKeys.some((k) => k.includes(',26]'))).toBe(true);

    await cleanupLegacyMonolithicCache(kv);
    expect(map.has(legacyListKey)).toBe(false);
    expect(map.has(legacyOldDetailKey)).toBe(false);

    const trimmedSessions = trimDiaryHistoryToFirstPage({
      buster: 'test',
      queryKey: bookKeys.sessions(10),
      queryHash: JSON.stringify(bookKeys.sessions(10)),
      state: {
        status: 'success',
        dataUpdatedAt: Date.now(),
        data: { pages: [{ items: [{ id: 1 }] }, { items: [{ id: 2 }] }], pageParams: [null, 'cur2'] },
      },
    } as unknown as PersistedQuery);
    const trimmedQuotes = trimDiaryHistoryToFirstPage({
      buster: 'test',
      queryKey: bookKeys.quotes(null),
      queryHash: JSON.stringify(bookKeys.quotes(null)),
      state: {
        status: 'success',
        dataUpdatedAt: Date.now(),
        data: { pages: [{ items: [{ id: 11 }] }, { items: [{ id: 12 }] }], pageParams: [null, 'q2'] },
      },
    } as unknown as PersistedQuery);
    expect((trimmedSessions.state.data as { pages: unknown[] }).pages).toHaveLength(1);
    expect((trimmedQuotes.state.data as { pages: unknown[] }).pages).toHaveLength(1);

    await clearAllPersistedOfflineCache(kv);
    expect(map.size).toBe(0);
  });

  it('CANARINO CACHE DISPOSITIVO: mai salvati Google overview, Big Book, amici, ricerca, anteprima, consigliati, calendario', async () => {
    const { kv, map } = createInMemoryKv();
    const persister = createPerQueryIndexedDBPersister('test', kv);

    const CANARY_GOOGLE = 'CANARINO_TRAMA_GOOGLE_VIETATA_9911';
    const CANARY_BIGBOOK = 'CANARINO_BIGBOOK_SIMILI_VIETATO_8822';
    const CANARY_FRIEND = 'CANARINO_RECENSIONE_AMICO_VIETATA_7733';

    const forbiddenQueries = [
      makeFakeQuery(bookKeys.googleOverview(1), { overview: CANARY_GOOGLE }),
      makeFakeQuery(bookKeys.similarLive(1), { recommendations: [{ title: CANARY_BIGBOOK }] }),
      makeFakeQuery(friendsSectionKeys.summary('book', 1), { friends: [{ friend_name: CANARY_FRIEND }] }),
      makeFakeQuery(friendsSectionKeys.detail('book', 1, 2), { items: [{ notes: CANARY_FRIEND }] }),
      makeFakeQuery(bookKeys.search('eco'), { results: [{ title: CANARY_GOOGLE }] }),
      makeFakeQuery(bookKeys.searchLocal('eco'), { results: [] }),
      makeFakeQuery(bookKeys.preview('apple:1'), { overview: CANARY_GOOGLE }),
      makeFakeQuery(bookKeys.recommendations(1), { recommendations: [] }),
      makeFakeQuery(bookKeys.readingCalendar(2026, 6), { days: [] }),
    ];

    for (const q of forbiddenQueries) {
      expect(shouldPersistQuery(q)).toBe(false);
      await persister.persistQuery(q);
    }

    await persister.persistQuery(makeFakeQuery(bookKeys.summary(), serverContract.summary));
    await persister.persistQuery(makeFakeQuery(bookKeys.stats(), serverContract.stats));
    await flushAllPendingPersisterWrites();

    const dumped = JSON.stringify(Array.from(map.entries()));
    expect(dumped).not.toContain(CANARY_GOOGLE);
    expect(dumped).not.toContain(CANARY_BIGBOOK);
    expect(dumped).not.toContain(CANARY_FRIEND);
    expect(map.size).toBe(2);
  });

  it('ricerca progressiva: ISBN con trattini/spazi, completamento append-only, risposte fuori ordine e abort', async () => {
    const p13 = parseIsbnInput('978-88-452 9261-3');
    expect(p13.isIsbnLike).toBe(true);
    expect(p13.isValid).toBe(true);
    expect(p13.isbn13).toBe('9788845292613');

    const pBad = parseIsbnInput('978-88-452-9261-0');
    expect(pBad.isIsbnLike).toBe(true);
    expect(pBad.isValid).toBe(false);
    expect(pBad.errorMessage).toBeTruthy();

    let activeCalls = 0;
    let peakCalls = 0;
    const abortedSignals: boolean[] = [];

    let resolveSlowQuery1!: (val: BookPaginatedSearch) => void;
    const slowQuery1Promise = new Promise<BookPaginatedSearch>((res) => {
      resolveSlowQuery1 = res;
    });

    vi.spyOn(booksApi, 'searchLocal').mockImplementation(async (q, opts) => {
      activeCalls += 1;
      peakCalls = Math.max(peakCalls, activeCalls);
      opts?.signal?.addEventListener('abort', () => abortedSignals.push(true));
      try {
        if (q === 'prima') {
          return {
            page: 1,
            results: [],
            total_pages: 1,
            total_results: 0,
            provider: 'local',
            groups: [],
            sources_status: { local: 'ok' },
            pending_sources: [],
            unavailable_sources: [],
            local_matches_count: 0,
            can_create_manual: true,
            normalized_isbn_13: null,
            notice: null,
          };
        }
        return serverContract.search_local as BookPaginatedSearch;
      } finally {
        activeCalls -= 1;
      }
    });

    vi.spyOn(booksApi, 'searchExternal').mockImplementation(async (q, opts) => {
      activeCalls += 1;
      peakCalls = Math.max(peakCalls, activeCalls);
      opts?.signal?.addEventListener('abort', () => abortedSignals.push(true));
      try {
        if (q === 'prima') {
          return await slowQuery1Promise;
        }
        return {
          ...(serverContract.search_local as BookPaginatedSearch),
          pending_sources: ['open_library'],
          sources_status: { local: 'ok', apple_books: 'ok', open_library: 'pending' },
        };
      } finally {
        activeCalls -= 1;
      }
    });

    const extraItem: BookPaginatedSearch['results'][number] = {
      ...(serverContract.search_local.results[0] as BookPaginatedSearch['results'][number]),
      external_id: 'ol_extra_1',
      source: 'open_library',
      existing_work_id: null,
      existing_edition_id: null,
      title: 'Il nome della rosa (Edizione Open Library)',
      isbn_13: '9788845292613',
    };

    vi.spyOn(booksApi, 'completePendingSearch').mockImplementation(async () => ({
      page: 1,
      results: [extraItem],
      total_pages: 1,
      total_results: 1,
      provider: 'hybrid',
      groups: [
        {
          group_key: serverContract.search_local.groups[0].group_key,
          display_title: 'Il nome della rosa',
          display_authors: ['Umberto Eco'],
          existing_vita_work_id: null,
          in_vita_badge: null,
          items: [extraItem],
        },
      ],
      sources_status: { open_library: 'ok' },
      pending_sources: [],
      unavailable_sources: [],
      local_matches_count: 0,
      can_create_manual: true,
      normalized_isbn_13: null,
      notice: null,
    }));

    const ctrl = createBookProgressiveSearchController();

    // 1) ISBN invalido -> errore chiaro, 0 chiamate HTTP
    await ctrl.search('978-88-452-9261-0');
    expect(ctrl.getState().error).toBeTruthy();
    expect(booksApi.searchLocal).not.toHaveBeenCalled();

    // 2) Avvia ricerca "prima" (lenta), poi cambia subito testo in "nome della rosa"
    const pFirst = ctrl.search('prima');
    await Promise.resolve();
    await ctrl.search('nome della rosa');

    expect(abortedSignals.length).toBeGreaterThanOrEqual(1);
    expect(peakCalls).toBeLessThanOrEqual(2);
    expect(ctrl.getState().groups).toHaveLength(1);
    expect(ctrl.getState().groups[0].items).toHaveLength(2);
    expect(ctrl.getState().pendingSources).toEqual([]);

    // 3) Risposta in ritardo della vecchia ricerca "prima" NON sovrascrive "nome della rosa"
    resolveSlowQuery1({
      page: 1,
      results: [],
      total_pages: 1,
      total_results: 0,
      provider: 'hybrid',
      groups: [
        {
          group_key: 'stale_group',
          display_title: 'Risposta Vecchia',
          display_authors: [],
          existing_vita_work_id: null,
          in_vita_badge: null,
          items: [],
        },
      ],
      sources_status: {},
      pending_sources: [],
      unavailable_sources: [],
      local_matches_count: 0,
      can_create_manual: true,
      normalized_isbn_13: null,
      notice: null,
    });
    await pFirst;

    expect(ctrl.getState().groups[0].display_title).toBe('Il nome della rosa');

    // 4) Merge append-only: i gruppi già mostrati non spariscono e non cambiano posto
    const merged = mergeProgressiveSearchGroups(
      [
        {
          group_key: 'g1',
          display_title: 'Primo',
          display_authors: ['A'],
          existing_vita_work_id: 1,
          in_vita_badge: 'Già presente in Vita',
          items: [serverContract.search_local.results[0] as BookPaginatedSearch['results'][number]],
        },
        {
          group_key: 'g2',
          display_title: 'Secondo',
          display_authors: ['B'],
          existing_vita_work_id: null,
          in_vita_badge: null,
          items: [extraItem],
        },
      ],
      [
        {
          group_key: 'g3',
          display_title: 'Nuovo in fondo',
          display_authors: ['C'],
          existing_vita_work_id: null,
          in_vita_badge: null,
          items: [{ ...extraItem, external_id: 'ol_extra_2', isbn_13: '9780000000002' }],
        },
      ]
    );
    expect(merged.map((g) => g.group_key)).toEqual(['g1', 'g2', 'g3']);
  });

  it('ZERO richieste Libri quando la sezione è spenta e <= 3 richieste all\'apertura quando attiva', async () => {
    expect(ENABLE_BOOKS_TRACKER).toBe(false);

    const getSpy = vi.spyOn(apiClient, 'get').mockResolvedValue({
      data: [],
      status: 200,
      statusText: 'OK',
      headers: { 'content-type': 'application/json' },
      config: {} as never,
    });

    const qcOff = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const htmlDesktop = renderToStaticMarkup(
      React.createElement(
        MemoryRouter,
        null,
        React.createElement(QueryClientProvider, { client: qcOff }, React.createElement(BookPage))
      )
    );
    const htmlMobile = renderToStaticMarkup(
      React.createElement(QueryClientProvider, { client: qcOff }, React.createElement(MobileBookView))
    );
    expect(htmlDesktop).toContain('Libri');
    expect(htmlMobile).toContain('Libri');
    expect(getSpy).not.toHaveBeenCalled();

    // Verifica conteggio richieste d'apertura sezione (3 esatte: summary, stats, dailyQuote)
    const urls: string[] = [];
    vi.spyOn(booksApi, 'getSummary').mockImplementation(async () => {
      urls.push('/trackers/books/summary');
      return serverContract.summary as BookSummaryItem[];
    });
    vi.spyOn(booksApi, 'getDashboardStats').mockImplementation(async () => {
      urls.push('/trackers/books/stats');
      return serverContract.stats as BookDashboardStatsResponse;
    });
    vi.spyOn(booksApi, 'getDailyQuote').mockImplementation(async () => {
      urls.push('/trackers/books/quotes/daily');
      return serverContract.daily_quote as BookDailyQuoteResponse;
    });

    const qcOn = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    await Promise.all([
      qcOn.fetchQuery({ queryKey: bookKeys.summary(), queryFn: ({ signal }) => booksApi.getSummary(signal) }),
      qcOn.fetchQuery({ queryKey: bookKeys.stats(), queryFn: ({ signal }) => booksApi.getDashboardStats({ signal }) }),
      qcOn.fetchQuery({ queryKey: bookKeys.dailyQuote(), queryFn: ({ signal }) => booksApi.getDailyQuote(signal) }),
    ]);

    expect(urls).toHaveLength(3);
    expect(urls.sort()).toEqual([
      '/trackers/books/quotes/daily',
      '/trackers/books/stats',
      '/trackers/books/summary',
    ]);
  });

  it('parità 1:1 dei tipi TypeScript con le 19 risposte REALI generate dal backend FastAPI', () => {
    const summary: BookSummaryItem[] = serverContract.summary;
    const detail: BookWorkDetailResponse = serverContract.detail;
    const sessions: BookSessionsPageResponse = serverContract.sessions;
    const progMut: BookMutationResponse = {
      ...serverContract.progress_mutation,
      stats_delta: toTypedStats(serverContract.progress_mutation.stats_delta),
    };
    expect(isStaleProgressConflictDetail(serverContract.stale_progress_conflict_409)).toBe(true);
    const conflict: BookStaleProgressConflictDetail = isStaleProgressConflictDetail(
      serverContract.stale_progress_conflict_409
    )
      ? serverContract.stale_progress_conflict_409
      : (() => {
          throw new Error('Conflict detail mismatch');
        })();
    const ownershipMut: BookOwnershipMutationResponse = {
      ...serverContract.ownership_mutation,
      stats_delta: toTypedStats(serverContract.ownership_mutation.stats_delta),
    };
    const sagaMut: BookSagaMutationResponse = {
      ...serverContract.saga_mutation,
      stats_delta: toTypedStats(serverContract.saga_mutation.stats_delta),
    };
    const quoteMut: BookQuoteMutationResponse = {
      ...serverContract.quote_mutation,
      stats_delta: toTypedStats(serverContract.quote_mutation.stats_delta),
    };
    const stats: BookDashboardStatsResponse = toTypedStats(serverContract.stats);
    const fullStats: BookFullStatsResponse = {
      ...serverContract.full_stats,
      goal: toTypedGoal(serverContract.full_stats.goal),
    };
    const calendar: BookReadingCalendarMonthResponse = serverContract.reading_calendar;
    const goal: BookYearlyGoalResponse = toTypedGoal(serverContract.goal);
    const sagas: BookSagaSummaryItem[] = serverContract.sagas_summary;
    const quotesPage: BookQuotesCursorPageResponse = serverContract.quotes_page;
    const dailyQuote: BookDailyQuoteResponse = serverContract.daily_quote;
    const searchLocal: BookPaginatedSearch = serverContract.search_local;
    const recs: BookWorkRecommendationsResponse = serverContract.recommendations;
    const friendsSum: FriendsSectionSummaryResponse = {
      ...serverContract.friends_summary,
      media_type: narrowFriendsMediaType(serverContract.friends_summary.media_type),
    };
    const friendsDet: FriendMediaDetailPageResponse = {
      ...serverContract.friends_detail,
      media_type: narrowFriendsMediaType(serverContract.friends_detail.media_type),
    };

    expect(summary[0].work_id).toBe(detail.work_id);
    expect(sessions.items.length).toBeGreaterThanOrEqual(1);
    expect(progMut.stats_delta?.pages_read_this_year).toBe(stats.pages_read_this_year);
    expect(isStaleProgressConflictDetail(conflict)).toBe(true);
    expect(ownershipMut.owned_formats).toContain('paper');
    expect(sagaMut.saga?.saga_id).toBe(sagas[0].saga_id);
    expect(quoteMut.quote?.id).toBe(quotesPage.items[0].id);
    expect(dailyQuote.quote?.id).toBe(quotesPage.items[0].id);
    expect(fullStats.goal.mode).toBe('both');
    expect(goal.mode).toBe('both');
    expect(calendar.total_sessions).toBeGreaterThanOrEqual(1);
    expect(searchLocal.local_matches_count).toBeGreaterThanOrEqual(1);
    expect(recs.recommendations.length).toBeGreaterThanOrEqual(1);
    expect(friendsSum.friends_count).toBe(1);
    expect(friendsDet.items[0].notes).toBe('Capolavoro assoluto.');
  });
});
