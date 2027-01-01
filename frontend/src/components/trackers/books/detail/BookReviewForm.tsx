// src/components/trackers/books/detail/BookReviewForm.tsx
// Form inline Nuova / Modifica Recensione (e registrazione lettura / storico) allineato 1:1 a MovieReviewForm:
// - Stessa disposizione di Film: header con freccia indietro, formato, visibilità; riga data semplificata
//   (Data fine + Inizio facoltativo, oppure "Non ricordo il giorno" -> Anno facoltativo); textarea, tag, stelle e Salva.
// - Nessuna scritta "Data completa", "Solo anno" o "Data sconosciuta", nessuna nota privata.
import React, { useState } from 'react';
import type { BookFormat, BookReviewVisibility } from '@/types/books';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import {
  ReviewVisibilityIcon,
  type ReviewVisibilityType,
} from '@/components/trackers/shared/detail/ReviewVisibilityBadge';
import { DesktopTrackerReviewTagBar } from '@/components/trackers/shared/detail/DesktopTrackerReviewTagBar';
import { sanitizeDecimalString } from '@/utils/decimalUtils';

export interface BookReviewFormProps {
  editingLogId: number | null;
  onBack: () => void;
  finishDate: string;
  setFinishDate: (d: string) => void;
  startDate: string;
  setStartDate: (d: string) => void;
  dontRememberDay: boolean;
  setDontRememberDay: (v: boolean) => void;
  yearStr: string;
  setYearStr: (y: string) => void;
  readingFormat: BookFormat;
  setReadingFormat: (f: BookFormat) => void;
  visibility: BookReviewVisibility;
  setVisibility: (v: BookReviewVisibility) => void;
  rating: number;
  setRating: (n: number) => void;
  review: string;
  setReview: (r: string) => void;
  selectedTagIds: number[];
  onChangeTagIds: (ids: number[]) => void;
  formError?: string | null;
  isSaving?: boolean;
  onSave: () => void;
}

const VISIBILITY_OPTIONS: ReadonlyArray<{
  value: BookReviewVisibility;
  label: string;
}> = [
  { value: 'private', label: 'Solo io' },
  { value: 'friends_only', label: 'Amici' },
  { value: 'public', label: 'Pubblico' },
];

