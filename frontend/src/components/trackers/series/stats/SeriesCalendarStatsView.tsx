// src/components/trackers/SeriesStatsViews/SeriesCalendarStatsView.tsx
import React, { useState, useMemo } from 'react';
import { useSeriesWatchCalendar } from '@/hooks/trackers/useSeriesWatchCalendar';
import type { DayWatchSummary } from '@/hooks/trackers/useSeriesWatchCalendar';
import { CalendarIcon } from '@/components/shared/utils/CalendarTimeIcons';
import { LoadingIcon } from '@/components/shared/utils/Icons';
import {
  MediaCalendarHeader,
  MediaStatsCalendarGrid,
  CalendarDayDetailModal,
  type CalendarGridDayData,
  type CalendarDayWatchItem,
} from '@/components/trackers/shared/stats';

export const SeriesCalendarStatsView: React.FC = () => {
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
  } = useSeriesWatchCalendar();

  const [selectedDay, setSelectedDay] = useState<DayWatchSummary | null>(null);

  const today = new Date();
  const isCurrentMonth = today.getFullYear() === year && today.getMonth() === month;

  const handleDateChange = (dateStr: string) => {
    const [yyyy, mm] = dateStr.split('-').map(Number);
    setCurrentDate(new Date(yyyy, mm - 1, 1));
  };

  const gridDaysMap: Record<number, CalendarGridDayData> = useMemo(() => {
    const map: Record<number, CalendarGridDayData> = {};
    Object.entries(currentMonthDaysMap).forEach(([dayStr, d]) => {
      const dayNum = Number(dayStr);
      map[dayNum] = {
        dayNumber: dayNum,
        dateStr: d.dateStr,
        hasWatches: d.items.length > 0,
        itemCount: d.items.length,
        posters: d.seriesList.map((s) => s.posterPath),
        bottomTitle: d.uniqueSeriesTitles.join(', '),
      };
    });
    return map;
  }, [currentMonthDaysMap]);

  const dayDetailItems: CalendarDayWatchItem[] = useMemo(() => {
    if (!selectedDay) return [];
    return selectedDay.items.map((item, idx) => ({
      id: `${item.episodeId}-${idx}`,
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
      seriesId: item.seriesId,
      seasonNumber: item.seasonNumber,
    }));
  }, [selectedDay]);

  return (
    <div className="flex flex-col h-full gap-2.5 overflow-hidden text-left">
      {/* 1. Header Mese Unificato */}
      <MediaCalendarHeader
        year={year}
        month={month}
        monthName={monthName}
        onPrevMonth={goToPrevMonth}
        onNextMonth={goToNextMonth}
        onToday={goToToday}
        onDateChange={handleDateChange}
        isCurrentMonth={isCurrentMonth}
        todayLabel="Mese Corrente"
        rightBadges={
          isLoading ? (
            <div
              data-testid="desktop-series-calendar-loading"
              className="flex items-center gap-1.5 px-2.5 py-1 bg-blue-50 border border-blue-200 rounded-lg whitespace-nowrap"
            >
              <LoadingIcon className="w-3.5 h-3.5 animate-spin text-blue-500" />
              <span className="text-xs font-bold text-blue-700">Caricamento...</span>
            </div>
          ) : hasLoadIssue ? (
            <button
              type="button"
              data-testid="desktop-series-calendar-header-retry"
              onClick={() => {
                void retryMonth();
              }}
              className="flex items-center gap-1.5 px-2.5 py-1 bg-amber-50 hover:bg-amber-100 border border-amber-200 rounded-lg text-xs font-extrabold text-amber-800 whitespace-nowrap cursor-pointer"
            >
              <span>Non caricato · Riprova</span>
            </button>
          ) : (
            <>
              <div className="flex items-center gap-1.5 px-2.5 py-1 bg-blue-50 border border-blue-200 rounded-lg whitespace-nowrap">
                <CalendarIcon className="w-3.5 h-3.5 text-blue-500" />
                <span className="text-xs font-bold text-blue-700">
                  {monthStats.totalEpisodes}{' '}
                  {monthStats.totalEpisodes === 1 ? 'episodio' : 'episodi'}
                </span>
              </div>

              {monthStats.uniqueSeriesCount > 0 && (
                <div className="px-2.5 py-1 bg-emerald-50 border border-emerald-200 rounded-lg text-xs font-bold text-emerald-700 whitespace-nowrap">
                  {monthStats.uniqueSeriesCount} serie
                </div>
              )}

              {monthStats.activeDaysCount > 0 && (
                <div className="px-2.5 py-1 bg-amber-50 border border-amber-200 rounded-lg text-xs font-bold text-amber-700 whitespace-nowrap">
                  {monthStats.activeDaysCount} gg
                </div>
              )}
            </>
          )
        }
      />

      {hasLoadIssue && (
        <div
          data-testid="desktop-calendar-load-issue"
          className="px-3.5 py-2.5 rounded-xl bg-amber-50 border border-amber-200 flex items-center justify-between gap-3 shrink-0"
        >
          <span className="text-xs font-bold text-amber-900">
            {loadIssueMessage || 'Impossibile caricare le visioni del mese.'}
          </span>
          <button
            type="button"
            data-testid="desktop-calendar-retry-btn"
            onClick={() => {
              void retryMonth();
            }}
            className="px-3 py-1 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-extrabold cursor-pointer shrink-0"
          >
            Riprova
          </button>
        </div>
      )}

      {/* 2. Griglia Calendario Standardizzata (mostrata sempre anche vuota) */}
      <MediaStatsCalendarGrid
        weeks={weeks}
        currentMonthDaysMap={gridDaysMap}
        isCurrentMonth={isCurrentMonth}
        todayDayNumber={today.getDate()}
        countUnitShort="ep"
        isLoading={isLoading}
        onSelectDay={(dayData) => {
          const raw = currentMonthDaysMap[dayData.dayNumber];
          if (raw) setSelectedDay(raw);
        }}
      />

      {/* 3. Modal Dettaglio Visioni */}
      <CalendarDayDetailModal
        isOpen={Boolean(selectedDay && selectedDay.items.length > 0)}
        onClose={() => setSelectedDay(null)}
        dayNumber={selectedDay?.dayNumber || 1}
        monthName={monthName}
        year={year}
        itemTypeLabelSingular="episodio registrato"
        itemTypeLabelPlural="episodi registrati"
        items={dayDetailItems}
      />
    </div>
  );
};

export default SeriesCalendarStatsView;
