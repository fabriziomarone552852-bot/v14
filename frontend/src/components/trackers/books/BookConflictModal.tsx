// src/components/trackers/books/BookConflictModal.tsx
// Modale conflitto progresso tra dispositivi (409 STALE_PROGRESS_CONFLICT):
// mostra posizione del server e posizione locale, con scelte "Mantieni quella del server" e "Usa questa".
import React, { useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import {
  useBookSyncConflictStore,
  type PendingBookProgressConflict,
} from '@/offline/bookSyncConflictStore';
import { formatAudioMinutes } from '@/utils/bookDisplayUtils';
import type { BookProgressUpdateRequest, BookSummaryItem } from '@/types/books';

export interface BookConflictModalProps {
  books: ReadonlyArray<BookSummaryItem>;
  onForceUseLocal: (workId: number, payload: BookProgressUpdateRequest) => Promise<unknown>;
  onKeepServer: (workId: number) => void;
  /** Facoltativo: consente il rendering deterministico nei test SSR/unit. */
  conflictOverride?: PendingBookProgressConflict | null;
}

export const BookConflictModal: React.FC<BookConflictModalProps> = ({
  books,
  onForceUseLocal,
  onKeepServer,
  conflictOverride,
}) => {
  const conflicts = useBookSyncConflictStore((s) => s.conflicts);
  const dismissConflict = useBookSyncConflictStore((s) => s.dismissConflict);
  const [isApplying, setIsApplying] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const active = conflictOverride !== undefined ? conflictOverride : conflicts[0] ?? null;
  if (!active) return null;

  const matchedBook = books.find((b) => b.work_id === active.workId);
  const { conflict } = active;

  const serverPositionLabel =
    conflict.client_unit === 'minutes'
      ? `${formatAudioMinutes(conflict.server_minutes)} (${Math.round(conflict.server_percent)}%)`
      : conflict.client_unit === 'percent'
      ? `${Math.round(conflict.server_percent)}%`
      : `Pagina ${conflict.server_page} (${Math.round(conflict.server_percent)}%)`;

  const localPositionLabel =
    conflict.client_unit === 'minutes'
      ? formatAudioMinutes(conflict.client_value)
      : conflict.client_unit === 'percent'
      ? `${conflict.client_value}%`
      : `Pagina ${conflict.client_value}`;

  const handleKeepServer = () => {
    setError(null);
    dismissConflict(active.id);
    onKeepServer(active.workId);
  };

  const handleUseLocal = async () => {
    setIsApplying(true);
    setError(null);
    try {
      await onForceUseLocal(active.workId, {
        ...active.originalPayload,
        allow_stale_override: true,
      });
      dismissConflict(active.id);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Errore nel salvataggio della posizione.');
    } finally {
      setIsApplying(false);
    }
  };

  return (
    <BaseModal
      isOpen={true}
      onClose={handleKeepServer}
      title="Conflitto tra dispositivi"
      maxWidthClass="max-w-md"
      footer={
        <div className="flex flex-wrap justify-end gap-2">
          <button
            type="button"
            disabled={isApplying}
            onClick={handleKeepServer}
            className="px-4 py-2 text-sm font-bold text-gray-700 bg-gray-100 hover:bg-gray-200 rounded-xl cursor-pointer"
          >
            Mantieni quella del server
          </button>
          <button
            type="button"
            disabled={isApplying}
            onClick={handleUseLocal}
            className="px-4 py-2 text-sm font-bold text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded-xl cursor-pointer"
          >
            {isApplying ? 'Invio...' : 'Usa questa'}
          </button>
        </div>
      }
    >
      <div className="space-y-4">
        <p className="text-sm text-gray-700">
          {matchedBook ? (
            <>
              Il libro <strong>{matchedBook.title}</strong> è stato aggiornato anche su un altro
              dispositivo. Scegli quale posizione mantenere.
            </>
          ) : (
            conflict.message
          )}
        </p>

        <div className="grid grid-cols-2 gap-3">
          <div className="p-3 rounded-xl border border-gray-200 bg-gray-50">
            <div className="text-[11px] font-bold uppercase text-gray-500">Sul server</div>
            <div className="text-sm font-extrabold text-gray-900 mt-1">{serverPositionLabel}</div>
          </div>
          <div className="p-3 rounded-xl border border-blue-200 bg-blue-50/60">
            <div className="text-[11px] font-bold uppercase text-blue-600">Da questo dispositivo</div>
            <div className="text-sm font-extrabold text-blue-900 mt-1">{localPositionLabel}</div>
          </div>
        </div>

        {error && (
          <div className="p-2.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 font-medium">
            {error}
          </div>
        )}
      </div>
    </BaseModal>
  );
};

export default BookConflictModal;
