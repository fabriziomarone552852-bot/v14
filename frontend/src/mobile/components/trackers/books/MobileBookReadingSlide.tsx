// src/mobile/components/trackers/books/MobileBookReadingSlide.tsx
import React, { useMemo, useState } from 'react';
import { BookOpen, PauseCircle, Play, Plus } from 'lucide-react';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { BookIcon } from '@/components/shared/utils/Icons';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';
import { getBookFormatLabel, type Book, type BookProgressPayload } from '@/types/books';
import { MobileQuickReadingProgressModal } from './MobileQuickReadingProgressModal';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';

interface MobileBookReadingSlideProps {
  className?: string;
  books: Book[];
  onOpenBookDetail: (book: Book) => void;
  onSaveProgress: (bookId: number, payload: BookProgressPayload) => void;
  onMarkRead: (bookId: number) => void;
  onResumeBook: (bookId: number) => void;
  onOpenCatalog: () => void;
}

export const MobileBookReadingSlide: React.FC<MobileBookReadingSlideProps> = ({
  className = '',
  books,
  onOpenBookDetail,
  onSaveProgress,
  onMarkRead,
  onResumeBook,
  onOpenCatalog,
}) => {
  const [quickProgressBookId, setQuickProgressBookId] = useState<number | null>(null);
  const { handleScroll, scrollbarClass } = useFadeScrollbar();

  const readingBooks = useMemo(
    () =>
      books
        .filter((b) => b.status === 'reading')
        .sort(
          (a, b) =>
            new Date(b.updated_at || b.started_at || 0).getTime() -
            new Date(a.updated_at || a.started_at || 0).getTime()
        ),
    [books]
  );

  const onHoldBooks = useMemo(
    () => books.filter((b) => b.status === 'on_hold'),
    [books]
  );

  const quickProgressBook = useMemo(
    () => books.find((b) => b.book_id === quickProgressBookId) || null,
    [books, quickProgressBookId]
  );

  return (
    <div
      onScroll={handleScroll}
      className={`absolute inset-0 w-full h-full flex flex-col px-3 pt-2 pb-4 overflow-y-auto ${scrollbarClass} ${className}`}
    >
      <div className="space-y-4">
        <div className="flex items-center justify-between px-1">
          <div className="flex items-center gap-2 text-blue-600">
            <BookOpen className="w-4 h-4" />
            <h3 className="text-xs font-extrabold uppercase tracking-wider text-gray-800">
              In Lettura ({readingBooks.length})
            </h3>
          </div>
        </div>

        {readingBooks.length === 0 ? (
          <div className="py-8 flex flex-col items-center gap-3">
            <EmptyState
              icon={<BookIcon className="w-10 h-10 opacity-40" />}
              message="Nessun libro in lettura. Inizia un libro dalla tua lista per tracciare qui pagine e percentuale."
            />
            <button
              type="button"
              onClick={onOpenCatalog}
              className="px-5 py-2.5 rounded-2xl bg-blue-600 text-white text-xs font-bold shadow-md active:scale-95 transition-transform cursor-pointer"
            >
              Scegli dal Catalogo
            </button>
          </div>
        ) : (
          <div className="space-y-3">
            {readingBooks.map((book) => {
              const cover = resolveTrackerImageUrl(book.custom_poster_path || book.cover_url, 'w300');
              const effPages = book.effective_page_count || book.page_count || 0;
              const usePercent =
                book.progress_unit === 'percent' ||
                book.preferred_format === 'audiobook' ||
                effPages <= 0;
              const pct = Math.max(0, Math.min(100, Math.round(book.progress_percent || 0)));

              return (
                <div
                  key={book.book_id}
                  onClick={() => onOpenBookDetail(book)}
                  className="flex items-center gap-3 p-3 rounded-2xl bg-white border border-gray-200/90 shadow-2xs active:scale-[0.99] transition-transform cursor-pointer"
                >
                  <div className="w-14 h-21 rounded-xl overflow-hidden bg-gray-100 shrink-0 border-2 border-amber-400 shadow-2xs">
                    {cover ? (
                      <img src={cover} alt={book.title} className="w-full h-full object-cover" />
                    ) : (
                      <div className="w-full h-full flex items-center justify-center text-gray-400">
                        <BookIcon className="w-6 h-6 opacity-40" />
                      </div>
                    )}
                  </div>

                  <div className="flex-1 min-w-0 space-y-1">
                    <h4 className="text-sm font-extrabold text-gray-900 line-clamp-2 leading-tight">
                      {book.title}
                    </h4>
                    <p className="text-xs text-gray-500 truncate">
                      {book.authors_text || getBookFormatLabel(book.preferred_format) || 'In lettura'}
                    </p>
                    <div className="pt-1 flex items-center gap-2">
                      <div className="flex-1 h-2 rounded-full bg-gray-200 overflow-hidden">
                        <div
                          className="h-full bg-gradient-to-r from-amber-400 to-emerald-500 rounded-full transition-all duration-300"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                      <span className="text-[11px] font-black text-gray-700 shrink-0">
                        {usePercent ? `${pct}%` : `${book.current_page}/${effPages}`}
                      </span>
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setQuickProgressBookId(book.book_id);
                    }}
                    className="shrink-0 w-10 h-10 rounded-xl bg-blue-600 active:scale-95 text-white flex items-center justify-center shadow-sm cursor-pointer"
                    title="Aggiorna avanzamento"
                  >
                    <Plus className="w-5 h-5" />
                  </button>
                </div>
              );
            })}
          </div>
        )}

        {/* SEZIONE IN PAUSA */}
        {onHoldBooks.length > 0 && (
          <div className="pt-2 space-y-2.5">
            <div className="flex items-center gap-2 px-1 text-orange-600">
              <PauseCircle className="w-4 h-4" />
              <h3 className="text-xs font-extrabold uppercase tracking-wider text-gray-700">
                In Pausa ({onHoldBooks.length})
              </h3>
            </div>
            <div className="space-y-2">
              {onHoldBooks.map((book) => {
                const cover = resolveTrackerImageUrl(book.custom_poster_path || book.cover_url, 'w200');
                return (
                  <div
                    key={book.book_id}
                    onClick={() => onOpenBookDetail(book)}
                    className="flex items-center gap-3 p-2.5 rounded-2xl bg-orange-50/50 border border-orange-200/70 cursor-pointer"
                  >
                    <div className="w-10 h-14 rounded-lg overflow-hidden bg-gray-100 shrink-0">
                      {cover && <img src={cover} alt={book.title} className="w-full h-full object-cover" />}
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="text-xs font-bold text-gray-900 truncate">{book.title}</p>
                      <p className="text-[11px] text-orange-700 font-semibold">
                        {Math.round(book.progress_percent || 0)}% completato
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onResumeBook(book.book_id);
                      }}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-orange-500 text-white text-[11px] font-bold cursor-pointer shrink-0"
                    >
                      <Play className="w-3 h-3 fill-current" />
                      <span>Riprendi</span>
                    </button>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>

      <MobileQuickReadingProgressModal
        book={quickProgressBook}
        onClose={() => setQuickProgressBookId(null)}
        onSaveProgress={onSaveProgress}
        onMarkRead={onMarkRead}
      />
    </div>
  );
};
