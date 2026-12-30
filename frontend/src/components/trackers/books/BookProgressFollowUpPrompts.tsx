// src/components/trackers/books/BookProgressFollowUpPrompts.tsx
// Pannelli di conferma post-salvataggio progresso ("L'hai finito?" e "Vuoi correggere anche la sessione?").
import React from 'react';
import { formatAudioMinutes } from '@/utils/bookDisplayUtils';
import { parseDecimalValue } from '@/utils/decimalUtils';
import type {
  BookFormat,
  BookProgressUnit,
  BookProgressUpdateRequest,
  BookSessionCorrectionSuggestion,
  BookSummaryItem,
} from '@/types/books';

export interface BuildProgressPayloadInput {
  book: BookSummaryItem;
  format: BookFormat;
  unit: BookProgressUnit;
  valueStr: string;
  hoursStr: string;
  minutesStr: string;
  totalPagesStr: string;
  totalHoursStr: string;
  totalMinsStr: string;
  dateStr: string;
  correctionOnly: boolean;
}

export function buildValidatedProgressPayload(
  input: BuildProgressPayloadInput
): { payload: BookProgressUpdateRequest; error: null } | { payload: null; error: string } {
  const {
    book,
    format,
    unit,
    valueStr,
    hoursStr,
    minutesStr,
    totalPagesStr,
    totalHoursStr,
    totalMinsStr,
    dateStr,
    correctionOnly,
  } = input;

  let numericValue = 0;
  if (unit === 'minutes') {
    const h = hoursStr.trim() ? parseDecimalValue(hoursStr) : 0;
    const m = minutesStr.trim() ? parseDecimalValue(minutesStr) : 0;
    if (h === null || m === null || h < 0 || m < 0) {
      return { payload: null, error: 'Inserisci ore e minuti validi.' };
    }
    numericValue = Math.round(h * 60 + m);
  } else {
    const parsed = parseDecimalValue(valueStr);
    if (parsed === null || parsed < 0) {
      return {
        payload: null,
        error:
          unit === 'percent'
            ? 'Inserisci una percentuale tra 0 e 100.'
            : 'Inserisci una pagina valida.',
      };
    }
    if (unit === 'percent' && parsed > 100) {
      return { payload: null, error: 'La percentuale non può superare 100.' };
    }
    numericValue = unit === 'pages' ? Math.round(parsed) : parsed;
  }

  let totalPagesOverride: number | null = null;
  if (format !== 'audiobook' && totalPagesStr.trim()) {
    const p = parseDecimalValue(totalPagesStr);
    if (p === null || !Number.isInteger(p) || p < 1) {
      return { payload: null, error: 'Il totale pagine deve essere un numero intero positivo.' };
    }
    if (p !== book.effective_total_pages) totalPagesOverride = p;
  }

  let totalMinutesOverride: number | null = null;
  if (format === 'audiobook' && (totalHoursStr.trim() || totalMinsStr.trim())) {
    const th = totalHoursStr.trim() ? parseDecimalValue(totalHoursStr) : 0;
    const tm = totalMinsStr.trim() ? parseDecimalValue(totalMinsStr) : 0;
    if (th === null || tm === null || th < 0 || tm < 0) {
      return { payload: null, error: 'Durata totale audiolibro non valida.' };
    }
    const tot = Math.round(th * 60 + tm);
    if (tot > 0 && tot !== book.effective_total_minutes) totalMinutesOverride = tot;
  }

  return {
    error: null,
    payload: {
      unit,
      value: numericValue,
      record_session: !correctionOnly,
      session_rome_date: dateStr,
      total_pages_override: totalPagesOverride,
      total_minutes_override: totalMinutesOverride,
      client_base_updated_at: book.updated_at,
      expected_cycle_number: book.current_cycle_number,
    },
  };
}

export interface BookSuggestFinishPromptProps {
  book: BookSummaryItem;
  onClose: () => void;
  onConfirmMarkAsRead: () => void;
}

export const BookSuggestFinishPrompt: React.FC<BookSuggestFinishPromptProps> = ({
  book,
  onClose,
  onConfirmMarkAsRead,
}) => (
  <div className="space-y-4 py-2">
    <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 space-y-1">
      <h4 className="text-base font-extrabold text-emerald-900">L’hai finito?</h4>
      <p className="text-sm text-emerald-800">
        Hai raggiunto la fine di <strong>{book.title}</strong>. Vuoi registrarlo ora come libro
        letto e aggiungere un voto?
      </p>
    </div>
    <div className="flex justify-end gap-2">
      <button
        type="button"
        onClick={onClose}
        className="px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100 rounded-xl cursor-pointer"
      >
        Non ancora
      </button>
      <button
        type="button"
        onClick={onConfirmMarkAsRead}
        className="px-4 py-2 text-sm font-bold text-white bg-emerald-600 hover:bg-emerald-700 rounded-xl cursor-pointer"
      >
        Sì, segnalo come letto
      </button>
    </div>
  </div>
);

export interface BookSessionCorrectionPromptProps {
  suggestion: BookSessionCorrectionSuggestion;
  isSubmitting: boolean;
  error: string | null;
  onLeaveAsIs: () => void;
  onConfirmCorrection: () => void;
}

export const BookSessionCorrectionPrompt: React.FC<BookSessionCorrectionPromptProps> = ({
  suggestion,
  isSubmitting,
  error,
  onLeaveAsIs,
  onConfirmCorrection,
}) => (
  <div className="space-y-4 py-2">
    <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 space-y-2">
      <h4 className="text-base font-extrabold text-amber-900">
        Vuoi correggere anche la sessione?
      </h4>
      <p className="text-xs text-amber-900 leading-relaxed">{suggestion.message}</p>
      {suggestion.proposed_to_page != null && (
        <p className="text-xs font-semibold text-amber-800">
          Sessione del {suggestion.session_rome_date || 'giorno corrente'}: da{' '}
          {suggestion.current_to_page} → {suggestion.proposed_to_page} pag.
        </p>
      )}
      {suggestion.proposed_to_minutes != null && (
        <p className="text-xs font-semibold text-amber-800">
          Sessione del {suggestion.session_rome_date || 'giorno corrente'}: da{' '}
          {formatAudioMinutes(suggestion.current_to_minutes)} →{' '}
          {formatAudioMinutes(suggestion.proposed_to_minutes)}
        </p>
      )}
    </div>
    {error && (
      <div className="p-2.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 font-medium">
        {error}
      </div>
    )}
    <div className="flex justify-end gap-2">
      <button
        type="button"
        onClick={onLeaveAsIs}
        className="px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100 rounded-xl cursor-pointer"
      >
        Lascia com’è
      </button>
      <button
        type="button"
        disabled={isSubmitting}
        onClick={onConfirmCorrection}
        className="px-4 py-2 text-sm font-bold text-white bg-amber-600 hover:bg-amber-700 disabled:opacity-50 rounded-xl cursor-pointer"
      >
        {isSubmitting ? 'Correzione...' : 'Sì, correggi la sessione'}
      </button>
    </div>
  </div>
);
