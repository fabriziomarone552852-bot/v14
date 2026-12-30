// src/components/trackers/books/TopBookCards.tsx
// 3 card in alto (Ultimo aggiunto, Ultimo posseduto, Ultimo letto) allineate 1:1 a TopMovieCards:
// solo etichetta e titolo (nessuna terza frase aggiuntiva), stesso sfondo sfocato quando c'è la copertina.
import React, { useMemo } from 'react';
import {
  TrackerTopCards,
  type TrackerTopCardItem,
} from '@/components/trackers/shared/TrackerTopCards';
import type { BookSummaryItem } from '@/types/books';

interface TopBookCardsProps {
  books: ReadonlyArray<BookSummaryItem>;
  onOpenBook: (workId: number) => void;
}

export const TopBookCards: React.FC<TopBookCardsProps> = ({ books, onOpenBook }) => {
  const { lastAdded, lastOwned, lastRead } = useMemo(() => {
    const added =
      books.length > 0
        ? [...books].sort(
            (a, b) =>
              new Date(b.added_at || b.updated_at || 0).getTime() -
              new Date(a.added_at || a.updated_at || 0).getTime()
          )[0]
        : null;

    const ownedList = books.filter((b) => b.is_obtained);
    const owned =
      ownedList.length > 0
        ? [...ownedList].sort(
            (a, b) =>
              new Date(b.updated_at || b.added_at || 0).getTime() -
              new Date(a.updated_at || a.added_at || 0).getTime()
          )[0]
        : null;

    const readList = books.filter((b) => b.status === 'read' || b.read_count > 0);
    const read =
      readList.length > 0
        ? [...readList].sort((a, b) => {
            const aDate = a.last_finished_rome_date || '';
            const bDate = b.last_finished_rome_date || '';
            if (aDate !== bDate) return bDate.localeCompare(aDate);
            return (
              new Date(b.updated_at || b.added_at || 0).getTime() -
              new Date(a.updated_at || a.added_at || 0).getTime()
            );
          })[0]
        : null;

    return { lastAdded: added, lastOwned: owned, lastRead: read };
  }, [books]);

  const cards: TrackerTopCardItem[] = [
    {
      label: 'Ultimo aggiunto',
      title: lastAdded?.title ?? null,
      posterPath: lastAdded?.cover_url ?? null,
      emptyTitle: 'Nessun libro aggiunto',
      onClick: lastAdded ? () => onOpenBook(lastAdded.work_id) : undefined,
    },
    {
      label: 'Ultimo posseduto',
      title: lastOwned?.title ?? null,
      posterPath: lastOwned?.cover_url ?? null,
      emptyTitle: 'Nessun libro posseduto',
      onClick: lastOwned ? () => onOpenBook(lastOwned.work_id) : undefined,
    },
    {
      label: 'Ultimo letto',
      title: lastRead?.title ?? null,
      posterPath: lastRead?.cover_url ?? null,
      emptyTitle: 'Nessun libro letto',
      onClick: lastRead ? () => onOpenBook(lastRead.work_id) : undefined,
    },
  ];

  return <TrackerTopCards cards={cards} />;
};

export default TopBookCards;
