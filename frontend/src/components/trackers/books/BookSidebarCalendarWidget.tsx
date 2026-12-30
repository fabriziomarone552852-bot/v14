// src/components/trackers/books/BookSidebarCalendarWidget.tsx
// Calendario colonna laterale Libri con lo stesso identico stile e layout di UpcomingMovieCalendarWidget:
// - Mostra le uscite Italia dai libri in libreria (0 richieste extra) + sessioni e libri completati
//   da GET /trackers/books/reading-calendar caricato in modo differito (dopo che la pagina è pronta).
import React, { useMemo, useState } from 'react';
import {
  generateWeeksGrid,
  getDaysInMonth,
  getFirstDayIndex,
  nomiMesiLungo,
} from '@/utils/dateUtils';
import { useBookReadingCalendar } from '@/hooks/queries/useBookQueries';
import type { BookSummaryItem } from '@/types/books';
import { formatAudioMinutes } from '@/utils/bookDisplayUtils';

export interface BookSidebarCalendarWidgetProps {
  books: ReadonlyArray<BookSummaryItem>;
  isPageReady: boolean;
  onOpenBook: (workId: number) => void;
}

interface CalendarDayEntry {
  key: string;
  workId: number;
  title: string;
  coverUrl: string | null;
  badge: string;
}

