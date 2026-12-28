// frontend/src/components/shared/feedback/StaleDataNotice.tsx
import React from 'react';
import { Clock, RefreshCw, AlertTriangle } from 'lucide-react';
import { formatItalianCacheTimestamp } from '@/utils/externalCacheUtils';

export interface StaleDataNoticeProps {
  message: string;
  cachedAt?: string | null;
  includeYear?: boolean;
  onRetry?: () => void;
  isRetrying?: boolean;
  compact?: boolean;
  className?: string;
}

/**
 * Avviso discreto e riutilizzabile mostrato quando un servizio esterno (Meteo, Cinema,
 * Google Calendar) non risponde e viene esposta l'ultima copia valida salvata con la sua data.
 */
export const StaleDataNotice: React.FC<StaleDataNoticeProps> = ({
  message,
  cachedAt,
  includeYear = false,
  onRetry,
  isRetrying = false,
  compact = false,
  className = '',
}) => {
  const formattedDate = formatItalianCacheTimestamp(cachedAt, includeYear);

  return (
    <div
      role="status"
      className={`flex items-center justify-between gap-2.5 rounded-xl border border-amber-200 bg-amber-50/90 text-amber-900 ${
        compact ? 'px-2.5 py-1.5 text-[11px]' : 'px-3 py-2 text-xs'
      } ${className}`}
    >
      <div className="flex items-start gap-2 min-w-0">
        <Clock className={`${compact ? 'w-3.5 h-3.5 mt-0.5' : 'w-4 h-4 mt-0.5'} text-amber-600 shrink-0`} />
        <div className="min-w-0 leading-snug">
          <span className="font-semibold">{message}</span>
          {formattedDate && (
            <span className="block text-[10.5px] font-bold text-amber-800/90 mt-0.5">
              Ultimo dato valido: {formattedDate}
            </span>
          )}
        </div>
      </div>

      {onRetry && (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onRetry();
          }}
          disabled={isRetrying}
          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white hover:bg-amber-100/70 border border-amber-300 text-amber-900 font-bold text-[11px] shrink-0 transition cursor-pointer disabled:opacity-50"
        >
          <RefreshCw className={`w-3 h-3 ${isRetrying ? 'animate-spin' : ''}`} />
          <span>Riprova</span>
        </button>
      )}
    </div>
  );
};

export interface ExternalServiceUnavailableStateProps {
  title: string;
  subtitle?: string;
  onRetry?: () => void;
  isRetrying?: boolean;
  compact?: boolean;
  className?: string;
}

/**
 * Stato uniforme quando un servizio esterno non risponde e non esiste alcuna copia valida
 * utilizzabile (es. Meteo > 24h o orari Cinema di oggi assenti).
 */
export const ExternalServiceUnavailableState: React.FC<ExternalServiceUnavailableStateProps> = ({
  title,
  subtitle,
  onRetry,
  isRetrying = false,
  compact = false,
  className = '',
}) => {
  return (
    <div
      role="alert"
      className={`rounded-2xl border border-amber-200/90 bg-amber-50/60 text-center flex flex-col items-center justify-center gap-2.5 ${
        compact ? 'p-4' : 'p-6'
      } ${className}`}
    >
      <div className="w-10 h-10 rounded-xl bg-amber-100 text-amber-700 flex items-center justify-center">
        <AlertTriangle className="w-5 h-5" />
      </div>
      <div className="max-w-sm space-y-1">
        <h4 className={`${compact ? 'text-xs' : 'text-sm'} font-extrabold text-slate-800`}>
          {title}
        </h4>
        {subtitle && (
          <p className="text-[11px] text-slate-600 leading-relaxed">{subtitle}</p>
        )}
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onRetry();
          }}
          disabled={isRetrying}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs shadow-xs transition cursor-pointer disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${isRetrying ? 'animate-spin' : ''}`} />
          <span>Riprova</span>
        </button>
      )}
    </div>
  );
};
