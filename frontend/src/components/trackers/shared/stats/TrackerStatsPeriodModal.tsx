import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { CheckCircleIcon, CloseIcon } from '@/components/shared/utils/Icons';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import { useBackHandler } from '@/utils/backButtonManager';
import type { StatsPeriodPreset, StatsPeriodRange } from '@/types/statsPeriod';
import {
  formatLocalYmd,
  resolvePresetDateRange,
} from '@/hooks/trackers/useStatsPeriodState';

export interface TrackerStatsPeriodModalProps {
  isOpen: boolean;
  onClose: () => void;
  currentPeriod: StatsPeriodRange;
  onApply: (next: StatsPeriodRange) => void;
  inlineCustomRange?: boolean;
}

const PRESET_OPTIONS: { id: StatsPeriodPreset; label: string; subtitle: string }[] = [
  { id: 'all', label: 'Generale', subtitle: 'Tutto lo storico complessivo' },
  { id: 'this_month', label: 'Questo mese', subtitle: 'Dal 1° del mese corrente ad oggi' },
  { id: 'this_year', label: "Quest'anno", subtitle: 'Dal 1° gennaio ad oggi' },
  { id: 'last_30_days', label: 'Ultimi 30 giorni', subtitle: 'Finestra mobile ultimi 30gg' },
  { id: 'last_365_days', label: 'Ultimi 365 giorni', subtitle: 'Finestra mobile ultimo anno' },
  { id: 'custom', label: 'Intervallo personalizzato', subtitle: 'Scegli data di inizio e fine' },
];

/**
 * Modale centrale condiviso (Web Desktop & Mobile) per selezionare il periodo
 * di riferimento delle statistiche nei tracker.
 */
