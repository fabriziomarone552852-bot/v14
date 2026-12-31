// src/components/trackers/books/detail/BookInlineNewEditionFields.tsx
// Campi compatti in-pagina per "La mia edizione non c'è" dentro "Personalizza edizione e saga".
// Obbligatorio solo il formato; resto facoltativo e precompilato dall'Opera dove possibile.
import React from 'react';
import { sanitizeDecimalString } from '@/utils/decimalUtils';
import { BOOK_FORMAT_OPTIONS, type BookBindingDetail } from '@/types/books';
import type { NewEditionDraftState } from './editionAndSagaSaveRunner';

export interface BookInlineNewEditionFieldsProps {
  draft: NewEditionDraftState;
  onChange: React.Dispatch<React.SetStateAction<NewEditionDraftState>>;
  disabled?: boolean;
}

export const BookInlineNewEditionFields: React.FC<BookInlineNewEditionFieldsProps> = ({
  draft,
  onChange,
  disabled = false,
}) => (
  <div className="p-3.5 rounded-xl bg-gray-50 border border-gray-200 space-y-3">
    <div>
      <span className="block text-[11px] font-bold uppercase text-gray-600 mb-1">Formato *</span>
      <div className="grid grid-cols-3 gap-2">
        {BOOK_FORMAT_OPTIONS.map((opt) => (
          <button
            key={opt.value}
            type="button"
            disabled={disabled}
            onClick={() => onChange((prev) => ({ ...prev, format: opt.value }))}
            className={`py-1.5 px-2 rounded-xl border text-xs font-bold cursor-pointer transition-all ${
              draft.format === opt.value
                ? 'border-blue-500 bg-blue-50 text-blue-700'
                : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-100'
            }`}
          >
            {opt.label}
          </button>
        ))}
      </div>
    </div>

    {draft.format === 'paper' && (
      <div className="flex items-center gap-2">
        <span className="text-[11px] font-bold text-gray-500 shrink-0">Rilegatura:</span>
        {(['', 'paperback', 'hardcover'] as ReadonlyArray<'' | BookBindingDetail>).map((b) => (
          <button
            key={b || 'none'}
            type="button"
            disabled={disabled}
            onClick={() => onChange((prev) => ({ ...prev, bindingDetail: b }))}
            className={`px-2.5 py-1 rounded-lg border text-[11px] font-semibold cursor-pointer ${
              draft.bindingDetail === b
                ? 'border-blue-500 bg-blue-50 text-blue-700'
                : 'border-gray-200 bg-white text-gray-600'
            }`}
          >
            {b === '' ? 'Non specificata' : b === 'paperback' ? 'Brossura' : 'Rigida'}
          </button>
        ))}
      </div>
    )}

    <div className="grid grid-cols-2 gap-2.5">
      <input
        type="text"
        value={draft.publisher}
        disabled={disabled}
        onChange={(e) => onChange((prev) => ({ ...prev, publisher: e.target.value }))}
        placeholder="Editore (facoltativo)"
        aria-label="Editore nuova edizione"
        className="px-2.5 py-1.5 rounded-xl border border-gray-300 bg-white text-xs text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
      />
      <div className="grid grid-cols-2 gap-2">
        <input
          type="text"
          inputMode="decimal"
          value={draft.publishedYearStr}
          disabled={disabled}
          onChange={(e) =>
            onChange((prev) => ({
              ...prev,
              publishedYearStr: sanitizeDecimalString(e.target.value),
            }))
          }
          placeholder="Anno"
          aria-label="Anno nuova edizione"
          className="px-2.5 py-1.5 rounded-xl border border-gray-300 bg-white text-xs text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <input
          type="text"
          value={draft.language}
          disabled={disabled}
          onChange={(e) => onChange((prev) => ({ ...prev, language: e.target.value }))}
          placeholder="Lingua (it)"
          aria-label="Lingua nuova edizione"
          className="px-2.5 py-1.5 rounded-xl border border-gray-300 bg-white text-xs text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      </div>
    </div>

    <div className="grid grid-cols-2 gap-2.5">
      {draft.format === 'audiobook' ? (
        <div className="grid grid-cols-2 gap-1.5">
          <input
            type="text"
            inputMode="decimal"
            value={draft.audioHoursStr}
            disabled={disabled}
            onChange={(e) =>
              onChange((prev) => ({
                ...prev,
                audioHoursStr: sanitizeDecimalString(e.target.value),
              }))
            }
            placeholder="Ore"
            aria-label="Ore durata audiolibro"
            className="px-2.5 py-1.5 rounded-xl border border-gray-300 bg-white text-xs text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          <input
            type="text"
            inputMode="decimal"
            value={draft.audioMinsStr}
            disabled={disabled}
            onChange={(e) =>
              onChange((prev) => ({
                ...prev,
                audioMinsStr: sanitizeDecimalString(e.target.value),
              }))
            }
            placeholder="Min"
            aria-label="Minuti durata audiolibro"
            className="px-2.5 py-1.5 rounded-xl border border-gray-300 bg-white text-xs text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
      ) : (
        <input
          type="text"
          inputMode="decimal"
          value={draft.pageCountStr}
          disabled={disabled}
          onChange={(e) =>
            onChange((prev) => ({
              ...prev,
              pageCountStr: sanitizeDecimalString(e.target.value),
            }))
          }
          placeholder="Pagine (facoltativo)"
          aria-label="Pagine nuova edizione"
          className="px-2.5 py-1.5 rounded-xl border border-gray-300 bg-white text-xs text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      )}
      <input
        type="text"
        value={draft.isbn13}
        disabled={disabled}
        onChange={(e) => onChange((prev) => ({ ...prev, isbn13: e.target.value }))}
        placeholder="ISBN-13 (facoltativo)"
        aria-label="ISBN-13 nuova edizione"
        className="px-2.5 py-1.5 rounded-xl border border-gray-300 bg-white text-xs font-mono text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
      />
    </div>
  </div>
);
