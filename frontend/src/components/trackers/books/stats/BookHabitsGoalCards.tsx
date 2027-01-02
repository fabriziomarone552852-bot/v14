// src/components/trackers/books/stats/BookHabitsGoalCards.tsx
// Seconda riga della tab Abitudini: "Obiettivo pagine annuale" e "Obiettivo libri annuale" affiancati,
// modificabili inline con aggiornamento immediato della barra nella pagina Libri (Blocco 7C-BIS).
import React, { useState } from 'react';
import { EditIcon } from '@/components/shared/utils/Icons';
import { useBookSocialMutations } from '@/hooks/mutations/useBookSocialMutations';
import { formatItalianInt } from '@/utils/bookDisplayUtils';
import type { BookYearlyGoalResponse } from '@/types/bookStats';

export interface BookHabitsGoalCardsProps {
  goal: BookYearlyGoalResponse;
}

export const BookHabitsGoalCards: React.FC<BookHabitsGoalCardsProps> = ({ goal }) => {
  const { updateYearlyGoalAsync, isUpdatingGoal } = useBookSocialMutations();
  const [editingGoal, setEditingGoal] = useState<'pages' | 'books' | null>(null);
  const [goalInput, setGoalInput] = useState('');

  const startEditGoal = (kind: 'pages' | 'books') => {
    setGoalInput(String(kind === 'pages' ? goal.pages_target : goal.books_target));
    setEditingGoal(kind);
  };

  const commitEditGoal = async () => {
    if (!editingGoal) return;
    const parsed = parseInt(goalInput, 10);
    const kind = editingGoal;
    setEditingGoal(null);
    if (!Number.isFinite(parsed) || parsed < 1) return;
    await updateYearlyGoalAsync({
      year: goal.year,
      books_target: kind === 'books' ? parsed : undefined,
      pages_target: kind === 'pages' ? parsed : undefined,
    });
  };

  const cards = [
    {
      kind: 'pages' as const,
      title: 'Obiettivo pagine annuale',
      current: goal.pages_current,
      target: goal.pages_target,
      unit: 'pagine',
      pct: Math.min(100, Math.max(0, goal.pages_percentage ?? 0)),
      barClass: 'bg-indigo-500',
      valClass: 'text-indigo-600',
    },
    {
      kind: 'books' as const,
      title: 'Obiettivo libri annuale',
      current: goal.books_current,
      target: goal.books_target,
      unit: 'libri',
      pct: Math.min(100, Math.max(0, goal.books_percentage ?? 0)),
      barClass: 'bg-blue-500',
      valClass: 'text-blue-600',
    },
  ];

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 shrink-0">
      {cards.map((g) => (
        <div
          key={g.kind}
          className="bg-white rounded-2xl px-5 py-3.5 shadow-sm border border-slate-200 flex flex-col gap-2"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-extrabold uppercase tracking-wider text-slate-600">
              {g.title}
            </span>
            <div className="flex items-center gap-1.5">
              {editingGoal === g.kind ? (
                <input
                  autoFocus
                  type="text"
                  inputMode="numeric"
                  aria-label={g.title}
                  disabled={isUpdatingGoal}
                  className="w-24 px-2 py-0.5 border border-blue-300 rounded-lg text-xs font-bold text-center focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white"
                  value={goalInput}
                  onChange={(e) => setGoalInput(e.target.value.replace(/[^0-9]/g, ''))}
                  onBlur={() => void commitEditGoal()}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') void commitEditGoal();
                    else if (e.key === 'Escape') setEditingGoal(null);
                  }}
                />
              ) : (
                <>
                  <span className={`text-sm font-black tabular-nums ${g.valClass}`}>
                    {formatItalianInt(g.current)} / {formatItalianInt(g.target)} {g.unit}
                  </span>
                  <button
                    type="button"
                    onClick={() => startEditGoal(g.kind)}
                    title={`Modifica ${g.title}`}
                    aria-label={`Modifica ${g.title}`}
                    className="p-1 rounded-lg text-slate-400 hover:text-blue-600 hover:bg-blue-50 transition-colors cursor-pointer"
                  >
                    <EditIcon className="w-3.5 h-3.5" />
                  </button>
                </>
              )}
            </div>
          </div>
          <div className="h-2 w-full bg-slate-100 rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-500 ${g.barClass}`}
              style={{ width: `${g.pct}%` }}
            />
          </div>
        </div>
      ))}
    </div>
  );
};

export default BookHabitsGoalCards;
