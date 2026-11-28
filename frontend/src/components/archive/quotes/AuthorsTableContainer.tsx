// frontend/src/components/archive/quotes/AuthorsTableContainer.tsx
import React from 'react';
import { ArchiveTableContainer } from '@/components/shared/layout/ArchiveTableContainer';
import { QuoteIcon } from '@/components/shared/utils/Icons';
import { ERROR_MESSAGES } from '@/data/loadingMessages';
import type {
  AuthorSortDirection,
  AuthorSortField,
  AuthorSummaryItem,
} from '@/types/quotes';

interface AuthorsTableContainerProps {
  sortField: AuthorSortField;
  sortDirection: AuthorSortDirection;
  onSort: (field: AuthorSortField) => void;
  isLoading: boolean;
  isError: boolean;
  onRetry: () => void;
  totalAuthorsCount: number;
  paginatedAuthors: AuthorSummaryItem[];
  hasActiveFilters: boolean;
  onResetFilters: () => void;
  currentPage: number;
  totalPages: number;
  onPageChange: (page: number) => void;
  containerRef: React.Ref<HTMLDivElement>;
  onSelectAuthor: (authorName: string) => void;
  panelClass: string;
}

const SortArrow: React.FC<{ direction: AuthorSortDirection }> = ({ direction }) => (
  <svg
    className={`w-3.5 h-3.5 text-gray-500 transition-transform duration-150 shrink-0 ${
      direction === 'desc' ? 'rotate-180' : ''
    }`}
    fill="none"
    viewBox="0 0 24 24"
    stroke="currentColor"
    strokeWidth={3}
  >
    <path strokeLinecap="round" strokeLinejoin="round" d="M5 15l7-7 7 7" />
  </svg>
);

export const AuthorsTableContainer: React.FC<AuthorsTableContainerProps> = ({
  sortField,
  sortDirection,
  onSort,
  isLoading,
  isError,
  onRetry,
  totalAuthorsCount,
  paginatedAuthors,
  hasActiveFilters,
  onResetFilters,
  currentPage,
  totalPages,
  onPageChange,
  containerRef,
  onSelectAuthor,
  panelClass,
}) => {
  const header = (
    <div className="grid grid-cols-[1fr_110px] sm:grid-cols-[1fr_180px] items-center gap-3 px-3 sm:px-5 py-2.5 border-b border-slate-200/80 bg-slate-50/75 text-[11px] font-bold uppercase tracking-wider text-slate-500 select-none shrink-0">
      <button
        type="button"
        onClick={() => onSort('author')}
        className="flex items-center gap-1.5 text-left hover:text-slate-900 transition-colors cursor-pointer"
      >
        <span>Autore</span>
        {sortField === 'author' && <SortArrow direction={sortDirection} />}
      </button>

      <button
        type="button"
        onClick={() => onSort('count')}
        className="flex items-center justify-end gap-1.5 text-right hover:text-slate-900 transition-colors cursor-pointer pr-1"
      >
        <span>Citazioni</span>
        {sortField === 'count' && <SortArrow direction={sortDirection} />}
      </button>
    </div>
  );

  return (
    <ArchiveTableContainer
      header={header}
      loading={isLoading}
      loadingMessage="Caricamento autori in corso..."
      isError={isError}
      errorMessage={ERROR_MESSAGES.archive}
      onRetry={onRetry}
      isEmpty={totalAuthorsCount === 0}
      emptyIcon={<QuoteIcon className="w-8 h-8 text-slate-400" />}
      emptyTitle="Nessun autore trovato"
      emptyDescription={
        hasActiveFilters
          ? 'Nessun autore corrisponde ai criteri di ricerca impostati.'
          : 'Non ci sono autori disponibili.'
      }
      hasActiveFilters={hasActiveFilters}
      onResetFilters={onResetFilters}
      currentPage={currentPage}
      totalPages={totalPages}
      onPageChange={onPageChange}
      className={panelClass}
      bodyRef={containerRef}
    >
      {paginatedAuthors.map((item) => (
        <button
          key={item.author}
          type="button"
          onClick={() => onSelectAuthor(item.author)}
          className="w-full grid grid-cols-[1fr_110px] sm:grid-cols-[1fr_180px] items-center gap-3 px-3 sm:px-5 py-3 text-left hover:bg-indigo-50/50 active:bg-indigo-50 transition-colors group cursor-pointer"
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="w-7 h-7 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200/70 text-xs font-extrabold flex items-center justify-center shrink-0">
              {item.author.charAt(0).toUpperCase()}
            </span>
            <div className="min-w-0">
              <div className="text-xs sm:text-sm font-bold text-slate-800 group-hover:text-indigo-700 truncate transition-colors">
                {item.author}
              </div>
              {item.personalCount > 0 && (
                <div className="text-[10px] font-semibold text-indigo-500">
                  {item.personalCount}{' '}
                  {item.personalCount === 1 ? 'personale' : 'personali'}
                  {item.baseCount > 0 ? ` · ${item.baseCount} base` : ''}
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center justify-end shrink-0 pr-1">
            <span className="inline-flex items-center justify-center min-w-[32px] px-2.5 py-1 rounded-full text-xs font-extrabold bg-slate-100 text-slate-700 group-hover:bg-indigo-100 group-hover:text-indigo-800 transition-colors tabular-nums">
              {item.totalCount}
            </span>
          </div>
        </button>
      ))}
    </ArchiveTableContainer>
  );
};

export default AuthorsTableContainer;
