// src/components/trackers/books/stats/BookStatsModal.tsx
// Modale Statistiche Libri 6 tab su MediaStatsModalShell, allineata 1:1 a Serie TV e Film (Blocco 7C-TER).
import React, { useState } from 'react';
import { useBookFullStats } from '@/hooks/queries/useBookQueries';
import { useStatsPeriodState } from '@/hooks/trackers/useStatsPeriodState';
import { MediaStatsModalShell } from '@/components/trackers/shared/stats';
import { BookGeneralStatsView } from './BookGeneralStatsView';
import { BookRatingsStatsView } from './BookRatingsStatsView';
import { BookHabitsStatsView } from './BookHabitsStatsView';
import { BookAuthorsSagasStatsView } from './BookAuthorsSagasStatsView';
import { BookRereadStatsView } from './BookRereadStatsView';
import { BookCalendarStatsView } from './BookCalendarStatsView';

export interface BookStatsModalProps {
  onClose: () => void;
  onOpenBook?: (workId: number) => void;
  onOpenBookSaga?: (workId: number) => void;
  onOpenAuthor?: (author: { name: string; workId: number | null }) => void;
}

const TABS = [
  { id: 'generale', label: 'Generale' },
  { id: 'voti', label: 'Voti' },
  { id: 'abitudini', label: 'Abitudini' },
  { id: 'authors_sagas', label: 'Autori e saghe' },
  { id: 'rilettura', label: 'Rilettura' },
  { id: 'calendario', label: 'Calendario' },
] as const;

type BookStatsTab = (typeof TABS)[number]['id'];

export const BookStatsModal: React.FC<BookStatsModalProps> = ({
  onClose,
  onOpenBook,
  onOpenBookSaga,
  onOpenAuthor,
}) => {
  const { periodRange, setPeriodRange, isPeriodFiltered } = useStatsPeriodState(true);
  const { data: stats, isLoading, isError } = useBookFullStats(
    isPeriodFiltered ? periodRange : undefined,
    { enabled: true }
  );
  const [activeTab, setActiveTab] = useState<BookStatsTab>('generale');

  const handleOpenBookAndClose = onOpenBook
    ? (workId: number) => {
        onClose();
        onOpenBook(workId);
      }
    : undefined;

  const handleOpenSagaAndClose = onOpenBookSaga
    ? (workId: number) => {
        onClose();
        onOpenBookSaga(workId);
      }
    : handleOpenBookAndClose;

  return (
    <MediaStatsModalShell
      title="Statistiche Libri"
      onClose={onClose}
      isLoading={isLoading}
      isError={isError || !stats}
      loadingMessage="Elaborazione statistiche libri in corso..."
      errorMessage="Errore durante il caricamento delle statistiche libri."
      tabs={TABS}
      activeTab={activeTab}
      onTabChange={(tabId) => setActiveTab(tabId as BookStatsTab)}
      periodRange={periodRange}
      onPeriodChange={setPeriodRange}
    >
      {stats && (
        <>
          {activeTab === 'generale' && (
            <BookGeneralStatsView stats={stats} onOpenBook={handleOpenBookAndClose} />
          )}
          {activeTab === 'voti' && <BookRatingsStatsView stats={stats} />}
          {activeTab === 'abitudini' && <BookHabitsStatsView stats={stats} />}
          {activeTab === 'authors_sagas' && (
            <BookAuthorsSagasStatsView
              periodRange={periodRange}
              isPeriodFiltered={isPeriodFiltered}
              onOpenAuthor={onOpenAuthor}
              onOpenBookSaga={handleOpenSagaAndClose}
            />
          )}
          {activeTab === 'rilettura' && <BookRereadStatsView stats={stats} />}
          {activeTab === 'calendario' && (
            <BookCalendarStatsView onOpenBook={handleOpenBookAndClose} />
          )}
        </>
      )}
    </MediaStatsModalShell>
  );
};

export default BookStatsModal;
