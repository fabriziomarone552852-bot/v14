// src/components/trackers/books/BookReadingSidebarWidget.tsx
import React, { useMemo } from 'react';
import { BookOpen, CalendarDays, Plus } from 'lucide-react';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';
import type { Book, BookProgressPayload } from '@/types/books';
import { getBookFormatLabel } from '@/types/books';

interface BookReadingSidebarWidgetProps {
  books: Book[];
  openBookDetail: (book: Book) => void;
  onQuickProgress: (bookId: number, payload: BookProgressPayload) => void;
}

export const BookReadingSidebarWidget: React.FC<BookReadingSidebarWidgetProps> = ({
  books,
  openBookDetail,
  onQuickProgress,
}) => {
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

  const upcomingBooks = useMemo(() => {
    const now = new Date();
    const minWindow = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000);
    return books
      .filter((b) => {
        if (b.status !== 'to_read') return false;
        if (!b.italy_release_date) return false;
        const rel = new Date(b.italy_release_date);
        return !Number.isNaN(rel.getTime()) && rel >= minWindow;
      })
      .sort(
        (a, b) =>
          new Date(a.italy_release_date || 0).getTime() -
          new Date(b.italy_release_date || 0).getTime()
      );
  }, [books]);

  const handleStep = (book: Book, e: React.MouseEvent) => {
    e.stopPropagation();
    const effPages = book.effective_page_count || book.page_count || 0;
    const usePercent = book.progress_unit === 'percent' || book.preferred_format === 'audiobook' || effPages <= 0;
    if (usePercent) {
      const nextPct = Math.min(100, Math.round(((book.progress_percent || 0) + 10) * 10) / 10);
      onQuickProgress(book.book_id, { progress_percent: nextPct, progress_unit: 'percent' });
    } else {
      const nextPage = Math.min(effPages, (book.current_page || 0) + 15);
      onQuickProgress(book.book_id, { current_page: nextPage, progress_unit: 'pages' });
    }
  };

  return (
    <div className="mx-2 mb-4 flex-1 flex flex-col gap-4 min-h-0">
      {/* IN LETTURA */}
      <div className="bg-white rounded-2xl border border-gray-200 p-4 shadow-2xs flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-blue-600">
            <BookOpen className="w-4 h-4" />
            <h3 className="text-xs font-extrabold uppercase tracking-wider text-gray-800">
              In Lettura ({readingBooks.length})
            </h3>
          </div>
        </div>

        {readingBooks.length === 0 ? (
          <p className="text-xs text-gray-400 italic py-2">
            Nessun libro attualmente in lettura.
          </p>
        ) : (
          <div className="space-y-3">
            {readingBooks.map((book) => {
              const cover = resolveTrackerImageUrl(book.custom_poster_path || book.cover_url, 'w200');
              const effPages = book.effective_page_count || book.page_count || 0;
              const usePercent =
                book.progress_unit === 'percent' ||
                book.preferred_format === 'audiobook' ||
                effPages <= 0;
              const pct = Math.max(0, Math.min(100, Math.round(book.progress_percent || 0)));

              return (
                <div
                  key={book.book_id}
                  onClick={() => openBookDetail(book)}
                  className="flex items-center gap-3 p-2.5 rounded-xl bg-gray-50/80 hover:bg-blue-50/50 border border-gray-100 transition-colors cursor-pointer"
                >
                  <div className="w-11 h-16 rounded-lg overflow-hidden bg-gray-200 shrink-0 shadow-2xs">
                    {cover ? (
                      <img src={cover} alt={book.title} className="w-full h-full object-cover" />
                    ) : (
                      <img src="/no-poster.png" alt="" className="w-full h-full object-cover opacity-50" />
                    )}
                  </div>
                  <div className="flex-1 min-w-0">
                    <h4 className="text-xs font-bold text-gray-900 truncate">{book.title}</h4>
                    <p className="text-[11px] text-gray-500 truncate">
                      {book.authors_text || getBookFormatLabel(book.preferred_format) || 'In corso'}
                    </p>
                    <div className="mt-1.5 flex items-center gap-2">
                      <div className="flex-1 h-1.5 rounded-full bg-gray-200 overflow-hidden">
                        <div
                          className="h-full bg-amber-400 rounded-full transition-all duration-300"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                      <span className="text-[10px] font-bold text-gray-600 shrink-0">
                        {usePercent ? `${pct}%` : `${book.current_page}/${effPages}`}
                      </span>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => handleStep(book, e)}
                    title={usePercent ? '+10%' : '+15 pagine'}
                    className="shrink-0 px-2 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-[11px] font-bold flex items-center gap-0.5 shadow-2xs cursor-pointer"
                  >
                    <Plus className="w-3 h-3" />
                    <span>{usePercent ? '10%' : '15'}</span>
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* PROSSIME USCITE IN ITALIA */}
      {upcomingBooks.length > 0 && (
        <div className="bg-white rounded-2xl border border-gray-200 p-4 shadow-2xs flex flex-col gap-3">
          <div className="flex items-center gap-2 text-indigo-600">
            <CalendarDays className="w-4 h-4" />
            <h3 className="text-xs font-extrabold uppercase tracking-wider text-gray-800">
              Uscite in Italia ({upcomingBooks.length})
            </h3>
          </div>
          <div className="space-y-2">
            {upcomingBooks.slice(0, 6).map((book) => {
              const cover = resolveTrackerImageUrl(book.custom_poster_path || book.cover_url, 'w200');
              const relDate = book.italy_release_date
                ? new Date(book.italy_release_date).toLocaleDateString('it-IT', {
                    day: '2-digit',
                    month: '2-digit',
                    year: 'numeric',
                  })
                : '';
              return (
                <div
                  key={book.book_id}
                  onClick={() => openBookDetail(book)}
                  className="flex items-center gap-3 p-2 rounded-xl hover:bg-gray-50 border border-gray-100 cursor-pointer transition-colors"
                >
                  <div className="w-9 h-13 rounded-md overflow-hidden bg-gray-100 shrink-0">
                    {cover && <img src={cover} alt={book.title} className="w-full h-full object-cover" />}
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-xs font-bold text-gray-900 truncate">{book.title}</p>
                    <p className="text-[11px] font-semibold text-indigo-600">dal {relDate}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