export const BookReviewForm: React.FC<BookReviewFormProps> = ({
  editingLogId,
  onBack,
  finishDate,
  setFinishDate,
  startDate,
  setStartDate,
  dontRememberDay,
  setDontRememberDay,
  yearStr,
  setYearStr,
  readingFormat,
  setReadingFormat,
  visibility,
  setVisibility,
  rating,
  setRating,
  review,
  setReview,
  selectedTagIds,
  onChangeTagIds,
  formError = null,
  isSaving = false,
  onSave,
}) => {
  const [isVisibilityDropdownOpen, setIsVisibilityDropdownOpen] = useState(false);
  const [isFinishPickerOpen, setIsFinishPickerOpen] = useState(false);
  const [isStartPickerOpen, setIsStartPickerOpen] = useState(false);

  const formatDateDisplay = (iso: string, fallback: string) =>
    iso ? new Date(`${iso}T00:00:00`).toLocaleDateString('it-IT') : fallback;

  return (
    <div className="flex flex-col h-full w-full min-w-0 animate-fadeIn text-left">
      {/* Header bar identica a MovieReviewForm */}
      <div className="flex items-center justify-between pb-3 mb-3 border-b border-gray-200 shrink-0 gap-2 flex-wrap">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onBack}
            className="p-2 bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-full transition-colors cursor-pointer"
            title="Torna indietro"
            aria-label="Torna indietro"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 19l-7-7m0 0l7-7m-7 7h18" />
            </svg>
          </button>
          <h2 className="text-lg font-bold text-gray-900">
            {editingLogId ? 'Modifica Recensione' : 'Nuova Recensione'}
          </h2>
        </div>

        <div className="flex items-center gap-2 flex-wrap justify-end">
          <select
            aria-label="Formato di lettura"
            value={readingFormat}
            onChange={(e) => setReadingFormat(e.target.value as BookFormat)}
            className="px-3 py-2 border border-gray-200 rounded-xl text-xs font-semibold text-gray-700 bg-white hover:border-blue-500 transition-colors cursor-pointer shadow-xs"
          >
            <option value="paper">Carta</option>
            <option value="ebook">eBook</option>
            <option value="audiobook">Audiolibro</option>
          </select>

          <div className="relative" style={{ width: '120px' }}>
            <button
              type="button"
              onClick={() => setIsVisibilityDropdownOpen((prev) => !prev)}
              className="w-full px-3 py-2 border border-gray-200 rounded-xl text-xs bg-white cursor-pointer flex justify-between items-center hover:border-blue-500 transition-colors shadow-xs select-none"
            >
              <div className="flex items-center gap-1.5">
                <span className="text-gray-500">
                  <ReviewVisibilityIcon
                    visibility={visibility as ReviewVisibilityType}
                    className="w-3.5 h-3.5"
                  />
                </span>
                <span className="text-gray-700 font-semibold text-xs">
                  {VISIBILITY_OPTIONS.find((o) => o.value === visibility)?.label ?? 'Amici'}
                </span>
              </div>
              <svg
                className={`w-3.5 h-3.5 text-gray-400 transition-transform ${
                  isVisibilityDropdownOpen ? 'rotate-180' : ''
                }`}
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
              </svg>
            </button>

            {isVisibilityDropdownOpen && (
              <>
                <div
                  className="fixed inset-0 z-40"
                  onClick={() => setIsVisibilityDropdownOpen(false)}
                />
                <div className="absolute z-50 w-full bg-white border border-gray-100 rounded-xl shadow-xl py-1 mt-1 animate-fadeIn right-0 top-full">
                  {VISIBILITY_OPTIONS.map((opt) => (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => {
                        setVisibility(opt.value);
                        setIsVisibilityDropdownOpen(false);
                      }}
                      className="w-full px-3 py-2 text-xs hover:bg-gray-50 cursor-pointer flex items-center gap-2 transition-colors text-left"
                    >
                      <ReviewVisibilityIcon
                        visibility={opt.value as ReviewVisibilityType}
                        className="w-3.5 h-3.5 text-gray-400"
                      />
                      <span className="text-gray-700">{opt.label}</span>
                    </button>
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
      </div>

      {/* Date semplificate: Data fine + Inizio facoltativo, oppure "Non ricordo il giorno" -> solo Anno facoltativo */}
      <div className="flex flex-col gap-2 pb-3 mb-3 border-b border-gray-100 shrink-0">
        {!dontRememberDay ? (
          <div className="flex items-center gap-3 flex-wrap">
            <div className="flex items-center gap-1.5">
              <span className="text-xs font-semibold text-gray-500">Fine:</span>
              <DatePicker
                value={finishDate}
                onChange={setFinishDate}
                isOpen={isFinishPickerOpen}
                onClose={() => setIsFinishPickerOpen(false)}
                onToggle={() => {
                  setIsStartPickerOpen(false);
                  setIsFinishPickerOpen((v) => !v);
                }}
                usePortal={true}
                customTrigger={
                  <div
                    onClick={() => {
                      setIsStartPickerOpen(false);
                      setIsFinishPickerOpen((v) => !v);
                    }}
                    className="px-3 py-1.5 border border-gray-200 rounded-xl text-xs bg-white cursor-pointer flex items-center gap-1.5 hover:border-blue-500 transition-colors shadow-xs select-none"
                  >
                    <svg className="w-3.5 h-3.5 text-gray-500 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
                    </svg>
                    <span className="text-xs text-gray-700 font-semibold">
                      {formatDateDisplay(finishDate, 'Oggi')}
                    </span>
                  </div>
                }
              />
            </div>

            <div className="flex items-center gap-1.5">
              <span className="text-xs font-semibold text-gray-500">Inizio (facoltativo):</span>
              <DatePicker
                value={startDate}
                onChange={setStartDate}
                isOpen={isStartPickerOpen}
                onClose={() => setIsStartPickerOpen(false)}
                onToggle={() => {
                  setIsFinishPickerOpen(false);
                  setIsStartPickerOpen((v) => !v);
                }}
                usePortal={true}
                customTrigger={
                  <div
                    onClick={() => {
                      setIsFinishPickerOpen(false);
                      setIsStartPickerOpen((v) => !v);
                    }}
                    className="px-3 py-1.5 border border-gray-200 rounded-xl text-xs bg-white cursor-pointer flex items-center gap-1.5 hover:border-blue-500 transition-colors shadow-xs select-none"
                  >
                    <svg className="w-3.5 h-3.5 text-gray-500 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
                    </svg>
                    <span className={`text-xs ${startDate ? 'text-gray-700 font-semibold' : 'text-gray-400 italic'}`}>
                      {formatDateDisplay(startDate, 'Non indicata')}
                    </span>
                  </div>
                }
              />
              {Boolean(startDate) && (
                <button
                  type="button"
                  onClick={() => setStartDate('')}
                  className="p-1 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-lg transition-colors cursor-pointer"
                  title="Rimuovi data di inizio"
                  aria-label="Rimuovi data di inizio"
                >
                  <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              )}
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-2">
            <label htmlFor="book-review-year" className="text-xs font-semibold text-gray-600">
              Anno (facoltativo):
            </label>
            <input
              id="book-review-year"
              type="text"
              inputMode="decimal"
              value={yearStr}
              onChange={(e) => setYearStr(sanitizeDecimalString(e.target.value).replace(/[.,]/g, '').slice(0, 4))}
              placeholder="Es. 2024"
              className="w-28 px-3 py-1.5 border border-gray-200 rounded-xl text-xs bg-white text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
            />
          </div>
        )}

        <label className="inline-flex items-center gap-2 text-xs font-medium text-gray-600 cursor-pointer select-none self-start">
          <input
            type="checkbox"
            checked={dontRememberDay}
            onChange={(e) => setDontRememberDay(e.target.checked)}
            className="rounded border-gray-300 text-blue-600 focus:ring-blue-500 cursor-pointer"
          />
          <span>Non ricordo il giorno</span>
        </label>
      </div>

      {/* Review text input identico a MovieReviewForm */}
      <div className="flex flex-col flex-1 min-h-[150px] mb-2">
        <textarea
          aria-label="Testo recensione"
          value={review}
          onChange={(e) => setReview(e.target.value)}
          className="w-full h-full p-4 bg-gray-50 border border-gray-200 rounded-2xl focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 outline-none resize-none text-sm text-gray-800 transition-colors"
          placeholder="Cosa ne pensi di questo libro? Impressioni, commenti o note sulla lettura..."
        />
      </div>

      {formError && (
        <div
          role="alert"
          className="mb-2 px-3 py-2 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 font-medium shrink-0"
        >
          {formError}
        </div>
      )}

      {/* Barra Tag sopra al rating e al tasto Salva, identica a MovieReviewForm */}
      <div className="w-full min-w-0 border-t border-gray-100 pt-1.5 pb-1 shrink-0">
        <DesktopTrackerReviewTagBar
          selectedTagIds={selectedTagIds}
          onChangeTagIds={onChangeTagIds}
        />
      </div>

      {/* Footer bar con Rating a Stelle e Tasto Salva, identico a MovieReviewForm */}
      <div className="flex items-center justify-between pt-3 border-t border-gray-100 shrink-0">
        <div className="flex items-center gap-2">
          <StarRating value={rating} onChange={setRating} hideNumber size="xl" />
          {rating > 0 && (
            <button
              type="button"
              onClick={() => setRating(0)}
              className="text-xs font-semibold text-gray-400 hover:text-red-500 cursor-pointer"
              title="Rimuovi voto"
            >
              ✕
            </button>
          )}
        </div>

        <button
          type="button"
          disabled={isSaving}
          onClick={onSave}
          className="px-8 py-2.5 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white font-bold rounded-xl shadow-md transition-colors cursor-pointer"
        >
          {isSaving ? 'Salvataggio...' : 'Salva'}
        </button>
      </div>
    </div>
  );
};
