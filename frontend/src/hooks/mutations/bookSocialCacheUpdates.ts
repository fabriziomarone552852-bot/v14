// src/hooks/mutations/bookSocialCacheUpdates.ts
// Aggiornamenti canonici 0-GET per possesso, citazioni, saghe e reset bulk Libri.
import type { InfiniteData, QueryClient } from '@tanstack/react-query';
import { bookKeys } from '@/hooks/queries/bookKeys';
import { evictPersistedBookDetails } from '@/offline/indexedDbPersister';
import type { BookSummaryItem, BookWorkDetailResponse } from '@/types/books';
import type {
  BookOwnershipMutationResponse,
  BookQuoteMutationResponse,
  BookQuotesCursorPageResponse,
  BookSagaMutationResponse,
  BookSagaSummaryItem,
} from '@/types/bookSocial';
import {
  applyBookStatsDelta,
  invalidateBookDerivedAggregates,
  isOfflineQueuedBookResponse,
  migrateRedirectedDetailKey,
  upsertBookSummaryItem,
} from './bookCacheUpdates';

export function syncDetailSagasFromSummary(
  queryClient: QueryClient,
  workId: number | null | undefined,
  summaryItem: BookSummaryItem | null | undefined
): void {
  if (workId == null || !summaryItem) return;
  queryClient.setQueryData<BookWorkDetailResponse | undefined>(
    bookKeys.detail(workId),
    (prev) => (prev ? { ...prev, sagas: summaryItem.sagas } : prev)
  );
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
  syncDetailSagasFromSummary(queryClient, response.work_id, response.summary_item);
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
        const withoutOptimistic = prev.quotes.filter(
          (q) => !(q.id < 0 && q.quote_text === quoteDetail.quote_text)
        );
        const exists = withoutOptimistic.some((q) => q.id === quoteDetail.id);
        return {
          ...prev,
          quotes: exists
            ? withoutOptimistic.map((q) => (q.id === quoteDetail.id ? quoteDetail : q))
            : [quoteDetail, ...withoutOptimistic],
        };
      }
      return prev;
    }
  );

  queryClient.setQueriesData<InfiniteData<BookQuotesCursorPageResponse>>(
    { queryKey: bookKeys.quotesListRoot() },
    (old) => {
      if (!old || !Array.isArray(old.pages) || old.pages.length === 0) return old;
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
          pages: [
            { ...first, items: nextFirstItems, total_returned: nextFirstItems.length },
            ...rest,
          ],
        };
      }
      return old;
    }
  );

  syncDetailSagasFromSummary(queryClient, response.work_id, response.summary_item);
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
  syncDetailSagasFromSummary(queryClient, response.work_id, response.summary_item);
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
