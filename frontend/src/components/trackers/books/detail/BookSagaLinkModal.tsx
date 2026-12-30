// src/components/trackers/books/detail/BookSagaLinkModal.tsx
// Modale "Aggiungi a una saga" (dal menu ⋮):
// - Tutti gli utenti possono creare una nuova saga o collegare il libro a una saga esistente
//   con posizione facoltativa (anche decimale, es. 1.5).
// - Modifica, scollegamento ed eliminazione saga visibili e consentiti SOLO agli Admin.
import React, { useEffect, useState } from 'react';
import { Plus, Trash2, Unlink } from 'lucide-react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { useConfirm } from '@/context/ConfirmContext';
import { booksApi } from '@/api/booksApi';
import { parseDecimalValue, sanitizeDecimalString } from '@/utils/decimalUtils';
import type { BookSummarySagaBrief } from '@/types/books';
import type {
  BookSagaCreateRequest,
  BookSagaLinkWorkRequest,
  BookSagaMutationResponse,
  BookSagaSummaryItem,
  BookSagaUpdateRequest,
} from '@/types/bookSocial';

export interface BookSagaLinkModalProps {
  isOpen: boolean;
  onClose: () => void;
  workId: number;
  bookTitle: string;
  currentBookSagas: ReadonlyArray<BookSummarySagaBrief>;
  availableSagas: ReadonlyArray<BookSagaSummaryItem>;
  isSuperuser: boolean;
  onCreateSaga: (payload: BookSagaCreateRequest) => Promise<BookSagaMutationResponse>;
  onLinkWorkToSaga: (sagaId: number, payload: BookSagaLinkWorkRequest) => Promise<BookSagaMutationResponse>;
  onUpdateSagaAdmin?: (sagaId: number, payload: BookSagaUpdateRequest) => Promise<BookSagaMutationResponse>;
  onUnlinkWorkAdmin?: (sagaId: number, workId: number) => Promise<BookSagaMutationResponse>;
  onDeleteSagaAdmin?: (sagaId: number, confirm: boolean) => Promise<BookSagaMutationResponse>;
}

