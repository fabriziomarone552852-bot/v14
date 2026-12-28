// src/mobile/components/modals/routine/MobileHabitLogsHistory.tsx
import React from 'react';
import { Loader2, RefreshCw } from 'lucide-react';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import type { MonthGroupedHabitLog } from '@/hooks/useHabitLogs';
import { QueryLoadIssueBanner } from '@/components/shared/feedback/QueryLoadIssueBanner';

interface MobileHabitLogsHistoryProps {
  isLoading: boolean;
  isFetching?: boolean;
  groupedLogs: MonthGroupedHabitLog[];
  hasLoadIssue?: boolean;
  loadIssueMessage?: string | null;
  onRetry?: () => void;
  totalCount?: number | null;
  loadedCount?: number;
  hasNextPage?: boolean;
  isFetchingNextPage?: boolean;
  isFetchNextPageError?: boolean;
  onLoadMore?: () => void;
}

export const MobileHabitLogsHistory: React.FC<MobileHabitLogsHistoryProps> = ({
  isLoading,
  isFetching = false,
  groupedLogs,
  hasLoadIssue = false,
  loadIssueMessage = null,
  onRetry,
  totalCount = null,
  loadedCount = 0,
  hasNextPage = false,
  isFetchingNextPage = false,
  isFetchNextPageError = false,
  onLoadMore,
}) => {
  const { handleScroll, scrollbarClass } = useFadeScrollbar();
  const remainingCount =
    totalCount !== null && totalCount > loadedCount ? totalCount - loadedCount : null;

  return (
    <div className="flex flex-col">
      <div className="flex items-center justify-between mb-2">
        <h4 className="text-xs font-bold text-gray-500 uppercase tracking-wider">
          Registro Storico Completamenti
        </h4>
        {!isLoading && !hasLoadIssue && totalCount !== null && totalCount > 0 && (
          <span className="text-[10px] font-bold text-gray-500 bg-gray-100 border border-gray-200/80 px-2 py-0.5 rounded-full">
            {totalCount}
          </span>
        )}
      </div>

      <div
        onScroll={handleScroll}
        className={`max-h-56 overflow-y-auto bg-gray-50 border border-gray-200/80 rounded-2xl p-3 shadow-inner ${scrollbarClass}`}
      >
        {isLoading ? (
          <div className="p-4 flex flex-col items-center justify-center gap-1.5 text-xs text-gray-400">
            <Loader2 className="w-4 h-4 animate-spin text-blue-600" />
            <span>Caricamento storico in corso...</span>
          </div>
        ) : hasLoadIssue && onRetry ? (
          <QueryLoadIssueBanner
            message={loadIssueMessage ?? 'Impossibile caricare lo storico completamenti.'}
            onRetry={onRetry}
            isRetrying={isFetching}
            compact
          />
        ) : groupedLogs.length === 0 ? (
          <div className="p-4 text-center text-xs text-gray-400 italic">
            Nessun completamento registrato.
          </div>
        ) : (
          <>
            {groupedLogs.map((monthGroup) => (
              <div key={monthGroup.month} className="mb-3 last:mb-0">
                <div className="text-[10px] font-bold text-gray-400 uppercase tracking-widest mb-1.5 sticky top-0 bg-gray-50 z-10 py-0.5">
                  {monthGroup.month}
                </div>
                <div className="space-y-1.5">
                  {monthGroup.logs.map((log, logIdx) => {
                    const completato = log.done >= log.target;
                    return (
                      <div
                        key={`${monthGroup.month}-${log.date}-${logIdx}`}
                        className="flex justify-between items-center bg-white border border-gray-200/70 px-3 py-2 rounded-xl text-xs font-medium shadow-2xs"
                      >
                        <span
                          className={`font-semibold ${
                            completato ? 'text-gray-800' : 'text-gray-500'
                          }`}
                        >
                          {log.date}
                        </span>
                        <div className="flex items-center gap-2">
                          <span
                            className={`font-black ${
                              completato ? 'text-green-600' : 'text-purple-600'
                            }`}
                          >
                            {log.done}/{log.target}
                          </span>
                          <div
                            className={`w-2.5 h-2.5 rounded-full ${
                              completato ? 'bg-green-500' : 'bg-gray-300'
                            }`}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}

            {hasNextPage && onLoadMore && (
              <div className="pt-2.5 flex flex-col items-center gap-1.5">
                {isFetchNextPageError && (
                  <span className="text-[11px] font-semibold text-amber-700">
                    Errore nel caricamento dei precedenti.
                  </span>
                )}
                <button
                  type="button"
                  onClick={onLoadMore}
                  disabled={isFetchingNextPage}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-white border border-gray-200 text-gray-700 text-xs font-bold shadow-2xs active:scale-95 transition cursor-pointer disabled:opacity-60"
                >
                  {isFetchingNextPage ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin text-blue-600" />
                      <span>Caricamento...</span>
                    </>
                  ) : isFetchNextPageError ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5" />
                      <span>Riprova precedenti</span>
                    </>
                  ) : (
                    <span>
                      Carica precedenti{remainingCount ? ` (${remainingCount})` : ''}
                    </span>
                  )}
                </button>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};

export default MobileHabitLogsHistory;
