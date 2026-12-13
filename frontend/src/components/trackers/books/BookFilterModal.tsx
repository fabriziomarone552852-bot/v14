// src/components/trackers/books/BookFilterModal.tsx
import React from 'react';
import { RotateCcw } from 'lucide-react';
import { ArchiveFilterSearchInput } from '@/components/archive/common';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { CustomSelect } from '@/components/trackers/shared/TrackerFilterCustomSelect';
import { DesktopMultiSelect } from '@/components/trackers/shared/DesktopMultiSelect';
import { DesktopGenreTriStateSelect } from '@/components/trackers/shared/DesktopGenreTriStateSelect';
import { DesktopTrackerListsSidePanel } from '@/components/trackers/shared/DesktopTrackerListsSidePanel';
import { TrackerMultiYearSelect } from '@/components/trackers/shared/TrackerMultiYearSelect';
import { useBookFilterOptions } from '@/hooks/trackers/useBookFilterOptions';
import {
  BOOK_FORMAT_OPTIONS,
  type Book,
  type BookFilters,
  type BookReadingFormat,
} from '@/types/books';
import type { MediaList } from '@/types/trackers';

interface BookFilterModalProps {
  isOpen: boolean;
  onClose: () => void;
  filters: BookFilters;
  onFilterChange: (next: BookFilters) => void;
  onReset: () => void;
  hasActiveFilters?: boolean;
  books: Book[];
  myLists: MediaList[];
}

const SORT_OPTIONS = [
  { value: 'last_review_date', label: 'Data ultima recensione' },
  { value: 'added_desc', label: 'Ultimi aggiunti' },
  { value: 'title_asc', label: 'Titolo (A-Z)' },
  { value: 'rating_desc', label: 'Voto più alto' },
  { value: 'progress_desc', label: 'Avanzamento lettura' },
  { value: 'year_desc', label: 'Anno pubblicazione' },
  { value: 'pages_desc', label: 'Numero pagine' },
];

const STATUS_OPTIONS = [
  { value: 'all', label: 'Tutti gli stati' },
  { value: 'reading', label: 'In lettura' },
  { value: 'to_read', label: 'Da leggere' },
  { value: 'read', label: 'Letti' },
  { value: 'on_hold', label: 'In pausa' },
  { value: 'dropped', label: 'Abbandonati' },
];

export const BookFilterModal: React.FC<BookFilterModalProps> = ({
  isOpen,
  onClose,
  filters,
  onFilterChange,
  onReset,
  hasActiveFilters = false,
  books,
  myLists,
}) => {
  const { availableGenres, availableAuthors, availableYears } = useBookFilterOptions(books);

  const SidePanel = (
    <DesktopTrackerListsSidePanel
      myLists={myLists}
      mediaType="book"
      selectedListIds={filters.listId !== null ? [filters.listId] : []}
      onToggleList={(listId) =>
        onFilterChange({
          ...filters,
          listId: filters.listId === listId ? null : listId,
        })
      }
      onClearSelection={() => onFilterChange({ ...filters, listId: null })}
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
      sidePanel={SidePanel}
      headerActions={headerActions}
      footer={null}
      overflowVisible={true}
    >
      <div className="space-y-4">
        {/* Toggle Ricerca Globale Online (identico a MovieFilterModal) */}
        <div className="flex items-center justify-between p-3 bg-blue-50/50 border border-blue-100 rounded-xl mb-4">
          <div className="flex flex-col">
            <span className="text-sm font-bold text-blue-900">🌐 Cerca online</span>
            <span className="text-xs text-blue-700/80">
              Cerca anche tra i libri non in lista (Google Books / Open Library)
            </span>
          </div>
          <button
            type="button"
            onClick={() => onFilterChange({ ...filters, globalSearch: !filters.globalSearch })}
            className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors focus:outline-none cursor-pointer shrink-0 ${
              filters.globalSearch ? 'bg-blue-600' : 'bg-gray-300'
            }`}
          >
            <span
              className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${
                filters.globalSearch ? 'translate-x-6' : 'translate-x-1'
              }`}
            />
          </button>
        </div>

        <ArchiveFilterSearchInput
          label="Cerca per Titolo, Autore o ISBN"
          value={filters.keyword || ''}
          onChange={(val) => onFilterChange({ ...filters, keyword: val })}
          placeholder="Es. Il nome della rosa, Umberto Eco, 978..."
        />

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <CustomSelect
            label="Ordina per"
            value={filters.sortBy}
            options={SORT_OPTIONS}
            onChange={(val: string) =>
              onFilterChange({ ...filters, sortBy: val as BookFilters['sortBy'] })
            }
          />
          <CustomSelect
            label="Stato lettura"
            value={filters.status}
            options={STATUS_OPTIONS}
            onChange={(val: string) =>
              onFilterChange({ ...filters, status: val as BookFilters['status'] })
            }
          />
        </div>

        <DesktopMultiSelect
          label="Formato di lettura"
          values={filters.formats}
          options={BOOK_FORMAT_OPTIONS.map((o) => ({ value: o.value, label: o.label }))}
          onChange={(vals) =>
            onFilterChange({ ...filters, formats: vals as BookReadingFormat[] })
          }
          allLabel="Tutti i formati"
        />

        {availableGenres.length > 0 && (
          <DesktopGenreTriStateSelect
            label="Genere"
            options={availableGenres.map((g) => ({ value: g, label: g }))}
            rule={filters.genres}
            onChange={(nextGenres) => onFilterChange({ ...filters, genres: nextGenres })}
          />
        )}

        {availableAuthors.length > 0 && (
          <DesktopMultiSelect
            label="Autore"
            values={filters.authors}
            options={availableAuthors.map((a) => ({ value: a, label: a }))}
            onChange={(authors) => onFilterChange({ ...filters, authors })}
            allLabel="Tutti gli autori"
          />
        )}

        {availableYears.length > 0 && (
          <TrackerMultiYearSelect
            label="Anno di pubblicazione"
            years={filters.years}
            onChange={(years) => onFilterChange({ ...filters, years })}
          />
        )}
      </div>
    </BaseModal>
  );
};
