import React from 'react';
import { Loader2, RefreshCw } from 'lucide-react';
import type { MonthGroupedHabitLog } from '@/hooks/useHabitLogs';
import { QueryLoadIssueBanner } from '@/components/shared/feedback/QueryLoadIssueBanner';

export interface HabitLogsHistoryPanelProps {
  variant: 'habit' | 'routine';
  groupedLogs: MonthGroupedHabitLog[];
  isLoading: boolean;
  isFetching?: boolean;
  hasLoadIssue: boolean;
  loadIssueMessage: string | null;
  onRetry: () => void;
  totalCount: number | null;
  loadedCount: number;
  hasNextPage: boolean;
  isFetchingNextPage: boolean;
  isFetchNextPageError: boolean;
  onLoadMore: () => void;
}

/**
 * Pannello laterale condiviso Desktop per lo storico paginato dei completamenti
 * di Abitudini e Routine (`HabitDetailModal` e `RoutineDetailModal`, `PERF-006`).
 */
export const HabitLogsHistoryPanel: React.FC<HabitLogsHistoryPanelProps> = ({
  variant,
  groupedLogs,
  isLoading,
  isFetching = false,
  hasLoadIssue,
  loadIssueMessage,
  onRetry,
  totalCount,
  loadedCount,
  hasNextPage,
  isFetchingNextPage,
  isFetchNextPageError,
  onLoadMore,
}) => {
  const remainingCount =
    totalCount !== null && totalCount > loadedCount ? totalCount - loadedCount : null;

  return (
    <div className="bg-white rounded-2xl shadow-2xl border border-gray-100 overflow-hidden flex flex-col h-full">
      <div className="px-4 py-3 border-b border-gray-100 bg-gray-50 shrink-0 flex items-center justify-between gap-2">
        <h4 className="text-sm font-extrabold text-gray-800 uppercase tracking-wider flex items-center gap-2">
          Registro Storico
        </h4>
        {!isLoading && !hasLoadIssue && totalCount !== null && totalCount > 0 && (
          <span className="text-[11px] font-bold text-gray-500 bg-white border border-gray-200 px-2 py-0.5 rounded-full">
            {totalCount}
          </span>
        )}
      </div>

      <div className="flex-1 overflow-y-auto custom-scrollbar py-2 px-3 max-h-[70vh]">
        {isLoading ? (
          <div className="p-6 flex flex-col items-center justify-center gap-2 text-sm text-gray-400">
            <Loader2 className="w-5 h-5 animate-spin text-blue-600" />
            <span>Caricamento storico...</span>
          </div>
        ) : hasLoadIssue ? (
          <div className="p-2">
            <QueryLoadIssueBanner
              message={loadIssueMessage ?? 'Impossibile caricare lo storico.'}
              onRetry={onRetry}
              isRetrying={isFetching}
              compact
            />
          </div>
        ) : groupedLogs.length === 0 ? (
          <div className="p-4 text-center text-sm text-gray-400 italic">
            Nessun completamento registrato.
          </div>
        ) : (
          <>
            {groupedLogs.map((monthGroup) => (
              <div key={monthGroup.month} className="mb-4 last:mb-0">
                <div className="text-[10px] font-bold text-gray-400 uppercase tracking-widest mb-2 pl-1 sticky top-0 bg-white z-10 py-1">
                  {monthGroup.month}
                </div>
                <div className="space-y-1.5 border-l-2 border-gray-100 ml-2 pl-3">
                  {monthGroup.logs.map((log, logIdx) => {
                    const completato = log.done >= log.target;
                    return (
                      <div
                        key={`${monthGroup.month}-${log.date}-${logIdx}`}
                        className="flex justify-between items-center bg-gray-50 hover:bg-gray-100 px-3 py-2 rounded-lg transition-colors group"
                      >
                        <span
                          className={`text-sm font-bold ${
                            completato
                              ? 'text-gray-700'
                              : variant === 'habit'
                                ? 'text-gray-400'
                                : 'text-gray-500'
                          }`}
                        >
                          {log.date}
                        </span>
                        {variant === 'habit' ? (
                          <div
                            className={`w-5 h-5 rounded-md flex items-center justify-center ${
                              completato
                                ? 'bg-green-100 text-green-600 border border-green-200'
                                : 'bg-gray-200 text-gray-400'
                            }`}
                          >
                            {completato ? (
                              <svg
                                className="w-3.5 h-3.5"
                                fill="none"
                                viewBox="0 0 24 24"
                                stroke="currentColor"
                              >
                                <path
                                  strokeLinecap="round"
                                  strokeLinejoin="round"
                                  strokeWidth={3}
                                  d="M5 13l4 4L19 7"
                                />
                              </svg>
                            ) : (
                              <svg
                                className="w-3 h-3"
                                fill="none"
                                viewBox="0 0 24 24"
                                stroke="currentColor"
                              >
                                <path
                                  strokeLinecap="round"
                                  strokeLinejoin="round"
                                  strokeWidth={3}
                                  d="M6 18L18 6M6 6l12 12"
                                />
                              </svg>
                            )}
                          </div>
                        ) : (
                          <div className="flex items-center gap-2">
                            <span
                              className={`text-xs font-black ${
                                completato ? 'text-green-600' : 'text-orange-500'
                              }`}
                            >
                              {log.done}/{log.target}
                            </span>
                            <div
                              className={`w-3 h-3 rounded-full ${
                                completato ? 'bg-green-500' : 'bg-gray-300'
                              }`}
                            />
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}

            {hasNextPage && (
              <div className="pt-3 pb-1 flex flex-col items-center gap-1.5">
                {isFetchNextPageError && (
                  <span className="text-[11px] font-semibold text-amber-700">
                    Errore nel caricamento dei precedenti.
                  </span>
                )}
                <button
                  type="button"
                  onClick={onLoadMore}
                  disabled={isFetchingNextPage}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-gray-100 hover:bg-gray-200 text-gray-700 text-xs font-bold transition cursor-pointer disabled:opacity-60"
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

export default HabitLogsHistoryPanel;
