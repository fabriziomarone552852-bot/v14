// frontend/src/components/archive/quotes/PersonalQuoteFilterModal.tsx
import React from 'react';
import {
  ArchiveFilterModal,
  ArchiveFilterSearchInput,
  ArchiveFilterSegmentedGroup,
} from '@/components/archive/common';
import type { QuoteSourceFilter } from '@/types/quotes';

interface PersonalQuoteFilterModalProps {
  isOpen: boolean;
  onClose: () => void;
  keyword: string;
  onKeywordChange: (value: string) => void;
  sourceFilter: QuoteSourceFilter;
  onSourceFilterChange: (value: QuoteSourceFilter) => void;
  selectedAuthor: string | null;
  onClearAuthor: () => void;
  onReset: () => void;
  hasActiveFilters: boolean;
}

export const PersonalQuoteFilterModal: React.FC<PersonalQuoteFilterModalProps> = ({
  isOpen,
  onClose,
  keyword,
  onKeywordChange,
  sourceFilter,
  onSourceFilterChange,
  selectedAuthor,
  onClearAuthor,
  onReset,
  hasActiveFilters,
}) => {
  return (
    <ArchiveFilterModal
      isOpen={isOpen}
      onClose={onClose}
      title="Cerca & Filtra Citazioni"
      onReset={onReset}
      hasActiveFilters={hasActiveFilters}
    >
      <ArchiveFilterSearchInput
        label="Parola Chiave (Testo o Autore)"
        value={keyword}
        onChange={onKeywordChange}
        placeholder="Cerca una frase o un autore..."
      />

      <ArchiveFilterSegmentedGroup<QuoteSourceFilter>
        label="Origine Citazioni"
        value={sourceFilter}
        onChange={onSourceFilterChange}
        gridColsClass="grid-cols-3"
        options={[
          {
            value: 'all',
            label: 'Tutte',
            activeClass:
              'ring-2 ring-indigo-600 font-extrabold shadow-sm bg-slate-100 text-slate-800 border-slate-200',
          },
          {
            value: 'personal',
            label: 'Personali',
            activeClass:
              'ring-2 ring-indigo-600 font-extrabold shadow-sm bg-indigo-50 text-indigo-800 border-indigo-200',
          },
          {
            value: 'base',
            label: 'Base',
            activeClass:
              'ring-2 ring-indigo-600 font-extrabold shadow-sm bg-slate-100 text-slate-800 border-slate-200',
          },
        ]}
      />

      {selectedAuthor && (
        <div className="pt-1 flex items-center justify-between gap-2 rounded-xl border border-indigo-200 bg-indigo-50/70 px-3 py-2 text-xs">
          <span className="font-bold text-indigo-800 truncate">
            Autore attivo: {selectedAuthor}
          </span>
          <button
            type="button"
            onClick={onClearAuthor}
            className="text-indigo-600 hover:text-indigo-800 font-extrabold shrink-0 cursor-pointer"
          >
            Rimuovi ✕
          </button>
        </div>
      )}
    </ArchiveFilterModal>
  );
};

export default PersonalQuoteFilterModal;
