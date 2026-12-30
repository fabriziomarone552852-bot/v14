// src/components/trackers/books/detail/BookAddEditionForm.tsx
// Sotto-form "Aggiungi edizione" per BookEditionCustomizeModal (Blocco 7B-1).
import React, { useState } from 'react';
import { Plus } from 'lucide-react';
import { parseDecimalValue, sanitizeDecimalString } from '@/utils/decimalUtils';
import {
  BOOK_FORMAT_OPTIONS,
  type BookBindingDetail,
  type BookEditionDetailItem,
  type BookFormat,
  type BookWorkEditionCreateRequest,
} from '@/types/books';

export interface BookAddEditionFormProps {
  workId: number;
  isSaving: boolean;
  onCancel: () => void;
  onSubmitEdition: (
    workId: number,
    payload: BookWorkEditionCreateRequest
  ) => Promise<BookEditionDetailItem>;
  onCreated: (created: BookEditionDetailItem) => void;
  onError: (msg: string | null) => void;
  setSaving: (saving: boolean) => void;
}

export const BookAddEditionForm: React.FC<BookAddEditionFormProps> = ({
  workId,
  isSaving,
  onCancel,
  onSubmitEdition,
  onCreated,
  onError,
  setSaving,
}) => {
  const [format, setFormat] = useState<BookFormat>('paper');
  const [binding, setBinding] = useState<BookBindingDetail | ''>('');
  const [publisher, setPublisher] = useState('');
  const [yearStr, setYearStr] = useState('');
  const [pagesStr, setPagesStr] = useState('');
  const [minutesStr, setMinutesStr] = useState('');
  const [language, setLanguage] = useState('it');
  const [isbn13, setIsbn13] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    onError(null);
    const parsedYear = yearStr.trim() ? parseDecimalValue(yearStr) : null;
    const parsedPages = pagesStr.trim() ? parseDecimalValue(pagesStr) : null;
    const parsedMins = minutesStr.trim() ? parseDecimalValue(minutesStr) : null;

    setSaving(true);
    try {
      const created = await onSubmitEdition(workId, {
        format,
        binding_detail: format === 'paper' && binding ? binding : null,
        publisher: publisher.trim() || null,
        published_year: parsedYear != null ? Math.round(parsedYear) : null,
        language: language.trim() || 'it',
        page_count: format !== 'audiobook' && parsedPages != null ? Math.round(parsedPages) : null,
        audio_duration_minutes:
          format === 'audiobook' && parsedMins != null ? Math.round(parsedMins) : null,
        isbn_13: isbn13.trim() || null,
      });
      setPublisher('');
      setYearStr('');
      setPagesStr('');
      setMinutesStr('');
      setIsbn13('');
      onCreated(created);
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Impossibile aggiungere l'edizione.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <div className="grid grid-cols-3 gap-2">
        {BOOK_FORMAT_OPTIONS.map((opt) => (
          <button
            key={opt.value}
            type="button"
            onClick={() => setFormat(opt.value)}
            className={`py-2 px-2 rounded-xl border text-xs font-bold cursor-pointer ${
              format === opt.value
                ? 'border-blue-500 bg-blue-50 text-blue-700'
                : 'border-gray-200 bg-white text-gray-600'
            }`}
          >
            {opt.label}
          </button>
        ))}
      </div>

      {format === 'paper' && (
        <div>
          <label className="block text-[11px] font-bold text-gray-500 uppercase mb-1">
            Rilegatura (facoltativa)
          </label>
          <div className="grid grid-cols-3 gap-2">
            {(
              [
                { id: '', label: 'Non indicata' },
                { id: 'paperback', label: 'Brossura' },
                { id: 'hardcover', label: 'Rigida' },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id || 'none'}
                type="button"
                onClick={() => setBinding(opt.id)}
                className={`py-1.5 px-2 rounded-xl border text-xs font-semibold cursor-pointer ${
                  binding === opt.id
                    ? 'border-blue-500 bg-blue-50 text-blue-700'
                    : 'border-gray-200 bg-white text-gray-600'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor="add-ed-pub" className="block text-[11px] font-bold text-gray-500 uppercase mb-1">
            Editore
          </label>
          <input
            id="add-ed-pub"
            type="text"
            value={publisher}
            onChange={(e) => setPublisher(e.target.value)}
            placeholder="Es. Bompiani"
            className="w-full px-3 py-2 border border-gray-300 rounded-xl text-xs"
          />
        </div>
        <div>
          <label htmlFor="add-ed-year" className="block text-[11px] font-bold text-gray-500 uppercase mb-1">
            Anno
          </label>
          <input
            id="add-ed-year"
            type="text"
            inputMode="decimal"
            value={yearStr}
            onChange={(e) => setYearStr(sanitizeDecimalString(e.target.value))}
            placeholder="Es. 2024"
            className="w-full px-3 py-2 border border-gray-300 rounded-xl text-xs"
          />
        </div>
        <div>
          <label htmlFor="add-ed-len" className="block text-[11px] font-bold text-gray-500 uppercase mb-1">
            {format === 'audiobook' ? 'Durata (minuti)' : 'Pagine'}
          </label>
          <input
            id="add-ed-len"
            type="text"
            inputMode="decimal"
            value={format === 'audiobook' ? minutesStr : pagesStr}
            onChange={(e) =>
              format === 'audiobook'
                ? setMinutesStr(sanitizeDecimalString(e.target.value))
                : setPagesStr(sanitizeDecimalString(e.target.value))
            }
            placeholder={format === 'audiobook' ? 'Es. 620' : 'Es. 420'}
            className="w-full px-3 py-2 border border-gray-300 rounded-xl text-xs"
          />
        </div>
        <div>
          <label htmlFor="add-ed-lang" className="block text-[11px] font-bold text-gray-500 uppercase mb-1">
            Lingua
          </label>
          <input
            id="add-ed-lang"
            type="text"
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            placeholder="it"
            className="w-full px-3 py-2 border border-gray-300 rounded-xl text-xs"
          />
        </div>
      </div>

      <div>
        <label htmlFor="add-ed-isbn" className="block text-[11px] font-bold text-gray-500 uppercase mb-1">
          ISBN-13 (facoltativo)
        </label>
        <input
          id="add-ed-isbn"
          type="text"
          value={isbn13}
          onChange={(e) => setIsbn13(e.target.value)}
          placeholder="978-..."
          className="w-full px-3 py-2 border border-gray-300 rounded-xl text-xs font-mono"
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
          className="inline-flex items-center gap-1.5 px-4 py-2 text-sm font-bold text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded-xl cursor-pointer"
        >
          <Plus className="w-4 h-4" />
          Aggiungi edizione
        </button>
      </div>
    </form>
  );
};
