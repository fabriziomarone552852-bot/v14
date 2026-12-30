// src/hooks/trackers/useBookPageLogic.ts
// Logica della pagina Desktop Libri (Blocco 7A):
// - Al massimo 3 richieste Libri all'apertura (`summary`, `stats`, `dailyQuote`).
// - Saghe e liste personali caricate solo quando si apre la finestra filtri (`enabled: isFilterModalOpen`).
// - Filtri client-side a 0ms (accent-insensitive), contatori accurati, guardie anti-falso-zero.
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
  type BookLibraryFilters,
  type BookLibraryTabId,
} from '@/utils/bookDisplayUtils';
import type { BookSummaryItem } from '@/types/books';

export interface BookStatusCounts {
  all: number;
  reading: number;
  to_read: number;
  read: number;
  on_hold: number;
  dropped: number;
}

export function useBookPageLogic() {
  const [filters, setFilters] = useState<BookLibraryFilters>(DEFAULT_BOOK_LIBRARY_FILTERS);
  const [activeTab, setActiveTab] = useState<BookLibraryTabId>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [isOnlineSearchActive, setIsOnlineSearchActive] = useState(false);

  const [isFilterModalOpen, setIsFilterModalOpen] = useState(false);
  const [isGoalModalOpen, setIsGoalModalOpen] = useState(false);
  const [isRandomModalOpen, setIsRandomModalOpen] = useState(false);
  const [isManualCreateModalOpen, setIsManualCreateModalOpen] = useState(false);
  const [isQuoteExpanded, setIsQuoteExpanded] = useState(false);

  // Modali operativi (Blocco 7A)
  const [selectedDetailWorkId, setSelectedDetailWorkId] = useState<number | null>(null);
  const [progressBook, setProgressBook] = useState<BookSummaryItem | null>(null);
  const [readCompleteBook, setReadCompleteBook] = useState<BookSummaryItem | null>(null);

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

  // Contatori sempre aggiornati sullo stato della libreria (indipendenti dal tab selezionato)
  const statusCounts = useMemo<BookStatusCounts>(() => {
    const counts: BookStatusCounts = {
      all: books.length,
      reading: 0,
      to_read: 0,
      read: 0,
      on_hold: 0,
      dropped: 0,
    };
    for (const b of books) {
      if (b.status === 'reading') counts.reading += 1;
      else if (b.status === 'to_read') counts.to_read += 1;
      else if (b.status === 'read') counts.read += 1;
      else if (b.status === 'on_hold') counts.on_hold += 1;
      else if (b.status === 'dropped') counts.dropped += 1;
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
  const goalHeader = useMemo(() => formatBookGoalHeader(stats?.goal), [stats?.goal]);

  const handleSearchChange = useCallback((value: string) => {
    setSearchQuery(value);
    setFilters((prev) => ({ ...prev, keyword: value }));
    if (value.trim().length < 2) {
      setIsOnlineSearchActive(false);
    }
  }, []);

  const handleResetFilters = useCallback(() => {
    setFilters((prev) => ({
      ...DEFAULT_BOOK_LIBRARY_FILTERS,
      keyword: prev.keyword,
    }));
    setActiveTab('all');
  }, []);

  // Mantiene sincronizzati i modali aperti se il summary si aggiorna
  const activeProgressBook = useMemo(() => {
    if (!progressBook) return null;
    return books.find((b) => b.work_id === progressBook.work_id) ?? progressBook;
  }, [books, progressBook]);

  const activeReadCompleteBook = useMemo(() => {
    if (!readCompleteBook) return null;
    return books.find((b) => b.work_id === readCompleteBook.work_id) ?? readCompleteBook;
  }, [books, readCompleteBook]);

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
    isInitialLoading: summaryQuery.isLoading && summaryQuery.data === undefined,
    isRefreshing: summaryQuery.isFetching && summaryQuery.data !== undefined,
    loadGuard,
    handleRetry,
    filters,
    setFilters,
    hasActiveFilters,
    handleResetFilters,
    activeTab,
    setActiveTab,
    searchQuery,
    handleSearchChange,
    isOnlineSearchActive,
    setIsOnlineSearchActive,
    isFilterModalOpen,
    setIsFilterModalOpen,
    isGoalModalOpen,
    setIsGoalModalOpen,
    isRandomModalOpen,
    setIsRandomModalOpen,
    isManualCreateModalOpen,
    setIsManualCreateModalOpen,
    isQuoteExpanded,
    setIsQuoteExpanded,
    selectedDetailWorkId,
    setSelectedDetailWorkId,
    progressBook: activeProgressBook,
    setProgressBook,
    readCompleteBook: activeReadCompleteBook,
    setReadCompleteBook,
  };
}
