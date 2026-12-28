import { renderToStaticMarkup } from 'react-dom/server';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import {
  InfiniteQueryObserver,
  QueryClient,
  QueryObserver,
  onlineManager,
} from '@tanstack/react-query';
import { api } from '@/api/apiService';
import {
  computeQueryLoadGuardState,
  executeQueryRetry,
} from '@/hooks/ui/useQueryLoadGuard';
import { QueryLoadIssueBanner } from '@/components/shared/feedback/QueryLoadIssueBanner';
import { HabitLogsHistoryPanel } from '@/components/day/HabitLogsHistoryPanel';
import { MobileHabitLogsHistory } from '@/mobile/components/modals/routine/MobileHabitLogsHistory';
import {
  fetchHabitLogsPage,
  type HabitLogPageResponse,
} from '@/hooks/useHabitLogs';
import { createCrossDeviceResumeController } from '@/hooks/useCrossDeviceResumeSync';
import {
  applyAcceptedFriendshipToCache,
  SOCIAL_QUERY_KEYS,
} from '@/hooks/useSocial';
import { useOutboxStore } from '@/offline/outboxStore';
import { useNetworkStore } from '@/offline/networkManager';
import { formatDateString } from '@/utils/dateUtils';
import type { FriendshipResponse } from '@/types/social';
import type { DayRolloverEventDetail } from '@/hooks/uiYear/useYearNavigation';

function createTestQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        refetchOnWindowFocus: false,
        networkMode: 'offlineFirst',
      },
    },
  });
}

