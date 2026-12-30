// src/components/trackers/books/BookLibrary.tsx
// Contenitore Libreria & Ricerca Desktop Libri: riusa TrackerLibraryShell e BookCatalogSections.
import React, { useMemo } from 'react';
import {
  BookOpen,
  BookMarked,
  BookPlus,
  CheckCircle2,
  Library,
  PauseCircle,
  XCircle,
} from 'lucide-react';
import {
  TrackerLibraryShell,
  type TrackerLibraryTab,
} from '@/components/trackers/shared/TrackerLibraryShell';
import type { ProgressiveBookSearchState } from '@/hooks/queries/useBookProgressiveSearch';
import type { BookStatusCounts } from '@/hooks/trackers/useBookPageLogic';
import type { BookSearchResult, BookSearchVisualGroup, BookSummaryItem } from '@/types/books';
import type { BookLibraryTabId } from '@/utils/bookDisplayUtils';
import { BookCatalogSections } from './BookCatalogSections';
import { BookSearchResultsView } from './BookSearchResultsView';

export interface BookLibraryProps {
  searchQuery: string;
  onSearchChange: (val: string) => void;
  isOnlineSearchMode: boolean;
  onToggleOnlineSearchMode: (next: boolean) => void;
  searchState: ProgressiveBookSearchState;
  onRetrySearch: () => void;
  hasActiveFilters: boolean;
  onOpenFilterModal: () => void;
  activeTab: BookLibraryTabId;
  onTabChange: (tab: BookLibraryTabId) => void;
  statusCounts: BookStatusCounts;
  allBooks: ReadonlyArray<BookSummaryItem>;
  displayBooks: ReadonlyArray<BookSummaryItem>;
  isAdding?: boolean;
  onOpenBook: (workId: number) => void;
  onPreviewSearchItem: (item: BookSearchResult) => void;
  onAddSearchItem: (group: BookSearchVisualGroup, selectedItem: BookSearchResult) => void;
  onOpenManualCreate: () => void;
}

export const BookLibrary: React.FC<BookLibraryProps> = ({
  searchQuery,
  onSearchChange,
  isOnlineSearchMode,
  onToggleOnlineSearchMode,
  searchState,
  onRetrySearch,
  hasActiveFilters,
  onOpenFilterModal,
  activeTab,
  onTabChange,
  statusCounts,
  allBooks,
  displayBooks,
  isAdding = false,
  onOpenBook,
  onPreviewSearchItem,
  onAddSearchItem,
  onOpenManualCreate,
}) => {
  const tabs: TrackerLibraryTab<BookLibraryTabId>[] = useMemo(
    () => [
      { id: 'all', label: `Tutti (${statusCounts.all})`, icon: <Library className="w-4 h-4" /> },
      { id: 'reading', label: `In lettura (${statusCounts.reading})`, icon: <BookOpen className="w-4 h-4" /> },
      { id: 'to_read', label: `Da leggere (${statusCounts.to_read})`, icon: <BookMarked className="w-4 h-4" /> },
      { id: 'read', label: `Letti (${statusCounts.read})`, icon: <CheckCircle2 className="w-4 h-4" /> },
      { id: 'on_hold', label: `In pausa (${statusCounts.on_hold})`, icon: <PauseCircle className="w-4 h-4" /> },
      { id: 'dropped', label: `Abbandonati (${statusCounts.dropped})`, icon: <XCircle className="w-4 h-4" /> },
    ],
    [statusCounts]
  );

  const hasQuery = searchQuery.trim().length >= 2;
  const showOnlineResults = hasQuery && isOnlineSearchMode;

  const centerAction = (
    <div className="flex items-center gap-2">
      {hasQuery ? (
        <div className="inline-flex items-center rounded-full bg-white/95 border border-gray-200 p-0.5 shadow-xs text-xs">
          <button
            type="button"
            onClick={() => onToggleOnlineSearchMode(true)}
            className={`px-2.5 py-1 rounded-full font-bold transition-colors cursor-pointer ${
              isOnlineSearchMode
                ? 'bg-blue-600 text-white'
                : 'text-gray-600 hover:text-gray-900'
            }`}
          >
            Cerca nuovi libri
          </button>
          <button
            type="button"
            onClick={() => onToggleOnlineSearchMode(false)}
            className={`px-2.5 py-1 rounded-full font-bold transition-colors cursor-pointer ${
              !isOnlineSearchMode
                ? 'bg-blue-600 text-white'
                : 'text-gray-600 hover:text-gray-900'
            }`}
          >
            Solo libreria ({displayBooks.length})
          </button>
        </div>
      ) : (
        <button
          type="button"
          onClick={onOpenManualCreate}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white/95 hover:bg-blue-50 border border-gray-200 text-xs font-bold text-gray-700 hover:text-blue-700 shadow-xs transition-colors cursor-pointer"
        >
          <BookPlus className="w-3.5 h-3.5 text-blue-600" />
          Libro manuale
        </button>
      )}
    </div>
  );

  return (
    <TrackerLibraryShell<BookLibraryTabId>
      searchQuery={searchQuery}
      onSearchChange={(val) => {
        onSearchChange(val);
        if (val.trim().length >= 2) {
          onToggleOnlineSearchMode(true);
        }
      }}
      searchPlaceholder="Cerca titolo, autore o ISBN..."
      onOpenFilterModal={onOpenFilterModal}
      hasActiveFilters={hasActiveFilters}
      tabs={tabs}
      activeTab={activeTab}
      onTabChange={onTabChange}
      centerAction={centerAction}
      isSearchingOrDiscovering={showOnlineResults}
      isSearchLoading={false}
      hasNoSearchResults={false}
      searchResultsContent={
        <BookSearchResultsView
          query={searchQuery.trim()}
          searchState={searchState}
          userBooks={allBooks}
          isAdding={isAdding}
          onOpenOwnedBook={onOpenBook}
          onPreviewItem={onPreviewSearchItem}
          onAddItem={onAddSearchItem}
          onOpenManualCreate={onOpenManualCreate}
          onRetry={onRetrySearch}
        />
      }
      isLibraryEmpty={displayBooks.length === 0}
      emptyLibraryMessage={
        allBooks.length === 0
          ? 'La tua libreria è ancora vuota. Cerca un titolo o un ISBN qui sopra per iniziare!'
          : 'Nessun libro corrisponde ai filtri selezionati.'
      }
      emptyLibraryIcon={<BookOpen className="w-12 h-12 opacity-20" />}
    >
      <div className="space-y-4">
        <div className="flex items-center justify-between text-xs text-gray-500 px-0.5">
          <span>
            {displayBooks.length === allBooks.length
              ? `${allBooks.length} ${allBooks.length === 1 ? 'libro' : 'libri'} in libreria`
              : `Mostrati ${displayBooks.length} di ${allBooks.length} libri`}
          </span>
          {hasActiveFilters && (
            <button
              type="button"
              onClick={onOpenFilterModal}
              className="font-semibold text-blue-600 hover:underline cursor-pointer"
            >
              Filtri attivi
            </button>
          )}
        </div>
        <BookCatalogSections books={displayBooks} onOpenBook={onOpenBook} />
      </div>
    </TrackerLibraryShell>
  );
};

export default BookLibrary;
