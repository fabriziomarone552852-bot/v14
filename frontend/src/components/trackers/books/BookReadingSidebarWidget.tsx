// src/components/trackers/books/BookReadingSidebarWidget.tsx
// Colonna laterale "In lettura ora": copertina, progresso, pulsanti "Aggiorna" e "L'ho letto".
import React, { useState } from 'react';
import { BookOpen, CheckCircle2, TrendingUp } from 'lucide-react';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { getBookFormatLabel, type BookSummaryItem } from '@/types/books';
import { formatBookNativeProgress, getBookEffectiveFormat } from '@/utils/bookDisplayUtils';

export interface BookReadingSidebarWidgetProps {
  readingBooks: ReadonlyArray<BookSummaryItem>;
  onOpenBook: (workId: number) => void;
  onOpenProgress: (book: BookSummaryItem) => void;
  onOpenReadComplete: (book: BookSummaryItem) => void;
}

const ReadingBookRow: React.FC<{
  book: BookSummaryItem;
  onOpenBook: (workId: number) => void;
  onOpenProgress: (book: BookSummaryItem) => void;
  onOpenReadComplete: (book: BookSummaryItem) => void;
}> = ({ book, onOpenBook, onOpenProgress, onOpenReadComplete }) => {
  const [imgFailed, setImgFailed] = useState(false);
  const progressText = formatBookNativeProgress(book);
  const pct = Math.max(0, Math.min(100, Math.round(book.progress_percent || 0)));
  const fmtLabel = getBookFormatLabel(getBookEffectiveFormat(book));

  return (
    <div className="rounded-xl border border-gray-200 bg-white p-3 shadow-xs hover:shadow-sm transition-shadow space-y-2.5">
      <div className="flex items-start gap-3">
        <button
          type="button"
          onClick={() => onOpenBook(book.work_id)}
          className="w-12 h-18 shrink-0 rounded-lg overflow-hidden bg-slate-800 border border-gray-200 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-400"
          aria-label={`Apri scheda di ${book.title}`}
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
            <div className="w-full h-full p-1 flex items-center justify-center bg-gradient-to-br from-slate-700 to-slate-900 text-white text-[8px] font-bold text-center">
              <span className="line-clamp-3">{book.title}</span>
            </div>
          )}
        </button>

        <div className="flex-1 min-w-0">
          <button
            type="button"
            onClick={() => onOpenBook(book.work_id)}
            className="text-left w-full cursor-pointer group focus:outline-none"
          >
            <h4 className="text-sm font-bold text-gray-900 group-hover:text-blue-600 transition-colors line-clamp-2 leading-snug">
              {book.title}
            </h4>
            {book.authors.length > 0 && (
              <p className="text-xs text-gray-500 truncate mt-0.5">{book.authors.join(', ')}</p>
            )}
          </button>

          <div className="mt-1.5 flex items-center justify-between gap-2 text-[11px]">
            <span className="px-1.5 py-0.5 rounded bg-gray-100 text-gray-600 font-semibold">
              {fmtLabel}
            </span>
            <span className="font-bold text-amber-700 truncate">
              {progressText || `${pct}%`}
            </span>
          </div>

          <div className="mt-1.5 h-2 w-full bg-gray-100 rounded-full overflow-hidden">
            <div
              className="h-full bg-amber-400 rounded-full transition-all duration-300"
              style={{ width: `${pct}%` }}
            />
          </div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <button
          type="button"
          onClick={() => onOpenProgress(book)}
          className="inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-blue-50 hover:bg-blue-100 border border-blue-200 text-blue-700 text-xs font-bold transition-colors cursor-pointer"
        >
          <TrendingUp className="w-3.5 h-3.5" />
          Aggiorna
        </button>
        <button
          type="button"
          onClick={() => onOpenReadComplete(book)}
          className="inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 text-emerald-700 text-xs font-bold transition-colors cursor-pointer"
        >
          <CheckCircle2 className="w-3.5 h-3.5" />
          L’ho letto
        </button>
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
  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-4 flex flex-col flex-1 min-h-0">
      <div className="flex items-center justify-between mb-3 shrink-0">
        <div className="flex items-center gap-2">
          <BookOpen className="w-4 h-4 text-amber-500" />
          <h3 className="text-sm font-extrabold text-gray-800 uppercase tracking-wider">
            In lettura ora
          </h3>
        </div>
        {readingBooks.length > 0 && (
          <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200 text-xs font-bold">
            {readingBooks.length}
          </span>
        )}
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto modal-scrollbar space-y-3 pr-1">
        {readingBooks.length === 0 ? (
          <div className="py-8">
            <EmptyState
              icon={<BookOpen className="w-10 h-10 opacity-20" />}
              message="Nessun libro in lettura in questo momento."
            />
          </div>
        ) : (
          readingBooks.map((book) => (
            <ReadingBookRow
              key={book.work_id}
              book={book}
              onOpenBook={onOpenBook}
              onOpenProgress={onOpenProgress}
              onOpenReadComplete={onOpenReadComplete}
            />
          ))
        )}
      </div>
    </div>
  );
};

export default BookReadingSidebarWidget;
