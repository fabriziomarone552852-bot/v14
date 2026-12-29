import React, { useState } from 'react';
import { EditIcon } from '@/components/shared/utils/Icons';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { sanitizeIntegerString } from '@/utils/decimalUtils';

export interface MonthlyTrendEntry {
  period: string;
  value: number;
  unitLabel: string;
}

export interface MobileStatsMonthlyTrendCardProps {
  selectedYear: string;
  onYearChange: (nextYear: string) => void;
  goalCurrent: number;
  goalTarget: number;
  onSaveGoal: (newGoal: number) => void;
  entries: MonthlyTrendEntry[];
}

/**
 * Card riutilizzabile Mobile per l'andamento mensile annuale con selettore anno,
 * modifica obiettivo annuale e barre interattive al tocco.
 */
export const MobileStatsMonthlyTrendCard: React.FC<MobileStatsMonthlyTrendCardProps> = ({
  selectedYear,
  onYearChange,
  goalCurrent,
  goalTarget,
  onSaveGoal,
  entries,
}) => {
  const [selectedMonth, setSelectedMonth] = useState<string | null>(null);
  const [isEditingGoal, setIsEditingGoal] = useState(false);
  const [goalInputValue, setGoalInputValue] = useState('');

  const maxVal = Math.max(1, ...entries.map((x) => x.value));

  const handleEditGoal = (e: React.MouseEvent) => {
    e.stopPropagation();
    setGoalInputValue(goalTarget.toString());
    setIsEditingGoal(true);
  };

  const handleCommitGoal = () => {
    const parsed = parseInt(goalInputValue, 10);
    if (!isNaN(parsed) && parsed > 0) {
      onSaveGoal(parsed);
    }
    setIsEditingGoal(false);
  };

  return (
    <div className="bg-white rounded-2xl p-4 shadow-sm border border-slate-200">
      <div className="flex justify-between items-center mb-3 pb-2 border-b border-slate-100">
        <h3 className="text-xs font-black text-slate-800 uppercase tracking-wider">
          Andamento
        </h3>

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => onYearChange((parseInt(selectedYear, 10) - 1).toString())}
            className="p-1 text-slate-500 hover:text-slate-800 active:scale-90 transition-all text-base leading-none font-bold cursor-pointer"
            aria-label="Anno precedente"
          >
            ‹
          </button>
          <span className="text-xs font-extrabold text-slate-700">{selectedYear}</span>
          <button
            type="button"
            onClick={() => onYearChange((parseInt(selectedYear, 10) + 1).toString())}
            className="p-1 text-slate-500 hover:text-slate-800 active:scale-90 transition-all text-base leading-none font-bold cursor-pointer"
            aria-label="Anno successivo"
          >
            ›
          </button>
        </div>

        <div className="flex items-center gap-1">
          <span className="text-[11px] font-bold text-slate-500 flex items-center gap-1">
            Goal: {goalCurrent}/
            {isEditingGoal ? (
              <input
                autoFocus
                type="text"
                inputMode="numeric"
                aria-label="Obiettivo annuale"
                className="w-12 px-1 py-0.5 border border-blue-300 rounded text-xs text-center focus:outline-none focus:ring-1 focus:ring-blue-500 bg-white"
                value={goalInputValue}
                onChange={(e) => setGoalInputValue(sanitizeIntegerString(e.target.value))}
                onBlur={handleCommitGoal}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') handleCommitGoal();
                  if (e.key === 'Escape') setIsEditingGoal(false);
                }}
              />
            ) : (
              <span className="font-extrabold text-blue-600">{goalTarget}</span>
            )}
          </span>
          {!isEditingGoal && (
            <button
              type="button"
              onClick={handleEditGoal}
              className="text-blue-500 hover:text-blue-700 p-0.5 cursor-pointer"
              title="Modifica obiettivo"
            >
              <EditIcon className="w-3 h-3" />
            </button>
          )}
        </div>
      </div>

      {entries.length > 0 ? (
        <div className="h-36 flex items-end justify-between gap-1 pt-6 pb-1 relative">
          {entries.map((t) => {
            const pct = maxVal > 0 ? (t.value / maxVal) * 100 : 0;
            const isSelected = selectedMonth === t.period;

            return (
              <div
                key={t.period}
                onClick={() =>
                  setSelectedMonth((curr) => (curr === t.period ? null : t.period))
                }
                className="flex flex-col items-center gap-1 flex-1 h-full justify-end cursor-pointer relative"
                title="Tocca per vedere i dettagli"
              >
                {isSelected && (
                  <span className="absolute -top-5 text-[9px] font-black text-blue-600 bg-blue-50 border border-blue-200 px-1 py-0.5 rounded shadow-xs whitespace-nowrap animate-fadeIn z-10">
                    {t.value}
                    {t.unitLabel}
                  </span>
                )}
                <div
                  className={`w-full max-w-[16px] rounded-t transition-all duration-300 ${
                    isSelected
                      ? 'bg-blue-600 ring-2 ring-blue-300'
                      : 'bg-blue-400 hover:bg-blue-500'
                  }`}
                  style={{ height: `${Math.max(4, pct)}%` }}
                />
                <span
                  className={`text-[9px] truncate w-full text-center ${
                    isSelected ? 'text-blue-600 font-extrabold' : 'text-slate-500 font-bold'
                  }`}
                >
                  {t.period.slice(0, 3)}
                </span>
              </div>
            );
          })}
        </div>
      ) : (
        <EmptyState
          message={`Nessun dato per l'anno ${selectedYear}.`}
          icon={<span className="text-2xl not-italic">📅</span>}
        />
      )}
    </div>
  );
};

export default MobileStatsMonthlyTrendCard;
