// src/hooks/trackers/useBookDetailModalLogic.ts
import { useMemo, useState } from 'react';
import { useMediaLists } from '@/hooks/queries/useTrackersQueries';
import {
  useBookDetail,
  useBookFriendsReviews,
  useBookRecommendations,
  useEnrichBookPreview,
  usePreviewBookRecommendations,
} from '@/hooks/queries/useBookQueries';
import { resolveImageUrl } from '@/utils/imageUtils';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';
import { findTrackedBookForRecommendation } from '@/utils/bookRecommendationsUtils';
import {
  extractBookId,
  findMatchingTrackedBook,
  isBookSearchResult,
  searchResultToPreviewBook,
  type Book,
  type BookDetailTarget,
  type BookRecommendationItem,
  type BookSearchResult,
  type BookStatus,
} from '@/types/books';
import type { SeriesFriendDisplayItem } from '@/types/trackers';

interface UseBookDetailModalLogicParams {
  isOpen: boolean;
  bookTarget: BookDetailTarget;
  allBooks: Book[];
  onAddExternalBook?: (
    result: BookSearchResult,
    status?: BookStatus
  ) => Promise<Book | null | undefined>;
  onRemoveBook: (book: Book) => void;
  onSelectBook?: (book: Book) => void;
  onResetToOverview?: () => void;
}

export const useBookDetailModalLogic = ({
  isOpen,
  bookTarget,
  allBooks,
  onAddExternalBook,
  onRemoveBook,
  onSelectBook,
  onResetToOverview,
}: UseBookDetailModalLogicParams) => {
  const [isAdding, setIsAdding] = useState(false);
  const [previewRecommendation, setPreviewRecommendation] =
    useState<BookRecommendationItem | null>(null);

  const trackedBook = useMemo(
    () => findMatchingTrackedBook(allBooks, bookTarget),
    [allBooks, bookTarget]
  );
  const targetId = trackedBook?.book_id ?? extractBookId(bookTarget);
  const { data: fetchedBook } = useBookDetail(targetId, isOpen && !trackedBook && targetId > 0);

  const searchTarget = useMemo<BookSearchResult | null>(() => {
    if (trackedBook || fetchedBook) return null;
    return isBookSearchResult(bookTarget) ? bookTarget : null;
  }, [trackedBook, fetchedBook, bookTarget]);

  const { data: previewEnrichment } = useEnrichBookPreview(
    searchTarget,
    isOpen && Boolean(searchTarget) && targetId === 0
  );

  const enrichedSearchResult = useMemo<BookSearchResult | null>(() => {
    if (!searchTarget) return null;
    if (!previewEnrichment) return searchTarget;
    return {
      ...searchTarget,
      cover_url: previewEnrichment.cover_url || searchTarget.cover_url || null,
      italy_release_date:
        previewEnrichment.italy_release_date || searchTarget.italy_release_date || null,
      publisher: searchTarget.publisher || previewEnrichment.publisher || null,
      isbn_13: searchTarget.isbn_13 || previewEnrichment.isbn_13 || null,
      isbn_10: searchTarget.isbn_10 || previewEnrichment.isbn_10 || null,
      page_count: searchTarget.page_count || previewEnrichment.page_count || null,
      genres: previewEnrichment.genres || searchTarget.genres || null,
    };
  }, [searchTarget, previewEnrichment]);

  const previewBook = useMemo(() => {
    if (!enrichedSearchResult) return null;
    return searchResultToPreviewBook(enrichedSearchResult);
  }, [enrichedSearchResult]);

  const book = trackedBook || fetchedBook || previewBook;
  const isTracked = Boolean(trackedBook || (fetchedBook && fetchedBook.status !== 'untracked'));

  const { data: myLists = [] } = useMediaLists();
  const { data: friendsLogs = [], isLoading: isFriendsLoading } = useBookFriendsReviews(
    targetId,
    isOpen && targetId > 0
  );

  // Post-add (in catalog): Big Book API + DB cache
  const { data: catalogRecsData, isLoading: isCatalogRecsLoading } = useBookRecommendations(
    targetId,
    isOpen && targetId > 0
  );

  // Pre-add (preview from search): genre-overlap cascade (0 Big Book API calls)
  const { data: previewRecsData, isLoading: isPreviewRecsLoading } = usePreviewBookRecommendations(
    enrichedSearchResult,
    isOpen && targetId === 0 && Boolean(enrichedSearchResult)
  );

  const recommendations =
    targetId > 0
      ? catalogRecsData?.recommendations || []
      : previewRecsData?.recommendations || [];
  const isRecommendationsLoading =
    targetId > 0 ? isCatalogRecsLoading : isPreviewRecsLoading;

  const listsWithBook = useMemo(
    () =>
      targetId > 0
        ? myLists.filter((l) =>
            (l.items || []).some((it) => it.book_id === targetId || it.book?.id === targetId)
          )
        : [],
    [myLists, targetId]
  );

  const friendsDisplay = useMemo<SeriesFriendDisplayItem[]>(() => {
    const seen = new Set<number>();
    const out: SeriesFriendDisplayItem[] = [];
    for (const fl of friendsLogs) {
      if (seen.has(fl.friend_id)) continue;
      seen.add(fl.friend_id);
      out.push({
        id: fl.friend_id,
        name: fl.friend_name,
        avatar: fl.friend_avatar ? resolveImageUrl(fl.friend_avatar) : '/default-avatar.png',
        status: fl.status || 'read',
      });
    }
    return out;
  }, [friendsLogs]);

  const sagaBooks = useMemo(() => {
    if (!book?.series_name) return [];
    const norm = book.series_name.trim().toLowerCase();
    return allBooks
      .filter((b) => (b.series_name || '').trim().toLowerCase() === norm)
      .sort((a, b) => (a.series_position ?? 999) - (b.series_position ?? 999));
  }, [allBooks, book?.series_name]);

  const handleAddCurrentBook = async () => {
    if (isTracked || isAdding || !onAddExternalBook || !enrichedSearchResult) return;
    setIsAdding(true);
    try {
      await onAddExternalBook(enrichedSearchResult, 'to_read');
    } finally {
      setIsAdding(false);
    }
  };

  const handleToggleLibrary = () => {
    if (!book) return;
    if (isTracked) {
      onRemoveBook(book);
    } else {
      void handleAddCurrentBook();
    }
  };

  const handleSelectRecommendation = (rec: BookRecommendationItem) => {
    const existing = findTrackedBookForRecommendation(rec, allBooks);
    if (existing && onSelectBook) {
      onSelectBook(existing);
      onResetToOverview?.();
      return;
    }
    setPreviewRecommendation(rec);
  };

  const posterUrl = book
    ? resolveTrackerImageUrl(book.custom_poster_path || book.cover_url, 'w500') || '/no-poster.png'
    : '/no-poster.png';
  const backdropUrl = book
    ? resolveTrackerImageUrl(
        book.custom_backdrop_path || book.custom_poster_path || book.cover_url,
        'w780'
      )
    : undefined;
  const genres = useMemo(
    () =>
      (book?.genres || '')
        .split(',')
        .map((g) => g.trim())
        .filter(Boolean),
    [book?.genres]
  );

  return {
    book,
    isTracked,
    isAdding,
    recommendations,
    isRecommendationsLoading,
    listsWithBook,
    friendsDisplay,
    isFriendsLoading,
    sagaBooks,
    posterUrl,
    backdropUrl,
    genres,
    previewRecommendation,
    setPreviewRecommendation,
    handleAddCurrentBook,
    handleToggleLibrary,
    handleSelectRecommendation,
  };
};
