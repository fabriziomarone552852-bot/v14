// src/mobile/components/trackers/stats/MobileSeriesStatsCalendarModal.tsx
import React, { useMemo } from 'react';
import { useSeriesWatchCalendar } from '@/hooks/trackers/useSeriesWatchCalendar';
import {
  MobileTrackerStatsCalendarModal,
  type MobileCalendarDayData,
} from '../../shared/stats/MobileTrackerStatsCalendarModal';

export interface MobileSeriesStatsCalendarModalProps {
  isOpen: boolean;
  onClose: () => void;
  zIndexClass?: string;
  slowTimeoutMs?: number;
}

export const MobileSeriesStatsCalendarModal: React.FC<MobileSeriesStatsCalendarModalProps> = ({
  isOpen,
  onClose,
  zIndexClass = 'z-[10030]',
  slowTimeoutMs,
}) => {
  const {
    year,
    month,
    monthName,
    weeks,
    currentMonthDaysMap,
    monthStats,
    goToPrevMonth,
    goToNextMonth,
    goToToday,
    setCurrentDate,
    isLoading,
    hasLoadIssue,
    loadIssueMessage,
    retryMonth,
  } = useSeriesWatchCalendar({ enabled: isOpen, slowTimeoutMs });

  const daysMap = useMemo(() => {
    const map: Record<number, MobileCalendarDayData> = {};
    Object.entries(currentMonthDaysMap).forEach(([dayStr, d]) => {
      const dayNum = Number(dayStr);
      map[dayNum] = {
        dayNumber: dayNum,
        dateStr: d.dateStr,
        items: d.items.map((item) => ({
          id: item.episodeId,
          title: item.seriesTitle,
          subtitle:
            item.seasonNumber > 0
              ? `S${String(item.seasonNumber).padStart(2, '0')}E${String(
                  item.episodeNumber
                ).padStart(2, '0')}${item.episodeTitle ? ` - ${item.episodeTitle}` : ''}`
              : item.episodeTitle || 'Visione serie',
          posterPath: item.posterPath,
          rating: item.rating,
          notes: item.notes,
          typeFallbackLabel: 'TV',
          seriesId: item.seriesId,
          seasonNumber: item.seasonNumber,
        })),
        posters:
          d.seriesList && d.seriesList.length > 0
            ? d.seriesList.map((s) => s.posterPath)
            : [d.primaryPoster],
        bottomTitle: d.uniqueSeriesTitles.join(', '),
      };
    });
    return map;
  }, [currentMonthDaysMap]);

  const handleSelectDate = (dateStr: string) => {
    const [yyyy, mm] = dateStr.split('-').map(Number);
    if (Number.isInteger(yyyy) && Number.isInteger(mm)) {
      setCurrentDate(new Date(yyyy, mm - 1, 1));
    }
  };

  return (
    <MobileTrackerStatsCalendarModal
      isOpen={isOpen}
      onClose={onClose}
      zIndexClass={zIndexClass}
      title="Calendario"
      subtitle="Visioni Serie TV"
      year={year}
      month={month}
      monthName={monthName}
      weeks={weeks}
      daysMap={daysMap}
      totalCount={monthStats.totalEpisodes}
      unitLabel="ep"
      isLoading={isLoading}
      hasLoadIssue={hasLoadIssue}
      loadIssueMessage={loadIssueMessage}
      onRetryMonth={() => {
        void retryMonth();
      }}
      goToPrevMonth={goToPrevMonth}
      goToNextMonth={goToNextMonth}
      goToToday={goToToday}
      onSelectDate={handleSelectDate}
      itemTypeLabelSingular="visione registrata"
      itemTypeLabelPlural="visioni registrate"
    />
  );
};

export default MobileSeriesStatsCalendarModal;
