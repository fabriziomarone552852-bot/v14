// src/mobile/components/trackers/books/MobileQuickReadingProgressModal.tsx
import React from 'react';
import { createPortal } from 'react-dom';
import { CloseIcon } from '@/components/shared/utils/Icons';
import { useBackHandler } from '@/utils/backButtonManager';
import { BookProgressControl } from '@/components/trackers/books/detail/BookProgressControl';
import type { Book, BookProgressPayload } from '@/types/books';

interface MobileQuickReadingProgressModalProps {
  book: Book | null;
  onClose: () => void;
  onSaveProgress: (bookId: number, payload: BookProgressPayload) => void;
  onMarkRead: (bookId: number) => void;
}

export const MobileQuickReadingProgressModal: React.FC<MobileQuickReadingProgressModalProps> = ({
  book,
  onClose,
  onSaveProgress,
  onMarkRead,
}) => {
  useBackHandler(
    Boolean(book),
    () => {
      onClose();
      return true;
    },
    30
  );

  if (!book) return null;

  return createPortal(
    <div className="fixed inset-0 z-[10060] flex items-center justify-center safe-dialog-viewport animate-fadeIn">
      <div className="absolute inset-0 bg-black/55 backdrop-blur-xs" onClick={onClose} />
      <div className="relative z-10 w-full max-w-sm bg-white rounded-3xl shadow-2xl border border-gray-200 overflow-hidden">
        <div className="px-4 py-3 border-b border-gray-100 flex items-center justify-between gap-2 bg-gray-50">
          <div className="min-w-0">
            <h3 className="text-sm font-black text-gray-900 truncate">{book.title}</h3>
            {book.authors_text && (
              <p className="text-[11px] text-gray-500 truncate">{book.authors_text}</p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-xl text-gray-400 hover:bg-gray-200 cursor-pointer shrink-0"
          >
            <CloseIcon className="w-5 h-5" />
          </button>
        </div>

        <div className="p-4">
          <BookProgressControl
            book={book}
            compact
            onSaveProgress={(payload) => {
              onSaveProgress(book.book_id, payload);
              onClose();
            }}
            onCompleteBook={() => {
              onMarkRead(book.book_id);
              onClose();
            }}
          />
        </div>
      </div>
    </div>,
    document.body
  );
};
