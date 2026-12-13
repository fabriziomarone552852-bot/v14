// src/components/trackers/books/BookCatalogSections.tsx
import React, { useMemo } from 'react';
import { MediaCard } from '@/components/trackers/shared/TrackerCard';
import type { Book } from '@/types/books';
import { normalizeMediaStatus } from '@/utils/mediaStatusTheme';

export interface BookCatalogSectionsProps {
  books: Book[];
  openBookDetail: (book: Book) => void;
}

interface CatalogSection {
  id: string;
  items: Book[];
}

export const BookCatalogSections: React.FC<BookCatalogSectionsProps> = ({
  books,
  openBookDetail,
}) => {
  // Suddivisione canonica speculare a TVSeriesCatalogSections e MovieCatalogSections:
  // 1. In lettura -> 2. Da leggere / In pausa -> 3. Letti -> 4. Abbandonati
  const sections: CatalogSection[] = useMemo(() => {
    const inLettura: Book[] = [];
    const inLista: Book[] = [];
    const letti: Book[] = [];
    const abbandonati: Book[] = [];

    books.forEach((b) => {
      const st = normalizeMediaStatus(b.status);
      if (st === 'dropped') {
        abbandonati.push(b);
      } else if (st === 'watching') {
        inLettura.push(b);
      } else if (st === 'completed') {
        letti.push(b);
      } else {
        inLista.push(b);
      }
    });

    return [
      { id: 'in_lettura', items: inLettura },
      { id: 'in_lista', items: inLista },
      { id: 'letti', items: letti },
      { id: 'abbandonati', items: abbandonati },
    ];
  }, [books]);

  return (
    <div className="flex flex-col gap-6 w-full animate-fadeIn select-none">
      {sections.map((sec) => {
        if (sec.items.length === 0) return null;

        return (
          <div
            key={sec.id}
            className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-x-4 gap-y-6 content-start"
          >
            {sec.items.map((book) => (
              <MediaCard
                key={book.book_id}
                id={book.book_id}
                title={book.title}
                posterPath={book.cover_url}
                customPosterPath={book.custom_poster_path}
                status={book.status}
                progressPercent={book.status === 'reading' ? book.progress_percent : null}
                onClick={() => openBookDetail(book)}
              />
            ))}
          </div>
        );
      })}
    </div>
  );
};

export default BookCatalogSections;
