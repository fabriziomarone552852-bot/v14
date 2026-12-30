// src/hooks/mutations/bookCacheUpdates.ts
// Aggiornamenti canonici 0-GET per libreria (`summary`), scheda (`book-detail`),
// sessioni paginate (`sessions`), contatori (`stats_delta`) e obiettivo annuale Libri (`v15.10.0`).
import type { InfiniteData, QueryClient } from '@tanstack/react-query';
import { bookKeys } from '@/hooks/queries/bookKeys';
import type {
  BookMutationResponse,
  BookSessionPageItem,
  BookSessionsPageResponse,
  BookSummaryItem,
  BookWorkDetailResponse,
} from '@/types/books';
import type { BookDashboardStatsResponse, BookYearlyGoalResponse } from '@/types/bookStats';
import { syncDetailSagasFromSummary } from './bookSocialCacheUpdates';

export {
  applyCanonicalOwnershipMutation,
  applyCanonicalQuoteMutation,
  applyCanonicalSagaMutation,
  resetAndInvalidateBooksBulk,
} from './bookSocialCacheUpdates';

export function isOfflineQueuedBookResponse(val: unknown): boolean {
  return Boolean(
    val &&
      typeof val === 'object' &&
      '_offlineQueued' in val &&
      (val as { _offlineQueued?: boolean })._offlineQueued
  );
}

export function applyBookStatsDelta(
  queryClient: QueryClient,
  statsDelta?: BookDashboardStatsResponse | null
): void {
  if (!statsDelta) return;
  queryClient.setQueryData<BookDashboardStatsResponse>(bookKeys.stats(), statsDelta);
  queryClient.setQueryData<BookDashboardStatsResponse>(
    bookKeys.stats(statsDelta.year),
    statsDelta
  );
  if (statsDelta.goal) {
    queryClient.setQueryData<BookYearlyGoalResponse>(bookKeys.goal(), statsDelta.goal);
    queryClient.setQueryData<BookYearlyGoalResponse>(
      bookKeys.goal(statsDelta.goal.year),
      statsDelta.goal
    );
  }
}

export function upsertBookSummaryItem(
  queryClient: QueryClient,
  summaryItem?: BookSummaryItem | null,
  redirectedFromWorkId?: number | null
): void {
  if (!summaryItem) return;
  queryClient.setQueryData<BookSummaryItem[]>(bookKeys.summary(), (old) => {
    const cleaned = (old ?? []).filter(
      (item) =>
        redirectedFromWorkId == null ||
        redirectedFromWorkId === summaryItem.work_id ||
        item.work_id !== redirectedFromWorkId
    );
    const exists = cleaned.some((item) => item.work_id === summaryItem.work_id);
    if (!exists) {
      return [summaryItem, ...cleaned];
    }
    return cleaned.map((item) =>
      item.work_id === summaryItem.work_id ? summaryItem : item
    );
  });
}

export function migrateRedirectedDetailKey(
  queryClient: QueryClient,
  canonicalWorkId: number,
  redirectedFromWorkId?: number | null
): void {
  if (redirectedFromWorkId == null || redirectedFromWorkId === canonicalWorkId) return;
  const oldDetail = queryClient.getQueryData<BookWorkDetailResponse>(
    bookKeys.detail(redirectedFromWorkId)
  );
  if (oldDetail && !queryClient.getQueryData(bookKeys.detail(canonicalWorkId))) {
    queryClient.setQueryData<BookWorkDetailResponse>(bookKeys.detail(canonicalWorkId), {
      ...oldDetail,
      work_id: canonicalWorkId,
      redirected_from_work_id: redirectedFromWorkId,
    });
  }
  queryClient.removeQueries({
    queryKey: bookKeys.detail(redirectedFromWorkId),
    exact: true,
  });
}

export function invalidateBookDerivedAggregates(queryClient: QueryClient): void {
  void queryClient.invalidateQueries({
    queryKey: bookKeys.fullStatsAll(),
    refetchType: 'active',
  });
  void queryClient.invalidateQueries({
    queryKey: bookKeys.readingCalendarAll(),
    refetchType: 'active',
  });
}

function upsertSessionInInfiniteCache(
  queryClient: QueryClient,
  workId: number,
  session: BookSessionPageItem
): void {
  queryClient.setQueryData<InfiniteData<BookSessionsPageResponse>>(
    bookKeys.sessions(workId),
    (old) => {
      if (!old || old.pages.length === 0) return old;
      const [first, ...rest] = old.pages;
      const existsInFirst = first.items.some((s) => s.id === session.id);
      if (existsInFirst) {
        return {
          ...old,
          pages: [
            {
              ...first,
              items: first.items.map((s) => (s.id === session.id ? session : s)),
            },
            ...rest,
          ],
        };
      }
      const nextRest = rest.map((page) => ({
        ...page,
        items: page.items.filter((s) => s.id !== session.id),
      }));
      const nextFirstItems = [session, ...first.items];
      return {
        ...old,
        pages: [
          { ...first, items: nextFirstItems, total_returned: nextFirstItems.length },
          ...nextRest,
        ],
      };
    }
  );
}

