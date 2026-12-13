// src/hooks/trackers/useBookPageLogic.ts
import { useState, useEffect, useMemo, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { userGoalsApi } from '@/api/userGoalsApi';
import { useAuth } from '@/context/AuthContext';
import { useConfirm } from '@/context/ConfirmContext';
import {
  useMyBooks,
  useBookDashboardStats,
  useBookQuotes,
  useInfiniteSearchBooks,
  BOOKS_QUERY_KEY,
} from '@/hooks/queries/useBookQueries';
import { useMediaLists } from '@/hooks/queries/useTrackersQueries';
import { useBookMutations } from '@/hooks/mutations/useBookMutations';
import { useDebounce } from '@/hooks/useDebounce';
import {
  DEFAULT_BOOK_FILTERS,
  hasActiveBookFilters,
} from './useBookFilterOptions';
import { useFilteredBooks } from './useFilteredBooks';
import type {
  Book,
  BookDetailTarget,
  BookFilters,
  BookSearchResult,
  BookStatus,
} from '@/types/books';
import { findMatchingTrackedBook } from '@/types/books';

export type BookDetailTabType = 'overview' | 'reading' | 'review' | 'saga';
export type BookCatalogTabType = 'all' | 'reading' | 'to_read' | 'read' | 'paused_dropped';

export const useBookPageLogic = () => {
  const { user } = useAuth();
  const { confirm } = useConfirm();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();

  const bookIdParam = searchParams.get('book_id');
  const openReviewParam = searchParams.get('open_review') === 'true';
  const openReviewLogIdParam = searchParams.get('open_review_log_id');

  const [detailModalOpen, setDetailModalOpen] = useState(() => Boolean(bookIdParam));
  const [detailModalBook, setDetailModalBook] = useState<BookDetailTarget | null>(() =>
    bookIdParam ? { id: Number(bookIdParam), book_id: Number(bookIdParam) } : null
  );
  const [detailModalTab, setDetailModalTab] = useState<BookDetailTabType>(() =>
    openReviewParam ? 'review' : 'overview'
  );
  const [detailModalReviewLogId, setDetailModalReviewLogId] = useState<number | undefined>(() =>
    openReviewLogIdParam ? Number(openReviewLogIdParam) : undefined
  );

  const openBookDetail = useCallback(
    (bookItem: BookDetailTarget, tab: BookDetailTabType = 'overview', reviewLogId?: number) => {
      setDetailModalBook(bookItem);
      setDetailModalTab(tab);
      setDetailModalReviewLogId(reviewLogId);
      setDetailModalOpen(true);
    },
    []
  );

  const { data: books = [], isLoading, isError } = useMyBooks();
  const { data: statsData } = useBookDashboardStats();
  const { data: myQuotes = [] } = useBookQuotes();
  const { data: myLists = [] } = useMediaLists();
  const mutations = useBookMutations();

  // Sincronizza deep-link URL -> apertura modale
  useEffect(() => {
    if (!bookIdParam) return;
    const targetId = Number(bookIdParam);
    if (!targetId) return;
    const found = books.find((b) => b.book_id === targetId);
    setDetailModalBook(found || { id: targetId, book_id: targetId });
    if (openReviewParam) setDetailModalTab('review');
    if (openReviewLogIdParam) setDetailModalReviewLogId(Number(openReviewLogIdParam));
    setDetailModalOpen(true);
    const next = new URLSearchParams(searchParams);
    next.delete('book_id');
    next.delete('open_review');
    next.delete('open_review_log_id');
    setSearchParams(next, { replace: true });
  }, [bookIdParam, openReviewParam, openReviewLogIdParam, books, searchParams, setSearchParams]);

  // Mantiene aggiornato il libro aperto quando la cache cambia ottimisticamente
  // (incluso il passaggio da anteprima ricerca esterna -> libro tracciato appena aggiunto)
  useEffect(() => {
    if (detailModalOpen && detailModalBook && books.length > 0) {
      const updated = findMatchingTrackedBook(books, detailModalBook);
      if (updated && updated !== detailModalBook) {
        setDetailModalBook(updated);
      }
    }
  }, [books, detailModalOpen, detailModalBook]);

  const [activeTab, setActiveTab] = useState<BookCatalogTabType>('all');
  const [goalViewType, setGoalViewType] = useState<'percent' | 'fraction'>('fraction');
  const [filters, setFilters] = useState<BookFilters>(DEFAULT_BOOK_FILTERS);
  const [debouncedQueryInput, setDebouncedQueryInput] = useState('');
  const debouncedQuery = useDebounce(debouncedQueryInput || filters.keyword, 350);

  const [isFilterModalOpen, setIsFilterModalOpen] = useState(false);
  const [isManualCreateOpen, setIsManualCreateOpen] = useState(false);
  const [isQuoteExpanded, setIsQuoteExpanded] = useState(false);
  const [isRandomModalOpen, setRandomModalOpen] = useState(false);
  const [statsModalOpen, setStatsModalOpen] = useState(false);

  const currentYear = new Date().getFullYear();
  const { data: yearlyGoalData } = useQuery({
    queryKey: ['yearly-goal', 'books', currentYear, user?.id],
    queryFn: () => userGoalsApi.getYearlyGoal('books', currentYear),
    enabled: Boolean(user?.id),
    staleTime: 1000 * 60 * 10,
  });

  const goal = yearlyGoalData?.goal_value ?? 12;
  const currentBooksRead = statsData?.books_read_this_year ?? 0;
  const goalPercent = goal > 0 ? Math.min(100, Math.round((currentBooksRead / goal) * 100)) : 0;

  const hasPersonalOnlyFilter = Boolean(
    filters.listId !== null ||
      filters.status !== 'all' ||
      filters.formats.length > 0 ||
      filters.authors.length > 0
  );
  const isGlobalSearchActive = Boolean(
    debouncedQuery.trim().length >= 2 && (!hasPersonalOnlyFilter || filters.globalSearch)
  );
  const {
    data: searchPages,
    isLoading: isSearchLoading,
    hasNextPage: hasMoreResults,
    isFetchingNextPage: isFetchingMore,
    fetchNextPage: fetchMoreResults,
  } = useInfiniteSearchBooks(debouncedQuery, isGlobalSearchActive);

  const searchResults: BookSearchResult[] = useMemo(
    () => (searchPages?.pages || []).flatMap((p) => p.results || []),
    [searchPages]
  );

  const displayBooks = useFilteredBooks(books, filters, activeTab, myLists);
  const hasActiveFilters = useMemo(() => hasActiveBookFilters(filters), [filters]);

  const handleRetry = useCallback(() => {
    queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
  }, [queryClient]);

  const handleFilterChange = useCallback((next: BookFilters) => {
    setFilters(next);
  }, []);

  const handleResetFilters = useCallback(() => {
    setFilters(DEFAULT_BOOK_FILTERS);
    setDebouncedQueryInput('');
  }, []);

  const handleAddExternalBook = useCallback(
    async (result: BookSearchResult, openAfter = false, initialStatus: BookStatus = 'to_read') => {
      const created = await mutations.addBookAsync({
        external_data: result,
        status: initialStatus,
      });
      if (openAfter && created) {
        openBookDetail(created);
      }
      return created;
    },
    [mutations, openBookDetail]
  );

  const handleRemoveBookWithConfirm = useCallback(
    (book: Book) => {
      confirm({
        title: 'Rimuovi libro',
        message: `Vuoi rimuovere "${book.title}" dalla tua libreria?`,
        isDestructive: true,
        confirmText: 'Rimuovi',
        onConfirm: () => {
          mutations.deleteBook(book.book_id);
          setDetailModalOpen(false);
        },
      });
    },
    [confirm, mutations]
  );

  const handleGenreClick = useCallback((genreName: string) => {
    setFilters({
      ...DEFAULT_BOOK_FILTERS,
      genres: { include: [genreName], exclude: [], mode: 'OR' },
    });
    setDetailModalOpen(false);
  }, []);

  const handleAuthorClick = useCallback((authorName: string) => {
    setFilters({
      ...DEFAULT_BOOK_FILTERS,
      authors: [authorName],
    });
    setDetailModalOpen(false);
  }, []);

  return {
    books,
    isLoading,
    isError,
    handleRetry,
    statsData,
    goal,
    currentBooksRead,
    goalPercent,
    goalViewType,
    setGoalViewType,
    myQuotes,
    myLists,
    displayBooks,
    activeTab,
    setActiveTab,
    filters,
    searchQuery: filters.keyword,
    hasActiveFilters,
    handleFilterChange,
    handleResetFilters,
    debouncedQuery,
    setDebouncedQuery: setDebouncedQueryInput,
    isGlobalSearchActive,
    isSearchLoading,
    searchResults,
    hasMoreResults: Boolean(hasMoreResults),
    isFetchingMore,
    fetchMoreResults,
    isFilterModalOpen,
    setIsFilterModalOpen,
    isManualCreateOpen,
    setIsManualCreateOpen,
    isQuoteExpanded,
    setIsQuoteExpanded,
    isRandomModalOpen,
    setRandomModalOpen,
    statsModalOpen,
    setStatsModalOpen,
    detailModalOpen,
    setDetailModalOpen,
    detailModalBook,
    setDetailModalBook,
    detailModalTab,
    setDetailModalTab,
    detailModalReviewLogId,
    openBookDetail,
    handleAddExternalBook,
    handleRemoveBookWithConfirm,
    handleGenreClick,
    handleAuthorClick,
    mutations,
  };
};
