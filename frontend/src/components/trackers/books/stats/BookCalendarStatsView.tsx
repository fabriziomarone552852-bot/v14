// src/components/trackers/books/stats/BookCalendarStatsView.tsx
// Tab "Calendario" Statistiche Libri allineata 1:1 a MovieCalendarStatsView:
// - Carica un mese per volta SOLO quando la tab è aperta (`useBookReadingCalendar`).
// - Copertine dei libri letti/finiti nel giorno, tocco sul giorno -> dettaglio, tocco sul libro -> scheda.
import React, { useEffect, useMemo, useState } from 'react';
import { useBookReadingCalendar } from '@/hooks/queries/useBookQueries';
import { useQueryLoadGuard } from '@/hooks/ui/useQueryLoadGuard';
import { bookKeys } from '@/hooks/queries/bookKeys';
import { CalendarIcon } from '@/components/shared/utils/CalendarTimeIcons';
import {
  CalendarDayDetailModal,
  MediaCalendarHeader,
  MediaStatsCalendarGrid,
  type CalendarDayWatchItem,
  type CalendarGridDayData,
} from '@/components/trackers/shared/stats';
import type { BookReadingCalendarDayResponse } from '@/types/bookStats';

export interface BookCalendarStatsViewProps {
  onOpenBook?: (workId: number) => void;
}

const MONTH_NAMES = [
  'Gennaio', 'Febbraio', 'Marzo', 'Aprile', 'Maggio', 'Giugno',
  'Luglio', 'Agosto', 'Settembre', 'Ottobre', 'Novembre', 'Dicembre',
];

function buildCalendarWeeks(year: number, monthIndex: number): (number | null)[][] {
  const firstDay = new Date(year, monthIndex, 1);
  const daysInMonth = new Date(year, monthIndex + 1, 0).getDate();
  const startOffset = (firstDay.getDay() + 6) % 7; // Lunedì = 0
  const cells: (number | null)[] = [];
  for (let i = 0; i < startOffset; i += 1) cells.push(null);
  for (let d = 1; d <= daysInMonth; d += 1) cells.push(d);
  while (cells.length % 7 !== 0) cells.push(null);
  const weeks: (number | null)[][] = [];
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7));
  return weeks;
}

interface BookCalendarDayRowItem extends CalendarDayWatchItem {
  workId: number;
}

