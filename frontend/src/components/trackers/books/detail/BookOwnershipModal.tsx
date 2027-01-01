// src/components/trackers/books/detail/BookOwnershipModal.tsx
// Modale "Le mie edizioni" (Blocco 7B-4 Punto 3):
// - Consente di possedere più edizioni dello stesso libro (es. 2 di carta diverse, 1 eBook, ecc.),
//   ciascuna con il proprio numero di copie, lasciando 1 solo libro in libreria.
// - Evidenzia l'edizione attualmente in lettura (che decide pagine e copertina).
// - Permette di scegliere tra le edizioni conosciute oppure "La mia edizione non c'è".
import React, { useMemo, useState } from 'react';
import { BookOpen, Headphones, Minus, Plus, Tablet, Trash2 } from 'lucide-react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { parseDecimalValue, sanitizeDecimalString } from '@/utils/decimalUtils';
import { formatBookEditionShortLabel } from '@/utils/bookEditionLabelUtils';
import {
  getBookFormatLabel,
  type BookEditionDetailItem,
  type BookFormat,
  type BookOwnershipItem,
  type BookWorkEditionCreateRequest,
} from '@/types/books';
import type { BookOwnershipUpsertRequest } from '@/types/bookSocial';
import { BookOwnershipNewEditionForm } from './BookOwnershipNewEditionForm';

export interface BookOwnershipModalProps {
  isOpen: boolean;
  onClose: () => void;
  workId: number;
  bookTitle: string;
  editions: ReadonlyArray<BookEditionDetailItem>;
  activeReadingEditionId?: number | null;
  ownerships: ReadonlyArray<BookOwnershipItem>;
  onUpsertOwnership: (workId: number, payload: BookOwnershipUpsertRequest) => Promise<unknown>;
  onDeleteOwnership: (
    workId: number,
    ownedFormat: BookFormat,
    options?: { ownershipId?: number | null; bookEditionId?: number | null }
  ) => Promise<unknown>;
  onAddEdition?: (workId: number, payload: BookWorkEditionCreateRequest) => Promise<BookEditionDetailItem>;
}

const FORMAT_ICONS: Record<string, React.ReactNode> = {
  paper: <BookOpen className="w-4 h-4" />,
  ebook: <Tablet className="w-4 h-4" />,
  audiobook: <Headphones className="w-4 h-4" />,
};

