// src/components/trackers/books/BookReadCompleteModal.tsx
// Modale "L'ho letto": data completa (con inizio facoltativo), solo anno o data sconosciuta, e voto a stelle.
import React, { useEffect, useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import { parseDecimalValue, sanitizeDecimalString } from '@/utils/decimalUtils';
import { getTodayRomeDateString } from '@/utils/bookDisplayUtils';
import type {
  BookDatePrecision,
  BookMutationResponse,
  BookReadCompleteRequest,
  BookSummaryItem,
} from '@/types/books';

export interface BookReadCompleteModalProps {
  isOpen: boolean;
  onClose: () => void;
  book: BookSummaryItem | null;
  isSubmitting: boolean;
  onConfirmRead: (
    workId: number,
    payload: BookReadCompleteRequest
  ) => Promise<BookMutationResponse>;
  defaultPrecision?: BookDatePrecision;
  zIndexClass?: string;
}

const PRECISION_OPTIONS: ReadonlyArray<{ id: BookDatePrecision; label: string }> = [
  { id: 'day', label: 'Data completa' },
  { id: 'year', label: 'Solo anno' },
  { id: 'unknown', label: 'Data sconosciuta' },
];

export const BookReadCompleteModal: React.FC<BookReadCompleteModalProps> = ({
  isOpen,
  onClose,
  book,
  isSubmitting,
  onConfirmRead,
  defaultPrecision = 'day',
  zIndexClass = 'z-[10050]',
}) => {
  const [precision, setPrecision] = useState<BookDatePrecision>('day');
  const [finishedDate, setFinishedDate] = useState(getTodayRomeDateString());
  const [startedDate, setStartedDate] = useState('');
  const [finishedYearStr, setFinishedYearStr] = useState(String(new Date().getFullYear()));
  const [stars, setStars] = useState(0);
  const [isFinishPickerOpen, setIsFinishPickerOpen] = useState(false);
  const [isStartPickerOpen, setIsStartPickerOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen || !book) return;
    setPrecision(defaultPrecision);
    setFinishedDate(getTodayRomeDateString());
    setStartedDate(defaultPrecision === 'day' ? book.started_rome_date || '' : '');
    setFinishedYearStr(String(new Date().getFullYear()));
    setStars(book.my_rating ? Math.round((book.my_rating / 2) * 2) / 2 : 0);
    setIsFinishPickerOpen(false);
    setIsStartPickerOpen(false);
    setError(null);
  }, [isOpen, book, defaultPrecision]);

  if (!book) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (precision === 'day' && startedDate && finishedDate && startedDate > finishedDate) {
      setError('La data di inizio non può essere successiva alla data di fine.');
      return;
    }

    let parsedYear: number | null = null;
    if (precision === 'year') {
      const y = parseDecimalValue(finishedYearStr);
      if (y === null || !Number.isInteger(y) || y < 1900 || y > new Date().getFullYear()) {
        setError('Inserisci un anno valido (non futuro).');
        return;
      }
      parsedYear = y;
    }

    const payload: BookReadCompleteRequest = {
      finished_date_precision: precision,
      finished_rome_date: precision === 'day' ? finishedDate : null,
      finished_year: precision === 'year' ? parsedYear : null,
      started_rome_date: precision === 'day' && startedDate ? startedDate : null,
      rating: stars > 0 ? Math.min(10, Math.max(1, stars * 2)) : null,
      idempotency_key: `read_${book.work_id}_${book.current_cycle_number}_${Date.now()}`,
    };

    try {
      await onConfirmRead(book.work_id, payload);
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Impossibile registrare la lettura.');
    }
  };

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title={`L’ho letto — ${book.title}`}
      maxWidthClass="max-w-md"
      zIndexClass={zIndexClass}
      footer={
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
            form="book-read-complete-form"
            disabled={isSubmitting}
            className="px-4 py-2 text-sm font-bold text-white bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 rounded-xl cursor-pointer"
          >
            {isSubmitting ? 'Salvataggio...' : 'Conferma lettura'}
          </button>
        </div>
      }
    >
      <form id="book-read-complete-form" onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-xs font-bold text-gray-600 uppercase mb-1.5">
            Quando l’hai finito?
          </label>
          <div className="grid grid-cols-3 gap-2">
            {PRECISION_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setPrecision(opt.id)}
                className={`py-2 px-2 rounded-xl border text-xs font-bold transition-all cursor-pointer ${
                  precision === opt.id
                    ? 'border-emerald-500 bg-emerald-50 text-emerald-800'
                    : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {precision === 'day' && (
          <div className="space-y-3">
            <div>
              <label className="block text-xs font-bold text-gray-600 uppercase mb-1">
                Data di fine
              </label>
              <DatePicker
                value={finishedDate}
                onChange={(d) => setFinishedDate(d)}
                isOpen={isFinishPickerOpen}
                onClose={() => setIsFinishPickerOpen(false)}
                onToggle={() => {
                  setIsStartPickerOpen(false);
                  setIsFinishPickerOpen((v) => !v);
                }}
                usePortal={true}
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="block text-xs font-bold text-gray-500 uppercase">
                  Data di inizio (facoltativa)
                </label>
                {startedDate && (
                  <button
                    type="button"
                    onClick={() => setStartedDate('')}
                    className="text-[11px] font-semibold text-gray-400 hover:text-red-500 cursor-pointer"
                  >
                    Rimuovi
                  </button>
                )}
              </div>
              <DatePicker
                value={startedDate}
                onChange={(d) => setStartedDate(d)}
                isOpen={isStartPickerOpen}
                onClose={() => setIsStartPickerOpen(false)}
                onToggle={() => {
                  setIsFinishPickerOpen(false);
                  setIsStartPickerOpen((v) => !v);
                }}
                placeholder="Non indicata"
                usePortal={true}
              />
            </div>
          </div>
        )}

        {precision === 'year' && (
          <div>
            <label htmlFor="read-complete-year" className="block text-xs font-bold text-gray-600 uppercase mb-1">
              Anno di lettura
            </label>
            <input
              id="read-complete-year"
              type="text"
              inputMode="decimal"
              value={finishedYearStr}
              onChange={(e) => setFinishedYearStr(sanitizeDecimalString(e.target.value))}
              placeholder={String(new Date().getFullYear())}
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
            />
          </div>
        )}

        {precision === 'unknown' && (
          <p className="text-xs text-gray-500 bg-gray-50 border border-gray-200 rounded-xl p-3">
            Il libro conterà nel totale dei libri letti senza comparire nel grafico mensile.
          </p>
        )}

        {/* Voto a stelle facoltativo */}
        <div className="pt-1">
          <div className="flex items-center justify-between mb-1">
            <label className="block text-xs font-bold text-gray-600 uppercase">
              Voto (facoltativo)
            </label>
            {stars > 0 && (
              <button
                type="button"
                onClick={() => setStars(0)}
                className="text-[11px] font-semibold text-gray-400 hover:text-red-500 cursor-pointer"
              >
                Rimuovi voto
              </button>
            )}
          </div>
          <StarRating value={stars} onChange={setStars} size="lg" />
        </div>

        {error && (
          <div
            role="alert"
            className="p-2.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 font-medium"
          >
            {error}
          </div>
        )}
      </form>
    </BaseModal>
  );
};

export default BookReadCompleteModal;
