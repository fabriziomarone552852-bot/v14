import React from 'react';
import { CalendarDayWatchList } from './CalendarDayWatchList';

export interface CalendarDayWatchItem {
  id: string | number;
  title: string;
  subtitle?: string | null;
  posterPath?: string | null;
  rating?: number | null;
  platformName?: string | null;
  notes?: string | null;
  badgeText?: string | null;
  seriesId?: number;
  seasonNumber?: number;
}

export interface CalendarDayDetailModalProps {
  isOpen: boolean;
  onClose: () => void;
  dayNumber: number;
  monthName: string;
  year: number;
  headerTitlePrefix?: string;
  closeAriaLabel?: string;
  fallbackIcon?: string;
  itemTypeLabelSingular?: string;
  itemTypeLabelPlural?: string;
  items: CalendarDayWatchItem[];
  initialExpandedGroupKeys?: ReadonlySet<string>;
  onItemClick?: (item: CalendarDayWatchItem) => void;
}

export const CalendarDayDetailModal: React.FC<CalendarDayDetailModalProps> = ({
  isOpen,
  onClose,
  dayNumber,
  monthName,
  year,
  headerTitlePrefix = 'Visioni di',
  closeAriaLabel = 'Chiudi dettaglio visioni',
  fallbackIcon = '🎬',
  itemTypeLabelSingular = 'visione registrata',
  itemTypeLabelPlural = 'visioni registrate',
  items = [],
  initialExpandedGroupKeys,
  onItemClick,
}) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-[10050] flex items-center justify-center p-4">
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-xs"
        onClick={onClose}
      />
      <div className="relative bg-white rounded-2xl shadow-2xl w-full max-w-lg p-5 z-10 flex flex-col gap-4 animate-fadeIn border border-slate-200 max-h-[85vh] overflow-hidden text-left">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div>
            <h3 className="text-base font-black text-slate-800">
              {headerTitlePrefix} {dayNumber} {monthName} {year}
            </h3>
            <p className="text-xs text-slate-400 font-bold">
              {items.length}{' '}
              {items.length === 1 ? itemTypeLabelSingular : itemTypeLabelPlural}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="w-8 h-8 rounded-full flex items-center justify-center text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer"
            aria-label={closeAriaLabel}
          >
            ✕
          </button>
        </div>

        {/* Lista visioni (piatta fino a 25, raggruppata per serie ed espandibile oltre 25) */}
        <div className="flex-1 min-h-0 overflow-y-auto space-y-2.5 custom-scrollbar pr-1">
          <CalendarDayWatchList
            key={`${year}-${monthName}-${dayNumber}`}
            items={items}
            variant="desktop"
            fallbackIcon={fallbackIcon}
            initialExpandedKeys={initialExpandedGroupKeys}
            onItemClick={onItemClick}
          />
        </div>

        {/* Footer */}
        <button
          type="button"
          onClick={onClose}
          className="w-full py-2.5 bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold rounded-xl text-sm transition-colors cursor-pointer"
        >
          Chiudi
        </button>
      </div>
    </div>
  );
};

export default CalendarDayDetailModal;
