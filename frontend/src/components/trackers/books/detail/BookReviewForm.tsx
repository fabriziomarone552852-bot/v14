// src/components/trackers/books/detail/BookReviewForm.tsx
// Form modifica recensione Libro (allineato a MovieReviewForm):
// voto a mezze stelle, formato, visibilità, data, testo recensione, tag e note private (solo utente).
import React, { useState } from 'react';
import { Lock } from 'lucide-react';
import type { BookDatePrecision, BookFormat, BookReviewVisibility } from '@/types/books';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import {
  ReviewVisibilityIcon,
  type ReviewVisibilityType,
} from '@/components/trackers/shared/detail/ReviewVisibilityBadge';
import { DesktopTrackerReviewTagBar } from '@/components/trackers/shared/detail/DesktopTrackerReviewTagBar';

export interface BookReviewFormProps {
  onBack: () => void;
  precision: BookDatePrecision;
  reviewDate: string;
  setReviewDate: (d: string) => void;
  readingFormat: BookFormat;
  setReadingFormat: (f: BookFormat) => void;
  visibility: BookReviewVisibility;
  setVisibility: (v: BookReviewVisibility) => void;
  rating: number;
  setRating: (n: number) => void;
  review: string;
  setReview: (r: string) => void;
  privateNotes: string;
  setPrivateNotes: (r: string) => void;
  selectedTagIds: number[];
  onChangeTagIds: (ids: number[]) => void;
  isSaving?: boolean;
  onSave: () => void;
}

const VISIBILITY_OPTIONS: ReadonlyArray<{
  value: BookReviewVisibility;
  label: string;
}> = [
  { value: 'friends_only', label: 'Amici' },
  { value: 'public', label: 'Pubblica' },
  { value: 'private', label: 'Personale (Solo io)' },
];

export const BookReviewForm: React.FC<BookReviewFormProps> = ({
  onBack,
  precision,
  reviewDate,
  setReviewDate,
  readingFormat,
  setReadingFormat,
  visibility,
  setVisibility,
  rating,
  setRating,
  review,
  setReview,
  privateNotes,
  setPrivateNotes,
  selectedTagIds,
  onChangeTagIds,
  isSaving = false,
  onSave,
}) => {
  const [isVisibilityOpen, setIsVisibilityOpen] = useState(false);
  const [isDatePickerOpen, setIsDatePickerOpen] = useState(false);

  return (
    <div className="flex flex-col h-full w-full min-w-0 animate-fadeIn text-left">
      <div className="flex items-center justify-between pb-4 mb-4 border-b border-gray-200 shrink-0 gap-2 flex-wrap">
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
          <h2 className="text-lg font-bold text-gray-900">Modifica Recensione</h2>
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

          <div className="relative">
            <button
              type="button"
              onClick={() => setIsVisibilityOpen((prev) => !prev)}
              className="px-3 py-2 border border-gray-200 rounded-xl text-xs bg-white cursor-pointer flex items-center gap-2 hover:border-blue-500 transition-colors shadow-xs"
            >
              <ReviewVisibilityIcon visibility={visibility as ReviewVisibilityType} className="w-4 h-4" />
              <span className="font-semibold text-gray-700">
                {VISIBILITY_OPTIONS.find((o) => o.value === visibility)?.label ?? 'Amici'}
              </span>
            </button>
            {isVisibilityOpen && (
              <>
                <div className="fixed inset-0 z-40" onClick={() => setIsVisibilityOpen(false)} />
                <div className="absolute right-0 top-full mt-1 w-48 bg-white border border-gray-100 rounded-xl shadow-xl py-1 z-50">
                  {VISIBILITY_OPTIONS.map((opt) => (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => {
                        setVisibility(opt.value);
                        setIsVisibilityOpen(false);
                      }}
                      className={`w-full px-3 py-2 text-left text-xs font-semibold flex items-center gap-2 hover:bg-gray-50 cursor-pointer ${
                        visibility === opt.value ? 'text-blue-600 bg-blue-50/40' : 'text-gray-700'
                      }`}
                    >
                      <ReviewVisibilityIcon visibility={opt.value as ReviewVisibilityType} className="w-3.5 h-3.5" />
                      {opt.label}
                    </button>
                  ))}
                </div>
              </>
            )}
          </div>

          {precision === 'day' && (
            <div className="w-36">
              <DatePicker
                value={reviewDate}
                onChange={setReviewDate}
                isOpen={isDatePickerOpen}
                onClose={() => setIsDatePickerOpen(false)}
                onToggle={() => setIsDatePickerOpen((v) => !v)}
                usePortal={true}
              />
            </div>
          )}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto custom-scrollbar flex flex-col gap-4 pr-1">
        <div className="flex items-center justify-between bg-white border border-gray-200 rounded-2xl p-4">
          <div className="flex flex-col gap-1">
            <span className="text-xs font-bold text-gray-500 uppercase tracking-wider">Il tuo voto</span>
            <StarRating value={rating} onChange={setRating} size="lg" />
          </div>
          {rating > 0 && (
            <button
              type="button"
              onClick={() => setRating(0)}
              className="text-xs font-semibold text-gray-400 hover:text-red-500 cursor-pointer"
            >
              Rimuovi voto
            </button>
          )}
        </div>

        <div className="flex flex-col gap-1.5">
          <label htmlFor="book-review-text" className="text-xs font-bold text-gray-500 uppercase tracking-wider">
            Recensione
          </label>
          <textarea
            id="book-review-text"
            value={review}
            onChange={(e) => setReview(e.target.value)}
            rows={5}
            placeholder="Scrivi cosa ti ha colpito di questo libro..."
            className="w-full px-4 py-3 text-sm bg-white border border-gray-200 rounded-2xl focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 resize-none leading-relaxed"
          />
        </div>

        <DesktopTrackerReviewTagBar
          selectedTagIds={selectedTagIds}
          onChangeTagIds={onChangeTagIds}
        />

        {/* Note private: campo separato, facoltativo e discreto, visibile solo all'utente */}
        <div className="rounded-2xl border border-gray-200/90 bg-gray-50/70 p-3.5 flex flex-col gap-1.5">
          <label
            htmlFor="book-review-private-notes"
            className="flex items-center gap-1.5 text-xs font-bold text-gray-500"
          >
            <Lock className="w-3.5 h-3.5 text-gray-400" />
            Note private · Visibili solo a te
          </label>
          <textarea
            id="book-review-private-notes"
            value={privateNotes}
            onChange={(e) => setPrivateNotes(e.target.value)}
            rows={2}
            placeholder="Appunti personali su questa lettura (mai mostrati agli amici)..."
            className="w-full px-3 py-2 text-xs bg-white border border-gray-200 rounded-xl focus:outline-none focus:border-blue-400 resize-none"
          />
        </div>
      </div>

      <div className="pt-4 mt-4 border-t border-gray-200 flex justify-end gap-2 shrink-0">
        <button
          type="button"
          onClick={onBack}
          className="px-4 py-2 text-xs font-bold text-gray-600 hover:bg-gray-100 rounded-xl transition-colors cursor-pointer"
        >
          Annulla
        </button>
        <button
          type="button"
          disabled={isSaving}
          onClick={onSave}
          className="px-5 py-2 text-xs font-bold text-white bg-blue-600 hover:bg-blue-700 rounded-xl transition-colors cursor-pointer disabled:opacity-50"
        >
          {isSaving ? 'Salvataggio...' : 'Salva'}
        </button>
      </div>
    </div>
  );
};
