// src/components/trackers/books/detail/useBookDetailQueries.ts
// Hook TanStack Query centralizzato per la scheda Libro (dettaglio, anteprima, trama Google,
// consigliati Motore di Vita, saghe, liste personali e sessioni a cursore).
import { useMemo } from 'react';
import {
  useBookFullSagas,
  useBookGoogleOverview,
  useBookPreview,
  useBookPreviewRecommendations,
  useBookRecommendations,
  useBookSagasSummary,
  useBookSessionsInfinite,
  useBookWorkDetail,
} from '@/hooks/queries/useBookQueries';
import { useMediaLists } from '@/hooks/queries/useTrackersQueries';
import { useFriendsSectionSummary } from '@/hooks/queries/useFriendsSectionQueries';
import {
  findBookSummaryMatch,
  resolveAliasedBookWorkId,
  useBookLibraryRegistryVersion,
} from '@/utils/bookLibraryMembership';
import type {
  BookPreviewRecommendationsRequest,
  BookSearchResult,
  BookSessionPageItem,
  BookSummaryItem,
} from '@/types/books';
import type { BookDetailTabType } from './BookDetailSidebar';
import type { BookDetailTarget } from './useBookDetailModalLogic';

export interface UseBookDetailQueriesParams {
  isOpen: boolean;
  currentTarget: BookDetailTarget | null;
  previewItem: BookSearchResult | null;
  activeTab: BookDetailTabType;
  isSagaLinkOpen: boolean;
  allUserBooks: ReadonlyArray<BookSummaryItem>;
}

