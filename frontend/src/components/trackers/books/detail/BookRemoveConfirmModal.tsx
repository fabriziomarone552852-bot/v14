// src/components/trackers/books/detail/BookRemoveConfirmModal.tsx
// Conferma rimozione libro dalla libreria con la stessa finestra standard (ConfirmDialog) di Film e Serie TV:
// - Testo breve coerente con Film e Serie TV ("Sei sicuro di voler rimuovere questo libro dalla tua libreria?").
// - Casella "Elimina anche tutto lo storico" (spenta di base) visibile SOLO se esiste uno storico.
// - Se la casella è accesa, il testo cambia nell'avviso definitivo. Nessuna tabella o conteggio.
import React, { useEffect, useState } from 'react';
import ConfirmDialog from '@/components/shared/dialog/ConfirmDialog';

export interface BookRemoveConfirmModalProps {
  isOpen: boolean;
  onClose: () => void;
  hasHistory: boolean;
  onConfirmRemove: (options: {
    confirm: boolean;
    purgeHistory: boolean;
    confirmPurgeHistory: boolean;
  }) => Promise<void>;
}

export const BookRemoveConfirmModal: React.FC<BookRemoveConfirmModalProps> = ({
  isOpen,
  onClose,
  hasHistory,
  onConfirmRemove,
}) => {
  const [purgeHistory, setPurgeHistory] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setPurgeHistory(false);
      setIsSubmitting(false);
      setError(null);
    }
  }, [isOpen]);

  const handleConfirm = async () => {
    if (isSubmitting) return;
    setError(null);
    setIsSubmitting(true);
    try {
      await onConfirmRemove({
        confirm: true,
        purgeHistory: hasHistory && purgeHistory,
        confirmPurgeHistory: hasHistory && purgeHistory,
      });
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Impossibile rimuovere il libro.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <ConfirmDialog
      isOpen={isOpen}
      title="Rimuovi libro"
      confirmText={isSubmitting ? 'Rimozione...' : 'Rimuovi'}
      cancelText="Annulla"
      isDestructive={true}
      onCancel={onClose}
      onConfirm={() => void handleConfirm()}
      message={
        <div className="space-y-3 text-center">
          <p>
            {hasHistory && purgeHistory
              ? 'Perderai per sempre letture, sessioni, recensioni e citazioni di questo libro.'
              : `Sei sicuro di voler rimuovere questo libro dalla tua libreria?`}
          </p>

          {hasHistory && (
            <label className="inline-flex items-center justify-center gap-2 pt-1 text-xs font-semibold text-gray-700 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={purgeHistory}
                onChange={(e) => setPurgeHistory(e.target.checked)}
                disabled={isSubmitting}
                className="rounded border-gray-300 text-red-600 focus:ring-red-500 cursor-pointer"
              />
              <span>Elimina anche tutto lo storico</span>
            </label>
          )}

          {error && (
            <p className="text-xs font-medium text-red-600">{error}</p>
          )}
        </div>
      }
    />
  );
};
