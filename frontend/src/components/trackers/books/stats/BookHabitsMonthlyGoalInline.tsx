// src/components/trackers/books/stats/BookHabitsMonthlyGoalInline.tsx
// Testata obiettivi annuali inline dentro "Andamento Mensile" (Blocco 7C-TER Parte 1.1):
// - Stessa posizione e stile di Serie TV ("Obiettivo annuale: 2 / 24 libri · 619 / 7.200 pagine").
// - Modificabile direttamente lì con numeri interi completi nei campi e nel tooltip;
//   segue l'anno selezionato dalle frecce (< >) tramite useBookYearlyGoal.
import React, { useEffect, useState } from 'react';
import { Check, X } from 'lucide-react';
import type { BookYearlyGoalResponse } from '@/types/bookStats';
import { EditIcon } from '@/components/shared/utils/Icons';
import { useBookYearlyGoal } from '@/hooks/queries/useBookQueries';
import { useBookSocialMutations } from '@/hooks/mutations/useBookSocialMutations';
import {
  DEFAULT_BOOKS_YEARLY_GOAL,
  DEFAULT_BOOK_PAGES_YEARLY_GOAL,
} from '@/utils/bookDisplayUtils';
import { parseDecimalValue, sanitizeDecimalString } from '@/utils/decimalUtils';
import { formatCompactCount, formatItalianFullInt } from '@/utils/numberFormatUtils';

export interface BookHabitsMonthlyGoalInlineProps {
  selectedYear: number;
  baseGoal: BookYearlyGoalResponse;
  fallbackYearBooks: number;
  fallbackYearPages: number;
}

export const BookHabitsMonthlyGoalInline: React.FC<BookHabitsMonthlyGoalInlineProps> = ({
  selectedYear,
  baseGoal,
  fallbackYearBooks,
  fallbackYearPages,
}) => {
  const isDifferentYear = selectedYear !== baseGoal.year;
  const { data: selectedYearGoalData } = useBookYearlyGoal(selectedYear, {
    enabled: isDifferentYear,
  });
  const { updateYearlyGoalAsync, isUpdatingGoal } = useBookSocialMutations();

  const activeGoal = isDifferentYear ? selectedYearGoalData : baseGoal;
  const booksCur = activeGoal ? activeGoal.books_current : fallbackYearBooks;
  const booksTgt = activeGoal?.books_target ?? baseGoal.books_target ?? DEFAULT_BOOKS_YEARLY_GOAL;
  const pagesCur = activeGoal ? activeGoal.pages_current : fallbackYearPages;
  const pagesTgt = activeGoal?.pages_target ?? baseGoal.pages_target ?? DEFAULT_BOOK_PAGES_YEARLY_GOAL;

  const [isEditingGoal, setIsEditingGoal] = useState(false);
  const [booksDraft, setBooksDraft] = useState('');
  const [pagesDraft, setPagesDraft] = useState('');

  useEffect(() => {
    setIsEditingGoal(false);
  }, [selectedYear]);

  const handleStartEditGoal = (e: React.MouseEvent) => {
    e.stopPropagation();
    setBooksDraft(String(booksTgt));
    setPagesDraft(String(pagesTgt));
    setIsEditingGoal(true);
  };

  const handleSaveGoal = async () => {
    const parsedBooks = parseDecimalValue(booksDraft);
    const parsedPages = parseDecimalValue(pagesDraft);
    if (
      parsedBooks === null ||
      !Number.isInteger(parsedBooks) ||
      parsedBooks < 1 ||
      parsedPages === null ||
      !Number.isInteger(parsedPages) ||
      parsedPages < 1
    ) {
      return;
    }
    try {
      await updateYearlyGoalAsync({
        year: selectedYear,
        books_target: parsedBooks,
        pages_target: parsedPages,
      });
      setIsEditingGoal(false);
    } catch {
      // Errore gestito dal toast warning della mutation
    }
  };

  const fullGoalTooltip = `Obiettivo annuale ${selectedYear}: ${formatItalianFullInt(booksCur)} / ${formatItalianFullInt(booksTgt)} libri · ${formatItalianFullInt(pagesCur)} / ${formatItalianFullInt(pagesTgt)} pagine`;

  return (
    <div
      className="flex-1 flex items-center justify-center gap-1.5 min-w-0"
      onClick={(e) => e.stopPropagation()}
    >
      {isEditingGoal ? (
        <div className="flex items-center gap-1.5 flex-wrap justify-center text-xs font-bold text-slate-500">
          <span>Obiettivo annuale:</span>
          <span className="tabular-nums">{formatCompactCount(booksCur)} /</span>
          <input
            autoFocus
            type="text"
            inputMode="decimal"
            aria-label={`Obiettivo libri ${selectedYear}`}
            className="w-14 px-1.5 py-0.5 border border-blue-300 rounded text-xs text-center font-bold text-slate-800 focus:outline-none focus:ring-1 focus:ring-blue-500 bg-white"
            value={booksDraft}
            onChange={(e) => setBooksDraft(sanitizeDecimalString(e.target.value))}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void handleSaveGoal();
              if (e.key === 'Escape') setIsEditingGoal(false);
            }}
          />
          <span>libri ·</span>
          <span className="tabular-nums">{formatCompactCount(pagesCur)} /</span>
          <input
            type="text"
            inputMode="decimal"
            aria-label={`Obiettivo pagine ${selectedYear}`}
            className="w-16 px-1.5 py-0.5 border border-blue-300 rounded text-xs text-center font-bold text-slate-800 focus:outline-none focus:ring-1 focus:ring-blue-500 bg-white"
            value={pagesDraft}
            onChange={(e) => setPagesDraft(sanitizeDecimalString(e.target.value))}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void handleSaveGoal();
              if (e.key === 'Escape') setIsEditingGoal(false);
            }}
          />
          <span>pagine</span>
          <button
            type="button"
            disabled={isUpdatingGoal}
            onClick={() => void handleSaveGoal()}
            aria-label="Salva obiettivi annuali"
            className="p-0.5 rounded bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 cursor-pointer"
          >
            <Check className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setIsEditingGoal(false)}
            aria-label="Annulla modifica obiettivi"
            className="p-0.5 rounded bg-slate-100 text-slate-600 hover:bg-slate-200 cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      ) : (
        <>
          <span
            className="text-xs font-bold text-slate-500 truncate tabular-nums"
            title={fullGoalTooltip}
          >
            Obiettivo annuale: {formatCompactCount(booksCur)} / {formatCompactCount(booksTgt)} libri ·{' '}
            {formatCompactCount(pagesCur)} / {formatCompactCount(pagesTgt)} pagine
          </span>
          <button
            type="button"
            onClick={handleStartEditGoal}
            aria-label="Modifica obiettivi annuali"
            title="Modifica obiettivi annuali"
            className="opacity-0 group-hover/goal:opacity-100 focus:opacity-100 text-blue-500 hover:text-blue-700 transition-opacity cursor-pointer shrink-0"
          >
            <EditIcon className="w-3 h-3" />
          </button>
        </>
      )}
    </div>
  );
};

export default BookHabitsMonthlyGoalInline;