export const BookCalendarStatsView: React.FC<BookCalendarStatsViewProps> = ({ onOpenBook }) => {
  const [currentDate, setCurrentDate] = useState<Date>(() => {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), 1);
  });
  const [selectedDay, setSelectedDay] = useState<{
    dayNumber: number;
    raw: BookReadingCalendarDayResponse;
  } | null>(null);

  const year = currentDate.getFullYear();
  const month = currentDate.getMonth(); // 0..11
  const monthName = MONTH_NAMES[month];

  useEffect(() => {
    setSelectedDay(null);
  }, [year, month]);

  const calQuery = useBookReadingCalendar(year, month + 1, { enabled: true });
  const loadGuard = useQueryLoadGuard({
    enabled: true,
    queryKey: bookKeys.readingCalendar(year, month + 1),
    isPending: calQuery.isPending && calQuery.data === undefined,
    isFetching: calQuery.isFetching,
    isError: calQuery.isError && calQuery.data === undefined,
    isPaused: calQuery.fetchStatus === 'paused',
    refetch: calQuery.refetch,
  });

  const weeks = useMemo(() => buildCalendarWeeks(year, month), [year, month]);

  // "Oggi" usa sempre today_rome dal server quando disponibile (mezzanotte italiana Europe/Rome)
  const todayParts = useMemo(() => {
    const romeStr = calQuery.data?.today_rome;
    if (romeStr && /^\d{4}-\d{2}-\d{2}$/.test(romeStr)) {
      const [y, m, d] = romeStr.split('-').map(Number);
      return { year: y, month: m - 1, day: d };
    }
    const now = new Date();
    return { year: now.getFullYear(), month: now.getMonth(), day: now.getDate() };
  }, [calQuery.data?.today_rome]);

  const isCurrentMonth = todayParts.year === year && todayParts.month === month;

  const { dayMapRaw, gridDaysMap, activeDaysCount } = useMemo(() => {
    const rawMap: Record<number, BookReadingCalendarDayResponse> = {};
    const gridMap: Record<number, CalendarGridDayData> = {};
    let active = 0;
    for (const day of calQuery.data?.days || []) {
      const dayNum = Number(day.date_str.split('-')[2]);
      if (!Number.isFinite(dayNum)) continue;
      rawMap[dayNum] = day;
      const posters: string[] = [];
      const titles: string[] = [];
      const pushBook = (title: string, cover: string | null) => {
        if (!titles.includes(title)) titles.push(title);
        if (cover && !posters.includes(cover)) posters.push(cover);
      };
      for (const cb of day.completed_books || []) pushBook(cb.book_title, cb.cover_url);
      for (const s of day.sessions || []) pushBook(s.book_title, s.cover_url);
      const count = (day.completed_books?.length ?? 0) + (day.sessions?.length ?? 0);
      if (count > 0) active += 1;
      gridMap[dayNum] = {
        dayNumber: dayNum,
        dateStr: day.date_str,
        hasWatches: count > 0,
        itemCount: count,
        posters,
        bottomTitle: titles.join(', '),
      };
    }
    return { dayMapRaw: rawMap, gridDaysMap: gridMap, activeDaysCount: active };
  }, [calQuery.data?.days]);

  const dayDetailItems = useMemo<BookCalendarDayRowItem[]>(() => {
    if (!selectedDay) return [];
    const rows: BookCalendarDayRowItem[] = [];
    for (const cb of selectedDay.raw.completed_books || []) {
      const parts = [cb.is_reread ? 'Rilettura completata' : 'Completato'];
      if (cb.residual_pages > 0) parts.push(`+${cb.residual_pages} pag.`);
      if (cb.residual_audio_minutes > 0) parts.push(`+${cb.residual_audio_minutes} min`);
      rows.push({
        id: `log-${cb.log_id}`,
        workId: cb.work_id,
        title: cb.book_title,
        subtitle: parts.join(' · '),
        posterPath: cb.cover_url,
        rating: cb.rating,
        platformName: cb.reading_format === 'audiobook' ? 'Audiolibro' : cb.reading_format === 'ebook' ? 'eBook' : 'Carta',
      });
    }
    for (const s of selectedDay.raw.sessions || []) {
      const unitLabel =
        s.audio_minutes_delta > 0
          ? `${s.audio_minutes_delta} min ascoltati`
          : `${s.pages_read} pag. lette`;
      const hourLabel = s.session_rome_hour != null ? ` · ore ${String(s.session_rome_hour).padStart(2, '0')}:00` : '';
      rows.push({
        id: `sess-${s.session_id}`,
        workId: s.work_id,
        title: s.book_title,
        subtitle: `Sessione: ${unitLabel}${hourLabel}`,
        posterPath: s.cover_url,
        platformName: s.reading_format === 'audiobook' ? 'Audiolibro' : s.reading_format === 'ebook' ? 'eBook' : 'Carta',
      });
    }
    return rows;
  }, [selectedDay]);

  const handleDateChange = (dateStr: string) => {
    const [yyyy, mm] = dateStr.split('-').map(Number);
    if (yyyy && mm) setCurrentDate(new Date(yyyy, mm - 1, 1));
  };

  return (
    <div className="flex flex-col h-full gap-2.5 overflow-hidden text-left">
      <MediaCalendarHeader
        year={year}
        month={month}
        monthName={monthName}
        onPrevMonth={() => setCurrentDate(new Date(year, month - 1, 1))}
        onNextMonth={() => setCurrentDate(new Date(year, month + 1, 1))}
        onToday={() => setCurrentDate(new Date(todayParts.year, todayParts.month, 1))}
        onDateChange={handleDateChange}
        isCurrentMonth={isCurrentMonth}
        todayLabel="Mese Corrente"
        rightBadges={
          loadGuard.isLoading || loadGuard.hasLoadIssue ? null : (
            <>
              <div className="flex items-center gap-1.5 px-2.5 py-1 bg-blue-50 border border-blue-200 rounded-lg whitespace-nowrap">
                <CalendarIcon className="w-3.5 h-3.5 text-blue-500" />
                <span className="text-xs font-bold text-blue-700">
                  {calQuery.data?.total_books_completed ?? 0}{' '}
                  {(calQuery.data?.total_books_completed ?? 0) === 1 ? 'libro finito' : 'libri finiti'}
                </span>
              </div>
              {(calQuery.data?.total_pages ?? 0) > 0 && (
                <div className="px-2.5 py-1 bg-indigo-50 border border-indigo-200 rounded-lg text-xs font-bold text-indigo-700 whitespace-nowrap">
                  {(calQuery.data?.total_pages ?? 0).toLocaleString('it-IT')} pag.
                </div>
              )}
              {activeDaysCount > 0 && (
                <div className="px-2.5 py-1 bg-amber-50 border border-amber-200 rounded-lg text-xs font-bold text-amber-700 whitespace-nowrap">
                  {activeDaysCount} gg
                </div>
              )}
            </>
          )
        }
      />

      <MediaStatsCalendarGrid
        weeks={weeks}
        currentMonthDaysMap={gridDaysMap}
        isCurrentMonth={isCurrentMonth}
        todayDayNumber={todayParts.day}
        countUnitShort="att."
        isLoading={loadGuard.isLoading}
        hasLoadIssue={loadGuard.hasLoadIssue}
        loadIssueMessage={loadGuard.loadIssueMessage}
        onRetryMonth={() => {
          void loadGuard.retry();
        }}
        loadingTestId="desktop-book-calendar-loading"
        onSelectDay={(dayData) => {
          const raw = dayMapRaw[dayData.dayNumber];
          if (raw) setSelectedDay({ dayNumber: dayData.dayNumber, raw });
        }}
      />

      <CalendarDayDetailModal
        isOpen={Boolean(selectedDay && dayDetailItems.length > 0)}
        onClose={() => setSelectedDay(null)}
        dayNumber={selectedDay?.dayNumber || 1}
        monthName={monthName}
        year={year}
        headerTitlePrefix="Letture di"
        closeAriaLabel="Chiudi dettaglio letture"
        fallbackIcon="📖"
        itemTypeLabelSingular="attività di lettura"
        itemTypeLabelPlural="attività di lettura"
        items={dayDetailItems}
        onItemClick={
          onOpenBook
            ? (item) => {
                const match = dayDetailItems.find((r) => r.id === item.id);
                if (match) {
                  setSelectedDay(null);
                  onOpenBook(match.workId);
                }
              }
            : undefined
        }
      />
    </div>
  );
};

export default BookCalendarStatsView;
