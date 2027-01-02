// src/components/trackers/books/BookCatalogSections.tsx
// Sezioni libreria Libri Desktop: identico ritmo visivo e scheda di MovieCatalogSections / TVSeriesCatalogSections
// (solo copertina, bordo di stato e titolo; nessun badge voto o barra avanzamento sulla griglia).
import React, { useMemo } from 'react';
import { TrackerCard } from '@/components/trackers/shared/TrackerCard';
import type { BookSummaryItem } from '@/types/books';

export interface BookCatalogSectionsProps {
  books: ReadonlyArray<BookSummaryItem>;
  onOpenBook: (workId: number) => void;
}

interface BookSectionGroup {
  id: string;
  items: BookSummaryItem[];
}

const BookCatalogCardItem = React.memo<{
  book: BookSummaryItem;
  onOpenBook: (workId: number) => void;
}>(({ book, onOpenBook }) => {
  return (
    <TrackerCard
      id={book.work_id}
      title={book.title}
      posterPath={book.cover_url}
      status={book.status}
      useBookCoverFallback={true}
      onClick={() => onOpenBook(book.work_id)}
    />
  );
});

BookCatalogCardItem.displayName = 'BookCatalogCardItem';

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
          {section.items.map((book) => (
            <BookCatalogCardItem key={book.work_id} book={book} onOpenBook={onOpenBook} />
          ))}
        </div>
      ))}
    </div>
  );
};

export default BookCatalogSections;
