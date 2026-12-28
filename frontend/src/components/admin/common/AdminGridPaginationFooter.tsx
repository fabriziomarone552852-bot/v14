// src/components/admin/common/AdminGridPaginationFooter.tsx
import React from 'react';
import { Loader2, RefreshCw } from 'lucide-react';

export interface AdminGridPaginationFooterProps {
  loadedCount: number;
  filteredCount: number;
  totalCount: number;
  hasMore: boolean;
  isFetchingNextPage: boolean;
  nextPageError?: string | null;
  onLoadMore: () => void;
  itemLabel?: string;
}

export const AdminGridPaginationFooter: React.FC<AdminGridPaginationFooterProps> = ({
  loadedCount,
  filteredCount,
  totalCount,
  hasMore,
  isFetchingNextPage,
  nextPageError,
  onLoadMore,
  itemLabel = 'righe',
}) => {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 bg-slate-50/90 border-t border-slate-200 text-xs">
      <div className="text-slate-500 font-medium">
        Caricate <strong className="font-mono text-slate-800">{loadedCount}</strong> di{' '}
        <strong className="font-mono text-slate-800">{filteredCount}</strong> {itemLabel} filtrate
        {totalCount !== filteredCount && (
          <span className="ml-1 text-slate-400">(su {totalCount} totali in archivio)</span>
        )}
      </div>

      <div className="flex items-center gap-2">
        {nextPageError && (
          <span className="text-rose-600 font-semibold text-[11px]">{nextPageError}</span>
        )}
        {hasMore ? (
          <button
            type="button"
            disabled={isFetchingNextPage}
            onClick={onLoadMore}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white font-bold text-xs shadow-2xs transition cursor-pointer disabled:opacity-50"
          >
            {isFetchingNextPage ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                <span>Caricamento...</span>
              </>
            ) : nextPageError ? (
              <>
                <RefreshCw className="w-3.5 h-3.5" />
                <span>Riprova pagina successiva</span>
              </>
            ) : (
              <span>Carica altri</span>
            )}
          </button>
        ) : (
          <span className="px-2.5 py-1 rounded-full bg-slate-200/70 text-slate-500 font-bold text-[11px]">
            Fine elenco
          </span>
        )}
      </div>
    </div>
  );
};

export default AdminGridPaginationFooter;
