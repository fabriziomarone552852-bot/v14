// src/mobile/components/trackers/stats/MobileTrackerStatsCalendarModal.tsx
import React, { useState, useEffect, useRef } from 'react';
import { useBackHandlerRef } from '@/utils/backButtonManager';
import {
  shouldAcceptSwipeEnd,
  shouldAcceptSwipeStart,
  type SwipeStartPoint,
} from '@/mobile/hooks/touchSwipeGuard';
import { LoadingIcon, UndoIcon } from '@/components/shared/utils/Icons';
import DatePicker from '@/components/shared/utils/DatePicker/DatePicker';
import { DayCellPostersGrid } from '@/components/trackers/shared/stats/DayCellPostersGrid';
import { MobileCalendarDayDetailDialog } from './MobileCalendarDayDetailDialog';
import { MobileFullscreenModalShell } from '@/mobile/components/common/MobileFullscreenModalShell';

export interface MobileCalendarItemDetail {
  id: string | number;
  title: string;
  subtitle?: string | null;
  posterPath?: string | null;
  rating?: number | null;
  notes?: string | null;
  typeFallbackLabel?: string;
  seriesId?: number;
  seasonNumber?: number;
}

export interface MobileCalendarDayData {
  dayNumber: number;
  dateStr: string;
  items: MobileCalendarItemDetail[];
  posters?: (string | null | undefined)[];
  bottomTitle?: string | null;
}

export interface MobileTrackerStatsCalendarModalProps {
  isOpen: boolean;
  onClose: () => void;
  zIndexClass?: string;
  title?: string;
  subtitle: string;
  year: number;
  month: number;
  monthName: string;
  weeks: (number | null)[][];
  daysMap: Record<number, MobileCalendarDayData>;
  totalCount: number;
  unitLabel: string;
  isLoading?: boolean;
  hasLoadIssue?: boolean;
  loadIssueMessage?: string | null;
  onRetryMonth?: () => void;
  goToPrevMonth: () => void;
  goToNextMonth: () => void;
  goToToday: () => void;
  onSelectDate?: (dateStr: string) => void;
  itemTypeLabelSingular?: string;
  itemTypeLabelPlural?: string;
}

