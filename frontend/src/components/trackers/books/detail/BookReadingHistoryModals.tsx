// src/components/trackers/books/detail/BookReadingHistoryModals.tsx
// Modali compatti per modificare una sessione di lettura o una lettura completata (Blocco 7B-1).
// Campi decimali universali (type="text" inputMode="decimal" + decimalUtils), zero alert/confirm nativi.
import React, { useEffect, useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import { parseDecimalValue, sanitizeDecimalString } from '@/utils/decimalUtils';
import { getTodayRomeDateString } from '@/utils/bookDisplayUtils';
import {
  BOOK_FORMAT_OPTIONS,
  type BookDatePrecision,
  type BookFormat,
  type BookLogDetailItem,
  type BookLogUpdateRequest,
  type BookSessionPageItem,
  type BookSessionUpdateRequest,
} from '@/types/books';

export interface BookEditSessionModalProps {
  session: BookSessionPageItem | null;
  onClose: () => void;
  isSaving: boolean;
  onSave: (sessionId: number, payload: BookSessionUpdateRequest) => Promise<void>;
}

export const BookEditSessionModal: React.FC<BookEditSessionModalProps> = ({
  session,
  onClose,
  isSaving,
  onSave,
}) => {
  const isAudio = session?.reading_format === 'audiobook' || session?.input_unit === 'minutes';
  const [dateStr, setDateStr] = useState(getTodayRomeDateString());
  const [isDateOpen, setIsDateOpen] = useState(false);
  const [amountStr, setAmountStr] = useState('');
  const [note, setNote] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!session) return;
    setDateStr(session.session_rome_date || getTodayRomeDateString());
    setIsDateOpen(false);
    if (isAudio) {
      setAmountStr(String(session.audio_minutes_delta ?? session.duration_minutes ?? 0));
    } else {
      setAmountStr(String(session.pages_read ?? 0));
    }
    setNote(session.note || '');
    setError(null);
  }, [session, isAudio]);

  if (!session) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const val = parseDecimalValue(amountStr);
    if (val === null || val < 0) {
      setError(isAudio ? 'Inserisci un numero valido di minuti.' : 'Inserisci un numero valido di pagine.');
      return;
    }
    const rounded = Math.round(val);
    const payload: BookSessionUpdateRequest = {
      session_rome_date: dateStr,
      note: note.trim() || null,
      ...(isAudio
        ? {
            audio_minutes_delta: rounded,
            to_minutes: session.from_minutes != null ? session.from_minutes + rounded : undefined,
          }
        : {
            pages_read: rounded,
            to_page: session.from_page != null ? session.from_page + rounded : undefined,
          }),
    };
    try {
      await onSave(session.id, payload);
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Impossibile modificare la sessione.');
    }
  };

  return (
    <BaseModal
      isOpen={Boolean(session)}
      onClose={onClose}
      title="Modifica sessione"
      maxWidthClass="max-w-sm"
      zIndexClass="z-[10050]"
      formId="book-edit-session-form"
      confirmText={isSaving ? 'Salvataggio...' : 'Salva'}
      isLoading={isSaving}
    >
      <form id="book-edit-session-form" onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-xs font-bold text-gray-600 uppercase mb-1">Data</label>
          <DatePicker
            value={dateStr}
            onChange={setDateStr}
            isOpen={isDateOpen}
            onClose={() => setIsDateOpen(false)}
            onToggle={() => setIsDateOpen((v) => !v)}
            usePortal={true}
          />
        </div>

        <div>
          <label htmlFor="edit-session-amount" className="block text-xs font-bold text-gray-600 uppercase mb-1">
            {isAudio ? 'Minuti ascoltati' : 'Pagine lette'}
          </label>
          <input
            id="edit-session-amount"
            type="text"
            inputMode="decimal"
            value={amountStr}
            onChange={(e) => setAmountStr(sanitizeDecimalString(e.target.value))}
            className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        <div>
          <label htmlFor="edit-session-note" className="block text-xs font-bold text-gray-600 uppercase mb-1">
            Nota (facoltativa)
          </label>
          <input
            id="edit-session-note"
            type="text"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Es. Letto in treno"
            className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        {error && (
          <div role="alert" className="p-2.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
            {error}
          </div>
        )}
      </form>
    </BaseModal>
  );
};

export interface BookEditLogModalProps {
  log: BookLogDetailItem | null;
  onClose: () => void;
  isSaving: boolean;
  onSave: (logId: number, payload: BookLogUpdateRequest) => Promise<void>;
}

