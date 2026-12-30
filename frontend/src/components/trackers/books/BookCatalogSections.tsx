// src/components/trackers/books/BookCatalogSections.tsx
// Sezioni libreria Libri Desktop: identico ritmo visivo di MovieCatalogSections / TVSeriesCatalogSections
// (sezioni separate da gap-6 senza titoli di sezione invasivi, griglia 2/3/4/5 colonne con TrackerCard).
import React, { useMemo } from 'react';
import { TrackerCard } from '@/components/trackers/shared/TrackerCard';
import type { BookSummaryItem } from '@/types/books';
import { formatBookNativeProgress, formatBookStarsFromRating } from '@/utils/bookDisplayUtils';

export interface BookCatalogSectionsProps {
  books: ReadonlyArray<BookSummaryItem>;
  onOpenBook: (workId: number) => void;
}

interface BookSectionGroup {
  id: string;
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
      { id: 'reading', items: reading },
      { id: 'to_read', items: toRead },
      { id: 'on_hold', items: onHold },
      { id: 'read', items: read },
      { id: 'dropped', items: dropped },
    ].filter((sec) => sec.items.length > 0);
  }, [books]);

  return (
    <div className="flex flex-col gap-6 w-full animate-fadeIn select-none">
      {sections.map((section) => (
        <div
          key={section.id}
          className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-x-4 gap-y-6 content-start"
        >
          {section.items.map((book) => {
            const starsText = formatBookStarsFromRating(book.my_rating);
            const showProgress =
              book.status === 'reading' || book.status === 'on_hold' || book.status === 'dropped';
            const progressLabel = showProgress ? formatBookNativeProgress(book) : null;

            return (
              <div
                key={book.work_id}
                style={{ contentVisibility: 'auto', containIntrinsicSize: '180px 270px' }}
              >
                <TrackerCard
                  id={book.work_id}
                  title={book.title}
                  posterPath={book.cover_url}
                  status={book.status}
                  progressPercent={showProgress ? book.progress_percent : null}
                  progressMetaLabel={progressLabel}
                  useBookCoverFallback={true}
                  topBadges={
                    starsText ? (
                      <div className="ml-auto">
                        <span className="px-1.5 py-0.5 rounded-md bg-black/70 text-amber-300 text-[10px] font-extrabold backdrop-blur-xs">
                          ★ {starsText}
                        </span>
                      </div>
                    ) : undefined
                  }
                  onClick={() => onOpenBook(book.work_id)}
                />
              </div>
            );
          })}
        </div>
      ))}
    </div>
  );
};

export default BookCatalogSections;