export const TrackerStatsPeriodModal: React.FC<TrackerStatsPeriodModalProps> = ({
  isOpen,
  onClose,
  currentPeriod,
  onApply,
  inlineCustomRange = false,
}) => {
  const [selectedPreset, setSelectedPreset] = useState<StatsPeriodPreset>(currentPeriod.preset);
  const [customStart, setCustomStart] = useState<string>(
    currentPeriod.startDate || formatLocalYmd(new Date())
  );
  const [customEnd, setCustomEnd] = useState<string>(
    currentPeriod.endDate || formatLocalYmd(new Date())
  );
  const [isStartPickerOpen, setIsStartPickerOpen] = useState(false);
  const [isEndPickerOpen, setIsEndPickerOpen] = useState(false);

  useBackHandler(
    isOpen && !isStartPickerOpen && !isEndPickerOpen,
    () => {
      onClose();
      return true;
    },
    30
  );

  useEffect(() => {
    if (isOpen) {
      setSelectedPreset(currentPeriod.preset);
      const todayStr = formatLocalYmd(new Date());
      setCustomStart(currentPeriod.startDate || todayStr);
      setCustomEnd(currentPeriod.endDate || todayStr);
      setIsStartPickerOpen(false);
      setIsEndPickerOpen(false);
    }
  }, [isOpen, currentPeriod]);

  if (!isOpen) return null;

  const handlePresetClick = (presetId: StatsPeriodPreset) => {
    if (presetId === 'custom') {
      if (selectedPreset === 'custom') {
        setSelectedPreset(currentPeriod.preset !== 'custom' ? currentPeriod.preset : 'all');
      } else {
        setSelectedPreset('custom');
      }
      return;
    }
    setSelectedPreset(presetId);
    const resolved = resolvePresetDateRange(presetId);
    onApply(resolved);
    onClose();
  };

  const handleApplyCustom = () => {
    let start = customStart;
    let end = customEnd;
    if (start && end && end < start) {
      [start, end] = [end, start];
    }
    onApply({
      preset: 'custom',
      startDate: start || null,
      endDate: end || null,
    });
    onClose();
  };

  const visiblePresets = inlineCustomRange
    ? PRESET_OPTIONS.filter((opt) => opt.id !== 'custom')
    : selectedPreset === 'custom'
    ? PRESET_OPTIONS.filter((opt) => opt.id === 'custom')
    : PRESET_OPTIONS;

  const showCustomRangeSection = inlineCustomRange || selectedPreset === 'custom';

  return createPortal(
    <div
      className="fixed inset-0 z-[10030] bg-black/50 backdrop-blur-2xs flex items-center justify-center p-4 animate-fadeIn select-none"
      onClick={onClose}
    >
      <div
        className="w-full max-w-sm bg-white rounded-3xl shadow-2xl border border-slate-200 overflow-hidden text-left"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
          <div>
            <h3 className="text-base font-black text-slate-900">Periodo Statistiche</h3>
            <p className="text-[11px] font-medium text-slate-500">
              Filtra metriche, voti, abitudini e proiezioni
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="w-8 h-8 rounded-full bg-slate-100 text-slate-500 hover:bg-slate-200 flex items-center justify-center cursor-pointer"
            aria-label="Chiudi selezione periodo"
          >
            <CloseIcon className="w-4 h-4" />
          </button>
        </div>

        {/* Lista Preset / Intervallo Personalizzato */}
        <div className="p-4 space-y-2">
          {visiblePresets.map((opt) => {
            const isSelected = selectedPreset === opt.id;
            const isCustomRowOpen = selectedPreset === 'custom' && opt.id === 'custom';
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => handlePresetClick(opt.id)}
                className={`w-full py-2.5 px-3.5 rounded-2xl border text-left flex items-center justify-between gap-3 transition-all cursor-pointer active:scale-[0.99] ${
                  isSelected
                    ? isCustomRowOpen
                      ? 'bg-purple-50 border-purple-200 text-purple-700'
                      : 'bg-blue-50 border-blue-200 text-blue-700'
                    : 'bg-slate-50/70 border-slate-100 text-slate-700 hover:bg-slate-100'
                }`}
              >
                <div className="min-w-0">
                  <div className="text-xs font-extrabold truncate">{opt.label}</div>
                  <div className="text-[10px] font-medium text-slate-400 truncate">
                    {opt.subtitle}
                  </div>
                </div>
                {isCustomRowOpen ? (
                  <CloseIcon className="w-4 h-4 text-purple-600 shrink-0" />
                ) : (
                  isSelected && <CheckCircleIcon className="w-5 h-5 text-blue-600 shrink-0" />
                )}
              </button>
            );
          })}

          {/* Selettori Dal / Al (sempre visibili su Desktop, o su click in Mobile) */}
          {showCustomRangeSection && (
            <div className="mt-2 p-3.5 bg-purple-50/70 border border-purple-200 rounded-2xl space-y-3 animate-fadeIn">
              {inlineCustomRange && (
                <div className="flex items-center justify-between">
                  <div className="text-xs font-extrabold text-purple-800">
                    Intervallo personalizzato
                  </div>
                  {selectedPreset === 'custom' && (
                    <CheckCircleIcon className="w-5 h-5 text-purple-600 shrink-0" />
                  )}
                </div>
              )}
              <div className="grid grid-cols-2 gap-2.5">
                <div className="space-y-1">
                  <label className="text-[10px] font-extrabold text-purple-700 uppercase tracking-wider px-1">
                    Dal
                  </label>
                  <DatePicker
                    value={customStart}
                    onChange={(d: string) => setCustomStart(d)}
                    isOpen={isStartPickerOpen}
                    onToggle={() => {
                      setIsEndPickerOpen(false);
                      setIsStartPickerOpen((p) => !p);
                    }}
                    onClose={() => setIsStartPickerOpen(false)}
                    overlay={!inlineCustomRange}
                    usePortal={inlineCustomRange}
                    align="left"
                    placeholder="Data inizio"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-[10px] font-extrabold text-purple-700 uppercase tracking-wider px-1">
                    Al
                  </label>
                  <DatePicker
                    value={customEnd}
                    onChange={(d: string) => setCustomEnd(d)}
                    isOpen={isEndPickerOpen}
                    onToggle={() => {
                      setIsStartPickerOpen(false);
                      setIsEndPickerOpen((p) => !p);
                    }}
                    onClose={() => setIsEndPickerOpen(false)}
                    overlay={!inlineCustomRange}
                    usePortal={inlineCustomRange}
                    align="right"
                    placeholder="Data fine"
                  />
                </div>
              </div>

              <div className="flex justify-center pt-1">
                <button
                  type="button"
                  onClick={handleApplyCustom}
                  className="px-6 py-2.5 rounded-xl bg-purple-600 text-white font-bold text-xs hover:bg-purple-700 shadow-sm cursor-pointer active:scale-95 transition-all"
                >
                  Applica periodo
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
};

export default TrackerStatsPeriodModal;