export function useBookDetailQueries({
  isOpen,
  currentTarget,
  previewItem,
  activeTab,
  isSagaLinkOpen,
  allUserBooks,
}: UseBookDetailQueriesParams) {
  const registryVersion = useBookLibraryRegistryVersion();

  const rawRequestedWorkId =
    currentTarget?.mode === 'work'
      ? resolveAliasedBookWorkId(currentTarget.workId)
      : currentTarget?.mode === 'preview'
      ? currentTarget.group.existing_vita_work_id
      : null;

  // Unica fonte di verità sullo stato in libreria (anche per preview e aggiunte in corso con work_id < 0)
  const summaryMatch = useMemo(() => {
    void registryVersion;
    const hit = findBookSummaryMatch(allUserBooks, {
      workId: rawRequestedWorkId,
      group: currentTarget?.mode === 'preview' ? currentTarget.group : null,
      item: previewItem,
    });
    if (hit) return hit;
    if (currentTarget?.mode === 'work' && currentTarget.initialSummary) {
      return currentTarget.initialSummary;
    }
    return null;
  }, [allUserBooks, rawRequestedWorkId, currentTarget, previewItem, registryVersion]);

  const requestedWorkId =
    summaryMatch && summaryMatch.work_id > 0
      ? summaryMatch.work_id
      : rawRequestedWorkId && rawRequestedWorkId > 0
      ? rawRequestedWorkId
      : null;

  const isWorkMode = Boolean(requestedWorkId && requestedWorkId > 0);
  const detailQuery = useBookWorkDetail(requestedWorkId, { enabled: isOpen && isWorkMode });
  const detail = detailQuery.data ?? null;
  const canonicalWorkId = detail?.work_id ?? requestedWorkId ?? null;

  // Se il libro è appena stato aggiunto dalla griglia (anche in volo con work_id < 0), `summaryMatch` è già presente!
  const isTracked = Boolean(summaryMatch || detail?.in_user_library);

  const previewParams = useMemo(() => {
    const needsPreviewLookup =
      !previewItem
        ? false
        : !isWorkMode ||
          (currentTarget?.mode === 'preview' &&
            !isTracked &&
            (previewItem.page_count == null || !previewItem.publisher));
    if (!needsPreviewLookup || !previewItem) return null;
    return {
      source: previewItem.source,
      title: previewItem.title,
      author: previewItem.authors.join(', ') || undefined,
      isbn_13: previewItem.isbn_13 ?? undefined,
      isbn_10: previewItem.isbn_10 ?? undefined,
      apple_track_id: previewItem.apple_track_id ?? undefined,
      google_books_id: previewItem.google_books_id ?? undefined,
      openlibrary_edition_key: previewItem.openlibrary_edition_key ?? undefined,
      openlibrary_work_id: previewItem.openlibrary_work_id ?? undefined,
      openlibrary_cover_id: previewItem.openlibrary_cover_id ?? undefined,
      cover_url: previewItem.cover_url ?? undefined,
      overview: previewItem.overview ?? undefined,
      source_url: previewItem.source_url ?? undefined,
      publisher: previewItem.publisher ?? undefined,
      published_date: previewItem.published_date ?? undefined,
      published_year: previewItem.published_year ?? undefined,
      page_count: previewItem.page_count ?? undefined,
      language: previewItem.language ?? undefined,
      genres: previewItem.genres ?? undefined,
      format: previewItem.format || undefined,
    };
  }, [isWorkMode, isTracked, currentTarget?.mode, previewItem]);

  const previewQuery = useBookPreview(previewParams, {
    enabled: isOpen && Boolean(previewParams),
  });

  const shouldFetchGoogleOverview = Boolean(
    isOpen && detail && !detail.overview && detail.google_overview_available
  );
  const googleOverviewQuery = useBookGoogleOverview(canonicalWorkId, {
    enabled: shouldFetchGoogleOverview,
  });

  const recsQuery = useBookRecommendations(canonicalWorkId, {
    enabled: isOpen && Boolean(canonicalWorkId) && activeTab === 'overview',
    limit: 6,
  });

  const previewRecsPayload = useMemo<BookPreviewRecommendationsRequest | null>(() => {
    if (canonicalWorkId || !isOpen || activeTab !== 'overview') return null;
    const pData = previewQuery.data;
    const title = pData?.title ?? previewItem?.title ?? (currentTarget?.mode === 'preview' ? currentTarget.group.display_title : '');
    if (!title.trim()) return null;
    const authors =
      (pData?.authors?.length ? pData.authors : null) ??
      (previewItem?.authors?.length ? previewItem.authors : null) ??
      (currentTarget?.mode === 'preview' ? currentTarget.group.display_authors : []);
    return {
      title,
      original_title: pData?.original_title ?? null,
      authors,
      genres: pData?.genres ?? previewItem?.genres ?? null,
      isbn_13: pData?.isbn_13 ?? previewItem?.isbn_13 ?? null,
      openlibrary_work_id: pData?.openlibrary_work_id ?? previewItem?.openlibrary_work_id ?? null,
      limit: 6,
    };
  }, [canonicalWorkId, isOpen, activeTab, previewQuery.data, previewItem, currentTarget]);

  const previewRecsQuery = useBookPreviewRecommendations(previewRecsPayload, {
    enabled: Boolean(previewRecsPayload),
  });

  const sagasSummaryQuery = useBookSagasSummary({
    enabled: isOpen && (Boolean(canonicalWorkId) || isSagaLinkOpen),
  });

  const fullSagaLookup = useMemo(() => {
    if (!isOpen) return null;
    if (canonicalWorkId && canonicalWorkId > 0) {
      return {
        workId: canonicalWorkId,
        title: detail?.canonical_title ?? summaryMatch?.title ?? null,
        author: (detail?.authors ?? summaryMatch?.authors ?? [])[0] ?? null,
        originalTitle: detail?.original_title ?? null,
      };
    }
    const pData = previewQuery.data;
    const t =
      pData?.title ??
      previewItem?.title ??
      (currentTarget?.mode === 'preview' ? currentTarget.group.display_title : '');
    if (!t.trim()) return null;
    const a =
      (pData?.authors?.[0] ?? previewItem?.authors?.[0] ?? (currentTarget?.mode === 'preview' ? currentTarget.group.display_authors[0] : null)) ||
      null;
    return {
      workId: null,
      title: t,
      author: a,
      originalTitle: pData?.original_title ?? null,
    };
  }, [
    isOpen,
    canonicalWorkId,
    detail?.canonical_title,
    detail?.authors,
    detail?.original_title,
    summaryMatch?.title,
    summaryMatch?.authors,
    previewQuery.data,
    previewItem?.title,
    previewItem?.authors,
    currentTarget,
  ]);

  const fullSagasQuery = useBookFullSagas(fullSagaLookup, {
    enabled: isOpen && Boolean(fullSagaLookup),
  });

  const fullSagas = useMemo(
    () => (fullSagasQuery.data?.sagas ?? []).filter((s) => s.volumes.length >= 2),
    [fullSagasQuery.data?.sagas]
  );

  const bookSagas = useMemo(() => {
    if (!canonicalWorkId) return [];
    const all = sagasSummaryQuery.data ?? [];
    const linkedIds = new Set((detail?.sagas ?? summaryMatch?.sagas ?? []).map((s) => s.saga_id));
    return all.filter(
      (saga) =>
        linkedIds.has(saga.saga_id) || saga.works.some((w) => w.work_id === canonicalWorkId)
    );
  }, [sagasSummaryQuery.data, detail?.sagas, summaryMatch?.sagas, canonicalWorkId]);

  const multiBookSagas = useMemo(
    () => bookSagas.filter((s) => s.known_works_count > 1 || s.works.length > 1),
    [bookSagas]
  );

  const myListsQuery = useMediaLists(isOpen && isTracked);
  const listsWithBook = useMemo(() => {
    if (!canonicalWorkId || !isTracked) return [];
    return (myListsQuery.data ?? []).filter((list) =>
      (list.items ?? []).some(
        (it) => it.book_work_id === canonicalWorkId || it.book_id === canonicalWorkId
      )
    );
  }, [myListsQuery.data, canonicalWorkId, isTracked]);

  const sessionsInfiniteQuery = useBookSessionsInfinite(canonicalWorkId, {
    enabled: isOpen && isTracked && activeTab === 'reading' && Boolean(canonicalWorkId),
    limit: 30,
  });

  const friendsSummaryQuery = useFriendsSectionSummary('book', canonicalWorkId, {
    enabled: isOpen && Boolean(canonicalWorkId),
  });

  const mergedSessions = useMemo<BookSessionPageItem[]>(() => {
    const pages = sessionsInfiniteQuery.data?.pages;
    if (pages && pages.length > 0) {
      const seen = new Set<number>();
      const out: BookSessionPageItem[] = [];
      for (const page of pages) {
        for (const item of page.items) {
          if (!seen.has(item.id)) {
            seen.add(item.id);
            out.push(item);
          }
        }
      }
      return out;
    }
    return detail?.sessions_page.items ?? [];
  }, [sessionsInfiniteQuery.data?.pages, detail?.sessions_page.items]);

  return {
    isWorkMode,
    detailQuery,
    detail,
    canonicalWorkId,
    summaryMatch,
    previewQuery,
    isTracked,
    googleOverviewQuery,
    recsQuery,
    previewRecsQuery,
    sagasSummaryQuery,
    fullSagasQuery,
    fullSagas,
    multiBookSagas,
    hasSagaTab: fullSagas.length > 0 || multiBookSagas.length > 0 || activeTab === 'saga',
    listsWithBook,
    sessionsInfiniteQuery,
    mergedSessions,
    friendsSummaryQuery,
  };
}
