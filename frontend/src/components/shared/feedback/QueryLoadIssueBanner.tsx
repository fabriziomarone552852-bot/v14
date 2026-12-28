import React from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

export interface QueryLoadIssueBannerProps {
  message: string;
  onRetry: () => void;
  isRetrying?: boolean;
  compact?: boolean;
  className?: string;
}

/**
 * Stato di errore/pausa/timeout riutilizzabile con pulsante `"Riprova"` (`PERF-006`).
 * Sostituisce qualsiasi spinner infinito o errore muto su modali, pannelli e tab.
 */
export const QueryLoadIssueBanner: React.FC<QueryLoadIssueBannerProps> = ({
  message,
  onRetry,
  isRetrying = false,
  compact = false,
  className = '',
}) => {
  return (
    <div
      role="alert"
      className={`rounded-2xl border border-amber-200/90 bg-amber-50/70 text-center flex flex-col items-center justify-center gap-2 ${
        compact ? 'p-3.5' : 'p-6'
      } ${className}`}
    >
      <div
        className={`${
          compact ? 'w-8 h-8 rounded-xl' : 'w-10 h-10 rounded-xl'
        } bg-amber-100 text-amber-700 flex items-center justify-center`}
      >
        <AlertTriangle className={compact ? 'w-4 h-4' : 'w-5 h-5'} />
      </div>
      <p
        className={`${
          compact ? 'text-xs' : 'text-sm'
        } font-bold text-slate-700 max-w-sm leading-snug`}
      >
        {message}
      </p>
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          onRetry();
        }}
        disabled={isRetrying}
        className={`inline-flex items-center gap-1.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold shadow-xs transition cursor-pointer disabled:opacity-50 ${
          compact ? 'px-3 py-1.5 text-[11px]' : 'px-4 py-2 text-xs'
        }`}
      >
        <RefreshCw className={`${compact ? 'w-3 h-3' : 'w-3.5 h-3.5'} ${isRetrying ? 'animate-spin' : ''}`} />
        <span>Riprova</span>
      </button>
    </div>
  );
};

export default QueryLoadIssueBanner;
