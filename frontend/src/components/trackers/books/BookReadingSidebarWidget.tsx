// src/components/trackers/books/BookReadingSidebarWidget.tsx
// Box "In lettura ora" compatto nella colonna laterale: visibile SOLO se ci sono libri in lettura,
// stessa larghezza (mx-2) e stessi angoli/bordi (rounded-2xl border-gray-200) di Citazione e Calendario.
import React, { useState } from 'react';
import { BookOpen } from 'lucide-react';
import type { BookSummaryItem } from '@/types/books';
import { formatBookNativeProgress } from '@/utils/bookDisplayUtils';

export interface BookReadingSidebarWidgetProps {
  readingBooks: ReadonlyArray<BookSummaryItem>;
  onOpenBook: (workId: number) => void;
  onOpenProgress: (book: BookSummaryItem) => void;
  onOpenReadComplete: (book: BookSummaryItem) => void;
}

const CompactReadingRow: React.FC<{
  book: BookSummaryItem;
  onOpenBook: (workId: number) => void;
  onOpenProgress: (book: BookSummaryItem) => void;
  onOpenReadComplete: (book: BookSummaryItem) => void;
}> = ({ book, onOpenBook, onOpenProgress, onOpenReadComplete }) => {
  const [imgFailed, setImgFailed] = useState(false);
  const progressText = formatBookNativeProgress(book);
  const pct = Math.max(0, Math.min(100, Math.round(book.progress_percent || 0)));

  return (
    <div className="flex items-center gap-2.5 p-2 rounded-xl bg-gray-50/80 border border-gray-100">
      <button
        type="button"
        onClick={() => onOpenBook(book.work_id)}
        className="w-9 h-13 shrink-0 rounded-md overflow-hidden bg-gray-200 cursor-pointer focus:outline-none"
        aria-label={`Apri ${book.title}`}
      >
        {book.cover_url && !imgFailed ? (
          <img
            src={book.cover_url}
            alt={book.title}
            loading="lazy"
            onError={() => setImgFailed(true)}
            className="w-full h-full object-cover"
          />
        ) : (
          <img src="/no-poster.png" alt="" className="w-full h-full object-cover opacity-50" />
        )}
      </button>

      <div className="flex-1 min-w-0">
        <button
          type="button"
          onClick={() => onOpenBook(book.work_id)}
          className="text-left w-full cursor-pointer group focus:outline-none"
        >
          <h4 className="text-xs font-bold text-gray-900 group-hover:text-blue-600 truncate">
            {book.title}
          </h4>
        </button>

        <div className="mt-1 flex items-center gap-2">
          <div className="flex-1 h-1.5 bg-gray-200 rounded-full overflow-hidden">
            <div
              className="h-full bg-amber-400 rounded-full transition-all duration-300"
              style={{ width: `${pct}%` }}
            />
          </div>
          <span className="text-[10px] font-bold text-gray-500 shrink-0">
            {progressText || `${pct}%`}
          </span>
        </div>

        <div className="mt-1.5 flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => onOpenProgress(book)}
            className="px-2 py-0.5 rounded-lg bg-blue-50 hover:bg-blue-100 border border-blue-200 text-blue-700 text-[11px] font-bold transition-colors cursor-pointer"
          >
            Aggiorna
          </button>
          <button
            type="button"
            onClick={() => onOpenReadComplete(book)}
            className="px-2 py-0.5 rounded-lg bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 text-emerald-700 text-[11px] font-bold transition-colors cursor-pointer"
          >
            L’ho letto
          </button>
        </div>
      </div>
    </div>
  );
};

export const BookReadingSidebarWidget: React.FC<BookReadingSidebarWidgetProps> = ({
  readingBooks,
  onOpenBook,
  onOpenProgress,
  onOpenReadComplete,
}) => {
  if (readingBooks.length === 0) return null;

  return (
    <div className="mx-2 bg-white border border-gray-200 rounded-2xl p-3.5 shadow-xs flex flex-col gap-2.5 shrink-0">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5">
          <BookOpen className="w-4 h-4 text-blue-600" />
          <h3 className="text-xs font-extrabold text-gray-800 uppercase tracking-wider">
            In lettura ora
          </h3>
        </div>
        <span className="text-[11px] font-bold text-gray-400">{readingBooks.length}</span>
      </div>

      <div className="space-y-2 max-h-44 overflow-y-auto modal-scrollbar pr-0.5">
        {readingBooks.map((book) => (
          <CompactReadingRow
            key={book.work_id}
            book={book}
            onOpenBook={onOpenBook}
            onOpenProgress={onOpenProgress}
            onOpenReadComplete={onOpenReadComplete}
          />
        ))}
      </div>
    </div>
  );
};

export default BookReadingSidebarWidget;
