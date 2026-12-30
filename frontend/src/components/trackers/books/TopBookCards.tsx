// src/components/trackers/books/TopBookCards.tsx
// 3 card in alto (Ultimo aggiunto, Ultimo posseduto, Ultimo letto) con stato vuoto onesto (Blocco 7A).
import React, { useMemo } from 'react';
import {
  TrackerTopCards,
  type TrackerTopCardItem,
} from '@/components/trackers/shared/TrackerTopCards';
import type { BookSummaryItem } from '@/types/books';
import { formatBookStarsFromRating } from '@/utils/bookDisplayUtils';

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
      subtitle: lastAdded?.authors.join(', ') || null,
      posterPath: lastAdded?.cover_url ?? null,
      emptyTitle: 'Nessun libro aggiunto',
      emptySubtitle: 'Cerca un titolo per iniziare la libreria',
      onClick: lastAdded ? () => onOpenBook(lastAdded.work_id) : undefined,
    },
    {
      label: 'Ultimo posseduto',
      title: lastOwned?.title ?? null,
      subtitle: lastOwned
        ? lastOwned.owned_formats.length > 0
          ? `Posseduto (${lastOwned.owned_formats.join(', ')})`
          : 'Nella tua collezione'
        : null,
      posterPath: lastOwned?.cover_url ?? null,
      emptyTitle: 'Nessun libro posseduto',
      emptySubtitle: 'Nessun formato segnato come posseduto',
      onClick: lastOwned ? () => onOpenBook(lastOwned.work_id) : undefined,
    },
    {
      label: 'Ultimo letto',
      title: lastRead?.title ?? null,
      subtitle: lastRead
        ? [
            lastRead.authors[0] || null,
            formatBookStarsFromRating(lastRead.my_rating)
              ? `★ ${formatBookStarsFromRating(lastRead.my_rating)}`
              : null,
          ]
            .filter(Boolean)
            .join(' · ')
        : null,
      posterPath: lastRead?.cover_url ?? null,
      emptyTitle: 'Nessun libro letto',
      emptySubtitle: 'Segna una lettura come finita per vederla qui',
      onClick: lastRead ? () => onOpenBook(lastRead.work_id) : undefined,
    },
  ];

  return <TrackerTopCards cards={cards} />;
};

export default TopBookCards;
