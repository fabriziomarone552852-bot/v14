// src/components/trackers/books/detail/BookReviewForm.tsx
// Form inline Nuova / Modifica Recensione allineato 1:1 a MovieReviewForm (Blocco 7B-4 Punto 4):
// - UNICA riga di testata identica ai Film: freccia indietro + titolo a sinistra;
//   Menu Edizione (possedute -> in lettura -> altra edizione), DatePicker con "X", Privacy a destra.
// - Nessuna seconda riga data, nessun campo Inizio/Anno/"Non ricordo il giorno", nessuna nota privata.
// - Letture già salvate con solo anno mostrano "Anno YYYY" e conservano l'anno se non toccate.
import React, { useState } from 'react';
import type {
  BookEditionDetailItem,
  BookFormat,
  BookOwnershipItem,
  BookReviewVisibility,
} from '@/types/books';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import {
  ReviewVisibilityIcon,
  type ReviewVisibilityType,
} from '@/components/trackers/shared/detail/ReviewVisibilityBadge';
import { DesktopTrackerReviewTagBar } from '@/components/trackers/shared/detail/DesktopTrackerReviewTagBar';
import { BookReviewEditionDropdown } from './BookReviewEditionDropdown';

export interface BookReviewFormProps {
  editingLogId: number | null;
  onBack: () => void;
  finishDate: string;
  setFinishDate: (d: string) => void;
  preservedYear?: number | null;
  editions?: ReadonlyArray<BookEditionDetailItem>;
  ownerships?: ReadonlyArray<BookOwnershipItem>;
  activeReadingEditionId?: number | null;
  selectedEditionId?: number | null;
  onSelectEdition?: (editionId: number | null, fallbackFormat?: BookFormat) => void;
  readingFormat: BookFormat;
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
  preservedYear = null,
  editions = [],
  ownerships = [],
  activeReadingEditionId = null,
  selectedEditionId = null,
  onSelectEdition,
  readingFormat,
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
  const [isEditionDropdownOpen, setIsEditionDropdownOpen] = useState(false);
  const [isVisibilityDropdownOpen, setIsVisibilityDropdownOpen] = useState(false);
  const [isDatePickerOpen, setIsDatePickerOpen] = useState(false);

  const dateDisplayLabel = finishDate
    ? new Date(`${finishDate}T00:00:00`).toLocaleDateString('it-IT')
    : preservedYear != null
    ? `Anno ${preservedYear}`
    : 'Senza data';

  const hasDateOrYear = Boolean(finishDate || preservedYear != null);

  return (
    <div className="flex flex-col h-full w-full min-w-0 animate-fadeIn text-left">
      {/* Header bar IDENTICA 1:1 a MovieReviewForm (unica riga, zero a-capo anche su Modifica Recensione) */}
      <div className="flex items-center justify-between pb-4 mb-4 border-b border-gray-200 shrink-0 gap-2">
        <div className="flex items-center gap-2.5 shrink-0">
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
          <h2 className="text-lg font-bold text-gray-900 whitespace-nowrap">
            {editingLogId ? 'Modifica Recensione' : 'Nuova Recensione'}
          </h2>
        </div>

        <div className="flex items-center gap-2 flex-nowrap justify-end min-w-0">
          {/* 1. Menu Edizione (al posto di Piattaforma nei Film) */}
          <BookReviewEditionDropdown
            isOpen={isEditionDropdownOpen}
            onToggle={() => {
              setIsEditionDropdownOpen((v) => !v);
              setIsVisibilityDropdownOpen(false);
            }}
            onClose={() => setIsEditionDropdownOpen(false)}
            editions={editions}
            ownerships={ownerships}
            activeReadingEditionId={activeReadingEditionId}
            selectedEditionId={selectedEditionId}
            readingFormat={readingFormat}
            onSelectEdition={onSelectEdition}
          />

          {/* 2. Date Picker (identico 1:1 a MovieReviewForm con X per togliere il giorno) */}
          <div className="flex items-center gap-1 shrink-0">
            <div className="relative">
              <DatePicker
                value={finishDate}
                onChange={setFinishDate}
                isOpen={isDatePickerOpen}
                onClose={() => setIsDatePickerOpen(false)}
                onToggle={() => setIsDatePickerOpen((v) => !v)}
                usePortal={true}
                customTrigger={
                  <div className="px-2.5 py-2 border border-gray-200 rounded-xl text-xs bg-white cursor-pointer flex justify-between items-center hover:border-blue-500 transition-colors shadow-xs select-none gap-1.5 whitespace-nowrap">
                    <svg className="w-4 h-4 text-gray-500 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth={2}
                        d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"
                      />
                    </svg>
                    <span
                      className={`text-xs ${
                        hasDateOrYear ? 'text-gray-700 font-semibold' : 'text-gray-400 italic'
                      }`}
                    >
                      {dateDisplayLabel}
                    </span>
                  </div>
                }
              />
            </div>
            {hasDateOrYear && (
              <button
                type="button"
                onClick={() => setFinishDate('')}
                className="p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-xl transition-colors cursor-pointer"
                title="Rimuovi data"
                aria-label="Rimuovi data"
              >
                <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            )}
          </div>

          {/* 3. Selettore Privacy (identico 1:1 a MovieReviewForm) */}
          <div className="relative shrink-0" style={{ width: '112px' }}>
            <button
              type="button"
              onClick={() => {
                setIsVisibilityDropdownOpen((prev) => !prev);
                setIsEditionDropdownOpen(false);
              }}
              className="w-full px-2.5 py-2 border border-gray-200 rounded-xl text-xs bg-white cursor-pointer flex justify-between items-center hover:border-blue-500 transition-colors shadow-xs select-none"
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

      {/* Review text input identico a MovieReviewForm */}
      <div className="flex flex-col flex-1 min-h-[180px] mb-2">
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
