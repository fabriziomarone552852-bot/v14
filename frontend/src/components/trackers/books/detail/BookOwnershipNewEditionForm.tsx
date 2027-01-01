// src/components/trackers/books/detail/BookOwnershipNewEditionForm.tsx
// Sotto-form compatto "La mia edizione non c'è" riutilizzabile dentro "Le mie edizioni" (stessi campi già esistenti).
import React, { useState } from 'react';
import {
  BOOK_FORMAT_OPTIONS,
  type BookBindingDetail,
  type BookFormat,
  type BookWorkEditionCreateRequest,
} from '@/types/books';
import { parseDecimalValue, sanitizeDecimalString } from '@/utils/decimalUtils';

export interface BookOwnershipNewEditionFormProps {
  defaultTitle: string;
  isSubmitting: boolean;
  onCancel: () => void;
  onSubmitNewEdition: (payload: BookWorkEditionCreateRequest, copies: number) => Promise<void>;
}

export const BookOwnershipNewEditionForm: React.FC<BookOwnershipNewEditionFormProps> = ({
  defaultTitle,
  isSubmitting,
  onCancel,
  onSubmitNewEdition,
}) => {
  const [format, setFormat] = useState<BookFormat>('paper');
  const [bindingDetail, setBindingDetail] = useState<BookBindingDetail | ''>('');
  const [publisher, setPublisher] = useState('');
  const [yearStr, setYearStr] = useState('');
  const [language, setLanguage] = useState('it');
  const [lengthStr, setLengthStr] = useState('');
  const [isbn13, setIsbn13] = useState('');
  const [copiesStr, setCopiesStr] = useState('1');
  const [localError, setLocalError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocalError(null);
    const parsedYear = yearStr.trim() ? parseDecimalValue(yearStr.trim()) : null;
    const parsedLen = lengthStr.trim() ? parseDecimalValue(lengthStr.trim()) : null;
    const parsedCopies = parseDecimalValue(copiesStr.trim());
    const copies = parsedCopies !== null && Number.isFinite(parsedCopies) ? Math.max(1, Math.min(99, Math.round(parsedCopies))) : 1;

    if (parsedYear !== null && (!Number.isInteger(parsedYear) || parsedYear < 1000 || parsedYear > 2100)) {
      setLocalError('Inserisci un anno valido.');
      return;
    }

    const payload: BookWorkEditionCreateRequest = {
      title: defaultTitle,
      format,
      binding_detail: format === 'paper' && bindingDetail ? bindingDetail : null,
      publisher: publisher.trim() || null,
      published_year: parsedYear !== null ? Math.round(parsedYear) : null,
      language: language.trim().toLowerCase() || 'it',
      page_count: format !== 'audiobook' && parsedLen && parsedLen > 0 ? Math.round(parsedLen) : null,
      audio_duration_minutes: format === 'audiobook' && parsedLen && parsedLen > 0 ? Math.round(parsedLen) : null,
      isbn_13: isbn13.trim() || null,
    };

    try {
      await onSubmitNewEdition(payload, copies);
    } catch (err: unknown) {
      setLocalError(err instanceof Error ? err.message : "Impossibile aggiungere l'edizione.");
    }
  };

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="rounded-xl border border-blue-200 bg-blue-50/40 p-3.5 space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-xs font-extrabold text-gray-800">Nuova edizione</span>
        <button
          type="button"
          onClick={onCancel}
          className="text-xs font-semibold text-gray-500 hover:text-gray-800 cursor-pointer"
        >
          Annulla
        </button>
      </div>

      <div className="grid grid-cols-2 gap-2.5">
        <div>
          <label className="block text-[11px] font-bold text-gray-600 mb-1">Formato</label>
          <select
            value={format}
            onChange={(e) => setFormat(e.target.value as BookFormat)}
            className="w-full px-2.5 py-1.5 text-xs bg-white border border-gray-300 rounded-lg font-semibold text-gray-800"
          >
            {BOOK_FORMAT_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>{opt.label}</option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-[11px] font-bold text-gray-600 mb-1">Copie</label>
          <input
            type="text"
            inputMode="decimal"
            value={copiesStr}
            onChange={(e) => setCopiesStr(sanitizeDecimalString(e.target.value).replace(/[.,]/g, '').slice(0, 2))}
            className="w-full px-2.5 py-1.5 text-xs bg-white border border-gray-300 rounded-lg font-bold text-gray-800"
          />
        </div>

        <div>
          <label className="block text-[11px] font-bold text-gray-600 mb-1">Editore</label>
          <input
            type="text"
            value={publisher}
            onChange={(e) => setPublisher(e.target.value)}
            placeholder="Es. Salani"
            className="w-full px-2.5 py-1.5 text-xs bg-white border border-gray-300 rounded-lg text-gray-800"
          />
        </div>

        <div>
          <label className="block text-[11px] font-bold text-gray-600 mb-1">Anno</label>
          <input
            type="text"
            inputMode="decimal"
            value={yearStr}
            onChange={(e) => setYearStr(sanitizeDecimalString(e.target.value).replace(/[.,]/g, '').slice(0, 4))}
            placeholder="Es. 1998"
            className="w-full px-2.5 py-1.5 text-xs bg-white border border-gray-300 rounded-lg text-gray-800"
          />
        </div>

        <div>
          <label className="block text-[11px] font-bold text-gray-600 mb-1">
            {format === 'audiobook' ? 'Durata (minuti)' : 'Pagine'}
          </label>
          <input
            type="text"
            inputMode="decimal"
            value={lengthStr}
            onChange={(e) => setLengthStr(sanitizeDecimalString(e.target.value).replace(/[.,]/g, '').slice(0, 5))}
            placeholder={format === 'audiobook' ? 'Es. 540' : 'Es. 320'}
            className="w-full px-2.5 py-1.5 text-xs bg-white border border-gray-300 rounded-lg text-gray-800"
          />
        </div>

        <div>
          <label className="block text-[11px] font-bold text-gray-600 mb-1">ISBN</label>
          <input
            type="text"
            value={isbn13}
            onChange={(e) => setIsbn13(e.target.value)}
            placeholder="Facoltativo"
            className="w-full px-2.5 py-1.5 text-xs bg-white border border-gray-300 rounded-lg text-gray-800 font-mono"
          />
        </div>

        <div>
          <label className="block text-[11px] font-bold text-gray-600 mb-1">Lingua</label>
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            className="w-full px-2.5 py-1.5 text-xs bg-white border border-gray-300 rounded-lg text-gray-800"
          >
            <option value="it">Italiano</option>
            <option value="en">Inglese</option>
            <option value="fr">Francese</option>
            <option value="es">Spagnolo</option>
            <option value="de">Tedesco</option>
          </select>
        </div>

        {format === 'paper' && (
          <div>
            <label className="block text-[11px] font-bold text-gray-600 mb-1">Rilegatura</label>
            <select
              value={bindingDetail}
              onChange={(e) => setBindingDetail(e.target.value as BookBindingDetail | '')}
              className="w-full px-2.5 py-1.5 text-xs bg-white border border-gray-300 rounded-lg text-gray-800"
            >
              <option value="">Non indicata</option>
              <option value="paperback">Brossura</option>
              <option value="hardcover">Copertina rigida</option>
            </select>
          </div>
        )}
      </div>

      {localError && (
        <p role="alert" className="text-xs text-red-700 font-medium">{localError}</p>
      )}

      <div className="flex justify-end">
        <button
          type="submit"
          disabled={isSubmitting}
          className="px-3.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-bold cursor-pointer"
        >
          {isSubmitting ? 'Salvataggio...' : 'Aggiungi ai posseduti'}
        </button>
      </div>
    </form>
  );
};
