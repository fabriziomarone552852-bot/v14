import React from 'react';
import { LoadingIcon } from '@/components/shared/utils/Icons';

export interface YearSyncLoadOverlayProps {
  isLoading: boolean;
  hasLoadIssue: boolean;
  loadIssueMessage: string | null;
  onRetry: () => void;
  testIdPrefix?: string;
  ariaLabel?: string;
  defaultErrorMessage?: string;
}

export const YearSyncLoadOverlay: React.FC<YearSyncLoadOverlayProps> = ({
  isLoading,
  hasLoadIssue,
  loadIssueMessage,
  onRetry,
  testIdPrefix = 'year-sync',
  ariaLabel = 'Caricamento anno',
  defaultErrorMessage = "Impossibile caricare i dati dell'anno selezionato.",
}) => {
  if (isLoading) {
    return (
      <div
        data-testid={`${testIdPrefix}-loading-overlay`}
        aria-label={ariaLabel}
        className="absolute inset-0 z-30 flex items-center justify-center bg-white/45 backdrop-blur-[1px] rounded-2xl pointer-events-none animate-fadeIn"
      >
        <div className="bg-white/95 p-3 rounded-full shadow-md border border-slate-100">
          <LoadingIcon className="w-7 h-7 text-blue-600 animate-spin" />
        </div>
      </div>
    );
  }

  if (hasLoadIssue) {
    return (
      <div className="absolute inset-0 z-30 flex items-center justify-center bg-white/65 backdrop-blur-[1px] rounded-2xl p-4 animate-fadeIn">
        <div
          data-testid={`${testIdPrefix}-load-issue`}
          className="max-w-sm w-full px-4 py-3 rounded-2xl bg-amber-50/95 border border-amber-200 shadow-lg flex flex-col items-center text-center gap-2.5"
        >
          <span className="text-xs font-bold text-amber-900 leading-snug">
            {loadIssueMessage || defaultErrorMessage}
          </span>
          <button
            type="button"
            data-testid={`${testIdPrefix}-retry-btn`}
            onClick={onRetry}
            className="px-3.5 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-extrabold cursor-pointer shadow-xs transition-colors"
          >
            Riprova
          </button>
        </div>
      </div>
    );
  }

  return null;
};

export default YearSyncLoadOverlay;
