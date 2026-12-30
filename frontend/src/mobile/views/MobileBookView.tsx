// src/mobile/views/MobileBookView.tsx
// Guscio Mobile Blocco 6 collegato ai nuovi hook Core (`Opera + Edizioni`).
// Mantiene `useMobileHorizontalSlidePages` + `onTouchCancel` (`touchSwipeGuard`).
// All'apertura lancia al massimo 3 richieste (`summary`, `stats`, `dailyQuote`).
import React from 'react';
import PageLoadingState from '@/components/shared/feedback/PageLoadingState';
import PageErrorState from '@/components/shared/feedback/PageErrorState';
import { MobileTrackerPaginationDots } from '@/mobile/components/trackers/shared';
import { useMobileHorizontalSlidePages } from '@/mobile/hooks/useMobileHorizontalSlidePages';
import {
  useBookDailyQuote,
  useBookDashboardStats,
  useBooksSummary,
} from '@/hooks/queries/useBookQueries';

export const MobileBookView: React.FC = () => {
  const summaryQuery = useBooksSummary();
  const statsQuery = useBookDashboardStats();
  const dailyQuoteQuery = useBookDailyQuote();

  const {
    activePageIndex,
    setActivePageIndex,
    getSlideClass,
    handleTouchStart,
    handleTouchEnd,
    handleTouchCancel,
  } = useMobileHorizontalSlidePages<0 | 1 | 2>({
    pageCount: 3,
    initialPage: 1,
    circular: true,
  });

  if (summaryQuery.isLoading && !summaryQuery.data) {
    return <PageLoadingState messages={['Caricamento Libri Mobile...']} />;
  }

  if (summaryQuery.isError && !summaryQuery.data) {
    return (
      <PageErrorState
        message="Errore nel caricamento dei libri."
        onRetry={() => {
          void summaryQuery.refetch();
          void statsQuery.refetch();
          void dailyQuoteQuery.refetch();
        }}
      />
    );
  }

  const books = summaryQuery.data ?? [];
  const stats = statsQuery.data;
  const dailyQuote = dailyQuoteQuery.data?.quote ?? null;

  return (
    <div
      className="h-full w-full flex flex-col justify-between overflow-hidden animate-fadeIn relative select-none"
      onTouchStart={handleTouchStart}
      onTouchEnd={handleTouchEnd}
      onTouchCancel={handleTouchCancel}
    >
      <div className="flex-1 min-h-0 w-full max-w-lg mx-auto flex flex-col pl-[calc(var(--vita-safe-left)+8px)] pr-[calc(var(--vita-safe-right)+8px)]">
        <div className="flex-1 min-h-0 relative overflow-hidden">
          <div className={getSlideClass(0)}>
            <div className="p-4 text-sm text-slate-600">
              Prossime uscite e saghe (disponibili dal Blocco 8A).
            </div>
          </div>
          <div className={getSlideClass(1)}>
            <div className="p-4 space-y-3">
              <h2 className="text-lg font-bold text-slate-900">Libri ({books.length})</h2>
              {dailyQuote && (
                <p className="text-xs italic text-slate-600">“{dailyQuote.quote_text}”</p>
              )}
              {books.length === 0 && (
                <p className="text-sm text-slate-500">Nessun libro in libreria.</p>
              )}
            </div>
          </div>
          <div className={getSlideClass(2)}>
            <div className="p-4 text-sm text-slate-600">
              Letti quest&apos;anno: <strong>{stats?.books_read_this_year ?? 0}</strong>
            </div>
          </div>
        </div>
      </div>

      <MobileTrackerPaginationDots<0 | 1 | 2>
        activePageIndex={activePageIndex}
        onSelectPage={setActivePageIndex}
        labels={['Uscite', 'In Lettura', 'Dashboard']}
      />
    </div>
  );
};

export default MobileBookView;
