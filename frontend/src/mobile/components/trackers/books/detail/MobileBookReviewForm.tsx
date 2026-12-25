// src/mobile/components/trackers/books/detail/MobileBookReviewForm.tsx
import React, { useState } from 'react';
import { ArrowLeft, BookOpen, Calendar, Check, X } from 'lucide-react';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import { ReviewVisibilityIcon } from '@/components/trackers/shared/detail/ReviewVisibilityBadge';
import { SelectModalDialog } from '@/components/shared/form/SelectModalDialog';
import { MobileTrackerReviewTagBar } from '../../shared/detail/MobileTrackerReviewTagBar';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import {
  BOOK_FORMAT_OPTIONS,
  getBookFormatLabel,
  type BookReadingFormat,
} from '@/types/books';

export interface MobileBookReviewFormProps {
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

export const MobileBookReviewForm: React.FC<MobileBookReviewFormProps> = ({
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
  const [isDatePickerOpen, setIsDatePickerOpen] = useState(false);
  const [isPrivacyModalOpen, setIsPrivacyModalOpen] = useState(false);
  const [isFormatModalOpen, setIsFormatModalOpen] = useState(false);
  const formScroll = useFadeScrollbar();
  const textareaScroll = useFadeScrollbar();

  return (
    <div className="h-full w-full flex flex-col overflow-visible bg-gray-50 select-none">
      {/* 1. CORPO SUPERIORE SCORREVOLE */}
      <div
        onScroll={formScroll.handleScroll}
        className={`flex-1 min-h-0 overflow-y-auto px-4 pt-3 pb-2 flex flex-col gap-2.5 ${formScroll.scrollbarClass}`}
      >
        <div className="shrink-0 flex items-center gap-2 border-b border-gray-200/80 pb-2">
          <button
            type="button"
            onClick={onBack}
            className="p-1 -ml-1 text-gray-500 hover:text-gray-800 active:scale-90 transition-all cursor-pointer rounded-lg hover:bg-gray-100"
            title="Torna indietro"
            aria-label="Torna indietro"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <h2 className="text-sm font-extrabold text-gray-900">
            {editingLogId ? 'Modifica Recensione Libro' : 'Nuova Recensione Libro'}
          </h2>
        </div>

        <div className="shrink-0 flex flex-col items-center justify-center py-1 border-b border-gray-200/70">
          <span className="text-[10px] font-bold text-gray-400 uppercase tracking-wider mb-0.5">
            Il Tuo Voto
          </span>
          <StarRating
            value={rating}
            onChange={setRating}
            iconClassName="w-8 h-8"
            gapClassName="gap-2"
            hideNumber
          />
        </div>

        <textarea
          value={review}
          onChange={(e) => setReview(e.target.value)}
          onScroll={textareaScroll.handleScroll}
          placeholder="Cosa ne pensi di questo libro?"
          className={`w-full flex-1 min-h-[100px] p-3 bg-white border border-gray-200/90 rounded-2xl outline-none resize-none text-xs sm:text-sm text-gray-800 placeholder-gray-400 focus:border-blue-400 focus:ring-2 focus:ring-blue-100 transition-all leading-relaxed shadow-2xs overflow-y-auto ${textareaScroll.scrollbarClass}`}
        />
      </div>

      {/* 2. RIGO TAG FUORI DALLO SCROLL */}
      {selectedTagIds !== undefined && onChangeTagIds !== undefined && (
        <div className="shrink-0 px-3 bg-gray-50 border-t border-gray-200 relative z-30 overflow-visible">
          <MobileTrackerReviewTagBar
            selectedTagIds={selectedTagIds}
            onChangeTagIds={onChangeTagIds}
          />
        </div>
      )}

      {/* 3. CONTROLLI E TASTO SALVA */}
      <div className="shrink-0 px-4 pt-2 pb-2 bg-gray-50/95 backdrop-blur-xs border-t border-gray-200/80 flex flex-col gap-2">
        <div className="grid grid-cols-3 gap-2 w-full">
          {/* Colonna 1: Data */}
          <div className="relative w-full">
            <DatePicker
              value={reviewDate}
              onChange={setReviewDate}
              isOpen={isDatePickerOpen}
              onClose={() => setIsDatePickerOpen(false)}
              onToggle={() => setIsDatePickerOpen((v) => !v)}
              overlay={true}
              align="center"
              customTrigger={
                <button
                  type="button"
                  className="w-full h-10 px-1 border border-gray-200 bg-white rounded-xl text-xs font-semibold flex items-center justify-center gap-1.5 hover:border-gray-300 active:scale-95 transition-all shadow-2xs cursor-pointer select-none"
                  title="Data completamento"
                >
                  <Calendar className="w-3.5 h-3.5 text-gray-500 shrink-0" />
                  <span className={`truncate ${reviewDate ? 'text-gray-700' : 'text-gray-400 italic'}`}>
                    {reviewDate
                      ? new Date(`${reviewDate}T00:00:00`).toLocaleDateString('it-IT', {
                          day: 'numeric',
                          month: 'short',
                        })
                      : 'Senza data'}
                  </span>
                </button>
              }
            />
            {Boolean(reviewDate) && (
              <button
                type="button"
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  setReviewDate('');
                  setIsDatePickerOpen(false);
                }}
                className="absolute -top-2 -right-2 w-6 h-6 bg-gray-600 hover:bg-red-500 text-white rounded-full flex items-center justify-center shadow-xs transition-colors cursor-pointer z-20"
                title="Rimuovi data"
                aria-label="Rimuovi data"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          {/* Colonna 2: Formato */}
          <button
            type="button"
            onClick={() => setIsFormatModalOpen(true)}
            className="w-full h-10 px-1 border border-gray-200 bg-white rounded-xl text-xs text-gray-700 font-semibold flex items-center justify-center gap-1.5 hover:border-gray-300 active:scale-95 transition-all shadow-2xs cursor-pointer select-none truncate"
            title="Formato lettura"
          >
            <BookOpen className="w-3.5 h-3.5 text-gray-500 shrink-0" />
            <span className="truncate">
              {readingFormat ? getBookFormatLabel(readingFormat) : 'Formato'}
            </span>
          </button>

          {/* Colonna 3: Privacy */}
          <button
            type="button"
            onClick={() => setIsPrivacyModalOpen(true)}
            className="w-full h-10 px-1 border border-gray-200 bg-white rounded-xl text-xs text-gray-700 font-semibold flex items-center justify-center gap-1.5 hover:border-gray-300 active:scale-95 transition-all shadow-2xs cursor-pointer select-none truncate"
            title="Visibilità recensione"
          >
            <ReviewVisibilityIcon visibility={visibility} className="w-3.5 h-3.5 text-gray-500 shrink-0" />
            <span className="truncate">
              {visibility === 'private' && 'Solo io'}
              {visibility === 'friends_only' && 'Amici'}
              {visibility === 'public' && 'Pubblico'}
            </span>
          </button>
        </div>

        <button
          type="button"
          onClick={onSave}
          className="w-full h-10 bg-blue-600 hover:bg-blue-700 active:scale-95 text-white font-bold text-xs rounded-xl shadow-xs transition-all cursor-pointer flex items-center justify-center"
        >
          Salva Recensione
        </button>
      </div>

      {/* Modale Centrale Formato */}
      <SelectModalDialog
        isOpen={isFormatModalOpen}
        onClose={() => setIsFormatModalOpen(false)}
        title="Formato di lettura"
        maxWidthClass="max-w-xs"
        zIndex={10060}
      >
        <div className="space-y-1.5 py-1">
          {BOOK_FORMAT_OPTIONS.map((opt) => {
            const isSelected = readingFormat === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => {
                  setReadingFormat(isSelected ? '' : opt.value);
                  setIsFormatModalOpen(false);
                }}
                className={`w-full p-3 rounded-2xl flex items-center justify-between text-xs font-bold transition-all cursor-pointer ${
                  isSelected
                    ? 'bg-blue-600 text-white shadow-xs'
                    : 'bg-gray-50 hover:bg-gray-100 text-gray-700'
                }`}
              >
                <span>{opt.label}</span>
                {isSelected && <Check className="w-4 h-4 text-white shrink-0 stroke-[3]" />}
              </button>
            );
          })}
        </div>
      </SelectModalDialog>

      {/* Modale Centrale Privacy */}
      <SelectModalDialog
        isOpen={isPrivacyModalOpen}
        onClose={() => setIsPrivacyModalOpen(false)}
        title="Visibilità Recensione"
        maxWidthClass="max-w-xs"
        zIndex={10060}
      >
        <div className="space-y-1.5 py-1">
          {[
            { value: 'private', label: 'Solo io', desc: 'Visibile solo a te' },
            { value: 'friends_only', label: 'Amici', desc: 'Visibile solo ai tuoi amici' },
            { value: 'public', label: 'Pubblico', desc: 'Visibile a tutta la community' },
          ].map((opt) => {
            const isSelected = visibility === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => {
                  setVisibility(opt.value);
                  setIsPrivacyModalOpen(false);
                }}
                className={`w-full p-3 rounded-2xl flex items-center justify-between text-xs font-bold transition-all cursor-pointer ${
                  isSelected
                    ? 'bg-blue-600 text-white shadow-xs'
                    : 'bg-gray-50 hover:bg-gray-100 text-gray-700 active:scale-[0.99]'
                }`}
              >
                <div className="flex items-center gap-2.5">
                  <ReviewVisibilityIcon
                    visibility={opt.value}
                    className={`w-4 h-4 ${isSelected ? 'text-white' : 'text-gray-500'}`}
                  />
                  <div className="flex flex-col text-left">
                    <span>{opt.label}</span>
                    <span
                      className={`text-[10px] font-normal ${
                        isSelected ? 'text-blue-100' : 'text-gray-400'
                      }`}
                    >
                      {opt.desc}
                    </span>
                  </div>
                </div>
                {isSelected && <Check className="w-4 h-4 text-white shrink-0 stroke-[3]" />}
              </button>
            );
          })}
        </div>
      </SelectModalDialog>
    </div>
  );
};

export default MobileBookReviewForm;
