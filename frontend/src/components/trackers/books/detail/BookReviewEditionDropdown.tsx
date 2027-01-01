// src/components/trackers/books/detail/BookReviewEditionDropdown.tsx
// Menu compatto "Edizione" nella testata di BookReviewForm (identico per stile a "Piattaforma" dei Film):
// mostra prima le edizioni possedute, poi l'edizione in lettura, poi le altre edizioni e "Altra edizione".
import React, { useMemo, useState } from 'react';
import { BookOpen } from 'lucide-react';
import {
  BOOK_FORMAT_OPTIONS,
  getBookFormatLabel,
  type BookEditionDetailItem,
  type BookFormat,
  type BookOwnershipItem,
} from '@/types/books';
import {
  buildBookReviewEditionOptions,
  formatBookEditionShortLabel,
} from '@/utils/bookEditionLabelUtils';

export interface BookReviewEditionDropdownProps {
  isOpen: boolean;
  onToggle: () => void;
  onClose: () => void;
  editions: ReadonlyArray<BookEditionDetailItem>;
  ownerships: ReadonlyArray<BookOwnershipItem>;
  activeReadingEditionId: number | null;
  selectedEditionId: number | null;
  readingFormat: BookFormat;
  onSelectEdition?: (editionId: number | null, fallbackFormat?: BookFormat) => void;
}

export const BookReviewEditionDropdown: React.FC<BookReviewEditionDropdownProps> = ({
  isOpen,
  onToggle,
  onClose,
  editions,
  ownerships,
  activeReadingEditionId,
  selectedEditionId,
  readingFormat,
  onSelectEdition,
}) => {
  const [showOtherFormatList, setShowOtherFormatList] = useState(false);

  const editionOptions = useMemo(
    () => buildBookReviewEditionOptions(editions, ownerships, activeReadingEditionId),
    [editions, ownerships, activeReadingEditionId]
  );

  const selectedEditionObj = useMemo(
    () => (selectedEditionId != null ? editions.find((e) => e.id === selectedEditionId) ?? null : null),
    [editions, selectedEditionId]
  );

  const triggerLabel = selectedEditionObj
    ? formatBookEditionShortLabel(selectedEditionObj)
    : getBookFormatLabel(readingFormat);

  return (
    <div className="relative">
      <button
        type="button"
        aria-label="Edizione letta"
        onClick={() => {
          onToggle();
          setShowOtherFormatList(false);
        }}
        className="px-2.5 py-2 border border-gray-200 rounded-xl text-xs bg-white cursor-pointer flex items-center gap-1.5 hover:border-blue-500 transition-colors shadow-xs select-none min-w-[130px] max-w-[180px]"
        title={triggerLabel}
      >
        <BookOpen className="w-4 h-4 text-gray-400 shrink-0" />
        <span className="font-semibold text-gray-800 truncate flex-1 text-left">
          {triggerLabel}
        </span>
        <svg
          className={`w-3.5 h-3.5 text-gray-400 shrink-0 transition-transform ${
            isOpen ? 'rotate-180' : ''
          }`}
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {isOpen && (
        <>
          <div
            className="fixed inset-0 z-40"
            onClick={() => {
              onClose();
              setShowOtherFormatList(false);
            }}
          />
          <div
            className="absolute z-50 right-0 top-full bg-white border border-gray-100 rounded-xl shadow-xl py-1 mt-1 animate-fadeIn max-h-60 overflow-y-auto custom-scrollbar"
            style={{ minWidth: '280px' }}
          >
            {editionOptions.map((opt) => {
              const isSelected = selectedEditionId === opt.edition.id;
              return (
                <button
                  key={opt.edition.id}
                  type="button"
                  onClick={() => {
                    onSelectEdition?.(opt.edition.id);
                    onClose();
                  }}
                  className={`w-full px-3 py-2 text-xs hover:bg-gray-50 cursor-pointer flex items-center justify-between gap-2 transition-colors text-left ${
                    isSelected ? 'bg-blue-50 text-blue-700 font-bold' : 'text-gray-700'
                  }`}
                >
                  <span className="truncate">{opt.label}</span>
                  <span className="flex items-center gap-1 shrink-0">
                    {opt.isOwned && (
                      <span className="px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 text-[10px] font-bold">
                        Posseduta
                      </span>
                    )}
                    {opt.isReading && (
                      <span className="px-1.5 py-0.5 rounded bg-blue-100 text-blue-700 text-[10px] font-bold">
                        In lettura
                      </span>
                    )}
                  </span>
                </button>
              );
            })}

            <div className="border-t border-gray-100 mt-1 pt-1">
              <button
                type="button"
                onClick={() => setShowOtherFormatList((v) => !v)}
                className="w-full px-3 py-2 text-xs font-semibold text-gray-600 hover:bg-gray-50 cursor-pointer flex items-center justify-between text-left"
              >
                <span>Altra edizione</span>
                <svg
                  className={`w-3.5 h-3.5 text-gray-400 transition-transform ${
                    showOtherFormatList ? 'rotate-180' : ''
                  }`}
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                </svg>
              </button>
              {showOtherFormatList &&
                BOOK_FORMAT_OPTIONS.map((fmtOpt) => {
                  const isSel = selectedEditionId == null && readingFormat === fmtOpt.value;
                  return (
                    <button
                      key={fmtOpt.value}
                      type="button"
                      onClick={() => {
                        onSelectEdition?.(null, fmtOpt.value);
                        onClose();
                        setShowOtherFormatList(false);
                      }}
                      className={`w-full pl-6 pr-3 py-1.5 text-xs hover:bg-gray-50 cursor-pointer text-left ${
                        isSel ? 'bg-blue-50 text-blue-700 font-bold' : 'text-gray-600'
                      }`}
                    >
                      {fmtOpt.label}
                    </button>
                  );
                })}
            </div>
          </div>
        </>
      )}
    </div>
  );
};
