// src/components/trackers/books/detail/BookProgressControl.tsx
import React, { useState, useEffect } from 'react';
import { CheckCircle2 } from 'lucide-react';
import { sanitizeDecimalString, parseDecimalValue } from '@/utils/decimalUtils';
import type { Book, BookProgressPayload, BookProgressUnit } from '@/types/books';

interface BookProgressControlProps {
  book: Book;
  onSaveProgress: (payload: BookProgressPayload) => void;
  onCompleteBook?: () => void;
  compact?: boolean;
}

/**
 * Controllo universale avanzamento lettura (Pagine o Percentuale %).
 * Per Audiolibri o libri senza conteggio pagine seleziona automaticamente `%` senza obbligare l'inserimento di pagine.
 */
export const BookProgressControl: React.FC<BookProgressControlProps> = ({
  book,
  onSaveProgress,
  onCompleteBook,
  compact = false,
}) => {
  const effPages = book.effective_page_count || book.page_count || 0;
  const hasPages = effPages > 0;
  const defaultUnit: BookProgressUnit =
    !hasPages || book.preferred_format === 'audiobook' || book.progress_unit === 'percent'
      ? 'percent'
      : 'pages';

  const [unit, setUnit] = useState<BookProgressUnit>(defaultUnit);
  const [pageInput, setPageInput] = useState<string>(String(book.current_page || 0));
  const [percentInput, setPercentInput] = useState<string>(String(book.progress_percent || 0));
  const [durationInput, setDurationInput] = useState<string>('');

  useEffect(() => {
    setPageInput(String(book.current_page || 0));
    setPercentInput(String(Math.round((book.progress_percent || 0) * 10) / 10));
    if (!hasPages) {
      setUnit('percent');
    } else if (book.progress_unit === 'percent' || book.progress_unit === 'pages') {
      setUnit(book.progress_unit);
    }
  }, [book.book_id, book.current_page, book.progress_percent, book.progress_unit, hasPages]);

  const clampedPct = Math.max(0, Math.min(100, book.progress_percent || 0));

  const submitProgress = (override?: Partial<BookProgressPayload>) => {
    const duration = durationInput.trim() ? parseInt(durationInput, 10) || null : null;
    if (override) {
      onSaveProgress({ ...override, duration_minutes: duration });
      setDurationInput('');
      return;
    }
    if (unit === 'percent' || !hasPages) {
      const pct = Math.max(0, Math.min(100, parseDecimalValue(percentInput, 0)));
      onSaveProgress({
        progress_percent: pct,
        progress_unit: 'percent',
        duration_minutes: duration,
      });
    } else {
      const pg = Math.max(0, Math.min(effPages, parseInt(pageInput, 10) || 0));
      onSaveProgress({
        current_page: pg,
        progress_unit: 'pages',
        duration_minutes: duration,
      });
    }
    setDurationInput('');
  };

  const quickSteps = unit === 'percent' || !hasPages ? [5, 10, 25] : [10, 25, 50];

  const handleQuickStep = (delta: number) => {
    if (unit === 'percent' || !hasPages) {
      const next = Math.min(100, Math.round(((book.progress_percent || 0) + delta) * 10) / 10);
      setPercentInput(String(next));
      submitProgress({ progress_percent: next, progress_unit: 'percent' });
    } else {
      const next = Math.min(effPages, (book.current_page || 0) + delta);
      setPageInput(String(next));
      submitProgress({ current_page: next, progress_unit: 'pages' });
    }
  };

  return (
    <div
      className={`rounded-2xl border border-gray-200/90 bg-white shadow-2xs ${
        compact ? 'p-3' : 'p-3.5'
      } space-y-2.5`}
    >
      {/* Intestazione & Toggle Pagine / % */}
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="text-[10px] font-extrabold uppercase tracking-wider text-gray-400">
            Progresso
          </p>
          <p className="text-xs font-extrabold text-gray-900 truncate">
            {unit === 'percent' || !hasPages
              ? `${Math.round(clampedPct)}% completato`
              : `Pag. ${book.current_page} / ${effPages} (${Math.round(clampedPct)}%)`}
          </p>
        </div>
        {hasPages && (
          <div className="inline-flex rounded-lg bg-gray-100 border border-gray-200/70 p-0.5 text-[10px] font-bold shrink-0">
            <button
              type="button"
              onClick={() => setUnit('pages')}
              className={`px-2 py-0.5 rounded-md cursor-pointer transition-colors ${
                unit === 'pages' ? 'bg-blue-600 text-white shadow-2xs' : 'text-gray-600 hover:text-gray-900'
              }`}
            >
              Pag.
            </button>
            <button
              type="button"
              onClick={() => setUnit('percent')}
              className={`px-2 py-0.5 rounded-md cursor-pointer transition-colors ${
                unit === 'percent' ? 'bg-blue-600 text-white shadow-2xs' : 'text-gray-600 hover:text-gray-900'
              }`}
            >
              %
            </button>
          </div>
        )}
      </div>

      {/* Barra progresso */}
      <div className="w-full h-2 rounded-full bg-gray-100 overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-300 ${
            clampedPct >= 100 ? 'bg-emerald-500' : 'bg-blue-600'
          }`}
          style={{ width: `${clampedPct}%` }}
        />
      </div>

      {/* Bottoni rapidi */}
      <div className="flex items-center gap-1.5">
        {quickSteps.map((step) => (
          <button
            key={step}
            type="button"
            onClick={() => handleQuickStep(step)}
            className="flex-1 py-1 rounded-xl bg-gray-50 border border-gray-200/90 hover:border-blue-400 hover:text-blue-600 hover:bg-blue-50/40 text-[11px] font-bold text-gray-700 transition-colors cursor-pointer"
          >
            +{step}
            {unit === 'percent' || !hasPages ? '%' : 'p'}
          </button>
        ))}
      </div>

      {/* Inserimento preciso + durata opzionale */}
      <div className="flex items-center gap-1.5">
        {unit === 'percent' || !hasPages ? (
          <div className="relative flex-1 min-w-0">
            <input
              type="text"
              inputMode="decimal"
              value={percentInput}
              onChange={(e) => setPercentInput(sanitizeDecimalString(e.target.value))}
              placeholder="0 - 100"
              className="w-full px-2.5 py-1.5 pr-6 rounded-xl border border-gray-200 bg-gray-50 focus:bg-white text-xs font-bold text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
            />
            <span className="absolute right-2 top-1/2 -translate-y-1/2 text-[11px] font-bold text-gray-400">
              %
            </span>
          </div>
        ) : (
          <div className="relative flex-1 min-w-0">
            <input
              type="text"
              inputMode="numeric"
              value={pageInput}
              onChange={(e) => setPageInput(e.target.value.replace(/[^0-9]/g, ''))}
              placeholder={`0 - ${effPages}`}
              className="w-full px-2.5 py-1.5 rounded-xl border border-gray-200 bg-gray-50 focus:bg-white text-xs font-bold text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
            />
          </div>
        )}

        <input
          type="text"
          inputMode="numeric"
          value={durationInput}
          onChange={(e) => setDurationInput(e.target.value.replace(/[^0-9]/g, ''))}
          placeholder="min"
          title="Durata sessione in minuti (opzionale)"
          className="w-13 px-2 py-1.5 rounded-xl border border-gray-200 bg-gray-50 focus:bg-white text-xs font-semibold text-gray-700 text-center focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
        />

        <button
          type="button"
          onClick={() => submitProgress()}
          className="px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold shadow-2xs cursor-pointer shrink-0 transition-colors"
        >
          Salva
        </button>
      </div>

      {onCompleteBook && book.status !== 'read' && (
        <button
          type="button"
          onClick={onCompleteBook}
          className="w-full py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold flex items-center justify-center gap-1.5 shadow-2xs transition-colors cursor-pointer"
        >
          <CheckCircle2 className="w-3.5 h-3.5" />
          <span>Segna come Letto</span>
        </button>
      )}
    </div>
  );
};
