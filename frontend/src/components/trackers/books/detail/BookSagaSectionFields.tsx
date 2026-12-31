// src/components/trackers/books/detail/BookSagaSectionFields.tsx
// Sezione Saga integrata dentro la schermata unica "Personalizza edizione e saga":
// - Collegamenti esistenti in sola lettura per utenti normali; modifica posizione e scollegamento per Admin.
// - Aggiunta di una o più saghe con suggerimenti tra quelle esistenti, creazione nuova e volume decimale (es. 1.5).
// - Spazio predisposto (`autoSagaSuggestionSlot`) per la futura proposta automatica (Blocco 7B-2), vuoto oggi.
import React, { useMemo, useState } from 'react';
import { BookMarked, Plus, Trash2, X } from 'lucide-react';
import { sanitizeDecimalString } from '@/utils/decimalUtils';
import { normalizeBookSearchText } from '@/utils/bookDisplayUtils';
import type { BookSummarySagaBrief } from '@/types/books';
import type { BookSagaSummaryItem } from '@/types/bookSocial';
import type { PendingSagaLinkDraft } from './useBookEditionAndSagaForm';

export interface BookSagaSectionFieldsProps {
  currentBookSagas: ReadonlyArray<BookSummarySagaBrief>;
  availableSagas: ReadonlyArray<BookSagaSummaryItem>;
  isSuperuser: boolean;
  pendingSagas: ReadonlyArray<PendingSagaLinkDraft>;
  onChangePendingSagas: React.Dispatch<React.SetStateAction<PendingSagaLinkDraft[]>>;
  adminPosEdits: Record<number, string>;
  onChangeAdminPosEdits: React.Dispatch<React.SetStateAction<Record<number, string>>>;
  adminUnlinkIds: ReadonlyArray<number>;
  onToggleAdminUnlink: (sagaId: number) => void;
  disabled?: boolean;
  /** Spazio riservato per la futura proposta automatica della saga (Blocco 7B-2). */
  autoSagaSuggestionSlot?: React.ReactNode;
}

