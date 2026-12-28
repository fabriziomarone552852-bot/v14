// src/mobile/components/trackers/stats/MobileTrackerStatsModalShell.tsx
import React, { useEffect, useState } from 'react';
import { useBackHandler } from '@/utils/backButtonManager';
import { LoadingIcon, BackIcon } from '@/components/shared/utils/Icons';
import { CalendarIcon } from '@/components/shared/utils/CalendarTimeIcons';
import type { StatsPeriodRange } from '@/types/statsPeriod';
import {
  DEFAULT_STATS_PERIOD,
  formatStatsPeriodLabel,
} from '@/hooks/trackers/useStatsPeriodState';
import { MobileStatsActionSpeedDial } from './MobileStatsActionSpeedDial';
import { MobileTrackerStatsPeriodModal } from './MobileTrackerStatsPeriodModal';
import { MobileFullscreenModalShell } from '@/mobile/components/common/MobileFullscreenModalShell';

export interface MobileTrackerStatsModalShellProps {
  isOpen: boolean;
  onClose: () => void;
  zIndexClass?: string;
  suppressBackHandler?: boolean;
  title?: string;
  subtitle: string;
  isLoading?: boolean;
  isError?: boolean;
  onRetry?: () => void;
  onOpenCalendar?: () => void;
  periodRange?: StatsPeriodRange;
  onPeriodChange?: (next: StatsPeriodRange) => void;
  children?: React.ReactNode;
}