export const BookSagaLinkModal: React.FC<BookSagaLinkModalProps> = ({
  isOpen,
  onClose,
  workId,
  bookTitle,
  currentBookSagas,
  availableSagas,
  isSuperuser,
  onCreateSaga,
  onLinkWorkToSaga,
  onUnlinkWorkAdmin,
  onDeleteSagaAdmin,
}) => {
  const { confirm } = useConfirm();
  const [mode, setMode] = useState<'existing' | 'new'>('existing');
  const [selectedSagaId, setSelectedSagaId] = useState<number>(availableSagas[0]?.saga_id ?? 0);
  const [newSagaName, setNewSagaName] = useState('');
  const [totalPlannedStr, setTotalPlannedStr] = useState('');
  const [positionStr, setPositionStr] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setMode(availableSagas.length > 0 ? 'existing' : 'new');
    setSelectedSagaId(availableSagas[0]?.saga_id ?? 0);
    setNewSagaName('');
    setTotalPlannedStr('');
    setPositionStr('');
    setError(null);
  }, [isOpen, availableSagas]);

  const handleLinkSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const parsedPos = positionStr.trim() ? parseDecimalValue(positionStr) : null;
    if (positionStr.trim() && (parsedPos === null || parsedPos < 0)) {
      setError('Inserisci una posizione valida (es. 1 o 1,5).');
      return;
    }

    setIsSaving(true);
    try {
      let targetSagaId = selectedSagaId;
      if (mode === 'new') {
        if (!newSagaName.trim()) {
          setError('Inserisci il nome della saga.');
          setIsSaving(false);
          return;
        }
        const totalPlanned = totalPlannedStr.trim() ? parseDecimalValue(totalPlannedStr) : null;
        const created = await onCreateSaga({
          name: newSagaName.trim(),
          total_planned_volumes: totalPlanned != null && totalPlanned > 0 ? Math.round(totalPlanned) : null,
          force_use_existing: true,
        });
        if (!created.saga) {
          throw new Error('Impossibile creare o recuperare la saga.');
        }
        targetSagaId = created.saga.saga_id;
      }

      if (!targetSagaId) {
        setError('Seleziona una saga.');
        setIsSaving(false);
        return;
      }

      await onLinkWorkToSaga(targetSagaId, {
        work_id: workId,
        position: parsedPos,
      });
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Impossibile collegare il libro alla saga.');
    } finally {
      setIsSaving(false);
    }
  };

  const handleAdminDeleteSaga = async (sagaId: number, sagaName: string) => {
    if (!onDeleteSagaAdmin) return;
    try {
      const preview = await booksApi.previewDeleteSagaAdmin(sagaId);
      confirm({
        title: `Elimina saga "${sagaName}"`,
        message: `Questa saga contiene ${preview.linked_works_count} libri. Eliminando la saga i libri resteranno intatti nelle librerie.`,
        confirmText: 'Elimina saga',
        cancelText: 'Annulla',
        isDestructive: true,
        onConfirm: async () => {
          await onDeleteSagaAdmin(sagaId, true);
        },
      });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Impossibile preparare eliminazione saga.');
    }
  };

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title="Aggiungi a una saga"
      maxWidthClass="max-w-md"
      zIndexClass="z-[10050]"
      isLoading={isSaving}
    >
      <div className="space-y-4">
        <p className="text-xs text-gray-500">
          Collega <strong className="text-gray-800">{bookTitle}</strong> a una saga esistente oppure
          creane una nuova.
        </p>

        {/* Saghe già collegate */}
        {currentBookSagas.length > 0 && (
          <div className="space-y-1.5">
            <span className="block text-[11px] font-bold uppercase text-gray-500">
              Saghe attuali
            </span>
            {currentBookSagas.map((s) => (
              <div
                key={s.saga_id}
                className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-gray-50 border border-gray-200 text-xs"
              >
                <span className="font-bold text-gray-800 truncate">
                  {s.saga_name}
                  {s.position ? ` · #${s.position}` : ''}
                </span>
                {isSuperuser && (
                  <div className="flex items-center gap-1 shrink-0">
                    {onUnlinkWorkAdmin && (
                      <button
                        type="button"
                        onClick={() => void onUnlinkWorkAdmin(s.saga_id, workId)}
                        className="p-1 rounded-lg text-gray-400 hover:text-amber-600 hover:bg-amber-50 cursor-pointer"
                        title="Scollega libro dalla saga (Admin)"
                      >
                        <Unlink className="w-3.5 h-3.5" />
                      </button>
                    )}
                    {onDeleteSagaAdmin && (
                      <button
                        type="button"
                        onClick={() => void handleAdminDeleteSaga(s.saga_id, s.saga_name)}
                        className="p-1 rounded-lg text-gray-400 hover:text-red-600 hover:bg-red-50 cursor-pointer"
                        title="Elimina saga (Admin)"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Scelta saga esistente vs nuova */}
        <div className="grid grid-cols-2 gap-1.5 p-1 bg-gray-100 rounded-xl text-xs font-bold">
          <button
            type="button"
            disabled={availableSagas.length === 0}
            onClick={() => setMode('existing')}
            className={`py-2 rounded-lg cursor-pointer disabled:opacity-40 ${
              mode === 'existing' ? 'bg-white text-blue-700 shadow-xs' : 'text-gray-600'
            }`}
          >
            Saga esistente
          </button>
          <button
            type="button"
            onClick={() => setMode('new')}
            className={`py-2 rounded-lg cursor-pointer ${
              mode === 'new' ? 'bg-white text-blue-700 shadow-xs' : 'text-gray-600'
            }`}
          >
            Nuova saga
          </button>
        </div>

        <form onSubmit={handleLinkSubmit} className="space-y-3">
          {mode === 'existing' ? (
            <div>
              <label htmlFor="saga-select" className="block text-xs font-bold text-gray-600 uppercase mb-1">
                Seleziona saga
              </label>
              <select
                id="saga-select"
                value={selectedSagaId}
                onChange={(e) => setSelectedSagaId(Number(e.target.value))}
                className="w-full px-3 py-2.5 bg-white border border-gray-300 rounded-xl text-sm"
              >
                {availableSagas.map((s) => (
                  <option key={s.saga_id} value={s.saga_id}>
                    {s.name} ({s.known_works_count} libri)
                  </option>
                ))}
              </select>
            </div>
          ) : (
            <>
              <div>
                <label htmlFor="new-saga-name" className="block text-xs font-bold text-gray-600 uppercase mb-1">
                  Nome della saga
                </label>
                <input
                  id="new-saga-name"
                  type="text"
                  value={newSagaName}
                  onChange={(e) => setNewSagaName(e.target.value)}
                  placeholder="Es. Il Signore degli Anelli"
                  className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm"
                />
              </div>
              <div>
                <label htmlFor="new-saga-total" className="block text-xs font-bold text-gray-600 uppercase mb-1">
                  Volumi totali previsti (facoltativo)
                </label>
                <input
                  id="new-saga-total"
                  type="text"
                  inputMode="decimal"
                  value={totalPlannedStr}
                  onChange={(e) => setTotalPlannedStr(sanitizeDecimalString(e.target.value))}
                  placeholder="Es. 3"
                  className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm"
                />
              </div>
            </>
          )}

          <div>
            <label htmlFor="saga-position" className="block text-xs font-bold text-gray-600 uppercase mb-1">
              Posizione nella saga (facoltativa, es. 1 o 1,5)
            </label>
            <input
              id="saga-position"
              type="text"
              inputMode="decimal"
              value={positionStr}
              onChange={(e) => setPositionStr(sanitizeDecimalString(e.target.value))}
              placeholder="Es. 1 oppure 1,5"
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm"
            />
          </div>

          {error && (
            <div role="alert" className="p-2.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
              {error}
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100 rounded-xl cursor-pointer"
            >
              Annulla
            </button>
            <button
              type="submit"
              disabled={isSaving}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-sm font-bold text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded-xl cursor-pointer"
            >
              <Plus className="w-4 h-4" />
              Collega libro
            </button>
          </div>
        </form>
      </div>
    </BaseModal>
  );
};
