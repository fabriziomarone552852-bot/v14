// src/components/trackers/books/BookFilterModal.tsx
// Modale filtri avanzati libreria Libri Desktop: riusa BaseModal, DesktopGenreTriStateSelect,
// DesktopMultiSelect, CustomSelect e DesktopTrackerListsSidePanel (Blocco 7A).
import React, { useMemo } from 'react';
import { RotateCcw } from 'lucide-react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { ArchiveFilterSearchInput } from '@/components/archive/common';
import { CustomSelect } from '@/components/trackers/shared/TrackerFilterCustomSelect';
import { DesktopMultiSelect } from '@/components/trackers/shared/DesktopMultiSelect';
import { DesktopGenreTriStateSelect } from '@/components/trackers/shared/DesktopGenreTriStateSelect';
import { DesktopTrackerListsSidePanel } from '@/components/trackers/shared/DesktopTrackerListsSidePanel';
import { toggleMultiOrValue } from '@/utils/trackerFilterUtils';
import {
  getBookLanguageLabel,
  type BookLibraryFilters,
  type BookSortBy,
} from '@/utils/bookDisplayUtils';
import type { BookFormat, BookStatus, BookSummaryItem } from '@/types/books';
import type { BookSagaSummaryItem } from '@/types/bookSocial';
import type { MediaList } from '@/types/trackers';

interface BookFilterModalProps {
  isOpen: boolean;
  onClose: () => void;
  filters: BookLibraryFilters;
  onFilterChange: (next: BookLibraryFilters) => void;
  onReset: () => void;
  hasActiveFilters: boolean;
  books: ReadonlyArray<BookSummaryItem>;
  sagas: ReadonlyArray<BookSagaSummaryItem>;
  myLists: ReadonlyArray<MediaList>;
}

const STATUS_OPTIONS: Array<{ value: BookStatus; label: string }> = [
  { value: 'reading', label: 'In lettura' },
  { value: 'to_read', label: 'Da leggere' },
  { value: 'read', label: 'Letti' },
  { value: 'on_hold', label: 'In pausa' },
  { value: 'dropped', label: 'Abbandonati' },
];

const FORMAT_OPTIONS: Array<{ value: BookFormat; label: string }> = [
  { value: 'paper', label: 'Carta' },
  { value: 'ebook', label: 'eBook' },
  { value: 'audiobook', label: 'Audiolibro' },
];

const OBTAINED_OPTIONS = [
  { value: 'obtained', label: 'Solo posseduti' },
  { value: 'not_obtained', label: 'Non posseduti' },
];

const SORT_OPTIONS: Array<{ value: BookSortBy; label: string }> = [
  { value: 'last_review_desc', label: 'Data ultima recensione' },
  { value: 'added_desc', label: 'Ultimi aggiunti' },
  { value: 'title_asc', label: 'Titolo (A-Z)' },
  { value: 'rating_desc', label: 'Voto più alto' },
  { value: 'progress_desc', label: 'Avanzamento %' },
  { value: 'pages_desc', label: 'Numero pagine' },
];