export const BookSidebarCalendarWidget: React.FC<BookSidebarCalendarWidgetProps> = ({
  books,
  isPageReady,
  onOpenBook,
}) => {
  const today = new Date();
  const [currentDate, setCurrentDate] = useState(
    () => new Date(today.getFullYear(), today.getMonth(), 1)
  );

  const year = currentDate.getFullYear();
  const month = currentDate.getMonth(); // 0..11

  const handlePrev = () => setCurrentDate(new Date(year, month - 1, 1));
  const handleNext = () => setCurrentDate(new Date(year, month + 1, 1));

  const firstDayIdx = getFirstDayIndex(year, month);
  const daysInMo = getDaysInMonth(year, month);
  const weeks = useMemo(() => generateWeeksGrid(firstDayIdx, daysInMo), [firstDayIdx, daysInMo]);

  // Richiesta differita: parte SOLO dopo che la pagina iniziale (3 richieste) è pronta
  const calendarQuery = useBookReadingCalendar(year, month + 1, {
    enabled: isPageReady,
  });

  const dayMap = useMemo(() => {
    const map: Record<number, CalendarDayEntry[]> = {};
    const pushEntry = (dayNum: number, entry: CalendarDayEntry) => {
      if (dayNum < 1 || dayNum > daysInMo) return;
      if (!map[dayNum]) map[dayNum] = [];
      if (!map[dayNum].some((e) => e.key === entry.key)) {
        map[dayNum].push(entry);
      }
    };

    // 1) Date di uscita Italia dai libri in libreria (equivalente delle uscite Film)
    for (const book of books) {
      const rawDate = book.personal_italy_release_date || book.italy_release_date;
      if (!rawDate) continue;
      const parts = rawDate.split('-');
      if (parts.length !== 3) continue;
      const rY = parseInt(parts[0], 10);
      const rM = parseInt(parts[1], 10) - 1;
      const rD = parseInt(parts[2], 10);
      if (rY === year && rM === month) {
        pushEntry(rD, {
          key: `rel-${book.work_id}`,
          workId: book.work_id,
          title: book.title,
          coverUrl: book.cover_url,
          badge: 'Uscita',
        });
      }
    }

    // 2) Attività reali del mese da /reading-calendar (libri completati e sessioni)
    const calDays = calendarQuery.data?.days ?? [];
    for (const dayObj of calDays) {
      const parts = dayObj.date_str.split('-');
      if (parts.length !== 3) continue;
      const dNum = parseInt(parts[2], 10);

      for (const comp of dayObj.completed_books) {
        pushEntry(dNum, {
          key: `comp-${comp.log_id}`,
          workId: comp.work_id,
          title: comp.book_title,
          coverUrl: comp.cover_url,
          badge: comp.is_reread ? 'Riletto' : 'Letto',
        });
      }

      for (const sess of dayObj.sessions) {
        const badge =
          sess.audio_minutes_delta > 0
            ? `+${formatAudioMinutes(sess.audio_minutes_delta)}`
            : sess.pages_read > 0
            ? `+${sess.pages_read} pag.`
            : 'Sessione';
        pushEntry(dNum, {
          key: `sess-${sess.session_id}`,
          workId: sess.work_id,
          title: sess.book_title,
          coverUrl: sess.cover_url,
          badge,
        });
      }
    }

    return map;
  }, [books, calendarQuery.data, daysInMo, month, year]);

  return (
    <div className="bg-white border border-gray-200 rounded-2xl p-4 shadow-xs relative flex flex-col flex-1 min-h-[290px]">
      {/* Header Calendario identico a UpcomingMovieCalendarWidget */}
      <div className="flex justify-center items-center mb-3 border-b border-gray-100 pb-3 gap-4">
        <button
          type="button"
          onClick={handlePrev}
          className="p-1.5 rounded-lg hover:bg-gray-100 text-gray-600 transition-colors border border-gray-200 shadow-xs bg-white active:scale-95 cursor-pointer"
          title="Mese precedente"
          aria-label="Mese precedente"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M15 19l-7-7 7-7" />
          </svg>
        </button>

        <div className="flex gap-1.5 items-baseline select-none">
          <h3 className="text-lg font-extrabold text-gray-800 capitalize">
            {nomiMesiLungo[month]}
          </h3>
          <span className="text-sm font-bold text-gray-400">{year}</span>
        </div>

        <button
          type="button"
          onClick={handleNext}
          className="p-1.5 rounded-lg hover:bg-gray-100 text-gray-600 transition-colors border border-gray-200 shadow-xs bg-white active:scale-95 cursor-pointer"
          title="Mese successivo"
          aria-label="Mese successivo"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M9 5l7 7-7 7" />
          </svg>
        </button>
      </div>

      {/* Intestazione Giorni Settimana */}
      <div className="grid grid-cols-7 gap-1 text-center mb-1 shrink-0">
        {['L', 'M', 'M', 'G', 'V', 'S', 'D'].map((d, i) => (
          <div key={i} className="text-xs font-bold text-gray-400 uppercase py-1">
            {d}
          </div>
        ))}
      </div>

      {/* Griglia Calendario */}
      <div className="grid grid-cols-7 gap-1 flex-1 min-h-0 pb-1 auto-rows-fr">
        {weeks.map((week, wIdx) => (
          <React.Fragment key={wIdx}>
            {week.map((day, dIdx) => {
              if (day === null) {
                return (
                  <div key={`empty-${wIdx}-${dIdx}`} className="p-2 border-transparent min-h-0" />
                );
              }

              const isToday =
                year === today.getFullYear() &&
                month === today.getMonth() &&
                day === today.getDate();
              const entries = dayMap[day] || null;

              let dayClasses =
                'w-8 h-8 flex items-center justify-center rounded-full text-xs font-bold transition-colors select-none';

              if (isToday) {
                if (entries) {
                  dayClasses +=
                    ' bg-blue-500 text-white shadow-md ring-4 ring-amber-200 hover:bg-blue-600';
                } else {
                  dayClasses +=
                    ' bg-amber-500 text-white shadow-md ring-4 ring-amber-100 hover:bg-amber-600';
                }
              } else if (entries) {
                dayClasses +=
                  ' bg-blue-500 text-white shadow-md hover:bg-blue-600 ring-2 ring-blue-200';
              } else {
                dayClasses += ' text-gray-700 hover:bg-gray-100';
              }

              let tooltipPosClass = 'bottom-full mb-2';
              if (wIdx === 0 || wIdx === 1) tooltipPosClass = 'top-full mt-2';

              let tooltipAlignClass = 'left-1/2 -translate-x-1/2';
              if (dIdx === 0 || dIdx === 1) tooltipAlignClass = 'left-0';
              if (dIdx === 5 || dIdx === 6) tooltipAlignClass = 'right-0';

              return (
                <div
                  key={dIdx}
                  className="relative p-1 flex items-center justify-center cursor-pointer group min-h-0"
                >
                  <span className={dayClasses}>{day}</span>

                  {entries && (
                    <div
                      className={`absolute ${tooltipPosClass} ${tooltipAlignClass} bg-slate-900 text-white rounded-xl shadow-2xl p-3 border border-slate-800 text-xs z-[100] w-52 opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all duration-200 pointer-events-none group-hover:pointer-events-auto`}
                    >
                      <div className="font-extrabold text-[11px] text-blue-300 uppercase tracking-wider border-b border-slate-700 pb-1 mb-2 text-left">
                        {`${day} ${nomiMesiLungo[month]}`}
                      </div>

                      <div className="flex flex-col gap-1.5 max-h-44 overflow-y-auto pr-0.5 custom-scrollbar">
                        {entries.map((entry) => (
                          <div
                            key={entry.key}
                            onClick={(e) => {
                              e.stopPropagation();
                              onOpenBook(entry.workId);
                            }}
                            className="bg-slate-800/90 rounded-lg p-1.5 text-[11px] font-medium text-slate-200 flex items-center gap-2 border-l-2 border-blue-500 text-left hover:bg-slate-700 cursor-pointer transition-colors"
                          >
                            <img
                              src={entry.coverUrl || '/no-poster.png'}
                              alt={entry.title}
                              className="w-6 h-9 object-cover rounded shrink-0 shadow-xs"
                            />
                            <div className="flex flex-col min-w-0 flex-1">
                              <span className="font-bold truncate text-white" title={entry.title}>
                                {entry.title}
                              </span>
                              <span className="text-[10px] text-blue-300 font-semibold">
                                {entry.badge}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </React.Fragment>
        ))}
      </div>

      {calendarQuery.isError && (
        <div className="mt-2 pt-2 border-t border-gray-100 flex items-center justify-between text-[11px] text-amber-700">
          <span>Calendario non aggiornato</span>
          <button
            type="button"
            onClick={() => void calendarQuery.refetch()}
            className="font-bold text-blue-600 hover:underline cursor-pointer"
          >
            Riprova
          </button>
        </div>
      )}
    </div>
  );
};

export default BookSidebarCalendarWidget;
