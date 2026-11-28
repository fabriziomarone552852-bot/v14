// src/components/time-capsules/TimeCapsuleComposerCard.tsx
import React from 'react';
import { Calendar, Lock, Sparkles } from 'lucide-react';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import {
  TIME_CAPSULE_PRESETS,
  type TimeCapsulePresetId,
} from './useTimeCapsulePageLogic';

interface TimeCapsuleComposerCardProps {
  title: string;
  onTitleChange: (val: string) => void;
  content: string;
  onContentChange: (val: string) => void;
  selectedPreset: TimeCapsulePresetId;
  onSelectPreset: (preset: Exclude<TimeCapsulePresetId, 'custom'>) => void;
  unlockDate: string;
  isDatePickerOpen: boolean;
  onToggleDatePicker: () => void;
  onCloseDatePicker: () => void;
  onSelectCustomDate: (dateStr: string) => void;
  customDateShortLabel: string | null;
  isSealing: boolean;
  onRequestSeal: (e: React.FormEvent) => void;
  panelClass: string;
}

export const TimeCapsuleComposerCard: React.FC<TimeCapsuleComposerCardProps> = ({
  title,
  onTitleChange,
  content,
  onContentChange,
  selectedPreset,
  onSelectPreset,
  unlockDate,
  isDatePickerOpen,
  onToggleDatePicker,
  onCloseDatePicker,
  onSelectCustomDate,
  customDateShortLabel,
  isSealing,
  onRequestSeal,
  panelClass,
}) => {
  const canSubmit = content.trim().length > 0 && !isSealing;

  return (
    <form
      onSubmit={onRequestSeal}
      className={`${panelClass} p-5 flex flex-col gap-3.5 h-full min-h-0 overflow-hidden`}
    >
      <div className="flex items-center gap-2.5 border-b border-slate-100 pb-3 shrink-0">
        <div className="w-9 h-9 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
          <Sparkles className="w-4 h-4" />
        </div>
        <div>
          <h2 className="text-sm font-extrabold text-slate-900">
            Scrivi al futuro Te
          </h2>
          <p className="text-xs text-slate-500">
            Una lettera, un promemoria oppure un pensiero da lasciare sigillato nel tempo
          </p>
        </div>
      </div>

      {/* Titolo lettera (senza etichetta) */}
      <input
        id="capsule-title"
        type="text"
        maxLength={200}
        value={title}
        onChange={(e) => onTitleChange(e.target.value)}
        placeholder="Titolo della lettera"
        className="w-full shrink-0 px-3.5 py-2.5 text-sm font-medium bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15 transition-all"
      />

      {/* Spazio principale del testo: occupa tutto lo spazio disponibile, scrollbar solo qui se lungo */}
      <textarea
        id="capsule-content"
        value={content}
        onChange={(e) => onContentChange(e.target.value)}
        placeholder="Caro me stesso del futuro..."
        className="w-full flex-1 min-h-0 px-4 py-3.5 text-sm leading-relaxed bg-slate-50 border border-slate-200 rounded-xl resize-none overflow-y-auto custom-scrollbar focus:outline-none focus:bg-white focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15 transition-all"
      />

      {/* Preset Rapidi + Personalizzato con DatePicker */}
      <div className="flex flex-col gap-2 shrink-0">
        <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
          Quando vuoi sbloccarla?
        </span>
        <div className="flex flex-wrap items-center gap-1.5">
          {TIME_CAPSULE_PRESETS.map((preset) => {
            const isSelected = selectedPreset === preset.id;
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() =>
                  onSelectPreset(preset.id as Exclude<TimeCapsulePresetId, 'custom'>)
                }
                className={`px-3 py-1.5 rounded-lg text-xs font-bold border transition-all cursor-pointer ${
                  isSelected
                    ? 'bg-indigo-600 text-white border-indigo-600 shadow-xs'
                    : 'bg-white text-slate-600 border-slate-200 hover:border-indigo-300 hover:text-indigo-600'
                }`}
              >
                {preset.label}
              </button>
            );
          })}

          <div className="inline-block">
            <DatePicker
              value={unlockDate}
              onChange={onSelectCustomDate}
              isOpen={isDatePickerOpen}
              onToggle={onToggleDatePicker}
              onClose={onCloseDatePicker}
              usePortal
              align="center"
              customTrigger={
                <button
                  type="button"
                  className={`px-3 py-1.5 rounded-lg text-xs font-bold border transition-all inline-flex items-center gap-1.5 cursor-pointer ${
                    selectedPreset === 'custom'
                      ? 'bg-indigo-600 text-white border-indigo-600 shadow-xs'
                      : 'bg-white text-slate-600 border-slate-200 hover:border-indigo-300 hover:text-indigo-600'
                  }`}
                >
                  <Calendar className="w-3.5 h-3.5" />
                  <span>
                    {customDateShortLabel
                      ? `Personalizzato (${customDateShortLabel})`
                      : 'Personalizzato'}
                  </span>
                </button>
              }
            />
          </div>
        </div>
      </div>

      {/* Bottone Sigilla nel futuro */}
      <button
        type="submit"
        disabled={!canSubmit}
        className="w-full shrink-0 py-2.5 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed text-white font-bold text-sm shadow-xs transition-all flex items-center justify-center gap-2 cursor-pointer"
      >
        <Lock className="w-4 h-4" />
        <span>{isSealing ? 'Sigillatura in corso...' : 'Sigilla nel futuro'}</span>
      </button>
    </form>
  );
};