export function removeSessionFromCaches(
  queryClient: QueryClient,
  workId: number,
  sessionId: number
): void {
  queryClient.setQueryData<BookWorkDetailResponse | undefined>(
    bookKeys.detail(workId),
    (prev) => {
      if (!prev) return prev;
      const nextItems = prev.sessions_page.items.filter((s) => s.id !== sessionId);
      return {
        ...prev,
        sessions_page: {
          ...prev.sessions_page,
          items: nextItems,
          total_returned: nextItems.length,
        },
      };
    }
  );
  queryClient.setQueryData<InfiniteData<BookSessionsPageResponse>>(
    bookKeys.sessions(workId),
    (old) => {
      if (!old || old.pages.length === 0) return old;
      return {
        ...old,
        pages: old.pages.map((page) => {
          const nextItems = page.items.filter((s) => s.id !== sessionId);
          return { ...page, items: nextItems, total_returned: nextItems.length };
        }),
      };
    }
  );
}

/**
 * Applica la risposta canonica di una mutazione 4B (`BookMutationResponse`)
 * a `summary`, `book-detail`, `sessions`, `stats` e `goal` senza riscaricare la libreria (`0 GET`).
 */
export function applyCanonicalBookMutation(
  queryClient: QueryClient,
  response?: BookMutationResponse | null
): void {
  if (!response || isOfflineQueuedBookResponse(response)) return;

  const cid = response.work_id;
  migrateRedirectedDetailKey(queryClient, cid, response.redirected_from_work_id);

  if (response.removed_from_library) {
    queryClient.setQueryData<BookSummaryItem[]>(bookKeys.summary(), (old) =>
      old
        ? old.filter(
            (item) =>
              item.work_id !== cid &&
              (response.redirected_from_work_id == null ||
                item.work_id !== response.redirected_from_work_id)
          )
        : old
    );
    queryClient.setQueryData<BookWorkDetailResponse | undefined>(
      bookKeys.detail(cid),
      (prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          in_user_library: false,
          tracking: null,
          logs: response.purged_history ? [] : prev.logs,
          abandoned_attempts: response.purged_history ? [] : prev.abandoned_attempts,
          quotes: response.purged_history ? [] : prev.quotes,
          ownerships: response.purged_history ? [] : prev.ownerships,
          sessions_page: response.purged_history
            ? {
                work_id: cid,
                items: [],
                next_cursor: null,
                has_more: false,
                cursor_reset: false,
                total_returned: 0,
              }
            : prev.sessions_page,
        };
      }
    );
    if (response.purged_history) {
      queryClient.removeQueries({ queryKey: bookKeys.sessions(cid), exact: true });
    }
  } else {
    upsertBookSummaryItem(queryClient, response.summary_item, response.redirected_from_work_id);
    queryClient.setQueryData<BookWorkDetailResponse | undefined>(
      bookKeys.detail(cid),
      (prev) => {
        if (!prev) return prev;
        const sum = response.summary_item;
        const nextTracking = sum
          ? {
              ...(prev.tracking ?? {
                tracking_id: sum.tracking_id,
                work_id: cid,
                current_segment_number: 1,
                segment_start_page: 0,
                segment_start_minutes: 0,
                prior_segments_unlogged_pages: 0,
                prior_segments_unlogged_audio_minutes: 0,
                started_at: null,
                dropped_rome_date: null,
                dropped_unlogged_pages: 0,
                dropped_unlogged_audio_minutes: 0,
                obtained_at: null,
                custom_poster_path: null,
                custom_backdrop_path: null,
                added_at: sum.added_at,
              }),
              edition_id: sum.edition_id,
              status: sum.status,
              preferred_format: sum.preferred_format,
              is_rereading: sum.is_rereading,
              current_cycle_number: sum.current_cycle_number,
              progress_unit: sum.progress_unit,
              current_page: sum.current_page,
              progress_percent: sum.progress_percent,
              current_minutes: sum.current_minutes,
              effective_total_pages: sum.effective_total_pages,
              effective_total_minutes: sum.effective_total_minutes,
              total_pages_override: sum.total_pages_override,
              total_minutes_override: sum.total_minutes_override,
              personal_italy_release_date: sum.personal_italy_release_date,
              started_rome_date: sum.started_rome_date,
              updated_at: sum.updated_at,
            }
          : prev.tracking;

        let nextSessions = prev.sessions_page.items;
        if (response.session) {
          const filtered = nextSessions.filter((s) => s.id !== response.session!.id);
          nextSessions = [response.session, ...filtered];
        }

        let nextLogs = prev.logs;
        if (response.log) {
          const exists = nextLogs.some((l) => l.id === response.log!.id);
          nextLogs = exists
            ? nextLogs.map((l) => (l.id === response.log!.id ? response.log! : l))
            : [response.log, ...nextLogs];
        }

        let nextAbandoned = prev.abandoned_attempts;
        if (response.abandoned_attempt) {
          const exists = nextAbandoned.some((a) => a.id === response.abandoned_attempt!.id);
          nextAbandoned = exists
            ? nextAbandoned.map((a) =>
                a.id === response.abandoned_attempt!.id ? response.abandoned_attempt! : a
              )
            : [response.abandoned_attempt, ...nextAbandoned];
        }

        return {
          ...prev,
          cover_url: sum?.cover_url ?? prev.cover_url,
          cover_source: sum?.cover_source ?? prev.cover_source,
          sagas: sum?.sagas ?? prev.sagas,
          in_user_library: true,
          tracking: nextTracking,
          logs: nextLogs,
          abandoned_attempts: nextAbandoned,
          sessions_page: {
            ...prev.sessions_page,
            items: nextSessions,
            total_returned: nextSessions.length,
          },
        };
      }
    );
    if (response.session) {
      upsertSessionInInfiniteCache(queryClient, cid, response.session);
    }
  }

  syncDetailSagasFromSummary(queryClient, response.work_id, response.summary_item);
  applyBookStatsDelta(queryClient, response.stats_delta);
  invalidateBookDerivedAggregates(queryClient);
}
