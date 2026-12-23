// src/mobile/components/trackers/stats/MobileTrackerStatsCalendarModal.tsx
import React, { useState } from 'react';
import { createPortal } from 'react-dom';
import { useBackHandler } from '@/utils/backButtonManager';
import { LoadingIcon, UndoIcon } from '@/components/shared/utils/Icons';
import { DayCellPostersGrid } from '@/components/trackers/shared/stats/DayCellPostersGrid';
import { CalendarDayWatchList } from '@/components/trackers/shared/stats/CalendarDayWatchList';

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
  itemTypeLabelSingular = 'visione registrata',
  itemTypeLabelPlural = 'visioni registrate',
}) => {
  const [selectedDay, setSelectedDay] = useState<MobileCalendarDayData | null>(null);

  // Gesture Touch Swipe Verticale per scorrere i mesi in alto e in basso
  const [touchStartY, setTouchStartY] = useState<number | null>(null);
  const [touchStartX, setTouchStartX] = useState<number | null>(null);

  const handleTouchStart = (e: React.TouchEvent) => {
    setTouchStartY(e.touches[0].clientY);
    setTouchStartX(e.touches[0].clientX);
  };

  const handleTouchEnd = (e: React.TouchEvent) => {
    if (touchStartY === null || touchStartX === null) return;
    const deltaY = e.changedTouches[0].clientY - touchStartY;
    const deltaX = e.changedTouches[0].clientX - touchStartX;
    setTouchStartY(null);
    setTouchStartX(null);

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

  // Supporto Tasto Indietro Hardware/Gesture Android
  useBackHandler(
    isOpen,
    () => {
      if (selectedDay) {
        setSelectedDay(null);
        return true;
      }
      onClose();
      return true;
    },
    20
  );

  if (!isOpen) return null;

  const today = new Date();
  const isCurrentMonth = today.getFullYear() === year && today.getMonth() === month;

  const content = (
    <div
      className={`fixed inset-0 ${zIndexClass} bg-slate-50 flex flex-col h-[100dvh] w-full overflow-hidden select-none animate-fadeIn`}
    >
      {/* 1. Header Superiore con Titolo e Tasto "X" di Chiusura */}
      <div className="flex items-center justify-between px-4 py-3 bg-white border-b border-slate-200 shrink-0 shadow-sm z-10">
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

      {/* 2. Barra Mese in Stile Agenda Mobile con Undo per ripristinare il mese corrente */}
      <div className="flex items-center justify-between px-4 py-2.5 bg-white border-b border-slate-200/80 shrink-0 shadow-xs">
        <div className="flex items-baseline gap-2">
          <h2 className="text-lg font-black text-slate-800 capitalize leading-tight">
            {monthName}
          </h2>
          <span className="text-sm font-black text-slate-900">{year}</span>
          {isLoading ? (
            <span
              data-testid="mobile-calendar-count-loading"
              className="inline-flex items-center gap-1 text-[11px] font-bold text-blue-600 bg-blue-50 px-2 py-0.5 rounded-full ml-1 border border-blue-100"
            >
              <LoadingIcon className="w-3 h-3 animate-spin text-blue-500" />
              <span>Caricamento...</span>
            </span>
          ) : hasLoadIssue ? (
            <span
              data-testid="mobile-calendar-count-issue"
              className="inline-flex items-center gap-1.5 text-[11px] font-bold text-amber-700 bg-amber-50 px-2 py-0.5 rounded-full ml-1 border border-amber-200"
            >
              <span>Non caricato</span>
              {onRetryMonth && (
                <button
                  type="button"
                  onClick={onRetryMonth}
                  className="underline font-black text-blue-600 active:opacity-70 cursor-pointer"
                >
                  Riprova
                </button>
              )}
            </span>
          ) : (
            <span className="text-[11px] font-bold text-blue-600 bg-blue-50 px-2 py-0.5 rounded-full ml-1 border border-blue-100">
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
        className="flex-1 min-h-0 flex flex-col p-2.5 overflow-hidden"
        onTouchStart={handleTouchStart}
        onTouchEnd={handleTouchEnd}
      >
        {hasLoadIssue && (
          <div
            data-testid="mobile-calendar-load-issue"
            className="mb-2 px-3 py-2.5 rounded-xl bg-amber-50 border border-amber-200 flex items-center justify-between gap-2.5 shrink-0 shadow-2xs"
          >
            <span className="text-xs font-bold text-amber-900 leading-snug">
              {loadIssueMessage || 'Impossibile caricare le visioni del mese.'}
            </span>
            {onRetryMonth && (
              <button
                type="button"
                data-testid="mobile-calendar-retry-btn"
                onClick={onRetryMonth}
                className="px-3 py-1.5 rounded-lg bg-blue-600 text-white text-xs font-extrabold shrink-0 shadow-xs active:scale-95 transition-transform cursor-pointer"
              >
                Riprova
              </button>
            )}
          </div>
        )}

        {/* Intestazione Colonne Giorni (L M M G V S D) */}
        <div className="grid grid-cols-7 gap-1.5 pb-1.5 text-center shrink-0">
          {['L', 'M', 'M', 'G', 'V', 'S', 'D'].map((d, i) => (
            <div key={`col-${i}`} className="text-[11px] font-extrabold text-slate-400">
              {d}
            </div>
          ))}
        </div>

        {/* Griglia Settimane / Giorni */}
        <div
          className={`grid grid-cols-7 gap-1.5 flex-1 min-h-0 auto-rows-fr transition-opacity duration-150 ${
            isLoading ? 'opacity-60 pointer-events-none' : ''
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
      </div>

      {/* 4. Modale Centrato Touch-Friendly con Dettagli Visioni del Giorno */}
      {selectedDay && (
        <div className="fixed inset-0 z-[10060] flex items-center justify-center p-4 bg-black/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-sm max-h-[80vh] flex flex-col overflow-hidden animate-scaleUp border border-slate-200">
            {/* Header Dialog */}
            <div className="flex items-center justify-between px-4 py-3 border-b border-slate-100 shrink-0">
              <div>
                <h3 className="text-sm font-black text-slate-800">
                  {selectedDay.dayNumber} {monthName} {year}
                </h3>
                <p className="text-[11px] text-slate-400 font-bold">
                  {selectedDay.items.length}{' '}
                  {selectedDay.items.length === 1 ? itemTypeLabelSingular : itemTypeLabelPlural}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedDay(null)}
                className="w-8 h-8 rounded-full flex items-center justify-center text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer font-bold"
              >
                ✕
              </button>
            </div>

            {/* Lista Visioni (piatta fino a 25, raggruppata per serie ed espandibile oltre 25) */}
            <div className="flex-1 min-h-0 overflow-y-auto p-3 space-y-2">
              <CalendarDayWatchList
                key={selectedDay.dateStr}
                items={selectedDay.items}
                variant="mobile"
              />
            </div>

            {/* Footer Dialog */}
            <div className="p-3 border-t border-slate-100 bg-slate-50 shrink-0">
              <button
                type="button"
                onClick={() => setSelectedDay(null)}
                className="w-full py-2.5 bg-white border border-slate-200 text-slate-700 font-bold rounded-xl text-xs shadow-xs active:scale-95 transition-all cursor-pointer"
              >
                Chiudi
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );

  return typeof document !== 'undefined' ? createPortal(content, document.body) : content;
};

export default MobileTrackerStatsCalendarModal;
