// src/components/trackers/books/stats/BookCalendarStatsView.tsx
import React, { useMemo, useState } from 'react';
import {
  generateWeeksGrid,
  nomiMesiLungo,
  getFirstDayIndex,
  getDaysInMonth,
} from '@/utils/dateUtils';
import { MediaCalendarHeader } from '@/components/trackers/shared/stats/MediaCalendarHeader';
import {
  MediaStatsCalendarGrid,
  type CalendarGridDayData,
} from '@/components/trackers/shared/stats/MediaStatsCalendarGrid';
import {
  CalendarDayDetailModal,
  type CalendarDayWatchItem,
} from '@/components/trackers/shared/stats/CalendarDayDetailModal';
import type { BookCalendarDayEntry } from '@/types/books';

interface BookCalendarStatsViewProps {
  days: Record<string, BookCalendarDayEntry[]>;
}

export const BookCalendarStatsView: React.FC<BookCalendarStatsViewProps> = ({ days }) => {
  const today = new Date();
  const [currentDate, setCurrentDate] = useState(
    new Date(today.getFullYear(), today.getMonth(), 1)
  );
  const [selectedDay, setSelectedDay] = useState<CalendarGridDayData | null>(null);

  const year = currentDate.getFullYear();
  const month = currentDate.getMonth();
  const isCurrentMonth = year === today.getFullYear() && month === today.getMonth();
  const monthName = nomiMesiLungo[month];

  const weeks = useMemo(() => {
    const firstDayIdx = getFirstDayIndex(year, month);
    const daysInMo = getDaysInMonth(year, month);
    return generateWeeksGrid(firstDayIdx, daysInMo);
  }, [year, month]);

  const { currentMonthDaysMap, monthBooksCount, monthPagesCount } = useMemo(() => {
    const map: Record<number, CalendarGridDayData> = {};
    let pagesTotal = 0;
    const completedSet = new Set<number>();

    Object.entries(days).forEach(([isoKey, entries]) => {
      const parts = isoKey.split('-');
      if (parts.length !== 3) return;
      const y = Number(parts[0]);
      const m = Number(parts[1]) - 1;
      const d = Number(parts[2]);
      if (y !== year || m !== month) return;

      const posters: (string | null | undefined)[] = [];
      let dayPages = 0;
      for (const e of entries) {
        if (e.poster_path && !posters.includes(e.poster_path)) {
          posters.push(e.poster_path);
        }
        dayPages += e.pages_read || 0;
        if (e.type === 'completed') completedSet.add(e.book_id);
      }
      pagesTotal += dayPages;

      map[d] = {
        dayNumber: d,
        dateStr: isoKey,
        hasWatches: entries.length > 0,
        itemCount: entries.length,
        posters,
        bottomTitle: dayPages > 0 ? `+${dayPages} pag.` : entries[0]?.title || null,
      };
    });

    return {
      currentMonthDaysMap: map,
      monthBooksCount: completedSet.size,
      monthPagesCount: pagesTotal,
    };
  }, [days, year, month]);

  const selectedItems = useMemo<CalendarDayWatchItem[]>(() => {
    if (!selectedDay) return [];
    const entries = days[selectedDay.dateStr] || [];
    return entries.map((e, idx) => ({
      id: `${selectedDay.dateStr}-${e.book_id}-${idx}`,
      title: e.title,
      subtitle:
        e.type === 'completed'
          ? 'Libro completato'
          : e.pages_read
          ? `+${e.pages_read} pagine (pag. ${e.to_page ?? ''})`
          : e.to_percent !== null && e.to_percent !== undefined
          ? `${e.to_percent}% completato`
          : 'Sessione di lettura',
      posterPath: e.poster_path,
      rating: e.rating ?? null,
      badgeText: e.duration_minutes ? `${e.duration_minutes} min` : null,
    }));
  }, [days, selectedDay]);

  return (
    <div className="h-full flex flex-col gap-3 min-h-[460px]">
      <MediaCalendarHeader
        year={year}
        month={month}
        monthName={monthName}
        isCurrentMonth={isCurrentMonth}
        onPrevMonth={() => setCurrentDate(new Date(year, month - 1, 1))}
        onNextMonth={() => setCurrentDate(new Date(year, month + 1, 1))}
        onToday={() => setCurrentDate(new Date(today.getFullYear(), today.getMonth(), 1))}
        onDateChange={(dateStr) => {
          const parsed = new Date(dateStr);
          if (!Number.isNaN(parsed.getTime())) {
            setCurrentDate(new Date(parsed.getFullYear(), parsed.getMonth(), 1));
          }
        }}
        rightBadges={
          <div className="flex items-center gap-2">
            <span className="px-2.5 py-1 rounded-full bg-blue-50 text-blue-700 text-xs font-extrabold border border-blue-100">
              {monthPagesCount} pag.
            </span>
            {monthBooksCount > 0 && (
              <span className="px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 text-xs font-extrabold border border-emerald-100">
                {monthBooksCount} {monthBooksCount === 1 ? 'libro' : 'libri'}
              </span>
            )}
          </div>
        }
      />

      <MediaStatsCalendarGrid
        weeks={weeks}
        currentMonthDaysMap={currentMonthDaysMap}
        isCurrentMonth={isCurrentMonth}
        todayDayNumber={today.getDate()}
        onSelectDay={(dayData) => dayData.hasWatches && setSelectedDay(dayData)}
      />

      <CalendarDayDetailModal
        isOpen={Boolean(selectedDay)}
        onClose={() => setSelectedDay(null)}
        dayNumber={selectedDay?.dayNumber ?? 1}
        monthName={monthName}
        year={year}
        itemTypeLabelSingular="sessione registrata"
        itemTypeLabelPlural="sessioni registrate"
        items={selectedItems}
      />
    </div>
  );
};