describe('PERF-006 (v15.9.19 Blocco 3)', () => {
  beforeEach(() => {
    onlineManager.setOnline(true);
    useOutboxStore.setState({ items: [], isInitialized: true });
    useNetworkStore.setState({
      isOnline: true,
      isServerReachable: true,
      syncState: 'idle',
      pendingCount: 0,
    });
    vi.restoreAllMocks();
  });

  afterEach(() => {
    onlineManager.setOnline(true);
  });

  it('useQueryLoadGuard + QueryLoadIssueBanner: gestisce error, paused offline e timeout + Riprova sblocca onlineManager', async () => {
    const qc = createTestQueryClient();
    const pausedState = computeQueryLoadGuardState({
      enabled: true,
      isPending: true,
      isPlaceholderData: false,
      isError: false,
      isPaused: true,
      isTimedOut: false,
    });
    expect(pausedState.isLoading).toBe(false);
    expect(pausedState.hasLoadIssue).toBe(true);
    expect(pausedState.loadIssueReason).toBe('paused');
    expect(pausedState.loadIssueMessage).toContain('Riprova');

    const timeoutState = computeQueryLoadGuardState({
      enabled: true,
      isPending: true,
      isPlaceholderData: false,
      isError: false,
      isPaused: false,
      isTimedOut: true,
    });
    expect(timeoutState.isLoading).toBe(false);
    expect(timeoutState.hasLoadIssue).toBe(true);
    expect(timeoutState.loadIssueReason).toBe('timeout');

    const bannerHtml = renderToStaticMarkup(
      <QueryLoadIssueBanner
        message={pausedState.loadIssueMessage ?? 'Errore'}
        onRetry={() => undefined}
        compact
      />
    );
    expect(bannerHtml).toContain('role="alert"');
    expect(bannerHtml).toContain('Riprova');

    // Simula query bloccata con onlineManager = false -> executeQueryRetry lo sblocca e rilancia refetch
    onlineManager.setOnline(false);
    const refetch = vi.fn(async () => ({ status: 'success' }));
    await executeQueryRetry(qc, ['test', 'paused-guard'], refetch);
    expect(onlineManager.isOnline()).toBe(true);
    expect(refetch).toHaveBeenCalledWith({ cancelRefetch: true });
  });

  it('HabitLogsHistoryPanel e MobileHabitLogsHistory: mostrano Riprova su errore e Carica precedenti senza falsi 0', () => {
    const desktopErrHtml = renderToStaticMarkup(
      <HabitLogsHistoryPanel
        variant="routine"
        groupedLogs={[]}
        isLoading={false}
        hasLoadIssue={true}
        loadIssueMessage="Connessione in attesa. Tocca Riprova."
        onRetry={() => undefined}
        totalCount={null}
        loadedCount={0}
        hasNextPage={false}
        isFetchingNextPage={false}
        isFetchNextPageError={false}
        onLoadMore={() => undefined}
      />
    );
    expect(desktopErrHtml).toContain('Riprova');
    expect(desktopErrHtml).not.toContain('Nessun completamento registrato');

    const mobileMoreHtml = renderToStaticMarkup(
      <MobileHabitLogsHistory
        isLoading={false}
        groupedLogs={[
          { month: 'Dicembre 2026', logs: [{ date: '28/12', done: 2, target: 2 }] },
        ]}
        hasLoadIssue={false}
        totalCount={75}
        loadedCount={30}
        hasNextPage={true}
        isFetchingNextPage={false}
        isFetchNextPageError={false}
        onLoadMore={() => undefined}
        onRetry={() => undefined}
      />
    );
    expect(mobileMoreHtml).toContain('75');
    expect(mobileMoreHtml).toContain('Carica precedenti (45)');
  });

  it('fetchHabitLogsPage + InfiniteQueryObserver: paginazione a cursore con stats su tutto lo storico e fallback v15.9.18', async () => {
    const qc = createTestQueryClient();
    const getSpy = vi.spyOn(api, 'get').mockImplementation(async (url: string, cfg?: unknown) => {
      const params = (cfg as { params?: { cursor?: string } } | undefined)?.params;
      if (url === '/habit-log/page' && !params?.cursor) {
        return {
          items: [
            { id: 102, habit_id: 7, data_riferimento: '2026-12-28', count: 1 },
            { id: 101, habit_id: 7, data_riferimento: '2026-12-27', count: 1 },
          ],
          next_cursor: 'cur_page_2',
          has_more: true,
          total_count: 75,
          stats: {
            total_logs: 75,
            completed_days: 70,
            current_streak: 5,
            longest_streak: 45,
          },
        };
      }
      if (url === '/habit-log/page' && params?.cursor === 'cur_page_2') {
        return {
          items: [{ id: 100, habit_id: 7, data_riferimento: '2026-11-15', count: 1 }],
          next_cursor: null,
          has_more: false,
          total_count: 75,
          stats: {
            total_logs: 75,
            completed_days: 70,
            current_streak: 5,
            longest_streak: 45,
          },
        };
      }
      return [];
    });

    const observer = new InfiniteQueryObserver<
      HabitLogPageResponse,
      Error,
      { pages: HabitLogPageResponse[]; pageParams: Array<string | undefined> },
      readonly ['habitLogs', number],
      string | undefined
    >(qc, {
      queryKey: ['habitLogs', 7] as const,
      initialPageParam: undefined,
      queryFn: ({ pageParam, signal }) => fetchHabitLogsPage(7, pageParam, signal),
      getNextPageParam: (lastPage) =>
        lastPage.has_more && lastPage.next_cursor ? lastPage.next_cursor : undefined,
    });

    const p1 = await observer.refetch();
    expect(p1.data?.pages).toHaveLength(1);
    expect(p1.data?.pages[0].total_count).toBe(75);
    expect(p1.data?.pages[0].stats?.longest_streak).toBe(45);
    expect(observer.getCurrentResult().hasNextPage).toBe(true);

    const p2 = await observer.fetchNextPage();
    expect(p2.data?.pages).toHaveLength(2);
    expect(observer.getCurrentResult().hasNextPage).toBe(false);
    expect(getSpy).toHaveBeenCalledTimes(2);

    // Fallback retrocompatibilità su server v15.9.18 senza /habit-log/page (404)
    vi.spyOn(api, 'get').mockImplementation(async (url: string) => {
      if (url === '/habit-log/page') {
        const err = Object.assign(new Error('Not Found'), { response: { status: 404 } });
        throw err;
      }
      if (url === '/habit-log?habit_id=9') {
        return [{ id: 1, habit_id: 9, data_riferimento: '2026-09-14', count: 1 }];
      }
      return [];
    });
    const fallbackRes = await fetchHabitLogsPage(9, undefined);
    expect(fallbackRes.items).toHaveLength(1);
    expect(fallbackRes.has_more).toBe(false);
    expect(fallbackRes.total_count).toBe(1);
  });

  it('useCrossDeviceResumeSync: <60s 0 refetch, >=60s refetch di tutte le stale attive, rimando su outbox/mutazioni', async () => {
    const qc = createTestQueryClient();
    let fakeNow = new Date(2026, 11, 28, 12, 0, 0).getTime();
    let staleCalls = 0;
    let freshCalls = 0;

    // Montiamo due query ATTIVE: una con staleTime scaduta (0) e una fresca (1 ora)
    const staleObs = new QueryObserver(qc, {
      queryKey: ['active-stale'],
      queryFn: async () => {
        staleCalls += 1;
        return staleCalls;
      },
      staleTime: 0,
    });
    const freshObs = new QueryObserver(qc, {
      queryKey: ['active-fresh'],
      queryFn: async () => {
        freshCalls += 1;
        return freshCalls;
      },
      staleTime: 60 * 60 * 1000,
    });
    const unsub1 = staleObs.subscribe(() => undefined);
    const unsub2 = freshObs.subscribe(() => undefined);

    await Promise.all([staleObs.refetch(), freshObs.refetch()]);
    expect(staleCalls).toBe(1);
    expect(freshCalls).toBe(1);

    const controller = createCrossDeviceResumeController({
      queryClient: qc,
      resumeThresholdMs: 60_000,
      now: () => fakeNow,
      isOnline: () => true,
    });

    // 1) Assenza breve (< 60s): 0 richieste
    controller.handleHide();
    fakeNow += 25_000;
    controller.handleShow();
    await new Promise((r) => setTimeout(r, 20));
    expect(staleCalls).toBe(1);
    expect(freshCalls).toBe(1);

    // 2) Assenza >= 60s libera: aggiorna TUTTE le query attive con staleTime scaduta
    controller.handleHide();
    fakeNow += 65_000;
    controller.handleShow();
    await new Promise((r) => setTimeout(r, 20));
    expect(staleCalls).toBe(2);
    expect(freshCalls).toBe(1);

    // 3) Assenza >= 60s con outbox pending + mutazione in volo: RIMANDA, poi esegue alla fine!
    useOutboxStore.setState({
      items: [
        {
          id: 'ob-1',
          timestamp: fakeNow,
          url: '/tasks',
          method: 'POST',
          retryCount: 0,
          status: 'pending',
        },
      ],
    });
    let resolveMutation: () => void = () => undefined;
    const pendingGate = new Promise<void>((resolve) => {
      resolveMutation = resolve;
    });
    const mutPromise = qc
      .getMutationCache()
      .build(qc, {
        mutationFn: () => pendingGate,
      })
      .execute(undefined);
    await new Promise((r) => setTimeout(r, 10));
    expect(qc.isMutating()).toBe(1);

    controller.handleHide();
    fakeNow += 90_000;
    controller.handleShow();
    expect(controller.isResumeRefetchDeferred()).toBe(true);
    expect(staleCalls).toBe(2);

    // Svuotiamo outbox ma la mutazione è ancora in volo -> resta rimandato
    useOutboxStore.setState({ items: [] });
    expect(controller.tryFlushResumeRefetch()).toBe(false);
    expect(controller.isResumeRefetchDeferred()).toBe(true);

    // Chiudiamo la mutazione -> il flush rimandato parte subito!
    resolveMutation();
    await mutPromise;
    expect(qc.isMutating()).toBe(0);
    expect(controller.tryFlushResumeRefetch()).toBe(true);
    expect(controller.isResumeRefetchDeferred()).toBe(false);
    await new Promise((r) => setTimeout(r, 20));
    expect(staleCalls).toBe(3);
    expect(freshCalls).toBe(1);

    unsub1();
    unsub2();
  });

  it('useCrossDeviceResumeSync: cambio giorno avanza le viste su oggi e preserva date scelte manualmente', () => {
    const qc = createTestQueryClient();
    let fakeNow = new Date(2026, 11, 31, 23, 59, 0).getTime();
    let selectedDate = new Date(2026, 11, 31, 12, 0, 0);
    const rollovers: DayRolloverEventDetail[] = [];

    const controller = createCrossDeviceResumeController({
      queryClient: qc,
      now: () => fakeNow,
      getSelectedDate: () => selectedDate,
      onAdvanceSelectedDate: (nextDate) => {
        selectedDate = nextDate;
      },
      onDayRollover: (detail) => {
        rollovers.push(detail);
      },
    });

    // 1) Vista ferma su "oggi" (2026-12-31) -> a mezzanotte passa automaticamente a 2027-01-01
    fakeNow = new Date(2027, 0, 1, 0, 2, 0).getTime();
    expect(controller.checkDayRollover()).toBe(true);
    expect(formatDateString(selectedDate)).toBe('2027-01-01');
    expect(rollovers).toEqual([{ previousDay: '2026-12-31', currentDay: '2027-01-01' }]);

    // 2) L'utente sceglie manualmente un'altra data (2026-12-20) -> passando al 2027-01-02 RESTA 2026-12-20
    selectedDate = new Date(2026, 11, 20, 12, 0, 0);
    fakeNow = new Date(2027, 0, 2, 0, 5, 0).getTime();
    expect(controller.checkDayRollover()).toBe(true);
    expect(formatDateString(selectedDate)).toBe('2026-12-20');
  });

  it('applyAcceptedFriendshipToCache: amicizia accettata appare subito nella lista amici e scompare dalle richieste', () => {
    const qc = createTestQueryClient();
    const pendingItem: FriendshipResponse = {
      id: 42,
      requester_id: 9,
      addressee_id: 2,
      status: 'pending',
      created_at: '2026-12-28T10:00:00Z',
      requester: { id: 9, username: 'nuovo_amico' },
    };
    const acceptedItem: FriendshipResponse = {
      ...pendingItem,
      status: 'accepted',
    };

    qc.setQueryData<FriendshipResponse[]>(SOCIAL_QUERY_KEYS.friends, []);
    qc.setQueryData<FriendshipResponse[]>(SOCIAL_QUERY_KEYS.pending, [pendingItem]);

    const invalidateSpy = vi.spyOn(qc, 'invalidateQueries');
    applyAcceptedFriendshipToCache(qc, 9, acceptedItem);

    const friendsNow = qc.getQueryData<FriendshipResponse[]>(SOCIAL_QUERY_KEYS.friends) ?? [];
    const pendingNow = qc.getQueryData<FriendshipResponse[]>(SOCIAL_QUERY_KEYS.pending) ?? [];

    expect(friendsNow).toHaveLength(1);
    expect(friendsNow[0].status).toBe('accepted');
    expect(friendsNow[0].requester?.username).toBe('nuovo_amico');
    expect(pendingNow).toHaveLength(0);
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: SOCIAL_QUERY_KEYS.all,
      refetchType: 'active',
    });
  });
});
