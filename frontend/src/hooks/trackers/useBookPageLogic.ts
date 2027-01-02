// src/hooks/trackers/useBookPageLogic.ts
// Logica della pagina Desktop Libri (Blocco 7A-BIS):
// - Al massimo 3 richieste Libri all'apertura (`summary`, `stats`, `dailyQuote`).
// - Saghe e liste personali partono solo all'apertura dei filtri (`enabled: isFilterModalOpen`).
// - Distinzione libreria vs ricerca online identica a Film/Serie TV (`hasPersonalOnlyBookFilter`).
import { useCallback, useMemo, useState } from 'react';
import {
  useBookDailyQuote,
  useBookDashboardStats,
  useBookSagasSummary,
  useBooksSummary,
} from '@/hooks/queries/useBookQueries';
import { useMediaLists } from '@/hooks/queries/useTrackersQueries';
import { useQueryLoadGuard } from '@/hooks/ui/useQueryLoadGuard';
import { bookKeys } from '@/hooks/queries/bookKeys';
import {
  DEFAULT_BOOK_LIBRARY_FILTERS,
  filterAndSortBooks,
  formatBookGoalHeader,
  hasActiveBookFilters,
  hasPersonalOnlyBookFilter,
  type BookLibraryFilters,
  type BookLibraryTabId,
} from '@/utils/bookDisplayUtils';
import type { BookSearchVisualGroup, BookSummaryItem } from '@/types/books';
import type { BookDetailTarget } from '@/components/trackers/books/detail/BookDetailModal';

export interface BookStatusCounts {
  all: number;
  reading: number;
  to_read: number;
  read: number;
}

