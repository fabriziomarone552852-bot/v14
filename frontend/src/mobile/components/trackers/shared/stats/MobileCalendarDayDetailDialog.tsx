// src/mobile/components/trackers/shared/stats/MobileCalendarDayDetailDialog.tsx
import React from 'react';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import { CalendarDayWatchList } from '@/components/trackers/shared/stats/CalendarDayWatchList';
import type { MobileCalendarDayData } from './MobileTrackerStatsCalendarModal';

export interface MobileCalendarDayDetailDialogProps {
  selectedDay: MobileCalendarDayData;
  monthName: string;
  year: number;
  itemTypeLabelSingular: string;
  itemTypeLabelPlural: string;
  onClose: () => void;
}

export const MobileCalendarDayDetailDialog: React.FC<MobileCalendarDayDetailDialogProps> = ({
  selectedDay,
  monthName,
  year,
  itemTypeLabelSingular,
  itemTypeLabelPlural,
  onClose,
}) => {
  const { handleScroll, scrollbarClass } = useFadeScrollbar();

  return (
    <div
      className="fixed inset-0 z-[10060] flex items-center justify-center safe-dialog-viewport bg-black/60 backdrop-blur-xs animate-fadeIn"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-2xl shadow-2xl w-full max-w-sm max-h-[80vh] flex flex-col overflow-hidden animate-scaleUp border border-slate-200"
        onClick={(e) => e.stopPropagation()}
      >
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
            onClick={onClose}
            aria-label="Chiudi dettaglio giorno"
            className="w-8 h-8 rounded-full flex items-center justify-center text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer font-bold"
          >
            ✕
          </button>
        </div>

        {/* Lista Visioni (piatta fino a 25, raggruppata per serie ed espandibile oltre 25) */}
        <div
          onScroll={handleScroll}
          className={`flex-1 min-h-0 overflow-y-auto p-3 space-y-2 ${scrollbarClass}`}
        >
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
            onClick={onClose}
            className="w-full py-2.5 bg-white border border-slate-200 text-slate-700 font-bold rounded-xl text-xs shadow-xs active:scale-95 transition-all cursor-pointer"
          >
            Chiudi
          </button>
        </div>
      </div>
    </div>
  );
};

export default MobileCalendarDayDetailDialog;
