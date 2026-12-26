// src/components/shared/layout/ArchiveTableContainer.tsx
import React from 'react';
import { Pagination } from '@/components/shared/utils/Pagination';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';

interface ArchiveTableContainerProps {
  // Intestazione Tabella
  header: React.ReactNode;

  // Stato di Caricamento
  loading?: boolean;
  loadingMessage?: string;

  // Stato Vuoto
  isEmpty?: boolean;
  emptyIcon?: React.ReactNode;
  emptyTitle?: string;
  emptyDescription?: string;
  hasActiveFilters?: boolean;
  onResetFilters?: () => void;

  // Stato di Errore
  isError?: boolean;
  errorMessage?: string;
  onRetry?: () => void;

  // Paginazione
  currentPage?: number;
  totalPages?: number;
  onPageChange?: (page: number) => void;
  footerExtra?: React.ReactNode;

  // Contenuto Righe
  children: React.ReactNode;

  className?: string;
  bodyRef?: React.Ref<HTMLDivElement>;
}

export const ArchiveTableContainer: React.FC<ArchiveTableContainerProps> = ({
  header,
  loading = false,
  loadingMessage = 'Caricamento in corso...',
  isError = false,
  errorMessage = 'Errore nel caricamento dei dati',
  onRetry,
  isEmpty = false,
  emptyIcon,
  emptyTitle = 'Nessun elemento trovato',
  emptyDescription = 'Non ci sono elementi che corrispondono ai criteri selezionati.',
  hasActiveFilters = false,
  onResetFilters,
  currentPage,
  totalPages = 1,
  onPageChange,
  footerExtra,
  children,
  className = '',
  bodyRef,
}) => {
  const { handleScroll, modalScrollbarClass } = useFadeScrollbar();
  const basePanelClass =
    'rounded-2xl border border-slate-200/90 bg-white shadow-xs flex-1 min-h-0 flex flex-col justify-between overflow-hidden relative z-10';

  return (
    <main className={`${basePanelClass} ${className}`}>
      <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
        {/* Intestazione Colonne */}
        {header}

        {/* Corpo Scrollabile / Adattivo */}
        <div
          ref={bodyRef}
          onScroll={handleScroll}
          className={`flex-1 min-h-0 overflow-y-auto ${modalScrollbarClass}`}
        >
          {isError ? (
            <div
              data-archive-placeholder="true"
              className="flex flex-col items-center justify-center py-20 text-slate-400"
            >
              <div className="text-3xl mb-3">⚠️</div>
              <p className="text-sm font-bold text-rose-700">{errorMessage}</p>
              {onRetry && (
                <div className="mt-4 p-1.5 bg-rose-50 border border-rose-200 rounded-2xl">
                  <button
                    type="button"
                    onClick={onRetry}
                    className="px-4 py-2 text-xs font-bold text-red-600 hover:bg-rose-100 rounded-xl transition cursor-pointer"
                  >
                    🔄 Riprova
                  </button>
                </div>
              )}
            </div>
          ) : loading ? (
            <div
              data-archive-placeholder="true"
              className="flex flex-col items-center justify-center py-20 text-slate-400"
            >
              <div className="w-8 h-8 border-3 border-blue-600 border-t-transparent rounded-full animate-spin mb-3" />
              <p className="text-sm font-medium">{loadingMessage}</p>
            </div>
          ) : isEmpty ? (
            <div
              data-archive-placeholder="true"
              className="flex flex-col items-center justify-center py-20 text-slate-400"
            >
              {emptyIcon && <div className="p-3 bg-slate-100 rounded-2xl mb-3">{emptyIcon}</div>}
              <p className="text-sm font-bold text-slate-700">{emptyTitle}</p>
              <p className="text-xs text-slate-500 mt-1 max-w-sm text-center">
                {emptyDescription}
              </p>
              {hasActiveFilters && onResetFilters && (
                <button
                  type="button"
                  onClick={onResetFilters}
                  className="mt-4 px-4 py-2 text-xs font-bold text-blue-600 bg-blue-50 hover:bg-blue-100 rounded-xl transition cursor-pointer"
                >
                  Azzera filtri
                </button>
              )}
            </div>
          ) : (
            children
          )}
        </div>
      </div>

      {/* Footer con Paginazione / Azioni Storico */}
      {((totalPages > 1 && currentPage && onPageChange) || footerExtra) && (
        <div className="p-2.5 border-t border-slate-100 shrink-0 flex flex-wrap items-center justify-center gap-3 bg-slate-50/50">
          {totalPages > 1 && currentPage && onPageChange && (
            <Pagination
              current={currentPage}
              total={totalPages}
              onChange={onPageChange}
            />
          )}
          {footerExtra}
        </div>
      )}
    </main>
  );
};

export default ArchiveTableContainer;