export const BookSagaSectionFields: React.FC<BookSagaSectionFieldsProps> = ({
  currentBookSagas,
  availableSagas,
  isSuperuser,
  pendingSagas,
  onChangePendingSagas,
  adminPosEdits,
  onChangeAdminPosEdits,
  adminUnlinkIds,
  onToggleAdminUnlink,
  disabled = false,
  autoSagaSuggestionSlot = null,
}) => {
  const [focusedDraftId, setFocusedDraftId] = useState<string | null>(null);

  const visibleExisting = useMemo(
    () => currentBookSagas.filter((s) => !adminUnlinkIds.includes(s.saga_id)),
    [currentBookSagas, adminUnlinkIds]
  );

  const addDraftRow = () => {
    const id = `saga-draft-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    onChangePendingSagas((prev) => [...prev, { draftId: id, sagaName: '', positionStr: '' }]);
    setFocusedDraftId(id);
  };

  const updateDraft = (draftId: string, patch: Partial<PendingSagaLinkDraft>) => {
    onChangePendingSagas((prev) =>
      prev.map((row) => (row.draftId === draftId ? { ...row, ...patch } : row))
    );
  };

  const removeDraft = (draftId: string) => {
    onChangePendingSagas((prev) => prev.filter((row) => row.draftId !== draftId));
  };

  const getSuggestions = (query: string) => {
    const norm = normalizeBookSearchText(query);
    const linkedIds = new Set(visibleExisting.map((s) => s.saga_id));
    return availableSagas
      .filter((s) => !linkedIds.has(s.saga_id))
      .filter((s) => !norm || normalizeBookSearchText(s.name).includes(norm))
      .slice(0, 6);
  };

  return (
    <div className="space-y-3 pt-3 border-t border-gray-200">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <BookMarked className="w-4 h-4 text-indigo-600" />
          <span className="text-xs font-extrabold uppercase tracking-wider text-gray-700">
            Saga
          </span>
        </div>
        <button
          type="button"
          disabled={disabled}
          onClick={addDraftRow}
          className="inline-flex items-center gap-1 text-xs font-bold text-blue-600 hover:text-blue-800 disabled:opacity-50 cursor-pointer"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>Aggiungi a una saga</span>
        </button>
      </div>

      {/* Spazio riservato alla proposta automatica futura (vuoto ora, nessuna UI extra visibile) */}
      {autoSagaSuggestionSlot}

      {/* Collegamenti esistenti: sola lettura per utenti normali, modificabili/scollegabili per Admin */}
      {currentBookSagas.length > 0 && (
        <div className="space-y-1.5">
          {currentBookSagas.map((saga) => {
            const isMarkedUnlink = adminUnlinkIds.includes(saga.saga_id);
            const posVal =
              saga.saga_id in adminPosEdits
                ? adminPosEdits[saga.saga_id]
                : saga.position != null
                ? String(saga.position)
                : '';

            return (
              <div
                key={saga.saga_id}
                className={`flex items-center justify-between gap-2 px-3 py-2 rounded-xl border text-xs ${
                  isMarkedUnlink
                    ? 'bg-red-50/70 border-red-200 line-through text-red-500'
                    : 'bg-gray-50 border-gray-200 text-gray-800'
                }`}
              >
                <div className="min-w-0 flex items-center gap-2">
                  <span className="font-bold truncate">{saga.saga_name}</span>
                  {!isSuperuser && saga.position != null && (
                    <span className="px-1.5 py-0.5 rounded-md bg-white border border-gray-200 text-[11px] font-bold text-indigo-700 shrink-0">
                      #{saga.position}
                    </span>
                  )}
                </div>

                {isSuperuser && (
                  <div className="flex items-center gap-1.5 shrink-0">
                    {!isMarkedUnlink && (
                      <input
                        type="text"
                        inputMode="decimal"
                        aria-label={`Volume nella saga ${saga.saga_name}`}
                        value={posVal}
                        disabled={disabled}
                        onChange={(e) =>
                          onChangeAdminPosEdits((prev) => ({
                            ...prev,
                            [saga.saga_id]: sanitizeDecimalString(e.target.value),
                          }))
                        }
                        placeholder="Vol."
                        className="w-16 px-2 py-1 rounded-lg border border-gray-300 bg-white text-xs text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
                      />
                    )}
                    <button
                      type="button"
                      disabled={disabled}
                      onClick={() => onToggleAdminUnlink(saga.saga_id)}
                      title={isMarkedUnlink ? 'Annulla scollegamento' : 'Scollega dalla saga (Admin)'}
                      className={`p-1 rounded-lg cursor-pointer transition-colors ${
                        isMarkedUnlink
                          ? 'text-blue-600 hover:bg-blue-50'
                          : 'text-gray-400 hover:text-red-600 hover:bg-red-50'
                      }`}
                    >
                      {isMarkedUnlink ? <X className="w-3.5 h-3.5" /> : <Trash2 className="w-3.5 h-3.5" />}
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Nuove saghe da collegare (una o più righe, con suggerimenti esistenti e volume decimale) */}
      {pendingSagas.length > 0 && (
        <div className="space-y-2">
          {pendingSagas.map((draft) => {
            const suggestions = focusedDraftId === draft.draftId ? getSuggestions(draft.sagaName) : [];
            const exactExisting = availableSagas.find(
              (s) => normalizeBookSearchText(s.name) === normalizeBookSearchText(draft.sagaName)
            );

            return (
              <div key={draft.draftId} className="relative space-y-1">
                <div className="flex items-center gap-2">
                  <div className="flex-1 min-w-0 relative">
                    <input
                      type="text"
                      value={draft.sagaName}
                      disabled={disabled}
                      onFocus={() => setFocusedDraftId(draft.draftId)}
                      onBlur={() => setTimeout(() => setFocusedDraftId((cur) => (cur === draft.draftId ? null : cur)), 150)}
                      onChange={(e) => updateDraft(draft.draftId, { sagaName: e.target.value })}
                      onKeyDown={(e) => {
                        if (e.key === 'Escape' && focusedDraftId === draft.draftId) {
                          e.preventDefault();
                          e.stopPropagation();
                          setFocusedDraftId(null);
                        }
                      }}
                      placeholder="Nome saga (scegli o crea nuova)"
                      className="w-full px-3 py-2 rounded-xl border border-gray-300 bg-white text-xs text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
                    />
                    {suggestions.length > 0 && (
                      <div className="absolute left-0 right-0 top-full mt-1 z-30 rounded-xl bg-white border border-gray-200 shadow-lg overflow-hidden max-h-40 overflow-y-auto modal-scrollbar">
                        {suggestions.map((sug) => (
                          <button
                            key={sug.saga_id}
                            type="button"
                            onMouseDown={(e) => {
                              e.preventDefault();
                              updateDraft(draft.draftId, { sagaName: sug.name });
                              setFocusedDraftId(null);
                            }}
                            className="w-full px-3 py-2 text-left text-xs text-gray-800 hover:bg-blue-50 flex items-center justify-between gap-2 cursor-pointer"
                          >
                            <span className="font-semibold truncate">{sug.name}</span>
                            <span className="text-[10px] text-gray-400 shrink-0">
                              {sug.known_works_count} {sug.known_works_count === 1 ? 'libro' : 'libri'}
                            </span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>

                  <input
                    type="text"
                    inputMode="decimal"
                    value={draft.positionStr}
                    disabled={disabled}
                    onChange={(e) =>
                      updateDraft(draft.draftId, {
                        positionStr: sanitizeDecimalString(e.target.value),
                      })
                    }
                    placeholder="Vol. (es. 1.5)"
                    aria-label="Numero del volume"
                    className="w-24 px-2.5 py-2 rounded-xl border border-gray-300 bg-white text-xs text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />

                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => removeDraft(draft.draftId)}
                    aria-label="Rimuovi riga saga"
                    className="p-2 rounded-xl text-gray-400 hover:text-red-600 hover:bg-red-50 cursor-pointer"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>

                {draft.sagaName.trim() && (
                  <p className="text-[11px] text-gray-500 pl-1">
                    {exactExisting
                      ? `Verrà collegato alla saga esistente "${exactExisting.name}".`
                      : `Verrà creata la nuova saga "${draft.sagaName.trim()}".`}
                  </p>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