export const MobileTrackerStatsCalendarModal: React.FC<MobileTrackerStatsCalendarModalProps> = ({
  isOpen,
  onClose,
  zIndexClass = 'z-[10030]',
  title = 'Calendario',
  subtitle,
  year,
  month,
  monthName,
  weeks,
  daysMap,
  totalCount,
  unitLabel,
  isLoading = false,
  hasLoadIssue = false,
  loadIssueMessage,
  onRetryMonth,
  goToPrevMonth,
  goToNextMonth,
  goToToday,
  onSelectDate,
  itemTypeLabelSingular = 'visione registrata',
  itemTypeLabelPlural = 'visioni registrate',
}) => {
  const [selectedDay, setSelectedDay] = useState<MobileCalendarDayData | null>(null);
  const [isDatePickerOpen, setIsDatePickerOpen] = useState(false);

  useEffect(() => {
    setSelectedDay(null);
  }, [year, month]);

  useEffect(() => {
    if (!isOpen) {
      setIsDatePickerOpen(false);
    }
  }, [isOpen]);

  // Supporto Tasto Indietro Hardware/Gesture Android (espone l'ID nello stack LIFO per lo swipe interno)
  const backHandlerIdRef = useBackHandlerRef(
    isOpen,
    () => {
      if (isDatePickerOpen) {
        setIsDatePickerOpen(false);
        return true;
      }
      if (selectedDay) {
        setSelectedDay(null);
        return true;
      }
      onClose();
      return true;
    },
    20
  );

  // Gesture Touch Swipe Verticale per scorrere i mesi in alto e in basso
  const touchStartRef = useRef<SwipeStartPoint | null>(null);
  const hasNestedOverlay = Boolean(selectedDay || isDatePickerOpen);

  const handleTouchStart = (e: React.TouchEvent) => {
    touchStartRef.current = shouldAcceptSwipeStart(e, {
      ownerBackHandlerId: backHandlerIdRef.current,
      hasNestedOverlay,
    });
  };

  const handleTouchCancel = () => {
    touchStartRef.current = null;
  };

  const handleTouchEnd = (e: React.TouchEvent) => {
    const start = touchStartRef.current;
    touchStartRef.current = null;
    const delta = shouldAcceptSwipeEnd(e, start, {
      ownerBackHandlerId: backHandlerIdRef.current,
      hasNestedOverlay,
    });
    if (!delta) return;

    const { deltaX, deltaY } = delta;
    // Se prevale lo scorrimento orizzontale o il movimento è troppo breve, ignora
    if (Math.abs(deltaX) > Math.abs(deltaY)) return;
    if (Math.abs(deltaY) < 45) return;

    if (deltaY < 0) {
      // Dito verso l'alto (scorrimento verso il basso) -> Mese successivo
      goToNextMonth();
    } else {
      // Dito verso il basso (scorrimento verso l'alto) -> Mese precedente
      goToPrevMonth();
    }
  };

  if (!isOpen) return null;

  const today = new Date();
  const isCurrentMonth = today.getFullYear() === year && today.getMonth() === month;
  const currentValueForPicker = `${year}-${String(month + 1).padStart(2, '0')}-01`;

  return (
    <MobileFullscreenModalShell
      zIndexClass={zIndexClass}
      backgroundClassName="bg-slate-50"
      topSafeArea="child"
      bottomSafeArea="shell"
      horizontalSafeArea="child"
      className="select-none"
    >
      {/* 1. Header Superiore con Titolo e Tasto "X" di Chiusura */}
      <div className="flex items-center justify-between pb-3 pt-[calc(var(--vita-safe-top)+12px)] pl-[calc(var(--vita-safe-left)+16px)] pr-[calc(var(--vita-safe-right)+16px)] bg-white border-b border-slate-200 shrink-0 shadow-sm z-10">
        <div>
          <h1 className="text-base font-black text-slate-800 uppercase tracking-wider leading-none">
            {title}
          </h1>
          <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">
            {subtitle}
          </span>
        </div>

        <button
          type="button"
          onClick={onClose}
          aria-label="Chiudi finestra calendario"
          className="w-9 h-9 rounded-xl text-gray-500 hover:text-gray-900 hover:bg-gray-100 active:scale-95 transition-all cursor-pointer shrink-0 flex items-center justify-center font-bold text-lg"
          title="Chiudi"
        >
          ✕
        </button>
      </div>

      {/* 2. Barra Mese in Stile Agenda Mobile (tap su mese/anno apre DatePicker mese/anno + Undo per oggi) */}
      <div className="flex items-center justify-between py-2.5 pl-[calc(var(--vita-safe-left)+16px)] pr-[calc(var(--vita-safe-right)+16px)] bg-white border-b border-slate-200/80 shrink-0 shadow-xs">
        <div className="flex items-center gap-2 min-w-0">
          {onSelectDate ? (
            <div className="w-fit shrink-0">
              <DatePicker
                value={currentValueForPicker}
                onChange={onSelectDate}
                isOpen={isDatePickerOpen}
                onClose={() => setIsDatePickerOpen(false)}
                onToggle={() => setIsDatePickerOpen((prev) => !prev)}
                align="left"
                selectionMode="month"
                overlay={true}
                customTrigger={
                  <button
                    type="button"
                    data-testid="mobile-calendar-month-picker-trigger"
                    aria-label="Seleziona mese e anno"
                    title="Tocca per scegliere mese e anno"
                    className="flex items-baseline gap-1.5 cursor-pointer group py-0.5 -ml-1 px-1 rounded-lg active:bg-slate-100 transition-colors"
                  >
                    <h2 className="text-lg font-black text-slate-800 group-hover:text-blue-600 group-active:text-blue-600 capitalize leading-tight transition-colors">
                      {monthName}
                    </h2>
                    <span className="text-sm font-black text-slate-900 group-hover:text-blue-600 group-active:text-blue-600 transition-colors">
                      {year}
                    </span>
                  </button>
                }
              />
            </div>
          ) : (
            <div className="flex items-baseline gap-2">
              <h2 className="text-lg font-black text-slate-800 capitalize leading-tight">
                {monthName}
              </h2>
              <span className="text-sm font-black text-slate-900">{year}</span>
            </div>
          )}
          {!isLoading && !hasLoadIssue && (
            <span className="text-[11px] font-bold text-blue-600 bg-blue-50 px-2 py-0.5 rounded-full ml-0.5 border border-blue-100 shrink-0">
              {totalCount} {unitLabel}
            </span>
          )}
        </div>

        {!isCurrentMonth && (
          <button
            type="button"
            onClick={goToToday}
            className="p-1.5 text-gray-500 hover:text-blue-600 active:scale-90 transition-all cursor-pointer rounded-lg hover:bg-gray-100"
            title="Torna al mese corrente"
            aria-label="Torna ad oggi"
          >
            <UndoIcon className="w-4 h-4 text-gray-600" />
          </button>
        )}
      </div>

      {/* 3. Area Calendario con Supporto al Touch Swipe Verticale */}
      <div
        className="flex-1 min-h-0 flex flex-col py-2.5 pl-[calc(var(--vita-safe-left)+10px)] pr-[calc(var(--vita-safe-right)+10px)] overflow-hidden"
        onTouchStart={handleTouchStart}
        onTouchEnd={handleTouchEnd}
        onTouchCancel={handleTouchCancel}
      >
        {/* Intestazione Colonne Giorni (L M M G V S D) */}
        <div className="grid grid-cols-7 gap-1.5 pb-1.5 text-center shrink-0">
          {['L', 'M', 'M', 'G', 'V', 'S', 'D'].map((d, i) => (
            <div key={`col-${i}`} className="text-[11px] font-extrabold text-slate-400">
              {d}
            </div>
          ))}
        </div>

        {/* Contenitore relativo della sola griglia giorni (swipe mese e chiusura restano sempre attivi) */}
        <div className="relative flex-1 min-h-0 flex flex-col">
          <div
            className={`grid grid-cols-7 gap-1.5 flex-1 min-h-0 auto-rows-fr transition-opacity duration-150 ${
              isLoading || hasLoadIssue ? 'opacity-55 pointer-events-none' : ''
            }`}
          >
          {weeks.map((week, wIdx) => (
            <React.Fragment key={`week-${wIdx}`}>
              {week.map((day, dIdx) => {
                if (day === null) {
                  return (
                    <div
                      key={`empty-${wIdx}-${dIdx}`}
                      className="bg-transparent border border-transparent rounded-xl"
                    />
                  );
                }

                const isToday = isCurrentMonth && day === today.getDate();
                const daySummary = daysMap[day];
                const hasWatches = Boolean(daySummary && daySummary.items.length > 0);

                return (
                  <button
                    key={`day-${day}`}
                    type="button"
                    onClick={() => {
                      if (hasWatches) {
                        setSelectedDay(daySummary);
                      }
                    }}
                    className={`relative rounded-xl border transition-all flex flex-col overflow-hidden select-none active:scale-95 ${
                      hasWatches
                        ? 'border-slate-300 shadow-xs cursor-pointer'
                        : 'border-slate-200/70 bg-white/70'
                    } ${
                      isToday
                        ? 'ring-2 ring-blue-500 border-blue-500'
                        : ''
                    }`}
                  >
                    {/* Suddivisione Locandine con DayCellPostersGrid */}
                    {hasWatches && daySummary.posters && (
                      <DayCellPostersGrid posters={daySummary.posters} />
                    )}

                    {/* Badge Numero Giorno */}
                    <div className="relative z-10 p-1 flex items-start justify-between w-full">
                      <span
                        className={`text-[11px] font-black leading-none px-1 py-0.5 rounded ${
                          hasWatches
                            ? 'bg-black/60 text-white backdrop-blur-xs'
                            : isToday
                            ? 'bg-blue-500 text-white'
                            : 'text-slate-600'
                        }`}
                      >
                        {day}
                      </span>

                      {hasWatches && daySummary.items.length > 1 && (
                        <span className="text-[9px] font-black px-1 py-0.2 rounded-full bg-blue-600 text-white leading-tight shadow-xs">
                          {daySummary.items.length}
                        </span>
                      )}
                    </div>

                    {/* Titolo abbreviato in basso */}
                    {hasWatches && daySummary.bottomTitle && (
                      <div className="relative z-10 mt-auto p-1 w-full text-left">
                        <p className="text-[9px] font-extrabold text-white truncate drop-shadow-xs leading-none">
                          {daySummary.bottomTitle}
                        </p>
                      </div>
                    )}
                  </button>
                );
              })}
            </React.Fragment>
          ))}
          </div>

          {isLoading && (
            <div
              data-testid="mobile-calendar-grid-loading"
              aria-label="Caricamento calendario"
              className="absolute inset-0 z-20 flex items-center justify-center bg-white/45 backdrop-blur-[1px] rounded-xl pointer-events-none animate-fadeIn"
            >
              <div className="bg-white/95 p-3 rounded-full shadow-md border border-slate-100">
                <LoadingIcon className="w-7 h-7 text-blue-600 animate-spin" />
              </div>
            </div>
          )}

          {!isLoading && hasLoadIssue && (
            <div className="absolute inset-0 z-20 flex items-center justify-center bg-white/65 backdrop-blur-[1px] rounded-xl p-4 animate-fadeIn">
              <div
                data-testid="mobile-calendar-load-issue"
                className="max-w-xs w-full px-4 py-3 rounded-2xl bg-amber-50/95 border border-amber-200 shadow-lg flex flex-col items-center text-center gap-2.5"
              >
                <span className="text-xs font-bold text-amber-900 leading-snug">
                  {loadIssueMessage || 'Impossibile caricare le visioni del mese.'}
                </span>
                {onRetryMonth && (
                  <button
                    type="button"
                    data-testid="mobile-calendar-retry-btn"
                    onClick={onRetryMonth}
                    className="px-3.5 py-1.5 rounded-xl bg-blue-600 text-white text-xs font-extrabold shrink-0 shadow-xs active:scale-95 transition-transform cursor-pointer"
                  >
                    Riprova
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* 4. Modale Centrato Touch-Friendly con Dettagli Visioni del Giorno */}
      {selectedDay && (
        <MobileCalendarDayDetailDialog
          selectedDay={selectedDay}
          monthName={monthName}
          year={year}
          itemTypeLabelSingular={itemTypeLabelSingular}
          itemTypeLabelPlural={itemTypeLabelPlural}
          onClose={() => setSelectedDay(null)}
        />
      )}
    </MobileFullscreenModalShell>
  );
};

export default MobileTrackerStatsCalendarModal;
