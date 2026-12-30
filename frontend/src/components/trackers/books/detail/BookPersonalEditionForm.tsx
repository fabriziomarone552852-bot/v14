// src/components/trackers/books/detail/BookPersonalEditionForm.tsx
// Sotto-form "Pagine e uscita" per BookEditionCustomizeModal (totale personale + uscita italiana personale).
import React, { useEffect, useState } from 'react';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import { parseDecimalValue, sanitizeDecimalString } from '@/utils/decimalUtils';
import type { BookTrackingDetailState, BookTrackingPatchRequest } from '@/types/books';

export interface BookPersonalEditionFormProps {
  workId: number;
  tracking: BookTrackingDetailState;
  isSaving: boolean;
  onCancel: () => void;
  onSavePersonal: (workId: number, payload: BookTrackingPatchRequest) => Promise<unknown>;
  onSaved: () => void;
  onError: (msg: string | null) => void;
  setSaving: (saving: boolean) => void;
}

export const BookPersonalEditionForm: React.FC<BookPersonalEditionFormProps> = ({
  workId,
  tracking,
  isSaving,
  onCancel,
  onSavePersonal,
  onSaved,
  onError,
  setSaving,
}) => {
  const [totalPagesStr, setTotalPagesStr] = useState('');
  const [totalMinutesStr, setTotalMinutesStr] = useState('');
  const [personalReleaseDate, setPersonalReleaseDate] = useState('');
  const [isReleasePickerOpen, setIsReleasePickerOpen] = useState(false);

  useEffect(() => {
    setTotalPagesStr(
      tracking.total_pages_override != null ? String(tracking.total_pages_override) : ''
    );
    setTotalMinutesStr(
      tracking.total_minutes_override != null ? String(tracking.total_minutes_override) : ''
    );
    setPersonalReleaseDate(tracking.personal_italy_release_date || '');
    setIsReleasePickerOpen(false);
  }, [tracking]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    onError(null);
    const pagesVal = totalPagesStr.trim() ? parseDecimalValue(totalPagesStr) : null;
    const minsVal = totalMinutesStr.trim() ? parseDecimalValue(totalMinutesStr) : null;
    if (totalPagesStr.trim() && (pagesVal === null || pagesVal <= 0)) {
      onError('Inserisci un totale pagine valido.');
      return;
    }
    if (totalMinutesStr.trim() && (minsVal === null || minsVal <= 0)) {
      onError('Inserisci una durata totale valida in minuti.');
      return;
    }
    setSaving(true);
    try {
      await onSavePersonal(workId, {
        total_pages_override: pagesVal != null ? Math.round(pagesVal) : null,
        total_minutes_override: minsVal != null ? Math.round(minsVal) : null,
        personal_italy_release_date: personalReleaseDate || null,
      });
      onSaved();
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : 'Impossibile salvare le personalizzazioni.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor="pers-pages" className="block text-xs font-bold text-gray-600 uppercase mb-1">
            Totale pagine personale
          </label>
          <input
            id="pers-pages"
            type="text"
            inputMode="decimal"
            value={totalPagesStr}
            onChange={(e) => setTotalPagesStr(sanitizeDecimalString(e.target.value))}
            placeholder="Usa valore edizione"
            className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm"
          />
        </div>
        <div>
          <label htmlFor="pers-mins" className="block text-xs font-bold text-gray-600 uppercase mb-1">
            Durata audio (minuti)
          </label>
          <input
            id="pers-mins"
            type="text"
            inputMode="decimal"
            value={totalMinutesStr}
            onChange={(e) => setTotalMinutesStr(sanitizeDecimalString(e.target.value))}
            placeholder="Usa valore edizione"
            className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm"
          />
        </div>
      </div>

      <div>
        <div className="flex items-center justify-between mb-1">
          <label className="block text-xs font-bold text-gray-600 uppercase">
            Uscita italiana personale
          </label>
          {personalReleaseDate && (
            <button
              type="button"
              onClick={() => setPersonalReleaseDate('')}
              className="text-[11px] font-semibold text-gray-400 hover:text-red-500 cursor-pointer"
            >
              Rimuovi
            </button>
          )}
        </div>
        <DatePicker
          value={personalReleaseDate}
          onChange={setPersonalReleaseDate}
          isOpen={isReleasePickerOpen}
          onClose={() => setIsReleasePickerOpen(false)}
          onToggle={() => setIsReleasePickerOpen((v) => !v)}
          placeholder="Non indicata"
          usePortal={true}
        />
      </div>

      <div className="flex justify-end gap-2 pt-2">
        <button
          type="button"
          onClick={onCancel}
          className="px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100 rounded-xl cursor-pointer"
        >
          Annulla
        </button>
        <button
          type="submit"
          disabled={isSaving}
          className="px-4 py-2 text-sm font-bold text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded-xl cursor-pointer"
        >
          Salva personalizzazioni
        </button>
      </div>
    </form>
  );
};
