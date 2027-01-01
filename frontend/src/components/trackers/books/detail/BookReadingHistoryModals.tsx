// src/components/trackers/books/detail/BookReadingHistoryModals.tsx
// Modale compatto per modificare una sessione di lettura (Blocco 7B-3-BIS).
// Campi decimali universali (type="text" inputMode="decimal" + decimalUtils), zero alert/confirm nativi.
import React, { useEffect, useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import { parseDecimalValue, sanitizeDecimalString } from '@/utils/decimalUtils';
import { getTodayRomeDateString } from '@/utils/bookDisplayUtils';
import type {
  BookSessionPageItem,
  BookSessionUpdateRequest,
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
      setError(
        isAudio ? 'Inserisci un numero valido di minuti.' : 'Inserisci un numero valido di pagine.'
      );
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
