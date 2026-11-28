// frontend/src/components/archive/quotes/QuotesPageGrid.tsx
import React from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { QuoteIcon, UndoIcon } from '@/components/shared/utils/Icons';
import { Pagination } from '@/components/shared/utils/Pagination';
import { ERROR_MESSAGES } from '@/data/loadingMessages';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import type { ArchiveQuoteItem, PersonalQuote, QuoteSourceFilter } from '@/types/quotes';
import { PersonalQuoteCard } from './PersonalQuoteCard';

interface QuotesPageGridProps {
  containerRef: (node: HTMLDivElement | null) => void;
  loading: boolean;
  isError: boolean;
  totalCount: number;
  hasActiveFilters: boolean;
  selectedAuthor: string | null;
  onClearAuthor: () => void;
  keyword: string;
  sourceFilter: QuoteSourceFilter;
  onSourceFilterChange: (val: QuoteSourceFilter) => void;
  paginatedQuotes: ArchiveQuoteItem[];
  currentPage: number;
  totalPages: number;
  onPageChange: (page: number) => void;
  onResetFilters: () => void;
  onEditQuote: (quote: PersonalQuote) => void;
  onDeleteQuote: (quote: PersonalQuote) => void;
  onFilterByAuthor: (author: string) => void;
  panelClass: string;
}

export const QuotesPageGrid: React.FC<QuotesPageGridProps> = ({
  containerRef,
  loading,
  isError,
  totalCount,
  hasActiveFilters,
  selectedAuthor,
  onClearAuthor,
  keyword,
  sourceFilter,
  onSourceFilterChange,
  paginatedQuotes,
  currentPage,
  totalPages,
  onPageChange,
  onResetFilters,
  onEditQuote,
  onDeleteQuote,
  onFilterByAuthor,
  panelClass,
}) => {
  const queryClient = useQueryClient();
  const { handleScroll, modalScrollbarClass } = useFadeScrollbar();

  return (
    <div className={`${panelClass} flex flex-col flex-1 min-h-0 overflow-hidden`}>
      {/* Barra chip filtri attivi (autore selezionato, origine, parola chiave) */}
      {(selectedAuthor || sourceFilter !== 'all' || keyword.trim()) && (
        <div className="px-4 py-2.5 border-b border-slate-100 bg-slate-50/70 flex flex-wrap items-center gap-2 shrink-0">
          {selectedAuthor && (
            <button
              type="button"
              onClick={onClearAuthor}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold bg-indigo-100 text-indigo-800 hover:bg-indigo-200/80 transition-colors cursor-pointer"
            >
              <span>Autore: {selectedAuthor}</span>
              <span aria-hidden="true">✕</span>
            </button>
          )}

          {sourceFilter !== 'all' && (
            <button
              type="button"
              onClick={() => onSourceFilterChange('all')}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold bg-slate-200/80 text-slate-700 hover:bg-slate-300/80 transition-colors cursor-pointer"
            >
              <span>{sourceFilter === 'personal' ? 'Solo Personali' : 'Solo Base'}</span>
              <span aria-hidden="true">✕</span>
            </button>
          )}

          {keyword.trim() && (
            <span className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold bg-blue-50 text-blue-700 border border-blue-200/70">
              Testo: "{keyword.trim()}"
            </span>
          )}

          <button
            type="button"
            onClick={onResetFilters}
            className="ml-auto inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold text-red-600 hover:text-red-700 hover:bg-red-50 transition-colors cursor-pointer"
          >
            <UndoIcon className="w-3.5 h-3.5" />
            <span>Azzera</span>
          </button>
        </div>
      )}

      <div
        ref={containerRef}
        onScroll={handleScroll}
        className={`flex-1 min-h-0 overflow-y-auto p-4 sm:p-5 ${modalScrollbarClass}`}
      >
        {isError ? (
          <div className="flex flex-col items-center justify-center h-64 text-slate-400 gap-3">
            <div className="text-3xl">⚠️</div>
            <p className="text-sm font-bold text-rose-700">{ERROR_MESSAGES.archive}</p>
            <div className="mt-2 p-1.5 bg-rose-50 border border-rose-200 rounded-2xl">
              <button
                type="button"
                onClick={() => queryClient.refetchQueries()}
                className="px-4 py-2 text-xs font-bold text-red-600 hover:bg-rose-100 rounded-xl transition cursor-pointer"
              >
                🔄 Riprova
              </button>
            </div>
          </div>
        ) : loading ? (
          <div className="flex flex-col items-center justify-center h-64 text-slate-400 gap-3">
            <div className="w-8 h-8 border-3 border-indigo-500 border-t-transparent rounded-full animate-spin" />
            <span className="text-sm font-semibold">Caricamento citazioni in corso...</span>
          </div>
        ) : totalCount === 0 ? (
          <div className="flex flex-col items-center justify-center h-64 text-center p-6">
            <div className="p-4 rounded-full bg-indigo-50/70 text-indigo-400 mb-3 border border-indigo-100">
              <QuoteIcon className="w-8 h-8 text-indigo-400" />
            </div>
            <h3 className="text-base font-bold text-slate-800">
              {hasActiveFilters ? 'Nessuna citazione trovata' : 'Nessuna citazione presente'}
            </h3>
            <p className="text-xs text-slate-500 mt-1 max-w-sm">
              {hasActiveFilters
                ? 'Nessuna citazione corrisponde ai filtri attivi. Prova ad azzerarli.'
                : 'Aggiungi le tue frasi preferite: verranno mescolate alle citazioni di base e usciranno solo a te.'}
            </p>
            {hasActiveFilters && (
              <button
                type="button"
                onClick={onResetFilters}
                className="mt-4 flex items-center gap-1.5 px-3 py-1.5 text-xs font-bold text-red-600 hover:text-red-700 bg-red-50 hover:bg-red-100 rounded-lg transition-colors cursor-pointer"
              >
                <UndoIcon className="w-3.5 h-3.5" />
                <span>Azzera filtri</span>
              </button>
            )}
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 items-start">
            {paginatedQuotes.map((item) => (
              <PersonalQuoteCard
                key={item.key}
                item={item}
                onEdit={onEditQuote}
                onDelete={onDeleteQuote}
                onFilterByAuthor={onFilterByAuthor}
              />
            ))}
          </div>
        )}
      </div>

      {totalPages > 1 && !loading && !isError && (
        <div className="border-t border-slate-100 px-4 py-2.5 bg-slate-50/60 shrink-0">
          <Pagination
            current={currentPage}
            total={totalPages}
            onChange={onPageChange}
          />
        </div>
      )}
    </div>
  );
};

export default QuotesPageGrid;
