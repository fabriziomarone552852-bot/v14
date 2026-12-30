// src/components/trackers/books/detail/BookRemoveConfirmModal.tsx
// Conferma rimozione dalla libreria (dal tasto ✓ sulla copertina, MAI dal menu ⋮):
// - Mostra l'anteprima reale dal server (`GET /remove-preview`) con conteggi di cosa resta.
// - Checkbox facoltativa spenta di base: "Elimina anche tutto lo storico" (con conferma esplicita).
import React, { useEffect, useState } from 'react';
import { AlertTriangle, Loader2 } from 'lucide-react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { booksApi } from '@/api/booksApi';
import type { BookRemovePreviewResponse } from '@/types/books';

export interface BookRemoveConfirmModalProps {
  isOpen: boolean;
  onClose: () => void;
  workId: number;
  bookTitle: string;
  onConfirmRemove: (options: {
    confirm: boolean;
    purgeHistory: boolean;
    confirmPurgeHistory: boolean;
  }) => Promise<void>;
}

export const BookRemoveConfirmModal: React.FC<BookRemoveConfirmModalProps> = ({
  isOpen,
  onClose,
  workId,
  bookTitle,
  onConfirmRemove,
}) => {
  const [preview, setPreview] = useState<BookRemovePreviewResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [purgeHistory, setPurgeHistory] = useState(false);
  const [confirmPurgeStep, setConfirmPurgeStep] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen || !workId) return;
    const ctrl = new AbortController();
    setPurgeHistory(false);
    setConfirmPurgeStep(false);
    setError(null);
    setIsLoading(true);
    booksApi
      .previewRemoveFromLibrary(workId, ctrl.signal)
      .then((res) => setPreview(res))
      .catch((err: unknown) => {
        if (err instanceof Error && err.name === 'AbortError') return;
        setError(err instanceof Error ? err.message : 'Impossibile caricare i dettagli rimozione.');
      })
      .finally(() => setIsLoading(false));
    return () => ctrl.abort();
  }, [isOpen, workId]);

  const hasHistory = Boolean(
    preview &&
      (preview.logs_count > 0 ||
        preview.sessions_count > 0 ||
        preview.quotes_count > 0 ||
        preview.abandoned_attempts_count > 0 ||
        preview.ownerships_count > 0)
  );

  const handleConfirm = async () => {
    if (purgeHistory && !confirmPurgeStep) {
      setConfirmPurgeStep(true);
      return;
    }
    setError(null);
    setIsSubmitting(true);
    try {
      await onConfirmRemove({
        confirm: true,
        purgeHistory,
        confirmPurgeHistory: purgeHistory && confirmPurgeStep,
      });
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Impossibile rimuovere il libro.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title="Rimuovi dalla libreria"
      maxWidthClass="max-w-md"
      zIndexClass="z-[10050]"
      footer={
        <div className="flex justify-end gap-2">
          <button
            type="button"
            disabled={isSubmitting}
            onClick={onClose}
            className="px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100 rounded-xl cursor-pointer"
          >
            Annulla
          </button>
          <button
            type="button"
            disabled={isLoading || isSubmitting}
            onClick={() => void handleConfirm()}
            className="px-4 py-2 text-sm font-bold text-white bg-red-600 hover:bg-red-700 disabled:opacity-50 rounded-xl cursor-pointer"
          >
            {isSubmitting
              ? 'Rimozione...'
              : purgeHistory && confirmPurgeStep
              ? 'Conferma eliminazione definitiva'
              : 'Rimuovi'}
          </button>
        </div>
      }
    >
      <div className="space-y-4">
        <p className="text-sm text-gray-700">
          Vuoi rimuovere <strong className="text-gray-900">{bookTitle}</strong> dalla tua libreria?
        </p>

        {isLoading ? (
          <div className="flex items-center gap-2 text-xs text-blue-600 py-3">
            <Loader2 className="w-4 h-4 animate-spin" />
            <span>Controllo dati collegati...</span>
          </div>
        ) : preview ? (
          <div className="space-y-3 text-xs">
            {hasHistory && (
              <div className="rounded-xl bg-gray-50 border border-gray-200 p-3 space-y-1.5 text-gray-700">
                <p className="font-bold text-gray-900">Dati personali collegati:</p>
                <div className="flex flex-wrap gap-2 text-[11px]">
                  {preview.logs_count > 0 && <span>Letture: <strong>{preview.logs_count}</strong></span>}
                  {preview.sessions_count > 0 && <span>Sessioni: <strong>{preview.sessions_count}</strong></span>}
                  {preview.quotes_count > 0 && <span>Citazioni: <strong>{preview.quotes_count}</strong></span>}
                  {preview.abandoned_attempts_count > 0 && (
                    <span>Abbandoni: <strong>{preview.abandoned_attempts_count}</strong></span>
                  )}
                  {preview.ownerships_count > 0 && (
                    <span>Formati posseduti: <strong>{preview.ownerships_count}</strong></span>
                  )}
                </div>
                <p className="text-gray-500 pt-0.5">{preview.will_preserve_description}</p>
              </div>
            )}

            {preview.lists_count > 0 && (
              <p className="text-[11px] text-gray-500">{preview.lists_preserved_notice}</p>
            )}

            {hasHistory && (
              <label className="flex items-start gap-2.5 p-3 rounded-xl border border-red-200 bg-red-50/50 cursor-pointer">
                <input
                  type="checkbox"
                  checked={purgeHistory}
                  onChange={(e) => {
                    setPurgeHistory(e.target.checked);
                    setConfirmPurgeStep(false);
                  }}
                  className="mt-0.5 rounded border-red-300 text-red-600 focus:ring-red-500"
                />
                <span className="text-xs text-red-900">
                  <strong className="block">Elimina anche tutto lo storico</strong>
                  Cancella definitivamente letture, sessioni, citazioni, abbandoni e formati
                  posseduti di questo libro. Le liste personali e il catalogo restano invariati.
                </span>
              </label>
            )}

            {purgeHistory && confirmPurgeStep && (
              <div className="flex items-start gap-2 p-3 rounded-xl bg-red-100 border border-red-300 text-xs text-red-900 font-semibold">
                <AlertTriangle className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
                <span>
                  Azione irreversibile: clicca di nuovo per eliminare definitivamente lo storico di
                  questo libro.
                </span>
              </div>
            )}
          </div>
        ) : null}

        {error && (
          <div role="alert" className="p-2.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
            {error}
          </div>
        )}
      </div>
    </BaseModal>
  );
};
