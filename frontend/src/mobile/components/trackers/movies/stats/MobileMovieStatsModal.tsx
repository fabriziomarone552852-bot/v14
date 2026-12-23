// src/mobile/components/trackers/stats/MobileMovieStatsModal.tsx
import React, { useEffect, useState } from 'react';
import { useMovieFullStats } from '@/hooks/queries/useMovieQueries';
import { useDeferredStatsSections } from '@/hooks/trackers/useDeferredStatsSections';
import { useStatsPeriodState } from '@/hooks/trackers/useStatsPeriodState';
import { MobileTrackerStatsModalShell } from '../../shared/stats/MobileTrackerStatsModalShell';
import { MobileMovieStatsOverviewSection } from './MobileMovieStatsOverviewSection';
import { MobileMovieStatsRatingsSection } from './MobileMovieStatsRatingsSection';
import { MobileMovieStatsHabitsSection } from './MobileMovieStatsHabitsSection';
import { MobileMovieStatsRewatchSection } from './MobileMovieStatsRewatchSection';
import { MobileMovieStatsCalendarModal } from './MobileMovieStatsCalendarModal';

export interface MobileMovieStatsModalProps {
  isOpen: boolean;
  onClose: () => void;
  zIndexClass?: string;
}

export const MobileMovieStatsModal: React.FC<MobileMovieStatsModalProps> = ({
  isOpen,
  onClose,
  zIndexClass = 'z-[10020]',
}) => {
  const { periodRange, setPeriodRange, isPeriodFiltered } = useStatsPeriodState(isOpen);
  const { data: stats, isLoading, isError, refetch } = useMovieFullStats(
    isPeriodFiltered ? periodRange : undefined,
    { enabled: isOpen }
  );
  const showBelowFold = useDeferredStatsSections(isOpen, Boolean(stats));
  const [isCalendarOpen, setIsCalendarOpen] = useState(false);

  useEffect(() => {
    if (!isOpen) setIsCalendarOpen(false);
  }, [isOpen]);

  return (
    <>
      <MobileTrackerStatsModalShell
        isOpen={isOpen}
        suppressBackHandler={isCalendarOpen}
        onClose={onClose}
        zIndexClass={zIndexClass}
        title="Statistiche"
        subtitle="Film"
        isLoading={isLoading}
        isError={isError || !stats}
        onRetry={() => refetch()}
        onOpenCalendar={() => setIsCalendarOpen(true)}
        periodRange={periodRange}
        onPeriodChange={setPeriodRange}
      >
        {stats && (
          <>
            {/* Sezione 1: Panoramica (montata immediatamente al 1° frame) */}
            <MobileMovieStatsOverviewSection stats={stats} />

            {/* Sezioni 2-4 sotto la piega: montate al frame successivo per apertura fluida */}
            {showBelowFold && (
              <>
                <MobileMovieStatsRatingsSection stats={stats} />
                <MobileMovieStatsHabitsSection stats={stats} />
                <MobileMovieStatsRewatchSection stats={stats} />
              </>
            )}
          </>
        )}
      </MobileTrackerStatsModalShell>

      {/* Finestra Modale Calendario Visioni Film */}
      <MobileMovieStatsCalendarModal
        isOpen={isCalendarOpen}
        onClose={() => setIsCalendarOpen(false)}
        zIndexClass="z-[10030]"
      />
    </>
  );
};

export default MobileMovieStatsModal;