export function useBookPageLogic() {
  const [filters, setFilters] = useState<BookLibraryFilters>(DEFAULT_BOOK_LIBRARY_FILTERS);
  const [activeTab, setActiveTab] = useState<BookLibraryTabId>('all');
  const [searchQuery, setSearchQuery] = useState('');

  const [isFilterModalOpen, setIsFilterModalOpen] = useState(false);
  const [isGoalModalOpen, setIsGoalModalOpen] = useState(false);
  const [isStatsModalOpen, setIsStatsModalOpen] = useState(false);
  const [goalViewType, setGoalViewType] = useState<'fraction' | 'percent'>('fraction');
  const [isRandomModalOpen, setIsRandomModalOpen] = useState(false);
  const [isManualCreateModalOpen, setIsManualCreateModalOpen] = useState(false);
  const [isQuoteExpanded, setIsQuoteExpanded] = useState(false);

  // Unica scheda unificata Libro (modalità work o anteprima) + modali rapidi barra laterale
  const [detailTarget, setDetailTarget] = useState<BookDetailTarget | null>(null);
  const [progressBook, setProgressBook] = useState<BookSummaryItem | null>(null);

  // Esattamente 3 richieste Libri all'apertura
  const summaryQuery = useBooksSummary();
  const statsQuery = useBookDashboardStats();
  const dailyQuoteQuery = useBookDailyQuote();

  // Richieste differite: partono solo all'apertura dei filtri (non contano tra le 3 iniziali)
  const sagasQuery = useBookSagasSummary({ enabled: isFilterModalOpen });
  const myListsQuery = useMediaLists(isFilterModalOpen);

  const loadGuard = useQueryLoadGuard({
    enabled: true,
    queryKey: bookKeys.summary(),
    isPending: summaryQuery.isPending && summaryQuery.data === undefined,
    isFetching: summaryQuery.isFetching,
    isError: summaryQuery.isError && summaryQuery.data === undefined,
    isPaused: summaryQuery.fetchStatus === 'paused',
    refetch: summaryQuery.refetch,
  });

  const handleRetry = useCallback(() => {
    void loadGuard.retry();
    void statsQuery.refetch();
    void dailyQuoteQuery.refetch();
  }, [loadGuard, statsQuery, dailyQuoteQuery]);

  const books = useMemo(() => summaryQuery.data ?? [], [summaryQuery.data]);
  const stats = statsQuery.data;
  const dailyQuote = dailyQuoteQuery.data?.quote ?? null;
  const isPageReady = summaryQuery.data !== undefined && !summaryQuery.isPending;

  const allowedWorkIdsByLists = useMemo<Set<number> | null>(() => {
    if (filters.listIds.length === 0) return null;
    const lists = myListsQuery.data ?? [];
    const allowed = new Set<number>();
    for (const list of lists) {
      if (!filters.listIds.includes(list.id)) continue;
      for (const item of list.items ?? []) {
        const wid = item.book_work_id ?? item.book_id;
        if (typeof wid === 'number' && wid > 0) {
          allowed.add(wid);
        }
      }
    }
    return allowed;
  }, [filters.listIds, myListsQuery.data]);

  const displayBooks = useMemo(
    () => filterAndSortBooks(books, filters, activeTab, allowedWorkIdsByLists),
    [books, filters, activeTab, allowedWorkIdsByLists]
  );

  const statusCounts = useMemo<BookStatusCounts>(() => {
    const counts: BookStatusCounts = { all: books.length, reading: 0, to_read: 0, read: 0 };
    for (const b of books) {
      if (b.status === 'reading') counts.reading += 1;
      else if (b.status === 'to_read') counts.to_read += 1;
      else if (b.status === 'read') counts.read += 1;
    }
    return counts;
  }, [books]);

  const currentlyReadingBooks = useMemo(
    () =>
      books
        .filter((b) => b.status === 'reading')
        .sort(
          (a, b) =>
            new Date(b.updated_at || b.added_at || 0).getTime() -
            new Date(a.updated_at || a.added_at || 0).getTime()
        ),
    [books]
  );

  const hasActiveFilters = useMemo(() => hasActiveBookFilters(filters), [filters]);
  const isOnlineSearchActive = useMemo(
    () => searchQuery.trim().length >= 2 && !hasPersonalOnlyBookFilter(filters),
    [searchQuery, filters]
  );
  const goalHeader = useMemo(() => formatBookGoalHeader(stats?.goal), [stats?.goal]);
  const handleHeaderGoalClick = useCallback(() => {
    if (!stats?.goal?.is_configured) {
      setIsGoalModalOpen(true);
      return;
    }
    setGoalViewType((prev) => (prev === 'percent' ? 'fraction' : 'percent'));
  }, [stats?.goal?.is_configured]);

  const handleSearchChange = useCallback((value: string) => {
    setSearchQuery(value);
    setFilters((prev) => ({
      ...prev,
      keyword: value,
      authorFilter: value.trim() === '' ? '' : prev.authorFilter,
    }));
  }, []);

  const handleOpenBookById = useCallback(
    (workId: number) => {
      const initialSummary = books.find((b) => b.work_id === workId) ?? null;
      setDetailTarget({ mode: 'work', workId, initialSummary });
    },
    [books]
  );

  const handleOpenPreviewGroup = useCallback((group: BookSearchVisualGroup) => {
    setDetailTarget({ mode: 'preview', group });
  }, []);

  const handleFilterByGenre = useCallback((genre: string) => {
    setActiveTab('all');
    setSearchQuery('');
    setFilters({
      ...DEFAULT_BOOK_LIBRARY_FILTERS,
      genres: { include: [genre], exclude: [], mode: 'OR' },
    });
  }, []);

  const handleFilterByAuthor = useCallback((author: string) => {
    setActiveTab('all');
    setSearchQuery(author);
    setFilters({
      ...DEFAULT_BOOK_LIBRARY_FILTERS,
      keyword: author,
      authorFilter: author,
    });
  }, []);

  const handleSearchInVita = useCallback((queryText: string) => {
    setActiveTab('all');
    setFilters({ ...DEFAULT_BOOK_LIBRARY_FILTERS, keyword: queryText });
    setSearchQuery(queryText);
  }, []);

  const handleFilterChange = useCallback((next: BookLibraryFilters) => {
    setFilters(next);
    setSearchQuery(next.keyword);
  }, []);

  const handleResetFilters = useCallback(() => {
    setFilters({ ...DEFAULT_BOOK_LIBRARY_FILTERS });
    setSearchQuery('');
    setActiveTab('all');
  }, []);

  const activeProgressBook = useMemo(() => {
    if (!progressBook) return null;
    return books.find((b) => b.work_id === progressBook.work_id) ?? progressBook;
  }, [books, progressBook]);

  return {
    books,
    displayBooks,
    currentlyReadingBooks,
    statusCounts,
    stats,
    goalHeader,
    dailyQuote,
    sagas: sagasQuery.data ?? [],
    myLists: myListsQuery.data ?? [],
    hasData: summaryQuery.data !== undefined,
    isPageReady,
    isRefreshing: summaryQuery.isFetching && summaryQuery.data !== undefined,
    loadGuard,
    handleRetry,
    filters,
    handleFilterChange,
    hasActiveFilters,
    handleResetFilters,
    activeTab,
    setActiveTab,
    searchQuery,
    handleSearchChange,
    isOnlineSearchActive,
    isFilterModalOpen,
    setIsFilterModalOpen,
    isGoalModalOpen,
    setIsGoalModalOpen,
    isStatsModalOpen,
    setIsStatsModalOpen,
    goalViewType,
    handleHeaderGoalClick,
    isRandomModalOpen,
    setIsRandomModalOpen,
    isManualCreateModalOpen,
    setIsManualCreateModalOpen,
    isQuoteExpanded,
    setIsQuoteExpanded,
    detailTarget,
    setDetailTarget,
    handleOpenBookById,
    handleOpenPreviewGroup,
    handleFilterByGenre,
    handleFilterByAuthor,
    handleSearchInVita,
    progressBook: activeProgressBook,
    setProgressBook,
  };
}
