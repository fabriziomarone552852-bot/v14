// src/components/trackers/books/BookProgressModal.tsx
// Modale "Aggiorna" progresso lettura (pagina, percentuale, ore e minuti),
// con DatePicker, "Solo correggi posizione", totale personale, "L'hai finito?" e "Vuoi correggere anche la sessione?".
import React, { useEffect, useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import { sanitizeDecimalString } from '@/utils/decimalUtils';
import {
  getBookEffectiveFormat,
  getTodayRomeDateString,
} from '@/utils/bookDisplayUtils';
import {
  BookSessionCorrectionPrompt,
  BookSuggestFinishPrompt,
  buildValidatedProgressPayload,
} from './BookProgressFollowUpPrompts';
import type {
  BookMutationResponse,
  BookProgressUnit,
  BookProgressUpdateRequest,
  BookSessionCorrectionSuggestion,
  BookSessionUpdateRequest,
  BookSummaryItem,
} from '@/types/books';

export interface BookProgressModalProps {
  isOpen: boolean;
  onClose: () => void;
  book: BookSummaryItem | null;
  isSubmitting: boolean;
  onSubmitProgress: (
    workId: number,
    payload: BookProgressUpdateRequest
  ) => Promise<BookMutationResponse | null>;
  onCorrectSession: (
    sessionId: number,
    payload: BookSessionUpdateRequest
  ) => Promise<BookMutationResponse>;
  onOpenMarkAsRead: (book: BookSummaryItem) => void;
  zIndexClass?: string;
}

export const BookProgressModal: React.FC<BookProgressModalProps> = ({
  isOpen,
  onClose,
  book,
  isSubmitting,
  onSubmitProgress,
  onCorrectSession,
  onOpenMarkAsRead,
  zIndexClass = 'z-[10050]',
}) => {
  const format = book ? getBookEffectiveFormat(book) : 'paper';
  const defaultUnitForBook: BookProgressUnit = !book
    ? 'pages'
    : format === 'audiobook'
    ? 'minutes'
    : format === 'ebook' && book.progress_unit === 'percent'
    ? 'percent'
    : 'pages';
  const [unit, setUnit] = useState<BookProgressUnit>(defaultUnitForBook);
  const [valueStr, setValueStr] = useState('');
  const [hoursStr, setHoursStr] = useState('');
  const [minutesStr, setMinutesStr] = useState('');
  const [totalPagesStr, setTotalPagesStr] = useState('');
  const [totalHoursStr, setTotalHoursStr] = useState('');
  const [totalMinsStr, setTotalMinsStr] = useState('');
  const [dateStr, setDateStr] = useState(getTodayRomeDateString());
  const [isDateOpen, setIsDateOpen] = useState(false);
  const [correctionOnly, setCorrectionOnly] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Prompt post-salvataggio richiesti dal piano
  const [suggestMarkRead, setSuggestMarkRead] = useState(false);
  const [sessionSuggestion, setSessionSuggestion] =
    useState<BookSessionCorrectionSuggestion | null>(null);
  const [isFixingSession, setIsFixingSession] = useState(false);

  useEffect(() => {
    if (!isOpen || !book) return;
    const fmt = getBookEffectiveFormat(book);
    const defaultUnit: BookProgressUnit =
      fmt === 'audiobook'
        ? 'minutes'
        : fmt === 'ebook' && book.progress_unit === 'percent'
        ? 'percent'
        : 'pages';
    setUnit(defaultUnit);
    if (defaultUnit === 'minutes') {
      const cur = Math.max(0, Math.round(book.current_minutes || 0));
      setHoursStr(String(Math.floor(cur / 60)));
      setMinutesStr(String(cur % 60));
      setValueStr('');
    } else if (defaultUnit === 'percent') {
      setValueStr(book.progress_percent > 0 ? String(book.progress_percent) : '');
      setHoursStr('');
      setMinutesStr('');
    } else {
      setValueStr(book.current_page > 0 ? String(book.current_page) : '');
      setHoursStr('');
      setMinutesStr('');
    }
    setTotalPagesStr(book.effective_total_pages ? String(book.effective_total_pages) : '');
    if (book.effective_total_minutes) {
      setTotalHoursStr(String(Math.floor(book.effective_total_minutes / 60)));
      setTotalMinsStr(String(book.effective_total_minutes % 60));
    } else {
      setTotalHoursStr('');
      setTotalMinsStr('');
    }
    setDateStr(getTodayRomeDateString());
    setIsDateOpen(false);
    setCorrectionOnly(false);
    setError(null);
    setSuggestMarkRead(false);
    setSessionSuggestion(null);
  }, [isOpen, book]);

  if (!book) return null;

  const missingTotal =
    format === 'audiobook'
      ? !book.effective_total_minutes
      : !book.effective_total_pages;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const validated = buildValidatedProgressPayload({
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
    });
    if (validated.error || !validated.payload) {
      setError(validated.error ?? 'Dati non validi.');
      return;
    }

    try {
      const res = await onSubmitProgress(book.work_id, validated.payload);
      if (res?.suggest_mark_as_read) {
        setSuggestMarkRead(true);
        return;
      }
      if (res?.position_below_logged_sessions && res.suggested_session_correction) {
        setSessionSuggestion(res.suggested_session_correction);
        return;
      }
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Errore nel salvataggio del progresso.');
    }
  };

  const handleConfirmSessionCorrection = async () => {
    if (!sessionSuggestion) return;
    setIsFixingSession(true);
    setError(null);
    try {
      const patch: BookSessionUpdateRequest = {
        to_page: sessionSuggestion.proposed_to_page,
        pages_read: sessionSuggestion.proposed_pages_read,
        to_minutes: sessionSuggestion.proposed_to_minutes,
        audio_minutes_delta: sessionSuggestion.proposed_audio_minutes_delta,
        to_percent: sessionSuggestion.proposed_to_percent,
      };
      await onCorrectSession(sessionSuggestion.session_id, patch);
      setSessionSuggestion(null);
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Impossibile correggere la sessione.');
    } finally {
      setIsFixingSession(false);
    }
  };

  const unitChoices: Array<{ id: BookProgressUnit; label: string }> =
    format === 'audiobook'
      ? [
          { id: 'minutes', label: 'Ore e minuti' },
          { id: 'percent', label: 'Percentuale' },
        ]
      : [
          { id: 'pages', label: 'Pagina' },
          { id: 'percent', label: 'Percentuale' },
        ];

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title={`Aggiorna progresso — ${book.title}`}
      maxWidthClass="max-w-md"
      zIndexClass={zIndexClass}
      footer={
        suggestMarkRead || sessionSuggestion ? null : (
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100 rounded-xl cursor-pointer"
            >
              Annulla
            </button>
            <button
              type="submit"
              form="book-progress-form"
              disabled={isSubmitting}
              className="px-4 py-2 text-sm font-bold text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded-xl cursor-pointer"
            >
              {isSubmitting ? 'Salvataggio...' : 'Salva progresso'}
            </button>
          </div>
        )
      }
    >
      {suggestMarkRead ? (
        <BookSuggestFinishPrompt
          book={book}
          onClose={onClose}
          onConfirmMarkAsRead={() => {
            onClose();
            onOpenMarkAsRead(book);
          }}
        />
      ) : sessionSuggestion ? (
        <BookSessionCorrectionPrompt
          suggestion={sessionSuggestion}
          isSubmitting={isFixingSession}
          error={error}
          onLeaveAsIs={onClose}
          onConfirmCorrection={handleConfirmSessionCorrection}
        />
      ) : (
        <form id="book-progress-form" onSubmit={handleSubmit} className="space-y-4">
          {/* Scelta unità in base al formato */}
          <div className="grid grid-cols-2 gap-2">
            {unitChoices.map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setUnit(opt.id)}
                className={`py-2 px-3 rounded-xl border text-xs font-bold transition-all cursor-pointer ${
                  unit === opt.id
                    ? 'border-blue-500 bg-blue-50 text-blue-700'
                    : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          {/* Posizione raggiunta (valore assoluto) */}
          {unit === 'minutes' ? (
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="prog-hours" className="block text-xs font-bold text-gray-600 uppercase mb-1">
                  Ore raggiunte
                </label>
                <input
                  id="prog-hours"
                  type="text"
                  inputMode="decimal"
                  value={hoursStr}
                  onChange={(e) => setHoursStr(sanitizeDecimalString(e.target.value))}
                  placeholder="0"
                  className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
              <div>
                <label htmlFor="prog-minutes" className="block text-xs font-bold text-gray-600 uppercase mb-1">
                  Minuti
                </label>
                <input
                  id="prog-minutes"
                  type="text"
                  inputMode="decimal"
                  value={minutesStr}
                  onChange={(e) => setMinutesStr(sanitizeDecimalString(e.target.value))}
                  placeholder="0"
                  className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
            </div>
          ) : (
            <div>
              <label htmlFor="prog-value" className="block text-xs font-bold text-gray-600 uppercase mb-1">
                {unit === 'percent' ? 'Percentuale raggiunta (%)' : 'Pagina raggiunta'}
              </label>
              <input
                id="prog-value"
                type="text"
                inputMode="decimal"
                value={valueStr}
                onChange={(e) => setValueStr(sanitizeDecimalString(e.target.value))}
                placeholder={unit === 'percent' ? 'Es. 45,5' : 'Es. 120'}
                className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
          )}

          {/* Totale personale se manca (o se l'utente vuole correggerlo) */}
          {missingTotal && (
            <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-200 space-y-2">
              <p className="text-xs font-semibold text-amber-900">
                {format === 'audiobook'
                  ? 'Manca la durata totale: puoi inserirla qui (facoltativo).'
                  : 'Manca il totale pagine di questa edizione: puoi inserirlo qui (facoltativo).'}
              </p>
              {format === 'audiobook' ? (
                <div className="grid grid-cols-2 gap-2">
                  <input
                    aria-label="Totale ore audiolibro"
                    type="text"
                    inputMode="decimal"
                    value={totalHoursStr}
                    onChange={(e) => setTotalHoursStr(sanitizeDecimalString(e.target.value))}
                    placeholder="Ore totali"
                    className="w-full px-3 py-1.5 border border-amber-300 bg-white rounded-lg text-xs"
                  />
                  <input
                    aria-label="Totale minuti audiolibro"
                    type="text"
                    inputMode="decimal"
                    value={totalMinsStr}
                    onChange={(e) => setTotalMinsStr(sanitizeDecimalString(e.target.value))}
                    placeholder="Minuti"
                    className="w-full px-3 py-1.5 border border-amber-300 bg-white rounded-lg text-xs"
                  />
                </div>
              ) : (
                <input
                  aria-label="Totale pagine personale"
                  type="text"
                  inputMode="decimal"
                  value={totalPagesStr}
                  onChange={(e) => setTotalPagesStr(sanitizeDecimalString(e.target.value))}
                  placeholder="Es. 350 pagine totali"
                  className="w-full px-3 py-1.5 border border-amber-300 bg-white rounded-lg text-xs"
                />
              )}
            </div>
          )}

          {/* Data sessione */}
          <div>
            <label className="block text-xs font-bold text-gray-600 uppercase mb-1">
              Data della lettura
            </label>
            <DatePicker
              value={dateStr}
              onChange={(d) => setDateStr(d)}
              isOpen={isDateOpen}
              onClose={() => setIsDateOpen(false)}
              onToggle={() => setIsDateOpen((v) => !v)}
              usePortal={true}
            />
          </div>

          {/* Opzione Solo correggi posizione */}
          <label className="flex items-start gap-2.5 p-2.5 rounded-xl border border-gray-200 bg-gray-50 cursor-pointer">
            <input
              type="checkbox"
              checked={correctionOnly}
              onChange={(e) => setCorrectionOnly(e.target.checked)}
              className="mt-0.5 rounded border-gray-300 text-blue-600 focus:ring-blue-500"
            />
            <span className="text-xs text-gray-700">
              <strong className="block text-gray-900">Solo correggi posizione</strong>
              Aggiorna il punto attuale senza registrare una nuova sessione giornaliera.
            </span>
          </label>

          {error && (
            <div
              role="alert"
              className="p-2.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 font-medium"
            >
              {error}
            </div>
          )}
        </form>
      )}
    </BaseModal>
  );
};

export default BookProgressModal;
