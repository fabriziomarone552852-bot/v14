// src/components/trackers/books/UpcomingBookCalendarWidget.tsx
import React, { useMemo, useState } from 'react';
import {
  generateWeeksGrid,
  nomiMesiLungo,
  getFirstDayIndex,
  getDaysInMonth,
} from '@/utils/dateUtils';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';
import type { Book } from '@/types/books';

interface UpcomingBookCalendarWidgetProps {
  books: Book[];
  openBookDetail: (book: Book) => void;
}

interface DayBookMarker {
  book: Book;
  kind: 'release' | 'session' | 'completed';
  label: string;
}

export const UpcomingBookCalendarWidget: React.FC<UpcomingBookCalendarWidgetProps> = ({
  books,
  openBookDetail,
}) => {
  const today = new Date();
  const [currentDate, setCurrentDate] = useState(
    new Date(today.getFullYear(), today.getMonth(), 1)
  );
  const [selectedDay, setSelectedDay] = useState<number | null>(null);

  const year = currentDate.getFullYear();
  const month = currentDate.getMonth();

  const handlePrev = () => {
    setSelectedDay(null);
    setCurrentDate(new Date(year, month - 1, 1));
  };
  const handleNext = () => {
    setSelectedDay(null);
    setCurrentDate(new Date(year, month + 1, 1));
  };

  const firstDayIdx = getFirstDayIndex(year, month);
  const daysInMo = getDaysInMonth(year, month);
  const weeks = generateWeeksGrid(firstDayIdx, daysInMo);

  const dayMap = useMemo(() => {
    const map: Record<number, DayBookMarker[]> = {};
    const addMarker = (d: Date, marker: DayBookMarker) => {
      if (d.getFullYear() !== year || d.getMonth() !== month) return;
      const dayNum = d.getDate();
      if (!map[dayNum]) map[dayNum] = [];
      if (!map[dayNum].some((x) => x.book.book_id === marker.book.book_id && x.kind === marker.kind)) {
        map[dayNum].push(marker);
      }
    };

    for (const book of books) {
      if (book.status === 'to_read' && book.italy_release_date) {
        const parts = book.italy_release_date.split('-');
        if (parts.length === 3) {
          addMarker(new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2])), {
            book,
            kind: 'release',
            label: 'Uscita IT',
          });
        }
      }
      for (const s of book.reading_sessions || []) {
        const dt = new Date(s.session_date);
        if (!Number.isNaN(dt.getTime())) {
          addMarker(dt, {
            book,
            kind: 'session',
            label: s.pages_read > 0 ? `+${s.pages_read} pag.` : `${s.to_percent ?? 0}%`,
          });
        }
      }
      for (const l of book.logs || []) {
        if (l.finished_at) {
          const dt = new Date(l.finished_at);
          if (!Number.isNaN(dt.getTime())) {
            addMarker(dt, { book, kind: 'completed', label: 'Letto' });
          }
        }
      }
    }
    return map;
  }, [books, year, month]);

  const selectedItems = selectedDay ? dayMap[selectedDay] || [] : [];

  return (
    <div className="bg-white border border-gray-200 rounded-2xl p-4 shadow-xs relative flex flex-col h-full">
      {/* Header Calendario identico a Film e Serie TV */}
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
                return <div key={`empty-${wIdx}-${dIdx}`} className="p-2 border-transparent min-h-0" />;
              }

              const isToday =
                year === today.getFullYear() &&
                month === today.getMonth() &&
                day === today.getDate();
              const markers = dayMap[day] || null;
              const hasRelease = markers?.some((m) => m.kind === 'release');
              const hasCompleted = markers?.some((m) => m.kind === 'completed');

              let dayClasses =
                'w-8 h-8 flex items-center justify-center rounded-full text-xs font-bold transition-colors select-none';
              if (isToday) {
                dayClasses += ' bg-blue-600 text-white shadow-sm';
              } else if (hasCompleted) {
                dayClasses += ' bg-emerald-100 text-emerald-800 hover:bg-emerald-200 cursor-pointer';
              } else if (hasRelease) {
                dayClasses += ' bg-indigo-100 text-indigo-800 hover:bg-indigo-200 cursor-pointer';
              } else if (markers) {
                dayClasses += ' bg-amber-100 text-amber-800 hover:bg-amber-200 cursor-pointer';
              } else {
                dayClasses += ' text-gray-600 hover:bg-gray-100';
              }

              return (
                <div
                  key={`day-${day}`}
                  onClick={() => markers && setSelectedDay(selectedDay === day ? null : day)}
                  className="flex items-center justify-center relative"
                >
                  <span className={dayClasses}>{day}</span>
                </div>
              );
            })}
          </React.Fragment>
        ))}
      </div>

      {/* Dettaglio rapido giorno selezionato */}
      {selectedItems.length > 0 && (
        <div className="mt-2 pt-2 border-t border-gray-100 space-y-1.5 max-h-28 overflow-y-auto custom-scrollbar shrink-0">
          {selectedItems.map((m, idx) => {
            const img = resolveTrackerImageUrl(m.book.custom_poster_path || m.book.cover_url, 'w200');
            return (
              <div
                key={`${m.book.book_id}-${idx}`}
                onClick={() => openBookDetail(m.book)}
                className="flex items-center gap-2 p-1.5 rounded-lg hover:bg-gray-50 cursor-pointer"
              >
                <div className="w-6 h-9 rounded overflow-hidden bg-gray-100 shrink-0">
                  {img && <img src={img} alt={m.book.title} className="w-full h-full object-cover" />}
                </div>
                <span className="text-xs font-bold text-gray-800 truncate flex-1">{m.book.title}</span>
                <span className="text-[10px] font-bold text-blue-600 shrink-0">{m.label}</span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
