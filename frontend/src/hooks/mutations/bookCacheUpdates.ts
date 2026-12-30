// src/hooks/mutations/bookCacheUpdates.ts
// Aggiornamenti canonici 0-GET per libreria (`summary`), scheda (`book-detail`),
// contatori (`stats_delta`) e obiettivo annuale Libri (`v15.10.0` Blocco 6C).
import type { InfiniteData, QueryClient } from '@tanstack/react-query';
import { bookKeys } from '@/hooks/queries/bookKeys';
import { evictPersistedBookDetails } from '@/offline/indexedDbPersister';
import type {
  BookMutationResponse,
  BookSummaryItem,
  BookWorkDetailResponse,
} from '@/types/books';
import type {
  BookOwnershipMutationResponse,
  BookQuoteMutationResponse,
  BookQuotesCursorPageResponse,
  BookSagaMutationResponse,
  BookSagaSummaryItem,
} from '@/types/bookSocial';
import type { BookDashboardStatsResponse, BookYearlyGoalResponse } from '@/types/bookStats';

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

function migrateRedirectedDetailKey(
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

/**
 * Applica la risposta canonica di una mutazione 4B (`BookMutationResponse`)
 * a `summary`, `book-detail`, `stats` e `goal` senza riscaricare la libreria (`0 GET`).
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
  }

  applyBookStatsDelta(queryClient, response.stats_delta);
  invalidateBookDerivedAggregates(queryClient);
}

export function applyCanonicalOwnershipMutation(
  queryClient: QueryClient,
  response?: BookOwnershipMutationResponse | null
): void {
  if (!response || isOfflineQueuedBookResponse(response)) return;
  migrateRedirectedDetailKey(queryClient, response.work_id, response.redirected_from_work_id);
  upsertBookSummaryItem(queryClient, response.summary_item, response.redirected_from_work_id);
  queryClient.setQueryData<BookWorkDetailResponse | undefined>(
    bookKeys.detail(response.work_id),
    (prev) => (prev ? { ...prev, ownerships: response.ownerships } : prev)
  );
  applyBookStatsDelta(queryClient, response.stats_delta);
}

export function applyCanonicalQuoteMutation(
  queryClient: QueryClient,
  response?: BookQuoteMutationResponse | null
): void {
  if (!response || isOfflineQueuedBookResponse(response)) return;
  migrateRedirectedDetailKey(queryClient, response.work_id, response.redirected_from_work_id);
  upsertBookSummaryItem(queryClient, response.summary_item, response.redirected_from_work_id);

  queryClient.setQueryData<BookWorkDetailResponse | undefined>(
    bookKeys.detail(response.work_id),
    (prev) => {
      if (!prev) return prev;
      if (response.deleted_quote_id != null) {
        return {
          ...prev,
          quotes: prev.quotes.filter((q) => q.id !== response.deleted_quote_id),
        };
      }
      if (response.quote) {
        const quoteDetail = {
          id: response.quote.id,
          work_id: response.quote.work_id,
          quote_text: response.quote.quote_text,
          page_number: response.quote.page_number,
          created_at: response.quote.created_at,
        };
        const exists = prev.quotes.some((q) => q.id === quoteDetail.id);
        return {
          ...prev,
          quotes: exists
            ? prev.quotes.map((q) => (q.id === quoteDetail.id ? quoteDetail : q))
            : [quoteDetail, ...prev.quotes],
        };
      }
      return prev;
    }
  );

  // Aggiorna la 1ª pagina delle citazioni infinite se presente in cache
  queryClient.setQueriesData<InfiniteData<BookQuotesCursorPageResponse>>(
    { queryKey: bookKeys.quotesAll() },
    (old) => {
      if (!old || old.pages.length === 0) return old;
      if (response.deleted_quote_id != null) {
        return {
          ...old,
          pages: old.pages.map((p) => ({
            ...p,
            items: p.items.filter((q) => q.id !== response.deleted_quote_id),
          })),
        };
      }
      if (response.quote) {
        const [first, ...rest] = old.pages;
        const exists = first.items.some((q) => q.id === response.quote!.id);
        const nextFirstItems = exists
          ? first.items.map((q) => (q.id === response.quote!.id ? response.quote! : q))
          : [response.quote, ...first.items];
        return {
          ...old,
          pages: [{ ...first, items: nextFirstItems, total_returned: nextFirstItems.length }, ...rest],
        };
      }
      return old;
    }
  );

  applyBookStatsDelta(queryClient, response.stats_delta);
  void queryClient.invalidateQueries({ queryKey: bookKeys.dailyQuote(), refetchType: 'active' });
}

export function applyCanonicalSagaMutation(
  queryClient: QueryClient,
  response?: BookSagaMutationResponse | null
): void {
  if (!response || isOfflineQueuedBookResponse(response)) return;
  if (response.work_id != null) {
    migrateRedirectedDetailKey(queryClient, response.work_id, response.redirected_from_work_id);
  }
  upsertBookSummaryItem(queryClient, response.summary_item, response.redirected_from_work_id);
  if (response.deleted_saga_id != null) {
    queryClient.setQueryData<BookSagaSummaryItem[]>(bookKeys.sagasSummary(), (old) =>
      old ? old.filter((s) => s.saga_id !== response.deleted_saga_id) : old
    );
    queryClient.removeQueries({ queryKey: bookKeys.sagaDetail(response.deleted_saga_id) });
  } else if (response.saga) {
    const saga = response.saga;
    queryClient.setQueryData<BookSagaSummaryItem>(bookKeys.sagaDetail(saga.saga_id), saga);
    queryClient.setQueryData<BookSagaSummaryItem[]>(bookKeys.sagasSummary(), (old) => {
      if (!old) return [saga];
      const exists = old.some((s) => s.saga_id === saga.saga_id);
      return exists ? old.map((s) => (s.saga_id === saga.saga_id ? saga : s)) : [...old, saga];
    });
  }
  applyBookStatsDelta(queryClient, response.stats_delta);
}

export async function resetAndInvalidateBooksBulk(
  queryClient: QueryClient,
  workIds?: ReadonlyArray<number>
): Promise<void> {
  await evictPersistedBookDetails(
    workIds && workIds.length > 0 ? { workIds } : undefined
  );
  if (workIds && workIds.length > 0) {
    for (const id of workIds) {
      await queryClient.invalidateQueries({
        queryKey: bookKeys.detail(id),
        refetchType: 'active',
      });
    }
  } else {
    await queryClient.invalidateQueries({
      queryKey: bookKeys.detailsRoot,
      refetchType: 'active',
    });
  }
  await queryClient.invalidateQueries({ queryKey: bookKeys.summary(), refetchType: 'active' });
  await queryClient.invalidateQueries({ queryKey: bookKeys.statsAll(), refetchType: 'active' });
  await queryClient.invalidateQueries({ queryKey: bookKeys.goalAll(), refetchType: 'active' });
  invalidateBookDerivedAggregates(queryClient);
}
