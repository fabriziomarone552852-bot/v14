// src/components/trackers/books/BookGoalModal.tsx
// Modale impostazione obiettivi annuali Libri (entrambi libri e pagine, senza selettore modalità).
import React, { useEffect, useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { parseDecimalValue, sanitizeDecimalString } from '@/utils/decimalUtils';
import { DEFAULT_BOOKS_YEARLY_GOAL, DEFAULT_BOOK_PAGES_YEARLY_GOAL } from '@/utils/bookDisplayUtils';
import type { BookYearlyGoalResponse, BookYearlyGoalUpdateRequest } from '@/types/bookStats';

interface BookGoalModalProps {
  isOpen: boolean;
  onClose: () => void;
  goal: BookYearlyGoalResponse | undefined;
  year: number;
  isSaving: boolean;
  onSave: (payload: BookYearlyGoalUpdateRequest) => Promise<unknown>;
}

export const BookGoalModal: React.FC<BookGoalModalProps> = ({
  isOpen,
  onClose,
  goal,
  year,
  isSaving,
  onSave,
}) => {
  const [booksTargetStr, setBooksTargetStr] = useState('');
  const [pagesTargetStr, setPagesTargetStr] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setBooksTargetStr(String(goal?.books_target ?? DEFAULT_BOOKS_YEARLY_GOAL));
    setPagesTargetStr(String(goal?.pages_target ?? DEFAULT_BOOK_PAGES_YEARLY_GOAL));
    setError(null);
  }, [isOpen, goal]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const parsedBooks = booksTargetStr.trim() ? parseDecimalValue(booksTargetStr) : null;
    const parsedPages = pagesTargetStr.trim() ? parseDecimalValue(pagesTargetStr) : null;

    if (parsedBooks === null || !Number.isInteger(parsedBooks) || parsedBooks < 1) {
      setError('Inserisci un numero intero positivo per i libri.');
      return;
    }
    if (parsedPages === null || !Number.isInteger(parsedPages) || parsedPages < 1) {
      setError('Inserisci un numero intero positivo per le pagine.');
      return;
    }

    const payload: BookYearlyGoalUpdateRequest = {
      year,
      books_target: parsedBooks,
      pages_target: parsedPages,
    };

    try {
      await onSave(payload);
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Errore nel salvataggio obiettivo.');
    }
  };

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title={`Obiettivi lettura ${year}`}
      maxWidthClass="max-w-md"
      footer={
        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100 rounded-xl transition-colors cursor-pointer"
          >
            Annulla
          </button>
          <button
            type="submit"
            form="book-goal-form"
            disabled={isSaving}
            className="px-4 py-2 text-sm font-bold text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded-xl transition-colors cursor-pointer"
          >
            {isSaving ? 'Salvataggio...' : 'Salva obiettivi'}
          </button>
        </div>
      }
    >
      <form id="book-goal-form" onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="goal-books-input" className="block text-xs font-bold text-gray-500 uppercase mb-1">
            Obiettivo libri annuale ({year})
          </label>
          <input
            id="goal-books-input"
            type="text"
            inputMode="decimal"
            value={booksTargetStr}
            onChange={(e) => setBooksTargetStr(sanitizeDecimalString(e.target.value))}
            placeholder="Es. 24"
            className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          {goal && (
            <p className="mt-1 text-xs text-gray-500">
              Finora hai letto {goal.books_current} {goal.books_current === 1 ? 'libro' : 'libri'} nel {year}.
            </p>
          )}
        </div>

        <div>
          <label htmlFor="goal-pages-input" className="block text-xs font-bold text-gray-500 uppercase mb-1">
            Obiettivo pagine annuale ({year})
          </label>
          <input
            id="goal-pages-input"
            type="text"
            inputMode="decimal"
            value={pagesTargetStr}
            onChange={(e) => setPagesTargetStr(sanitizeDecimalString(e.target.value))}
            placeholder="Es. 7200"
            className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          {goal && (
            <p className="mt-1 text-xs text-gray-500">
              Finora hai letto {goal.pages_current.toLocaleString('it-IT')} pagine nel {year}.
            </p>
          )}
        </div>

        {error && (
          <div className="p-2.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 font-medium">
            {error}
          </div>
        )}
      </form>
    </BaseModal>
  );
};

export default BookGoalModal;
