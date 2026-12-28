import React from 'react';
import { CalendarIcon, CalendarMonthIcon } from '@/components/shared/utils/Icons';
import { useBackHandler } from '@/utils/backButtonManager';

export interface MobileStatsActionSpeedDialProps {
  isOpen: boolean;
  onClose: () => void;
  onOpenCalendar?: () => void;
  onOpenPeriodSelector?: () => void;
  activePeriodLabel?: string;
  isPeriodFiltered?: boolean;
}

/**
 * Menu flottante stile Agenda Speed-Dial sul tasto calendario delle statistiche mobile.
 * Permette di scegliere tra Calendario Visioni e Cambio Periodo delle statistiche.
 */
export const MobileStatsActionSpeedDial: React.FC<MobileStatsActionSpeedDialProps> = ({
  isOpen,
  onClose,
  onOpenCalendar,
  onOpenPeriodSelector,
  activePeriodLabel,
  isPeriodFiltered = false,
}) => {
  useBackHandler(
    isOpen,
    () => {
      onClose();
      return true;
    },
    25
  );

  if (!isOpen) return null;

  return (
    <>
      <div
        className="fixed inset-0 z-[10025] bg-black/40 backdrop-blur-2xs transition-opacity animate-fadeIn"
        onClick={onClose}
        aria-hidden="true"
      />

      <div className="fixed top-[calc(var(--vita-safe-top)+4rem)] right-[calc(var(--vita-safe-right)+1rem)] z-[10026] flex flex-col items-end gap-3 animate-fadeIn select-none">
        {onOpenCalendar && (
          <button
            type="button"
            onClick={() => {
              onClose();
              onOpenCalendar();
            }}
            className="flex items-center gap-3 bg-white text-gray-800 px-4 py-2.5 rounded-full shadow-2xl border border-gray-200 hover:bg-blue-50 active:scale-95 transition-all cursor-pointer group"
          >
            <span className="text-sm font-bold tracking-wide text-slate-800">
              Apri calendario visioni
            </span>
            <span className="w-8 h-8 rounded-full bg-blue-600 text-white flex items-center justify-center shadow-sm group-hover:scale-110 transition-transform">
              <CalendarIcon className="w-4 h-4 text-white" />
            </span>
          </button>
        )}

        {onOpenPeriodSelector && (
          <button
            type="button"
            onClick={() => {
              onClose();
              onOpenPeriodSelector();
            }}
            className="flex items-center gap-3 bg-white text-gray-800 px-4 py-2.5 rounded-full shadow-2xl border border-gray-200 hover:bg-purple-50 active:scale-95 transition-all cursor-pointer group"
          >
            <div className="flex flex-col items-end">
              <span className="text-sm font-bold tracking-wide text-slate-800 leading-tight">
                Cambia periodo
              </span>
              {activePeriodLabel && (
                <span
                  className={`text-[10px] font-bold leading-tight ${
                    isPeriodFiltered ? 'text-purple-600' : 'text-slate-400'
                  }`}
                >
                  {activePeriodLabel}
                </span>
              )}
            </div>
            <span className="w-8 h-8 rounded-full bg-purple-600 text-white flex items-center justify-center shadow-sm group-hover:scale-110 transition-transform">
              <CalendarMonthIcon className="w-4 h-4 text-white" />
            </span>
          </button>
        )}
      </div>
    </>
  );
};

export default MobileStatsActionSpeedDial;
