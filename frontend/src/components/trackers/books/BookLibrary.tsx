// src/components/trackers/books/BookLibrary.tsx
import React, { useMemo } from 'react';
import {
  EyeIcon,
  EyePlayIcon,
  EyeHalfOpenIcon,
  EyeClosedIcon,
  BookIcon,
  PlusIcon,
} from '@/components/shared/utils/Icons';
import { TMDBMediaCard } from '@/components/trackers/shared/TMDBMediaCard';
import {
  TrackerLibraryShell,
  type TrackerLibraryTab,
} from '@/components/trackers/shared/TrackerLibraryShell';
import { BookCatalogSections } from './BookCatalogSections';
import type { Book, BookDetailTarget, BookFilters, BookSearchResult } from '@/types/books';
import type { BookCatalogTabType } from '@/hooks/trackers/useBookPageLogic';

interface BookLibraryProps {
  setIsFilterModalOpen: (open: boolean) => void;
  hasActiveFilters: boolean;
  searchQuery: string;
  setDebouncedQuery: (val: string) => void;
  handleFilterChange: (next: BookFilters) => void;
  filters: BookFilters;
  activeTab: BookCatalogTabType;
  setActiveTab: (tab: BookCatalogTabType) => void;
  debouncedQuery: string;
  isGlobalSearchActive: boolean;
  isSearchLoading: boolean;
  searchResults: BookSearchResult[];
  books: Book[];
  displayBooks: Book[];
  openBookDetail: (book: BookDetailTarget) => void;
  onAddExternalBook: (result: BookSearchResult, openAfter?: boolean) => Promise<Book | null | undefined>;
  onRemoveBook?: (book: Book) => void;
  onOpenManualCreate: () => void;
  hasMoreResults: boolean;
  isFetchingMore: boolean;
  fetchMoreResults: () => void;
}

export const BookLibrary: React.FC<BookLibraryProps> = ({
  setIsFilterModalOpen,
  hasActiveFilters,
  searchQuery,
  setDebouncedQuery,
  handleFilterChange,
  filters,
  activeTab,
  setActiveTab,
  debouncedQuery,
  isGlobalSearchActive,
  isSearchLoading,
  searchResults,
  books,
  displayBooks,
  openBookDetail,
  onAddExternalBook,
  onRemoveBook,
  onOpenManualCreate,
  hasMoreResults,
  isFetchingMore,
  fetchMoreResults,
}) => {
  const tabs: TrackerLibraryTab<BookCatalogTabType>[] = useMemo(
    () => [
      { id: 'read', label: 'Letti', icon: <EyeIcon className="w-4 h-4" /> },
      { id: 'reading', label: 'In lettura', icon: <EyePlayIcon className="w-4 h-4" /> },
      { id: 'all', label: 'Tutti', icon: <EyeHalfOpenIcon className="w-4 h-4" /> },
      { id: 'to_read', label: 'Da leggere', icon: <EyeClosedIcon className="w-4 h-4" /> },
    ],
    []
  );

  const findExistingLocal = (res: BookSearchResult): Book | undefined => {
    return books.find(
      (b) =>
        (res.existing_book_id && b.book_id === res.existing_book_id) ||
        (res.google_books_id && b.google_books_id === res.google_books_id) ||
        (res.isbn_13 && b.isbn_13 === res.isbn_13)
    );
  };

  const centerAction = (
    <button
      type="button"
      onClick={onOpenManualCreate}
      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold bg-white/95 backdrop-blur-md text-gray-600 border border-gray-200 hover:border-blue-400 hover:text-blue-600 shadow-sm transition-all active:scale-95 cursor-pointer"
      title="Aggiungi un libro manualmente"
    >
      <PlusIcon className="w-3.5 h-3.5" />
      <span>Manuale</span>
    </button>
  );

  return (
    <TrackerLibraryShell<BookCatalogTabType>
      searchQuery={searchQuery}
      onSearchChange={(val) => {
        setDebouncedQuery(val);
        handleFilterChange({ ...filters, keyword: val });
      }}
      searchPlaceholder="Cerca libri..."
      onOpenFilterModal={() => setIsFilterModalOpen(true)}
      hasActiveFilters={hasActiveFilters}
      tabs={tabs}
      activeTab={activeTab}
      onTabChange={setActiveTab}
      centerAction={centerAction}
      searchLoadingMessage="Ricerca libri in corso..."
      isSearchingOrDiscovering={isGlobalSearchActive}
      isSearchLoading={isSearchLoading}
      hasNoSearchResults={isGlobalSearchActive && !isSearchLoading && searchResults.length === 0}
      emptySearchMessage={
        debouncedQuery.trim()
          ? `Nessun risultato trovato per "${debouncedQuery}" con i filtri attivi`
          : 'Nessun risultato trovato con i filtri attivi'
      }
      emptySearchIcon={<BookIcon className="w-12 h-12 opacity-20" />}
      searchResultsContent={
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-x-4 gap-y-6 content-start">
          {searchResults.map((res) => {
            const existing = findExistingLocal(res);
            return (
              <TMDBMediaCard
                key={`${res.source}-${res.external_id}`}
                id={res.external_id}
                title={res.title}
                posterPath={res.cover_url}
                isTracked={Boolean(existing)}
                status={existing?.status}
                onCardClick={() => {
                  openBookDetail(existing || res);
                }}
                onAddClick={() => {
                  if (existing) {
                    onRemoveBook?.(existing);
                  } else {
                    void onAddExternalBook(res, false);
                  }
                }}
              />
            );
          })}
        </div>
      }
      hasMoreResults={hasMoreResults}
      isFetchingMore={isFetchingMore}
      onFetchMore={fetchMoreResults}
      isLibraryEmpty={displayBooks.length === 0}
      emptyLibraryMessage="Nessun libro trovato nella libreria."
      emptyLibraryIcon={<BookIcon className="w-12 h-12 opacity-20" />}
    >
      <BookCatalogSections books={displayBooks} openBookDetail={openBookDetail} />
    </TrackerLibraryShell>
  );
};

export default BookLibrary;