export const BookEditLogModal: React.FC<BookEditLogModalProps> = ({
  log,
  onClose,
  isSaving,
  onSave,
}) => {
  const [precision, setPrecision] = useState<BookDatePrecision>('day');
  const [finishedDate, setFinishedDate] = useState(getTodayRomeDateString());
  const [startedDate, setStartedDate] = useState('');
  const [finishedYearStr, setFinishedYearStr] = useState('');
  const [format, setFormat] = useState<BookFormat>('paper');
  const [stars, setStars] = useState(0);
  const [isFinishOpen, setIsFinishOpen] = useState(false);
  const [isStartOpen, setIsStartOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!log) return;
    const p: BookDatePrecision =
      log.finished_date_precision === 'year' || log.finished_date_precision === 'unknown'
        ? log.finished_date_precision
        : 'day';
    setPrecision(p);
    setFinishedDate(log.finished_rome_date || getTodayRomeDateString());
    setStartedDate(log.started_rome_date || '');
    setFinishedYearStr(log.finished_year ? String(log.finished_year) : String(new Date().getFullYear()));
    const fmt =
      log.reading_format === 'ebook' || log.reading_format === 'audiobook'
        ? log.reading_format
        : 'paper';
    setFormat(fmt);
    setStars(log.rating ? Math.round((log.rating / 2) * 2) / 2 : 0);
    setIsFinishOpen(false);
    setIsStartOpen(false);
    setError(null);
  }, [log]);

  if (!log) return null;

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
        setError('Inserisci un anno valido.');
        return;
      }
      parsedYear = y;
    }
    const payload: BookLogUpdateRequest = {
      finished_date_precision: precision,
      finished_rome_date: precision === 'day' ? finishedDate : null,
      finished_year: precision === 'year' ? parsedYear : null,
      started_rome_date: precision === 'day' && startedDate ? startedDate : null,
      reading_format: format,
      rating: stars > 0 ? Math.min(10, Math.max(1, stars * 2)) : null,
    };
    try {
      await onSave(log.id, payload);
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Impossibile salvare la lettura.');
    }
  };

  return (
    <BaseModal
      isOpen={Boolean(log)}
      onClose={onClose}
      title="Modifica lettura"
      maxWidthClass="max-w-md"
      zIndexClass="z-[10050]"
      formId="book-edit-log-form"
      confirmText={isSaving ? 'Salvataggio...' : 'Salva modifiche'}
      isLoading={isSaving}
    >
      <form id="book-edit-log-form" onSubmit={handleSubmit} className="space-y-4">
        <div className="grid grid-cols-3 gap-2">
          {(
            [
              { id: 'day', label: 'Data completa' },
              { id: 'year', label: 'Solo anno' },
              { id: 'unknown', label: 'Sconosciuta' },
            ] as ReadonlyArray<{ id: BookDatePrecision; label: string }>
          ).map((opt) => (
            <button
              key={opt.id}
              type="button"
              onClick={() => setPrecision(opt.id)}
              className={`py-2 px-2 rounded-xl border text-xs font-bold cursor-pointer ${
                precision === opt.id
                  ? 'border-blue-500 bg-blue-50 text-blue-700'
                  : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>

        {precision === 'day' && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-bold text-gray-600 uppercase mb-1">Data fine</label>
              <DatePicker
                value={finishedDate}
                onChange={setFinishedDate}
                isOpen={isFinishOpen}
                onClose={() => setIsFinishOpen(false)}
                onToggle={() => {
                  setIsStartOpen(false);
                  setIsFinishOpen((v) => !v);
                }}
                usePortal={true}
              />
            </div>
            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="block text-xs font-bold text-gray-500 uppercase">Inizio</label>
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
                onChange={setStartedDate}
                isOpen={isStartOpen}
                onClose={() => setIsStartOpen(false)}
                onToggle={() => {
                  setIsFinishOpen(false);
                  setIsStartOpen((v) => !v);
                }}
                placeholder="Non indicata"
                usePortal={true}
              />
            </div>
          </div>
        )}

        {precision === 'year' && (
          <div>
            <label htmlFor="edit-log-year" className="block text-xs font-bold text-gray-600 uppercase mb-1">
              Anno di lettura
            </label>
            <input
              id="edit-log-year"
              type="text"
              inputMode="decimal"
              value={finishedYearStr}
              onChange={(e) => setFinishedYearStr(sanitizeDecimalString(e.target.value))}
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
        )}

        <div>
          <label className="block text-xs font-bold text-gray-600 uppercase mb-1.5">Formato</label>
          <div className="grid grid-cols-3 gap-2">
            {BOOK_FORMAT_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() => setFormat(opt.value)}
                className={`py-2 px-2 rounded-xl border text-xs font-bold cursor-pointer ${
                  format === opt.value
                    ? 'border-blue-500 bg-blue-50 text-blue-700'
                    : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div>
          <div className="flex items-center justify-between mb-1">
            <label className="block text-xs font-bold text-gray-600 uppercase">Voto</label>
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
          <div role="alert" className="p-2.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
            {error}
          </div>
        )}
      </form>
    </BaseModal>
  );
};
