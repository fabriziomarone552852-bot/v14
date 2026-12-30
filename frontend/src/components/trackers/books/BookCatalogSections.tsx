// src/components/trackers/books/BookCatalogSections.tsx
// Sezioni libreria Libri Desktop: riusa TrackerCard con lo stesso metodo di MovieCatalogSections (fluido fino a 500+ libri).
import React, { useMemo } from 'react';
import { TrackerCard } from '@/components/trackers/shared/TrackerCard';
import { getBookFormatLabel, type BookSummaryItem } from '@/types/books';
import {
  formatBookNativeProgress,
  formatBookStarsFromRating,
  getBookEffectiveFormat,
} from '@/utils/bookDisplayUtils';

export interface BookCatalogSectionsProps {
  books: ReadonlyArray<BookSummaryItem>;
  onOpenBook: (workId: number) => void;
}

interface BookSectionGroup {
  id: string;
  label: string;
  items: BookSummaryItem[];
}

export const BookCatalogSections: React.FC<BookCatalogSectionsProps> = ({
  books,
  onOpenBook,
}) => {
  const sections = useMemo<BookSectionGroup[]>(() => {
    const reading: BookSummaryItem[] = [];
    const toRead: BookSummaryItem[] = [];
    const read: BookSummaryItem[] = [];
    const onHold: BookSummaryItem[] = [];
    const dropped: BookSummaryItem[] = [];

    for (const book of books) {
      if (book.status === 'reading') reading.push(book);
      else if (book.status === 'to_read') toRead.push(book);
      else if (book.status === 'read') read.push(book);
      else if (book.status === 'on_hold') onHold.push(book);
      else if (book.status === 'dropped') dropped.push(book);
      else toRead.push(book);
    }

    return [
      { id: 'reading', label: 'In lettura', items: reading },
      { id: 'to_read', label: 'Da leggere', items: toRead },
      { id: 'read', label: 'Letti', items: read },
      { id: 'on_hold', label: 'In pausa', items: onHold },
      { id: 'dropped', label: 'Abbandonati', items: dropped },
    ].filter((sec) => sec.items.length > 0);
  }, [books]);

  return (
    <div className="flex flex-col gap-6 w-full animate-fadeIn select-none">
      {sections.map((section) => (
        <section key={section.id} aria-label={section.label} className="space-y-3">
          {sections.length > 1 && (
            <div className="flex items-center justify-between px-0.5">
              <h3 className="text-xs font-extrabold uppercase tracking-wider text-gray-500">
                {section.label}
              </h3>
              <span className="text-xs font-semibold text-gray-400">{section.items.length}</span>
            </div>
          )}
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-x-4 gap-y-6 content-start">
            {section.items.map((book) => {
              const fmtLabel = getBookFormatLabel(getBookEffectiveFormat(book));
              const starsText = formatBookStarsFromRating(book.my_rating);
              const progressLabel = formatBookNativeProgress(book);

              return (
                <div
                  key={book.work_id}
                  style={{ contentVisibility: 'auto', containIntrinsicSize: '180px 270px' }}
                >
                  <TrackerCard
                    id={book.work_id}
                    title={book.title}
                    subtitle={book.authors.length > 0 ? book.authors.join(', ') : null}
                    posterPath={book.cover_url}
                    status={book.status}
                    progressPercent={
                      book.status === 'reading' || book.status === 'on_hold' || book.status === 'dropped'
                        ? book.progress_percent
                        : null
                    }
                    progressMetaLabel={progressLabel}
                    useBookCoverFallback={true}
                    topBadges={
                      <>
                        <div className="flex flex-col gap-1 items-start">
                          <span className="px-1.5 py-0.5 rounded-md bg-black/70 text-white text-[10px] font-bold backdrop-blur-xs">
                            {fmtLabel}
                          </span>
                          {book.is_obtained && (
                            <span className="px-1.5 py-0.5 rounded-md bg-emerald-600/90 text-white text-[10px] font-bold shadow-xs">
                              Posseduto
                            </span>
                          )}
                        </div>
                        {starsText && (
                          <span className="px-1.5 py-0.5 rounded-md bg-amber-400/95 text-slate-900 text-[10px] font-extrabold shadow-xs">
                            ★ {starsText}
                          </span>
                        )}
                      </>
                    }
                    onClick={() => onOpenBook(book.work_id)}
                  />
                </div>
              );
            })}
          </div>
        </section>
      ))}
    </div>
  );
};

export default BookCatalogSections;