export const MobileTrackerStatsModalShell: React.FC<MobileTrackerStatsModalShellProps> = ({
  isOpen,
  onClose,
  zIndexClass = 'z-[10020]',
  suppressBackHandler = false,
  title = 'Statistiche',
  subtitle,
  isLoading = false,
  isError = false,
  onRetry,
  onOpenCalendar,
  periodRange,
  onPeriodChange,
  children,
}) => {
  const [isSpeedDialOpen, setIsSpeedDialOpen] = useState(false);
  const [isPeriodModalOpen, setIsPeriodModalOpen] = useState(false);

  useEffect(() => {
    if (!isOpen) {
      setIsSpeedDialOpen(false);
      setIsPeriodModalOpen(false);
    }
  }, [isOpen]);

  // Supporto al tasto indietro nativo Android (Hardware / Gesture Back)
  useBackHandler(
    isOpen && !suppressBackHandler && !isSpeedDialOpen && !isPeriodModalOpen,
    () => {
      onClose();
      return true;
    },
    10
  );

  if (!isOpen) return null;

  const activePeriod = periodRange ?? DEFAULT_STATS_PERIOD;
  const isPeriodFiltered = Boolean(activePeriod.startDate || activePeriod.endDate);
  const activePeriodLabel = formatStatsPeriodLabel(activePeriod);
  const hasHeaderActions = Boolean(onOpenCalendar || onPeriodChange);

  const handleHeaderActionClick = () => {
    if (onPeriodChange) {
      setIsSpeedDialOpen((prev) => !prev);
    } else if (onOpenCalendar) {
      onOpenCalendar();
    }
  };

  return (
    <MobileFullscreenModalShell
      zIndexClass={zIndexClass}
      backgroundClassName="bg-slate-50"
      topSafeArea="child"
      bottomSafeArea="shell"
      horizontalSafeArea="child"
      className="select-none"
    >
      {/* 1. Header Superiore Fisso (sfondo esteso dietro status bar, controlli nell'area sicura) */}
      <div className="flex items-center justify-between pb-3 pt-[calc(var(--vita-safe-top)+12px)] pl-[calc(var(--vita-safe-left)+16px)] pr-[calc(var(--vita-safe-right)+16px)] bg-white border-b border-slate-200 shrink-0 shadow-sm z-10">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onClose}
            aria-label="Torna indietro"
            className="w-9 h-9 rounded-xl text-gray-700 hover:text-gray-900 hover:bg-gray-100 active:scale-95 transition-all cursor-pointer shrink-0 flex items-center justify-center"
            title="Torna indietro"
          >
            <BackIcon className="w-5 h-5 text-gray-800" />
          </button>
          <div>
            <h1 className="text-base font-black text-slate-800 uppercase tracking-wider leading-none">
              {title}
            </h1>
            <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">
              {subtitle}
            </span>
          </div>
        </div>

        {/* Tasto Azioni / Calendario sul limite destro */}
        {hasHeaderActions && (
          <button
            type="button"
            onClick={handleHeaderActionClick}
            aria-label={onPeriodChange ? 'Menu calendario e periodo' : 'Apri calendario visioni'}
            className={`relative w-9 h-9 rounded-xl border active:scale-95 transition-all cursor-pointer shrink-0 flex items-center justify-center shadow-xs ${
              isPeriodFiltered
                ? 'text-purple-600 bg-purple-50 border-purple-200 hover:bg-purple-100'
                : 'text-blue-600 bg-blue-50 border-blue-200 hover:bg-blue-100'
            }`}
            title={onPeriodChange ? 'Calendario e periodo' : 'Calendario visioni'}
          >
            <CalendarIcon
              className={`w-5 h-5 ${isPeriodFiltered ? 'text-purple-600' : 'text-blue-600'}`}
            />
            {isPeriodFiltered && (
              <span className="absolute -top-1 -right-1 w-2.5 h-2.5 rounded-full bg-purple-600 ring-2 ring-white" />
            )}
          </button>
        )}
      </div>

      {/* 2. Contenuto: Loading / Errore / Corpo a Scorrimento */}
      {isLoading ? (
        <div className="flex-1 flex flex-col items-center justify-center gap-3 p-6 text-center">
          <LoadingIcon className="w-9 h-9 animate-spin text-blue-500" />
          <p className="font-bold text-sm text-slate-600">
            Elaborazione statistiche in corso...
          </p>
        </div>
      ) : isError ? (
        <div className="flex-1 flex flex-col items-center justify-center gap-4 p-6 text-center">
          <span className="text-4xl">⚠️</span>
          <p className="font-bold text-sm text-red-500">
            Errore durante il caricamento delle statistiche.
          </p>
          <div className="flex gap-2">
            {onRetry && (
              <button
                type="button"
                onClick={onRetry}
                className="px-4 py-2 bg-blue-500 text-white font-bold text-xs rounded-xl hover:bg-blue-600 active:scale-95 transition-all cursor-pointer"
              >
                Riprova
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 bg-slate-200 text-slate-700 font-bold text-xs rounded-xl hover:bg-slate-300 active:scale-95 transition-all cursor-pointer"
            >
              Chiudi
            </button>
          </div>
        </div>
      ) : (
        /* 3. Scorrimento Verticale Continuo */
        <div className="flex-1 min-h-0 overflow-y-auto pt-5 pb-16 pl-[calc(var(--vita-safe-left)+16px)] pr-[calc(var(--vita-safe-right)+16px)] space-y-8 scrollbar-none">
          {children}
        </div>
      )}

      {onPeriodChange && (
        <>
          <MobileStatsActionSpeedDial
            isOpen={isSpeedDialOpen}
            onClose={() => setIsSpeedDialOpen(false)}
            onOpenCalendar={onOpenCalendar}
            onOpenPeriodSelector={() => setIsPeriodModalOpen(true)}
            activePeriodLabel={activePeriodLabel}
            isPeriodFiltered={isPeriodFiltered}
          />
          <MobileTrackerStatsPeriodModal
            isOpen={isPeriodModalOpen}
            onClose={() => setIsPeriodModalOpen(false)}
            currentPeriod={activePeriod}
            onApply={onPeriodChange}
          />
        </>
      )}
    </MobileFullscreenModalShell>
  );
};

export default MobileTrackerStatsModalShell;
