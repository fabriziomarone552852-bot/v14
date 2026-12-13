// src/components/trackers/books/TopBookCards.tsx
import React from 'react';
import { TrackerTopCards, type TrackerTopCardItem } from '@/components/trackers/shared/TrackerTopCards';
import type { Book } from '@/types/books';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';

interface TopBookCardsProps {
  books: Book[];
  openBookDetail: (book: Book) => void;
}

export const TopBookCards: React.FC<TopBookCardsProps> = ({ books, openBookDetail }) => {
  const readingBooks = books.filter((b) => b.status === 'reading');
  const readBooks = books.filter((b) => b.status === 'read');

  const currentReading =
    readingBooks.length > 0
      ? [...readingBooks].sort(
          (a, b) =>
            new Date(b.updated_at || b.started_at || b.added_at || 0).getTime() -
            new Date(a.updated_at || a.started_at || a.added_at || 0).getTime()
        )[0]
      : null;

  const lastAdded =
    books.length > 0
      ? [...books].sort(
          (a, b) =>
            new Date(b.added_at || b.updated_at || 0).getTime() -
            new Date(a.added_at || a.updated_at || 0).getTime()
        )[0]
      : null;

  const lastRead =
    readBooks.length > 0
      ? [...readBooks].sort((a, b) => {
          const bHas = Boolean(b.my_last_finished_at);
          const aHas = Boolean(a.my_last_finished_at);
          if (aHas !== bHas) return bHas ? 1 : -1;
          return (
            new Date(b.my_last_finished_at || b.updated_at || 0).getTime() -
            new Date(a.my_last_finished_at || a.updated_at || 0).getTime()
          );
        })[0]
      : null;

  const formatReadingSubtitle = (book: Book | null): string => {
    if (!book) return '';
    const effPages = book.effective_page_count || book.page_count || 0;
    if (book.progress_unit === 'percent' || effPages <= 0) {
      return `${Math.round(book.progress_percent || 0)}% completato`;
    }
    return `Pag. ${book.current_page} / ${effPages} (${Math.round(book.progress_percent || 0)}%)`;
  };

  const cards: TrackerTopCardItem[] = [
    {
      label: 'Ultimo aggiunto',
      title: lastAdded?.title || null,
      subtitle: lastAdded?.authors_text || null,
      posterPath: resolveTrackerImageUrl(
        lastAdded?.custom_poster_path || lastAdded?.cover_url,
        'w300'
      ),
      emptyTitle: 'Nessun libro in lista',
      onClick: lastAdded ? () => openBookDetail(lastAdded) : undefined,
    },
    {
      label: 'In lettura',
      title: currentReading?.title || null,
      subtitle: formatReadingSubtitle(currentReading),
      posterPath: resolveTrackerImageUrl(
        currentReading?.custom_poster_path || currentReading?.cover_url,
        'w300'
      ),
      emptyTitle: 'Nessun libro in lettura',
      onClick: currentReading ? () => openBookDetail(currentReading) : undefined,
    },
    {
      label: 'Ultimo letto',
      title: lastRead?.title || null,
      subtitle: lastRead?.my_rating
        ? `${(lastRead.my_rating / 2).toFixed(1)} ★ • ${lastRead.authors_text || ''}`
        : lastRead?.authors_text || null,
      posterPath: resolveTrackerImageUrl(
        lastRead?.custom_poster_path || lastRead?.cover_url,
        'w300'
      ),
      emptyTitle: 'Nessun libro letto',
      onClick: lastRead ? () => openBookDetail(lastRead) : undefined,
    },
  ];

  return <TrackerTopCards cards={cards} />;
};
