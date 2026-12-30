// src/components/trackers/books/BookGoalModal.tsx
// Modale impostazione obiettivo annuale Libri (libri, pagine o entrambi) - Blocco 7A.
// Usa esclusivamente campi decimali testuali con decimalUtils.ts (virgola e punto).
import React, { useEffect, useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { parseDecimalValue, sanitizeDecimalString } from '@/utils/decimalUtils';
import type { BookGoalMode, BookYearlyGoalResponse, BookYearlyGoalUpdateRequest } from '@/types/bookStats';

interface BookGoalModalProps {
  isOpen: boolean;
  onClose: () => void;
  goal: BookYearlyGoalResponse | undefined;
  year: number;
  isSaving: boolean;
  onSave: (payload: BookYearlyGoalUpdateRequest) => Promise<unknown>;
}

const MODE_OPTIONS: ReadonlyArray<{ id: BookGoalMode; label: string; description: string }> = [
  { id: 'books', label: 'Libri', description: 'Conta quanti libri finisci nell’anno' },
  { id: 'pages', label: 'Pagine', description: 'Conta le pagine lette nell’anno' },
  { id: 'both', label: 'Entrambi', description: 'Segui sia i libri sia le pagine insieme' },
];

export const BookGoalModal: React.FC<BookGoalModalProps> = ({
  isOpen,
  onClose,
  goal,
  year,
  isSaving,
  onSave,
}) => {
  const [mode, setMode] = useState<BookGoalMode>('books');
  const [booksTargetStr, setBooksTargetStr] = useState('');
  const [pagesTargetStr, setPagesTargetStr] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setMode(goal?.mode ?? 'books');
    setBooksTargetStr(goal?.books_target != null ? String(goal.books_target) : '');
    setPagesTargetStr(goal?.pages_target != null ? String(goal.pages_target) : '');
    setError(null);
  }, [isOpen, goal]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const parsedBooks = booksTargetStr.trim() ? parseDecimalValue(booksTargetStr) : null;
    const parsedPages = pagesTargetStr.trim() ? parseDecimalValue(pagesTargetStr) : null;

    if (booksTargetStr.trim() && (parsedBooks === null || !Number.isInteger(parsedBooks) || parsedBooks < 1)) {
      setError('Inserisci un numero intero positivo per i libri.');
      return;
    }
    if (pagesTargetStr.trim() && (parsedPages === null || !Number.isInteger(parsedPages) || parsedPages < 1)) {
      setError('Inserisci un numero intero positivo per le pagine.');
      return;
    }

    const payload: BookYearlyGoalUpdateRequest = {
      year,
      mode,
      books_target: parsedBooks,
      pages_target: parsedPages,
      clear_books_target: booksTargetStr.trim() === '' && goal?.books_target != null,
      clear_pages_target: pagesTargetStr.trim() === '' && goal?.pages_target != null,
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
      title={`Obiettivo lettura ${year}`}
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
            {isSaving ? 'Salvataggio...' : 'Salva obiettivo'}
          </button>
        </div>
      }
    >
      <form id="book-goal-form" onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-xs font-bold text-gray-500 uppercase mb-2">
            Cosa vuoi seguire
          </label>
          <div className="grid grid-cols-3 gap-2">
            {MODE_OPTIONS.map((opt) => {
              const selected = mode === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setMode(opt.id)}
                  className={`p-2.5 rounded-xl border text-left transition-all cursor-pointer ${
                    selected
                      ? 'border-blue-500 bg-blue-50 text-blue-800 shadow-xs'
                      : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50'
                  }`}
                >
                  <div className="text-sm font-bold">{opt.label}</div>
                  <div className="text-[11px] text-gray-500 leading-tight mt-0.5">{opt.description}</div>
                </button>
              );
            })}
          </div>
        </div>

        {(mode === 'books' || mode === 'both') && (
          <div>
            <label htmlFor="goal-books-input" className="block text-xs font-bold text-gray-500 uppercase mb-1">
              Obiettivo libri ({year})
            </label>
            <input
              id="goal-books-input"
              type="text"
              inputMode="decimal"
              value={booksTargetStr}
              onChange={(e) => setBooksTargetStr(sanitizeDecimalString(e.target.value))}
              placeholder="Es. 20"
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
            {goal && (
              <p className="mt-1 text-xs text-gray-500">
                Finora hai letto {goal.books_current} {goal.books_current === 1 ? 'libro' : 'libri'} nel {year}.
              </p>
            )}
          </div>
        )}

        {(mode === 'pages' || mode === 'both') && (
          <div>
            <label htmlFor="goal-pages-input" className="block text-xs font-bold text-gray-500 uppercase mb-1">
              Obiettivo pagine ({year})
            </label>
            <input
              id="goal-pages-input"
              type="text"
              inputMode="decimal"
              value={pagesTargetStr}
              onChange={(e) => setPagesTargetStr(sanitizeDecimalString(e.target.value))}
              placeholder="Es. 5000"
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
            {goal && (
              <p className="mt-1 text-xs text-gray-500">
                Finora hai letto {goal.pages_current.toLocaleString('it-IT')} pagine nel {year}.
              </p>
            )}
          </div>
        )}

        <p className="text-xs text-gray-500">
          Cambiare modalità conserva comunque il numero dell’altra unità. Lascia vuoto un campo per rimuovere l’obiettivo.
        </p>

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
