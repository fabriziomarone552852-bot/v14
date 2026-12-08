import React, { useRef, useState } from 'react';
import { CalendarIcon, LoadingIcon } from '@/components/shared/utils/Icons';
import type { StatsPeriodRange } from '@/types/statsPeriod';
import {
  DEFAULT_STATS_PERIOD,
  formatStatsPeriodLabel,
} from '@/hooks/trackers/useStatsPeriodState';
import { TrackerStatsPeriodModal } from './TrackerStatsPeriodModal';

export interface MediaStatsTab {
  id: string;
  label: string;
}

export interface MediaStatsModalShellProps {
  title: string;
  onClose: () => void;
  isLoading?: boolean;
  isError?: boolean;
  loadingMessage?: string;
  errorMessage?: string;
  tabs: readonly MediaStatsTab[] | MediaStatsTab[];
  activeTab: string;
  onTabChange: (tabId: string) => void;
  periodRange?: StatsPeriodRange;
  onPeriodChange?: (next: StatsPeriodRange) => void;
  children: React.ReactNode;
}

export const MediaStatsModalShell: React.FC<MediaStatsModalShellProps> = ({
  title,
  onClose,
  isLoading = false,
  isError = false,
  loadingMessage = 'Elaborazione statistiche in corso...',
  errorMessage = 'Errore durante il caricamento delle statistiche.',
  tabs,
  activeTab,
  onTabChange,
  periodRange,
  onPeriodChange,
  children,
}) => {
  const [isPeriodModalOpen, setIsPeriodModalOpen] = useState(false);
  const hasLoadedOnceRef = useRef(false);

  if (!isLoading && !isError) {
    hasLoadedOnceRef.current = true;
  }

  const activePeriod = periodRange ?? DEFAULT_STATS_PERIOD;
  const isPeriodFiltered = Boolean(activePeriod.startDate || activePeriod.endDate);
  const activePeriodLabel = formatStatsPeriodLabel(activePeriod);

  if (isLoading && !hasLoadedOnceRef.current) {
    return (
      <div className="fixed inset-0 z-[9999] flex items-center justify-center pointer-events-auto">
        <div
          className="absolute inset-0 bg-black/50 backdrop-blur-xs transition-opacity"
          onClick={onClose}
        />
        <div className="relative bg-white rounded-2xl shadow-2xl p-10 flex flex-col items-center gap-4 z-10 animate-fadeIn">
          <LoadingIcon className="w-10 h-10 animate-spin text-blue-500" />
          <p className="font-bold text-gray-600">{loadingMessage}</p>
        </div>
      </div>
    );
  }

  if (isError && !hasLoadedOnceRef.current) {
    return (
      <div className="fixed inset-0 z-[9999] flex items-center justify-center pointer-events-auto">
        <div
          className="absolute inset-0 bg-black/50 backdrop-blur-xs transition-opacity"
          onClick={onClose}
        />
        <div className="relative bg-white rounded-2xl shadow-2xl p-10 flex flex-col items-center gap-4 z-10 animate-fadeIn text-center">
          <span className="text-3xl">⚠️</span>
          <p className="font-bold text-red-500">{errorMessage}</p>
          <button
            type="button"
            onClick={onClose}
            className="px-6 py-2 bg-blue-500 text-white font-bold rounded-xl hover:bg-blue-600 transition-colors cursor-pointer"
          >
            Chiudi
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="fixed inset-0 z-[9999] flex items-center justify-center pointer-events-auto">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-xs transition-opacity"
        onClick={onClose}
      />

      {/* Modal Container */}
      <div className="relative bg-white rounded-2xl shadow-2xl w-[95vw] max-w-[1200px] h-[90vh] max-h-[900px] flex flex-col overflow-hidden animate-fadeIn z-10 pointer-events-auto text-left">
        {/* Header */}
        <div className="flex items-center justify-between px-8 py-4 border-b border-gray-200 bg-gray-100 shrink-0 gap-4">
          <h2 className="text-sm font-black text-gray-600 uppercase tracking-widest">
            {title}
          </h2>
          <div className="flex items-center gap-3">
            {onPeriodChange && (
              <button
                type="button"
                onClick={() => setIsPeriodModalOpen(true)}
                className={`flex items-center gap-2 px-3.5 py-1.5 rounded-xl text-xs font-extrabold border transition-all cursor-pointer shrink-0 shadow-xs ${
                  isPeriodFiltered
                    ? 'bg-purple-50 text-purple-700 border-purple-200 hover:bg-purple-100'
                    : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                }`}
                title="Cambia periodo di riferimento delle statistiche"
              >
                <CalendarIcon className="w-3.5 h-3.5" />
                <span>{isPeriodFiltered ? activePeriodLabel : 'Periodo: Generale'}</span>
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              aria-label="Chiudi finestra statistiche"
              className="w-8 h-8 flex items-center justify-center rounded-full text-gray-400 hover:text-gray-700 hover:bg-gray-200 transition-all cursor-pointer"
            >
              ✕
            </button>
          </div>
        </div>

        {/* Tab Navigation Bar */}
        <div className="flex px-6 pt-4 gap-2 bg-white border-b border-slate-200 shrink-0 overflow-x-auto custom-scrollbar">
          {tabs.map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onTabChange(tab.id)}
                className={`px-6 py-2.5 rounded-t-xl font-bold text-sm transition-colors uppercase tracking-wider whitespace-nowrap cursor-pointer ${
                  isActive
                    ? 'bg-blue-500 text-white'
                    : 'bg-slate-100 text-slate-500 hover:bg-slate-200'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        {/* Scrollable Content Container */}
        <div className="flex-1 min-h-0 overflow-y-auto p-4 sm:p-6 custom-scrollbar bg-slate-50 flex flex-col">
          {isLoading ? (
            <div className="flex-1 flex flex-col items-center justify-center gap-3 p-10">
              <LoadingIcon className="w-9 h-9 animate-spin text-blue-500" />
              <p className="font-bold text-sm text-gray-600">{loadingMessage}</p>
            </div>
          ) : isError ? (
            <div className="flex-1 flex flex-col items-center justify-center gap-3 p-10 text-center">
              <span className="text-3xl">⚠️</span>
              <p className="font-bold text-red-500">{errorMessage}</p>
            </div>
          ) : (
            children
          )}
        </div>
      </div>

      {onPeriodChange && (
        <TrackerStatsPeriodModal
          isOpen={isPeriodModalOpen}
          onClose={() => setIsPeriodModalOpen(false)}
          currentPeriod={activePeriod}
          onApply={onPeriodChange}
          inlineCustomRange
        />
      )}
    </div>
  );
};

export default MediaStatsModalShell;
