// src/components/trackers/books/stats/BookStatsModal.tsx
// Modale Statistiche Libri 5 tab su MediaStatsModalShell, allineata 1:1 a MovieStatsModal:
// - Carica full-stats SOLO quando la finestra è aperta.
// - Carica il calendario mensile SOLO quando si apre la tab "Calendario".
import React, { useState } from 'react';
import { useBookFullStats } from '@/hooks/queries/useBookQueries';
import { useStatsPeriodState } from '@/hooks/trackers/useStatsPeriodState';
import { MediaStatsModalShell } from '@/components/trackers/shared/stats';
import { BookGeneralStatsView } from './BookGeneralStatsView';
import { BookRatingsStatsView } from './BookRatingsStatsView';
import { BookHabitsStatsView } from './BookHabitsStatsView';
import { BookRereadStatsView } from './BookRereadStatsView';
import { BookCalendarStatsView } from './BookCalendarStatsView';

export interface BookStatsModalProps {
  onClose: () => void;
  onOpenGoalModal: () => void;
  onOpenBook?: (workId: number) => void;
}

const TABS = [
  { id: 'generale', label: 'Generale' },
  { id: 'voti', label: 'Voti' },
  { id: 'abitudini', label: 'Abitudini' },
  { id: 'rilettura', label: 'Rilettura' },
  { id: 'calendario', label: 'Calendario' },
] as const;

type BookStatsTab = (typeof TABS)[number]['id'];

export const BookStatsModal: React.FC<BookStatsModalProps> = ({
  onClose,
  onOpenGoalModal,
  onOpenBook,
}) => {
  const { periodRange, setPeriodRange, isPeriodFiltered } = useStatsPeriodState(true);
  const { data: stats, isLoading, isError } = useBookFullStats(
    isPeriodFiltered ? periodRange : undefined,
    { enabled: true }
  );
  const [activeTab, setActiveTab] = useState<BookStatsTab>('generale');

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
            <BookGeneralStatsView stats={stats} onOpenGoalModal={onOpenGoalModal} />
          )}
          {activeTab === 'voti' && <BookRatingsStatsView stats={stats} />}
          {activeTab === 'abitudini' && <BookHabitsStatsView stats={stats} />}
          {activeTab === 'rilettura' && <BookRereadStatsView stats={stats} />}
          {activeTab === 'calendario' && (
            <BookCalendarStatsView
              onOpenBook={
                onOpenBook
                  ? (workId) => {
                      onClose();
                      onOpenBook(workId);
                    }
                  : undefined
              }
            />
          )}
        </>
      )}
    </MediaStatsModalShell>
  );
};

export default BookStatsModal;
