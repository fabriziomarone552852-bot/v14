import React from 'react';
import { LoadingIcon } from '@/components/shared/utils/Icons';
import { DayCellPostersGrid } from './DayCellPostersGrid';

export interface CalendarGridDayData {
  dayNumber: number;
  dateStr: string;
  hasWatches: boolean;
  itemCount: number;
  posters?: (string | null | undefined)[];
  bottomTitle?: string | null;
}

export interface MediaStatsCalendarGridProps {
  weeks: (number | null)[][];
  currentMonthDaysMap: Record<number, CalendarGridDayData>;
  isCurrentMonth: boolean;
  todayDayNumber: number;
  countUnitShort?: string;
  isLoading?: boolean;
  hasLoadIssue?: boolean;
  loadIssueMessage?: string | null;
  onRetryMonth?: () => void;
  loadingTestId?: string;
  onSelectDay: (dayData: CalendarGridDayData) => void;
  className?: string;
}

export const MediaStatsCalendarGrid: React.FC<MediaStatsCalendarGridProps> = ({
  weeks,
  currentMonthDaysMap,
  isCurrentMonth,
  todayDayNumber,
  countUnitShort = '',
  isLoading = false,
  hasLoadIssue = false,
  loadIssueMessage,
  onRetryMonth,
  loadingTestId = 'desktop-calendar-grid-loading',
  onSelectDay,
  className = '',
}) => {
  return (
    <div
      className={`flex-1 min-h-0 bg-white border border-slate-200 rounded-2xl p-2.5 shadow-xs flex flex-col overflow-hidden ${className}`}
    >
      {/* Intestazione Giorni Settimana (sempre fissa, fuori dall'overlay) */}
      <div className="grid grid-cols-7 gap-1.5 pb-1 border-b border-slate-100 text-center shrink-0">
        {[
          'Lunedì',
          'Martedì',
          'Mercoledì',
          'Giovedì',
          'Venerdì',
          'Sabato',
          'Domenica',
        ].map((d) => (
          <div
            key={d}
            className="text-[11px] font-extrabold text-slate-400 uppercase tracking-wider py-0.5"
          >
            {d}
          </div>
        ))}
      </div>

      {/* Contenitore relativo della sola griglia giorni: l'overlay copre solo quest'area */}
      <div className="relative flex-1 min-h-0 pt-1.5 flex flex-col">
        <div
          className={`grid grid-cols-7 gap-1.5 flex-1 min-h-0 h-full transition-opacity duration-150 ${
            isLoading || hasLoadIssue ? 'opacity-55 pointer-events-none' : ''
          }`}
          style={{
            gridTemplateRows: `repeat(${weeks.length || 5}, minmax(0, 1fr))`,
          }}
        >
          {weeks.map((week, wIdx) => (
            <React.Fragment key={`week-${wIdx}`}>
              {week.map((day, dIdx) => {
                if (day === null) {
                  return (
                    <div
                      key={`empty-${wIdx}-${dIdx}`}
                      className="bg-slate-50/30 border border-dashed border-slate-200/60 rounded-xl min-h-0 h-full"
                    />
                  );
                }

                const isToday = isCurrentMonth && day === todayDayNumber;
                const dayData = currentMonthDaysMap[day];
                const hasWatches = Boolean(dayData && dayData.hasWatches);
                const hasPosters = Boolean(hasWatches && dayData?.posters && dayData.posters.length > 0);

                return (
                  <div
                    key={`day-${day}`}
                    onClick={() => {
                      if (hasWatches && dayData) {
                        onSelectDay(dayData);
                      }
                    }}
                    className={`relative rounded-xl border transition-colors flex flex-col overflow-hidden select-none min-h-0 h-full ${
                      hasWatches
                        ? hasPosters
                          ? 'cursor-pointer hover:shadow-md hover:border-blue-400 border-slate-300 z-0 hover:z-10'
                          : 'cursor-pointer hover:shadow-md hover:border-blue-400 border-blue-200 bg-blue-50/75 z-0 hover:z-10'
                        : 'border-slate-200/70 bg-white hover:bg-slate-50/60'
                    } ${isToday ? 'ring-2 ring-blue-500 border-blue-500' : ''}`}
                  >
                    {hasPosters && dayData?.posters && (
                      <DayCellPostersGrid posters={dayData.posters} />
                    )}

                    <div className="relative z-10 flex items-center justify-between p-1 sm:p-1.5">
                      <span
                        className={`text-[11px] sm:text-xs leading-none px-1.5 py-0.5 rounded-md ${
                          hasPosters
                            ? 'bg-black/60 text-white backdrop-blur-xs font-black'
                            : hasWatches
                            ? 'bg-blue-600 text-white font-black shadow-2xs'
                            : isToday
                            ? 'bg-blue-500 text-white font-extrabold shadow-xs'
                            : 'text-slate-700 font-bold'
                        }`}
                      >
                        {day}
                      </span>

                      {hasWatches && dayData && dayData.itemCount > 1 && (
                        <span className="text-[9px] font-black px-1.5 py-0.5 rounded-full bg-blue-600 text-white shadow-xs">
                          {dayData.itemCount} {countUnitShort}
                        </span>
                      )}
                    </div>

                    {hasWatches && dayData?.bottomTitle && (
                      <div className="relative z-10 mt-auto p-1 sm:p-1.5 w-full min-h-0">
                        <p
                          className={`text-[9px] sm:text-[10px] font-extrabold truncate leading-tight ${
                            hasPosters ? 'text-white drop-shadow-md' : 'text-slate-800'
                          }`}
                        >
                          {dayData.bottomTitle}
                        </p>
                      </div>
                    )}
                  </div>
                );
              })}
            </React.Fragment>
          ))}
        </div>

        {/* Overlay solo cerchio di caricamento (nessun testo, zero spostamento layout) */}
        {isLoading && (
          <div
            data-testid={loadingTestId}
            aria-label="Caricamento calendario"
            className="absolute inset-0 z-20 flex items-center justify-center bg-white/45 backdrop-blur-[1px] rounded-xl pointer-events-none animate-fadeIn"
          >
            <div className="bg-white/95 p-3 rounded-full shadow-md border border-slate-100">
              <LoadingIcon className="w-7 h-7 text-blue-600 animate-spin" />
            </div>
          </div>
        )}

        {/* Overlay errore / timeout con pulsante "Riprova" (frecce mese e chiusura restano cliccabili) */}
        {!isLoading && hasLoadIssue && (
          <div className="absolute inset-0 z-20 flex items-center justify-center bg-white/65 backdrop-blur-[1px] rounded-xl p-4 animate-fadeIn">
            <div
              data-testid="desktop-calendar-load-issue"
              className="max-w-sm w-full px-4 py-3 rounded-2xl bg-amber-50/95 border border-amber-200 shadow-lg flex flex-col items-center text-center gap-2.5"
            >
              <span className="text-xs font-bold text-amber-900 leading-snug">
                {loadIssueMessage || 'Impossibile caricare le visioni del mese.'}
              </span>
              {onRetryMonth && (
                <button
                  type="button"
                  data-testid="desktop-calendar-retry-btn"
                  onClick={onRetryMonth}
                  className="px-3.5 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-extrabold cursor-pointer shadow-xs transition-colors"
                >
                  Riprova
                </button>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default MediaStatsCalendarGrid;
