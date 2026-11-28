// frontend/src/views/Archive/QuotesPage.tsx
import React from 'react';
import { ArchiveHeader } from '@/components/shared/layout/ArchiveHeader';
import { QuoteIcon } from '@/components/shared/utils/Icons';
import { QuotesActionBar } from '@/components/archive/quotes/QuotesActionBar';
import { QuotesPageGrid } from '@/components/archive/quotes/QuotesPageGrid';
import { AuthorsTableContainer } from '@/components/archive/quotes/AuthorsTableContainer';
import { PersonalQuoteModal } from '@/components/archive/quotes/PersonalQuoteModal';
import { PersonalQuoteFilterModal } from '@/components/archive/quotes/PersonalQuoteFilterModal';
import { useQuotesPageLogic } from '@/components/archive/quotes/useQuotesPageLogic';
import { ARCHIVE_PANEL_CLASS } from './CategoriesPage';

export const QuotesPage: React.FC = () => {
  const logic = useQuotesPageLogic();

  return (
    <div className="h-full flex flex-col gap-2 sm:gap-3.5 w-full max-w-[1600px] mx-auto relative z-10 pb-1">
      {logic.errorToast && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-2.5 flex items-center justify-between gap-3 text-xs font-semibold text-rose-700">
          <span>{logic.errorToast}</span>
          <button
            type="button"
            onClick={logic.clearErrorToast}
            className="text-rose-500 hover:text-rose-700 font-bold cursor-pointer"
          >
            ✕
          </button>
        </div>
      )}

      {/* 1. HEADER ARCHIVIO */}
      <ArchiveHeader
        title="Citazioni & Autori"
        subtitle="Le tue citazioni private mescolate al mazzo base del giorno (visibili solo a te)."
        icon={<QuoteIcon className="w-5 h-5 text-white" />}
        badge={
          <span className="text-[10px] font-bold uppercase tracking-wider px-2.5 py-0.5 rounded-md bg-indigo-50 text-indigo-700 border border-indigo-200">
            {logic.personalCount} personali + {logic.baseCount} di base
          </span>
        }
        className={ARCHIVE_PANEL_CLASS}
      />

      {/* 2. BARRA AZIONI CON SLIDER CITAZIONI / AUTORI */}
      <QuotesActionBar
        activeTab={logic.activeTab}
        onTabChange={logic.handleTabChange}
        quotesCount={logic.quotesTotalCount}
        authorsCount={logic.authorsTotalCount}
        onOpenNew={logic.handleOpenNew}
        onOpenSearch={logic.filterModal.open}
        activeFiltersCount={logic.activeFiltersCount}
        panelClass={ARCHIVE_PANEL_CLASS}
      />

      {/* 3. VISTA ATTIVA: GRIGLIA CITAZIONI O TABELLA AUTORI */}
      {logic.activeTab === 'quotes' ? (
        <QuotesPageGrid
          containerRef={logic.gridContainerRef}
          loading={logic.loading}
          isError={logic.isError}
          totalCount={logic.quotesTotalCount}
          hasActiveFilters={logic.hasActiveFilters}
          selectedAuthor={logic.selectedAuthor}
          onClearAuthor={logic.clearSelectedAuthor}
          keyword={logic.keyword}
          sourceFilter={logic.sourceFilter}
          onSourceFilterChange={logic.setSourceFilter}
          paginatedQuotes={logic.paginatedQuotes}
          currentPage={logic.currentPage}
          totalPages={logic.quotesTotalPages}
          onPageChange={logic.setCurrentPage}
          onResetFilters={logic.handleResetFilters}
          onEditQuote={logic.handleOpenEdit}
          onDeleteQuote={logic.handleDeleteQuote}
          onFilterByAuthor={logic.handleSelectAuthor}
          panelClass={ARCHIVE_PANEL_CLASS}
        />
      ) : (
        <AuthorsTableContainer
          sortField={logic.authorSortField}
          sortDirection={logic.authorSortDirection}
          onSort={logic.handleSortAuthors}
          isLoading={logic.loading}
          isError={logic.isError}
          onRetry={() => logic.queryClient.refetchQueries()}
          totalAuthorsCount={logic.authorsTotalCount}
          paginatedAuthors={logic.paginatedAuthors}
          hasActiveFilters={logic.hasActiveFilters}
          onResetFilters={logic.handleResetFilters}
          currentPage={logic.currentPage}
          totalPages={logic.authorsTotalPages}
          onPageChange={logic.setCurrentPage}
          containerRef={logic.tableContainerRef}
          onSelectAuthor={logic.handleSelectAuthor}
          panelClass={ARCHIVE_PANEL_CLASS}
        />
      )}

      {/* 4. MODALI */}
      <PersonalQuoteFilterModal
        isOpen={logic.filterModal.isOpen}
        onClose={logic.filterModal.close}
        keyword={logic.keyword}
        onKeywordChange={logic.setKeyword}
        sourceFilter={logic.sourceFilter}
        onSourceFilterChange={logic.setSourceFilter}
        selectedAuthor={logic.selectedAuthor}
        onClearAuthor={logic.clearSelectedAuthor}
        onReset={logic.handleResetFilters}
        hasActiveFilters={logic.hasActiveFilters}
      />

      <PersonalQuoteModal
        isOpen={logic.formModal.isOpen}
        onClose={logic.formModal.close}
        quoteToEdit={logic.formModal.data}
        onSave={logic.handleSaveQuote}
      />
    </div>
  );
};

export default QuotesPage;
