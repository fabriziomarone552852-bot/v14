// src/components/trackers/books/detail/BookReviewForm.tsx
import React, { useState } from 'react';
import { BookOpen } from 'lucide-react';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import { ReviewVisibilityIcon } from '@/components/trackers/shared/detail/ReviewVisibilityBadge';
import { DesktopTrackerReviewTagBar } from '@/components/trackers/shared/detail/DesktopTrackerReviewTagBar';
import {
  BOOK_FORMAT_OPTIONS,
  getBookFormatLabel,
  type BookReadingFormat,
} from '@/types/books';

interface BookReviewFormProps {
  editingLogId: number | null;
  onBack: () => void;
  reviewDate: string;
  setReviewDate: (d: string) => void;
  visibility: string;
  setVisibility: (v: string) => void;
  readingFormat: BookReadingFormat | '';
  setReadingFormat: (f: BookReadingFormat | '') => void;
  review: string;
  setReview: (r: string) => void;
  rating: number;
  setRating: (n: number) => void;
  selectedTagIds?: number[];
  onChangeTagIds?: (ids: number[]) => void;
  onSave: () => void;
}

export const BookReviewForm: React.FC<BookReviewFormProps> = ({
  editingLogId,
  onBack,
  reviewDate,
  setReviewDate,
  visibility,
  setVisibility,
  readingFormat,
  setReadingFormat,
  review,
  setReview,
  rating,
  setRating,
  selectedTagIds,
  onChangeTagIds,
  onSave,
}) => {
  const [isVisibilityDropdownOpen, setIsVisibilityDropdownOpen] = useState(false);
  const [isFormatDropdownOpen, setIsFormatDropdownOpen] = useState(false);
  const [isDatePickerOpen, setIsDatePickerOpen] = useState(false);

  return (
    <div className="flex flex-col h-full w-full min-w-0 animate-fadeIn text-left">
      {/* Header bar identica a MovieReviewForm */}
      <div className="flex items-center justify-between pb-4 mb-4 border-b border-gray-200 shrink-0 gap-2">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onBack}
            className="p-2 bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-full transition-colors cursor-pointer"
            title="Torna indietro"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M10 19l-7-7m0 0l7-7m-7 7h18"
              />
            </svg>
          </button>
          <h2 className="text-lg font-bold text-gray-900">
            {editingLogId ? 'Modifica Recensione' : 'Nuova Recensione'}
          </h2>
        </div>

        <div className="flex items-center gap-2 flex-wrap justify-end">
          {/* Selettore Formato Lettura (4 formati) */}
          <div className="relative">
            <div
              onClick={() => {
                setIsFormatDropdownOpen((v) => !v);
                setIsVisibilityDropdownOpen(false);
              }}
              className="px-3 py-2 border border-gray-200 rounded-xl text-xs bg-white cursor-pointer flex items-center gap-2 hover:border-blue-500 transition-colors shadow-xs select-none min-w-[140px]"
            >
              <BookOpen className="w-4 h-4 text-gray-400 shrink-0" />
              <span
                className={`font-semibold truncate flex-1 ${
                  readingFormat ? 'text-gray-800' : 'text-gray-400'
                }`}
              >
                {readingFormat ? getBookFormatLabel(readingFormat) : 'Formato'}
              </span>
              {readingFormat ? (
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    setReadingFormat('');
                  }}
                  className="text-gray-300 hover:text-red-400 transition-colors text-base leading-none cursor-pointer"
                >
                  &#x2715;
                </button>
              ) : (
                <svg
                  className={`w-3.5 h-3.5 text-gray-400 transition-transform ${
                    isFormatDropdownOpen ? 'rotate-180' : ''
                  }`}
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                </svg>
              )}
            </div>

            {isFormatDropdownOpen && (
              <>
                <div className="fixed inset-0 z-40" onClick={() => setIsFormatDropdownOpen(false)} />
                <div className="absolute z-50 right-0 top-full w-44 bg-white border border-gray-100 rounded-xl shadow-xl py-1 mt-1 animate-fadeIn">
                  {BOOK_FORMAT_OPTIONS.map((opt) => (
                    <div
                      key={opt.value}
                      onClick={() => {
                        setReadingFormat(opt.value);
                        setIsFormatDropdownOpen(false);
                      }}
                      className={`px-3 py-2 text-xs hover:bg-gray-50 cursor-pointer flex items-center justify-between transition-colors ${
                        opt.value === readingFormat
                          ? 'bg-blue-50 text-blue-700 font-bold'
                          : 'text-gray-700'
                      }`}
                    >
                      <span>{opt.label}</span>
                      {opt.value === readingFormat && (
                        <svg className="w-3.5 h-3.5" fill="currentColor" viewBox="0 0 20 20">
                          <path
                            fillRule="evenodd"
                            d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                            clipRule="evenodd"
                          />
                        </svg>
                      )}
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>

          {/* Date Picker (svuotabile = Letto nel passato / Storico) */}
          <div className="flex items-center gap-1.5">
            <div className="relative">
              <DatePicker
                value={reviewDate}
                onChange={setReviewDate}
                isOpen={isDatePickerOpen}
                onClose={() => setIsDatePickerOpen(false)}
                onToggle={() => setIsDatePickerOpen((v) => !v)}
                usePortal={true}
                customTrigger={
                  <div
                    onClick={() => setIsDatePickerOpen((v) => !v)}
                    className="px-3 py-2 border border-gray-200 rounded-xl text-xs bg-white cursor-pointer flex justify-between items-center hover:border-blue-500 transition-colors shadow-xs select-none gap-2"
                  >
                    <div className="flex items-center gap-1.5">
                      <svg
                        className="w-4 h-4 text-gray-500 shrink-0"
                        fill="none"
                        stroke="currentColor"
                        viewBox="0 0 24 24"
                      >
                        <path
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          strokeWidth={2}
                          d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"
                        />
                      </svg>
                      <span
                        className={`text-xs ${
                          reviewDate ? 'text-gray-700 font-semibold' : 'text-gray-400 italic'
                        }`}
                      >
                        {reviewDate
                          ? new Date(`${reviewDate}T00:00:00`).toLocaleDateString('it-IT')
                          : 'Senza data'}
                      </span>
                    </div>
                  </div>
                }
              />
            </div>
            {Boolean(reviewDate) && (
              <button
                type="button"
                onClick={() => setReviewDate('')}
                className="p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-xl transition-colors cursor-pointer"
                title="Rimuovi data (inserimento storico)"
              >
                <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            )}
          </div>

          {/* Visibilità */}
          <div className="relative" style={{ width: '120px' }}>
            <div
              onClick={() => {
                setIsVisibilityDropdownOpen((v) => !v);
                setIsFormatDropdownOpen(false);
              }}
              className="w-full px-3 py-2 border border-gray-200 rounded-xl text-xs bg-white cursor-pointer flex justify-between items-center hover:border-blue-500 transition-colors shadow-xs select-none"
            >
              <div className="flex items-center gap-1.5">
                <span className="text-gray-500">
                  <ReviewVisibilityIcon visibility={visibility} className="w-3.5 h-3.5" />
                </span>
                <span className="text-gray-700 font-semibold text-xs">
                  {visibility === 'private' && 'Solo io'}
                  {visibility === 'friends_only' && 'Amici'}
                  {visibility === 'public' && 'Pubblico'}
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
            </div>

            {isVisibilityDropdownOpen && (
              <>
                <div
                  className="fixed inset-0 z-40"
                  onClick={() => setIsVisibilityDropdownOpen(false)}
                />
                <div className="absolute z-50 w-full bg-white border border-gray-100 rounded-xl shadow-xl py-1 mt-1 animate-fadeIn right-0 top-full">
                  {[
                    { value: 'private', label: 'Solo io' },
                    { value: 'friends_only', label: 'Amici' },
                    { value: 'public', label: 'Pubblico' },
                  ].map((opt) => (
                    <div
                      key={opt.value}
                      onClick={() => {
                        setVisibility(opt.value);
                        setIsVisibilityDropdownOpen(false);
                      }}
                      className="px-3 py-2 text-xs hover:bg-gray-50 cursor-pointer flex items-center gap-2 transition-colors"
                    >
                      <ReviewVisibilityIcon visibility={opt.value} className="w-3.5 h-3.5 text-gray-400" />
                      <span className="text-gray-700">{opt.label}</span>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
      </div>

      {/* Textarea Recensione */}
      <div className="flex flex-col flex-1 min-h-[180px] mb-2">
        <textarea
          value={review}
          onChange={(e) => setReview(e.target.value)}
          className="w-full h-full p-4 bg-gray-50 border border-gray-200 rounded-2xl focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 outline-none resize-none text-sm text-gray-800 transition-colors"
          placeholder="Cosa ne pensi di questo libro? Impressioni, passaggi preferiti o note sulla lettura..."
        />
      </div>

      {/* Barra Tag */}
      {selectedTagIds !== undefined && onChangeTagIds !== undefined && (
        <div className="w-full min-w-0 border-t border-gray-100 pt-1.5 pb-1 shrink-0">
          <DesktopTrackerReviewTagBar
            selectedTagIds={selectedTagIds}
            onChangeTagIds={onChangeTagIds}
          />
        </div>
      )}

      {/* Footer Rating + Salva */}
      <div className="flex items-center justify-between pt-3 border-t border-gray-100 shrink-0">
        <StarRating value={rating} onChange={setRating} hideNumber size="xl" />
        <button
          type="button"
          onClick={onSave}
          className="px-8 py-2.5 bg-blue-600 hover:bg-blue-700 text-white font-bold rounded-xl shadow-md transition-colors cursor-pointer"
        >
          Salva
        </button>
      </div>
    </div>
  );
};