export const BookFilterModal: React.FC<BookFilterModalProps> = ({
  isOpen,
  onClose,
  filters,
  onFilterChange,
  onReset,
  hasActiveFilters,
  books,
  sagas,
  myLists,
}) => {
  const { availableGenres, availableLanguages, availableSagas } = useMemo(() => {
    const genreSet = new Set<string>();
    const langSet = new Set<string>();
    const sagaSet = new Set<string>();

    for (const b of books) {
      if (b.genres) {
        for (const g of b.genres.split(',')) {
          const clean = g.trim();
          if (clean) genreSet.add(clean);
        }
      }
      if (b.edition_language) {
        langSet.add(b.edition_language.trim().toLowerCase().slice(0, 2));
      }
      for (const s of b.sagas) {
        if (s.saga_name) sagaSet.add(s.saga_name);
      }
    }
    for (const s of sagas) {
      if (s.name) sagaSet.add(s.name);
    }

    return {
      availableGenres: Array.from(genreSet)
        .sort((a, b) => a.localeCompare(b, 'it'))
        .map((g) => ({ value: g, label: g })),
      availableLanguages: Array.from(langSet)
        .sort((a, b) => a.localeCompare(b))
        .map((code) => ({ value: code, label: getBookLanguageLabel(code) })),
      availableSagas: Array.from(sagaSet)
        .sort((a, b) => a.localeCompare(b, 'it'))
        .map((s) => ({ value: s, label: s })),
    };
  }, [books, sagas]);

  const updateField = <K extends keyof BookLibraryFilters>(
    key: K,
    val: BookLibraryFilters[K]
  ) => {
    onFilterChange({ ...filters, [key]: val });
  };

  const sidePanel = (
    <DesktopTrackerListsSidePanel
      myLists={[...myLists]}
      mediaType="book"
      selectedListIds={filters.listIds}
      onToggleList={(listId) =>
        updateField('listIds', toggleMultiOrValue(filters.listIds, listId))
      }
      onClearSelection={() => updateField('listIds', [])}
      allLabel="Tutti i Libri"
      emptyForTypeLabel="Nessuna lista con libri."
    />
  );

  const headerActions = hasActiveFilters ? (
    <button
      type="button"
      onClick={onReset}
      title="Ripristina tutti i filtri"
      aria-label="Ripristina filtri"
      className="p-1.5 rounded-lg text-red-500 hover:text-red-700 hover:bg-red-50 transition-all active:scale-90 cursor-pointer"
    >
      <RotateCcw className="w-4 h-4" />
    </button>
  ) : undefined;

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title="Ricerca & Filtri Libri"
      maxWidthClass="max-w-md"
      sidePanel={sidePanel}
      headerActions={headerActions}
      footer={null}
      overflowVisible={true}
      hasUnsavedChanges={false}
    >
      <div className="space-y-4">
        <ArchiveFilterSearchInput
          label="Filtra nella tua libreria (titolo o autore)"
          value={filters.keyword}
          onChange={(val) => updateField('keyword', val)}
          placeholder="Es. Umberto Eco, Il nome della rosa..."
        />

        <div className="grid grid-cols-2 gap-4">
          <DesktopMultiSelect
            label="Stato"
            values={filters.statuses}
            options={STATUS_OPTIONS}
            onChange={(vals) => updateField('statuses', vals as BookStatus[])}
            allLabel="Tutti gli stati"
          />

          <DesktopMultiSelect
            label="Formato"
            values={filters.formats}
            options={FORMAT_OPTIONS}
            onChange={(vals) => updateField('formats', vals as BookFormat[])}
            allLabel="Tutti i formati"
          />
        </div>

        <div className="grid grid-cols-2 gap-4">
          <DesktopGenreTriStateSelect
            label="Genere"
            rule={filters.genres}
            options={availableGenres}
            onChange={(nextRule) => updateField('genres', nextRule)}
            allLabel="Tutti i generi"
          />

          <DesktopMultiSelect
            label="Lingua"
            values={filters.languages}
            options={availableLanguages}
            onChange={(vals) => updateField('languages', vals)}
            allLabel="Tutte le lingue"
          />
        </div>

        <DesktopMultiSelect
          label="Saga"
          values={filters.sagas}
          options={availableSagas}
          onChange={(vals) => updateField('sagas', vals)}
          allLabel="Tutte le saghe"
        />

        <div className="pt-2 border-t border-gray-100 grid grid-cols-1 sm:grid-cols-2 gap-4">
          <CustomSelect
            label="Possesso"
            value={filters.obtainedFilter}
            options={OBTAINED_OPTIONS}
            onChange={(val: string) =>
              updateField('obtainedFilter', val as 'all' | 'obtained' | 'not_obtained')
            }
            allLabel="Tutti i libri"
          />

          <CustomSelect
            label="Ordina per"
            value={filters.sortBy || 'last_review_desc'}
            options={SORT_OPTIONS}
            onChange={(val: string) => updateField('sortBy', val as BookSortBy)}
            allLabel="Data ultima recensione"
            showAllOption={false}
          />
        </div>
      </div>
    </BaseModal>
  );
};

export default BookFilterModal;
