// src/components/trackers/books/BookLibrary.tsx
// Contenitore Libreria & Ricerca Desktop Libri allineato 1:1 a MovieLibrary / TVSeriesLibrary:
// - Nessun doppio pulsante Cerca/Libreria: stessa regola automatica dei Film.
// - Pulsante centrale "+" per inserimento manuale (stesso stile dei pulsanti vicini, tooltip al passaggio).
// - Filtro formati dentro la finestra Ricerca & Filtri (senza bloccare la ricerca online).
// - Catalogo vuoto pulito identico a Film e Serie TV.
import React, { useMemo } from 'react';
import { Plus } from 'lucide-react';
import {
  BookIcon,
  EyeClosedIcon,
  EyeHalfOpenIcon,
  EyeIcon,
  EyePlayIcon,
} from '@/components/shared/utils/Icons';
import {
  TrackerLibraryShell,
  type TrackerLibraryTab,
} from '@/components/trackers/shared/TrackerLibraryShell';
import type { ProgressiveBookSearchState } from '@/hooks/queries/useBookProgressiveSearch';
import type { BookFormat, BookSearchVisualGroup, BookSummaryItem } from '@/types/books';
import type { BookLibraryTabId } from '@/utils/bookDisplayUtils';
import { BookCatalogSections } from './BookCatalogSections';
import { BookSearchResultsView } from './BookSearchResultsView';

export interface BookLibraryProps {
  searchQuery: string;
  onSearchChange: (val: string) => void;
  isOnlineSearchActive: boolean;
  searchState: ProgressiveBookSearchState;
  onRetrySearch: () => void;
  selectedFormats: ReadonlyArray<BookFormat>;
  hasActiveFilters: boolean;
  onOpenFilterModal: () => void;
  activeTab: BookLibraryTabId;
  onTabChange: (tab: BookLibraryTabId) => void;
  allBooks: ReadonlyArray<BookSummaryItem>;
  displayBooks: ReadonlyArray<BookSummaryItem>;
  onOpenBook: (workId: number) => void;
  onPreviewGroup: (group: BookSearchVisualGroup) => void;
  onQuickAddGroup: (group: BookSearchVisualGroup) => void;
  onOpenManualCreate: () => void;
}

export const BookLibrary: React.FC<BookLibraryProps> = ({
  searchQuery,
  onSearchChange,
  isOnlineSearchActive,
  searchState,
  onRetrySearch,
  selectedFormats,
  hasActiveFilters,
  onOpenFilterModal,
  activeTab,
  onTabChange,
  allBooks,
  displayBooks,
  onOpenBook,
  onPreviewGroup,
  onQuickAddGroup,
  onOpenManualCreate,
}) => {
  const tabs: TrackerLibraryTab<BookLibraryTabId>[] = useMemo(
    () => [
      { id: 'read', label: 'Letti', icon: <EyeIcon className="w-4 h-4" /> },
      { id: 'reading', label: 'In lettura', icon: <EyePlayIcon className="w-4 h-4" /> },
      { id: 'all', label: 'Tutti', icon: <EyeHalfOpenIcon className="w-4 h-4" /> },
      { id: 'to_read', label: 'Da leggere', icon: <EyeClosedIcon className="w-4 h-4" /> },
    ],
    []
  );

  const isInitialSearchLoading =
    isOnlineSearchActive &&
    (searchState.isLoadingLocal || searchState.isLoadingExternal) &&
    searchState.groups.length === 0 &&
    !searchState.error;

  return (
    <TrackerLibraryShell<BookLibraryTabId>
      searchQuery={searchQuery}
      onSearchChange={onSearchChange}
      searchPlaceholder="Cerca libri..."
      onOpenFilterModal={onOpenFilterModal}
      hasActiveFilters={hasActiveFilters}
      tabs={tabs}
      activeTab={activeTab}
      onTabChange={onTabChange}
      centerAction={
        <button
          type="button"
          onClick={onOpenManualCreate}
          title="Inserisci un libro manualmente"
          aria-label="Inserisci un libro manualmente"
          className="w-10 h-10 flex items-center justify-center border border-gray-200 hover:border-blue-400 rounded-full bg-white/95 backdrop-blur-md shadow-sm text-gray-600 hover:text-blue-600 hover:bg-blue-50/60 transition-all cursor-pointer active:scale-95 shrink-0 select-none"
        >
          <Plus className="w-5 h-5" strokeWidth={2.4} />
        </button>
      }
      isSearchingOrDiscovering={isOnlineSearchActive}
      isSearchLoading={isInitialSearchLoading}
      searchLoadingMessage="Ricerca libri in corso..."
      hasNoSearchResults={false}
      searchResultsContent={
        <BookSearchResultsView
          query={searchQuery.trim()}
          searchState={searchState}
          userBooks={allBooks}
          selectedFormats={selectedFormats}
          onOpenOwnedBook={onOpenBook}
          onPreviewGroup={onPreviewGroup}
          onQuickAddGroup={onQuickAddGroup}
          onOpenManualCreate={onOpenManualCreate}
          onRetry={onRetrySearch}
        />
      }
      isLibraryEmpty={displayBooks.length === 0}
      emptyLibraryMessage="Nessun libro trovato nella libreria."
      emptyLibraryIcon={<BookIcon className="w-12 h-12 opacity-20" />}
    >
      <BookCatalogSections books={displayBooks} onOpenBook={onOpenBook} />
    </TrackerLibraryShell>
  );
};

export default BookLibrary;