export const BookOwnershipModal: React.FC<BookOwnershipModalProps> = ({
  isOpen,
  onClose,
  workId,
  bookTitle,
  editions,
  activeReadingEditionId = null,
  ownerships,
  onUpsertOwnership,
  onDeleteOwnership,
  onAddEdition,
}) => {
  const [selectedChoice, setSelectedChoice] = useState<string>('');
  const [addCopiesStr, setAddCopiesStr] = useState<string>('1');
  const [isCreatingCustom, setIsCreatingCustom] = useState<boolean>(false);
  const [isBusy, setIsBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const editionsById = useMemo(() => {
    const map = new Map<number, BookEditionDetailItem>();
    for (const ed of editions) map.set(ed.id, ed);
    return map;
  }, [editions]);

  const ownedEditionIds = useMemo(
    () => new Set(ownerships.map((o) => o.book_edition_id).filter((id): id is number => id != null)),
    [ownerships]
  );

  const selectableEditions = useMemo(
    () => editions.filter((ed) => !ownedEditionIds.has(ed.id)),
    [editions, ownedEditionIds]
  );

  const effectiveChoice = useMemo(() => {
    if (selectedChoice && (selectedChoice.startsWith('fmt:') || selectableEditions.some((e) => `ed:${e.id}` === selectedChoice))) {
      return selectedChoice;
    }
    if (selectableEditions.length > 0) {
      const readingFirst = selectableEditions.find((e) => e.id === activeReadingEditionId) ?? selectableEditions[0];
      return `ed:${readingFirst.id}`;
    }
    return 'fmt:paper';
  }, [selectedChoice, selectableEditions, activeReadingEditionId]);

  const handleAddSelected = async () => {
    if (isBusy) return;
    setError(null);
    const parsedCopies = parseDecimalValue(addCopiesStr.trim());
    const copies = parsedCopies !== null && Number.isFinite(parsedCopies)
      ? Math.max(1, Math.min(99, Math.round(parsedCopies)))
      : 1;

    setIsBusy(true);
    try {
      if (effectiveChoice.startsWith('ed:')) {
        const edId = Number(effectiveChoice.slice(3));
        const ed = editionsById.get(edId);
        if (!ed) throw new Error('Edizione non trovata.');
        const fmt = (ed.format === 'ebook' || ed.format === 'audiobook' ? ed.format : 'paper') as BookFormat;
        await onUpsertOwnership(workId, {
          owned_format: fmt,
          copies_count: copies,
          book_edition_id: ed.id,
        });
      } else {
        const fmt = effectiveChoice.replace('fmt:', '') as BookFormat;
        await onUpsertOwnership(workId, {
          owned_format: fmt,
          copies_count: copies,
          book_edition_id: null,
        });
      }
      setAddCopiesStr('1');
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Impossibile aggiungere l'edizione.");
    } finally {
      setIsBusy(false);
    }
  };

  const handleChangeCopies = async (row: BookOwnershipItem, nextCopies: number) => {
    if (isBusy) return;
    const clamped = Math.max(1, Math.min(99, Math.round(nextCopies)));
    if (clamped === row.copies_count) return;
    setError(null);
    setIsBusy(true);
    try {
      await onUpsertOwnership(workId, {
        ownership_id: row.id,
        owned_format: row.owned_format as BookFormat,
        copies_count: clamped,
        book_edition_id: row.book_edition_id,
      });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Impossibile aggiornare il numero di copie.');
    } finally {
      setIsBusy(false);
    }
  };

  const handleRemoveRow = async (row: BookOwnershipItem) => {
    if (isBusy) return;
    setError(null);
    setIsBusy(true);
    try {
      await onDeleteOwnership(workId, row.owned_format as BookFormat, {
        ownershipId: row.id,
        bookEditionId: row.book_edition_id,
      });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Impossibile rimuovere l'edizione.");
    } finally {
      setIsBusy(false);
    }
  };

  const handleCreateCustomEdition = async (payload: BookWorkEditionCreateRequest, copies: number) => {
    if (!onAddEdition || isBusy) return;
    setError(null);
    setIsBusy(true);
    try {
      const created = await onAddEdition(workId, payload);
      const fmt = (created.format === 'ebook' || created.format === 'audiobook' ? created.format : 'paper') as BookFormat;
      await onUpsertOwnership(workId, {
        owned_format: fmt,
        copies_count: copies,
        book_edition_id: created.id,
      });
      setIsCreatingCustom(false);
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title="Le mie edizioni"
      maxWidthClass="max-w-lg"
      zIndexClass="z-[10050]"
      footer={
        <div className="flex justify-end w-full">
          <button
            type="button"
            onClick={onClose}
            className="px-6 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-bold transition-colors cursor-pointer"
          >
            Chiudi
          </button>
        </div>
      }
    >
      <div className="space-y-4 text-left">
        <p className="text-xs text-gray-500">
          <strong className="text-gray-800">{bookTitle}</strong> resta un solo libro in libreria. L&apos;edizione in lettura decide pagine e copertina.
        </p>

        {/* Elenco edizioni possedute */}
        <div className="space-y-2">
          <h4 className="text-[11px] font-extrabold uppercase tracking-wider text-gray-400">
            Edizioni possedute ({ownerships.length})
          </h4>
          {ownerships.length === 0 ? (
            <p className="text-xs text-gray-400 italic py-2">
              Nessuna edizione segnata come posseduta.
            </p>
          ) : (
            <div className="space-y-2">
              {ownerships.map((row) => {
                const ed = row.book_edition_id != null ? editionsById.get(row.book_edition_id) : null;
                const isReading = activeReadingEditionId != null && row.book_edition_id === activeReadingEditionId;
                const label = ed
                  ? formatBookEditionShortLabel(ed, row.owned_format)
                  : getBookFormatLabel(row.owned_format);
                return (
                  <div
                    key={row.id}
                    className="rounded-xl border border-gray-200 bg-white px-3 py-2.5 flex items-center justify-between gap-2"
                  >
                    <div className="flex items-center gap-2.5 min-w-0 flex-1">
                      <span className="text-blue-600 shrink-0">
                        {FORMAT_ICONS[row.owned_format] ?? FORMAT_ICONS.paper}
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="text-xs font-bold text-gray-900 truncate">{label}</span>
                          {isReading && (
                            <span className="px-1.5 py-0.5 rounded-md bg-blue-50 text-blue-700 text-[10px] font-bold">
                              In lettura
                            </span>
                          )}
                        </div>
                        {ed?.isbn_13 && (
                          <span className="text-[10px] font-mono text-gray-400 block">{ed.isbn_13}</span>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5 shrink-0">
                      <button
                        type="button"
                        disabled={isBusy || row.copies_count <= 1}
                        onClick={() => void handleChangeCopies(row, row.copies_count - 1)}
                        className="w-6 h-6 rounded-lg border border-gray-200 flex items-center justify-center text-gray-600 hover:bg-gray-50 disabled:opacity-40 cursor-pointer"
                        aria-label="Riduci copie"
                      >
                        <Minus className="w-3 h-3" />
                      </button>
                      <span className="w-7 text-center text-xs font-bold text-gray-800" title="Numero di copie">
                        {row.copies_count}
                      </span>
                      <button
                        type="button"
                        disabled={isBusy || row.copies_count >= 99}
                        onClick={() => void handleChangeCopies(row, row.copies_count + 1)}
                        className="w-6 h-6 rounded-lg border border-gray-200 flex items-center justify-center text-gray-600 hover:bg-gray-50 disabled:opacity-40 cursor-pointer"
                        aria-label="Aumenta copie"
                      >
                        <Plus className="w-3 h-3" />
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleRemoveRow(row)}
                        className="ml-1 p-1.5 rounded-lg text-gray-400 hover:text-red-600 hover:bg-red-50 transition-colors cursor-pointer"
                        title="Rimuovi edizione posseduta"
                        aria-label={`Rimuovi ${label}`}
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Aggiungi edizione posseduta */}
        <div className="pt-3 border-t border-gray-100 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <h4 className="text-[11px] font-extrabold uppercase tracking-wider text-gray-400">
              Aggiungi edizione
            </h4>
            {onAddEdition && !isCreatingCustom && (
              <button
                type="button"
                onClick={() => setIsCreatingCustom(true)}
                className="text-xs font-bold text-blue-600 hover:text-blue-700 hover:underline cursor-pointer"
              >
                La mia edizione non c&apos;è
              </button>
            )}
          </div>

          {isCreatingCustom && onAddEdition ? (
            <BookOwnershipNewEditionForm
              defaultTitle={bookTitle}
              isSubmitting={isBusy}
              onCancel={() => setIsCreatingCustom(false)}
              onSubmitNewEdition={handleCreateCustomEdition}
            />
          ) : (
            <div className="flex items-center gap-2">
              <select
                aria-label="Scegli edizione da aggiungere ai posseduti"
                value={effectiveChoice}
                onChange={(e) => setSelectedChoice(e.target.value)}
                className="flex-1 min-w-0 px-3 py-2 rounded-xl border border-gray-200 bg-white text-xs font-semibold text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
              >
                {selectableEditions.length > 0 && (
                  <optgroup label="Edizioni conosciute">
                    {selectableEditions.map((ed) => (
                      <option key={ed.id} value={`ed:${ed.id}`}>
                        {formatBookEditionShortLabel(ed)}
                        {ed.id === activeReadingEditionId ? ' (In lettura)' : ''}
                      </option>
                    ))}
                  </optgroup>
                )}
                <optgroup label="Solo formato (senza edizione)">
                  <option value="fmt:paper">Carta (generico)</option>
                  <option value="fmt:ebook">eBook (generico)</option>
                  <option value="fmt:audiobook">Audiolibro (generico)</option>
                </optgroup>
              </select>

              <input
                type="text"
                inputMode="decimal"
                aria-label="Numero di copie"
                value={addCopiesStr}
                onChange={(e) => setAddCopiesStr(sanitizeDecimalString(e.target.value).replace(/[.,]/g, '').slice(0, 2))}
                className="w-12 px-2 py-2 text-center text-xs font-bold bg-white border border-gray-200 rounded-xl"
                title="Copie"
              />

              <button
                type="button"
                disabled={isBusy}
                onClick={() => void handleAddSelected()}
                className="px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-bold cursor-pointer shrink-0"
              >
                Aggiungi
              </button>
            </div>
          )}
        </div>

        {error && (
          <div role="alert" className="p-2.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
            {error}
          </div>
        )}
      </div>
    </BaseModal>
  );
};
