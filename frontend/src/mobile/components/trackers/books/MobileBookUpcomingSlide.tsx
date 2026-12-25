// src/mobile/components/trackers/books/MobileBookUpcomingSlide.tsx
import React, { useMemo } from 'react';
import { CalendarDays, History } from 'lucide-react';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { BookIcon } from '@/components/shared/utils/Icons';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import type { Book } from '@/types/books';

interface MobileBookUpcomingSlideProps {
  className?: string;
  books: Book[];
  onOpenBookDetail: (book: Book) => void;
}

interface TimelineEntry {
  key: string;
  dateStr: string;
  book: Book;
  pagesRead: number;
  toPage?: number | null;
  toPercent?: number | null;
  isCompleted?: boolean;
}

export const MobileBookUpcomingSlide: React.FC<MobileBookUpcomingSlideProps> = ({
  className = '',
  books,
  onOpenBookDetail,
}) => {
  const { handleScroll, scrollbarClass } = useFadeScrollbar();
  const upcomingBooks = useMemo(() => {
    const now = new Date();
    const minWindow = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000);
    return books
      .filter((b) => {
        if (b.status !== 'to_read' || !b.italy_release_date) return false;
        const rel = new Date(b.italy_release_date);
        return !Number.isNaN(rel.getTime()) && rel >= minWindow;
      })
      .sort(
        (a, b) =>
          new Date(a.italy_release_date || 0).getTime() -
          new Date(b.italy_release_date || 0).getTime()
      );
  }, [books]);

  const recentTimeline = useMemo<TimelineEntry[]>(() => {
    const entries: TimelineEntry[] = [];
    for (const book of books) {
      for (const s of book.reading_sessions || []) {
        entries.push({
          key: `s-${s.id}`,
          dateStr: s.session_date,
          book,
          pagesRead: s.pages_read,
          toPage: s.to_page,
          toPercent: s.to_percent,
        });
      }
      for (const l of book.logs || []) {
        if (l.finished_at) {
          entries.push({
            key: `l-${l.id}`,
            dateStr: l.finished_at,
            book,
            pagesRead: 0,
            isCompleted: true,
          });
        }
      }
    }
    return entries
      .sort((a, b) => new Date(b.dateStr).getTime() - new Date(a.dateStr).getTime())
      .slice(0, 30);
  }, [books]);

  return (
    <div
      onScroll={handleScroll}
      className={`absolute inset-0 w-full h-full flex flex-col px-3 pt-2 pb-4 overflow-y-auto ${scrollbarClass} ${className}`}
    >
      <div className="space-y-5">
        {/* SEZIONE 1: PROSSIME USCITE IN ITALIA */}
        <section className="space-y-2.5">
          <div className="flex items-center gap-2 px-1 text-indigo-600">
            <CalendarDays className="w-4 h-4" />
            <h3 className="text-xs font-extrabold uppercase tracking-wider text-gray-800">
              Prossime Uscite in Italia ({upcomingBooks.length})
            </h3>
          </div>

          {upcomingBooks.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-gray-200 bg-gray-50/70 p-4 text-center text-xs text-gray-500">
              Nessun libro in lista con data di uscita imminente in Italia.
            </div>
          ) : (
            <div className="space-y-2">
              {upcomingBooks.map((book) => {
                const cover = resolveTrackerImageUrl(book.custom_poster_path || book.cover_url, 'w200');
                const formatted = book.italy_release_date
                  ? new Date(book.italy_release_date).toLocaleDateString('it-IT', {
                      day: '2-digit',
                      month: '2-digit',
                      year: 'numeric',
                    })
                  : '';
                return (
                  <div
                    key={book.book_id}
                    onClick={() => onOpenBookDetail(book)}
                    className="flex items-center gap-3 p-2.5 rounded-2xl bg-white border border-indigo-100 shadow-2xs active:scale-[0.99] transition-transform cursor-pointer"
                  >
                    <div className="w-12 h-17 rounded-xl overflow-hidden bg-gray-100 shrink-0 shadow-2xs">
                      {cover ? (
                        <img src={cover} alt={book.title} className="w-full h-full object-cover" />
                      ) : (
                        <div className="w-full h-full flex items-center justify-center text-gray-400">
                          <BookIcon className="w-5 h-5 opacity-40" />
                        </div>
                      )}
                    </div>
                    <div className="flex-1 min-w-0">
                      <span className="inline-block text-[10px] font-extrabold text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded-full mb-1">
                        dal {formatted}
                      </span>
                      <h4 className="text-sm font-bold text-gray-900 truncate">{book.title}</h4>
                      {book.authors_text && (
                        <p className="text-xs text-gray-500 truncate">{book.authors_text}</p>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        {/* SEZIONE 2: TIMELINE LETTURE RECENTI */}
        <section className="space-y-2.5">
          <div className="flex items-center gap-2 px-1 text-blue-600">
            <History className="w-4 h-4" />
            <h3 className="text-xs font-extrabold uppercase tracking-wider text-gray-800">
              Timeline Letture Recenti
            </h3>
          </div>

          {recentTimeline.length === 0 ? (
            <EmptyState
              icon={<BookIcon className="w-8 h-8 opacity-40" />}
              message="Nessuna sessione registrata. Aggiorna le pagine o la percentuale dei tuoi libri in lettura per vedere la timeline qui."
            />
          ) : (
            <div className="space-y-2">
              {recentTimeline.map((entry) => {
                const cover = resolveTrackerImageUrl(
                  entry.book.custom_poster_path || entry.book.cover_url,
                  'w200'
                );
                const dateLabel = new Date(entry.dateStr).toLocaleDateString('it-IT', {
                  day: '2-digit',
                  month: 'short',
                });
                return (
                  <div
                    key={entry.key}
                    onClick={() => onOpenBookDetail(entry.book)}
                    className="flex items-center gap-3 p-2.5 rounded-2xl bg-white border border-gray-200/80 shadow-2xs active:scale-[0.99] transition-transform cursor-pointer"
                  >
                    <div className="w-10 h-14 rounded-lg overflow-hidden bg-gray-100 shrink-0">
                      {cover && <img src={cover} alt={entry.book.title} className="w-full h-full object-cover" />}
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="text-xs font-bold text-gray-900 truncate">{entry.book.title}</p>
                      <p className="text-[11px] text-gray-500 font-semibold mt-0.5">
                        {entry.isCompleted ? (
                          <span className="text-emerald-600 font-bold">✓ Completato</span>
                        ) : entry.pagesRead > 0 ? (
                          <span className="text-blue-600 font-bold">
                            +{entry.pagesRead} pag. (pag. {entry.toPage})
                          </span>
                        ) : entry.toPercent !== null && entry.toPercent !== undefined ? (
                          <span className="text-amber-600 font-bold">{entry.toPercent}% completato</span>
                        ) : (
                          'Aggiornamento lettura'
                        )}
                      </p>
                    </div>
                    <span className="text-[11px] font-bold text-gray-400 shrink-0">{dateLabel}</span>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  );
};
