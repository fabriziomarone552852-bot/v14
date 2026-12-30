// src/components/trackers/books/detail/BookEditionCustomizeModal.tsx
// Modale "Personalizza edizione" (dal menu ⋮):
// 1) Cambia edizione con posizione proposta dal server (previewSwitchEdition -> confirmSwitchEdition);
// 2) Aggiungi nuova edizione (delegato a BookAddEditionForm);
// 3) Totale personale pagine/minuti e uscita italiana personale.
import React, { useEffect, useState } from 'react';
import { Loader2 } from 'lucide-react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { booksApi } from '@/api/booksApi';
import { parseDecimalValue, sanitizeDecimalString } from '@/utils/decimalUtils';
import { formatAudioMinutes, getBookLanguageLabel } from '@/utils/bookDisplayUtils';
import {
  BOOK_BINDING_LABELS,
  getBookFormatLabel,
  type BookEditionDetailItem,
  type BookEditionSwitchConfirmRequest,
  type BookEditionSwitchPreviewResponse,
  type BookTrackingDetailState,
  type BookTrackingPatchRequest,
  type BookWorkEditionCreateRequest,
} from '@/types/books';
import { BookAddEditionForm } from './BookAddEditionForm';
import { BookPersonalEditionForm } from './BookPersonalEditionForm';

export interface BookEditionCustomizeModalProps {
  isOpen: boolean;
  onClose: () => void;
  workId: number;
  editions: ReadonlyArray<BookEditionDetailItem>;
  tracking: BookTrackingDetailState;
  onConfirmSwitchEdition: (
    workId: number,
    payload: BookEditionSwitchConfirmRequest
  ) => Promise<unknown>;
  onAddEdition: (
    workId: number,
    payload: BookWorkEditionCreateRequest
  ) => Promise<BookEditionDetailItem>;
  onPatchTracking: (workId: number, payload: BookTrackingPatchRequest) => Promise<unknown>;
}

type CustomizeTab = 'switch' | 'add' | 'personal';

function formatEditionOption(ed: BookEditionDetailItem): string {
  const len =
    ed.format === 'audiobook'
      ? ed.audio_duration_minutes
        ? formatAudioMinutes(ed.audio_duration_minutes)
        : null
      : ed.page_count
      ? `${ed.page_count} pag.`
      : null;
  const binding =
    ed.binding_detail === 'hardcover' || ed.binding_detail === 'paperback'
      ? BOOK_BINDING_LABELS[ed.binding_detail]
      : null;
  return [
    getBookFormatLabel(ed.format) || 'Carta',
    binding,
    getBookLanguageLabel(ed.language),
    ed.publisher,
    ed.published_year ? String(ed.published_year) : null,
    len,
  ]
    .filter(Boolean)
    .join(' · ');
}

export const BookEditionCustomizeModal: React.FC<BookEditionCustomizeModalProps> = ({
  isOpen,
  onClose,
  workId,
  editions,
  tracking,
  onConfirmSwitchEdition,
  onAddEdition,
  onPatchTracking,
}) => {
  const [tab, setTab] = useState<CustomizeTab>('switch');
  const [selectedEditionId, setSelectedEditionId] = useState<number>(
    tracking.edition_id ?? editions[0]?.id ?? 0
  );
  const [switchPreview, setSwitchPreview] = useState<BookEditionSwitchPreviewResponse | null>(null);
  const [isLoadingPreview, setIsLoadingPreview] = useState(false);
  const [proposedValueStr, setProposedValueStr] = useState('');

  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setTab('switch');
    setSelectedEditionId(tracking.edition_id ?? editions[0]?.id ?? 0);
    setSwitchPreview(null);
    setProposedValueStr('');
    setError(null);
  }, [isOpen, tracking, editions]);

  useEffect(() => {
    if (!isOpen || tab !== 'switch') return;
    if (!selectedEditionId || selectedEditionId === tracking.edition_id) {
      setSwitchPreview(null);
      setProposedValueStr('');
      return;
    }
    const ctrl = new AbortController();
    setIsLoadingPreview(true);
    setError(null);
    booksApi
      .previewSwitchEdition(workId, selectedEditionId, ctrl.signal)
      .then((res) => {
        setSwitchPreview(res);
        setProposedValueStr(
          res.to_format === 'audiobook'
            ? res.proposed_minutes != null
              ? String(res.proposed_minutes)
              : ''
            : res.proposed_page != null
            ? String(res.proposed_page)
            : ''
        );
      })
      .catch((err: unknown) => {
        if (err instanceof Error && err.name === 'AbortError') return;
        setError(err instanceof Error ? err.message : 'Anteprima cambio edizione non disponibile.');
      })
      .finally(() => setIsLoadingPreview(false));

    return () => ctrl.abort();
  }, [isOpen, tab, selectedEditionId, tracking.edition_id, workId]);

  const handleConfirmSwitch = async () => {
    if (!selectedEditionId || selectedEditionId === tracking.edition_id) {
      onClose();
      return;
    }
    setError(null);
    setIsSaving(true);
    try {
      const targetEd = editions.find((e) => e.id === selectedEditionId);
      const isTargetAudio =
        switchPreview?.to_format === 'audiobook' || targetEd?.format === 'audiobook';
      const parsedVal = proposedValueStr.trim() ? parseDecimalValue(proposedValueStr) : null;
      await onConfirmSwitchEdition(workId, {
        to_edition_id: selectedEditionId,
        ...(isTargetAudio
          ? { new_minutes: parsedVal != null ? Math.max(0, Math.round(parsedVal)) : undefined }
          : { new_page: parsedVal != null ? Math.max(0, Math.round(parsedVal)) : undefined }),
      });
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Impossibile cambiare edizione.');
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title="Personalizza edizione"
      maxWidthClass="max-w-lg"
      zIndexClass="z-[10050]"
      isLoading={isSaving}
    >
      <div className="space-y-4">
        <div className="grid grid-cols-3 gap-1.5 p-1 bg-gray-100 rounded-xl text-xs font-bold">
          {(
            [
              { id: 'switch', label: 'Cambia edizione' },
              { id: 'add', label: 'Aggiungi edizione' },
              { id: 'personal', label: 'Pagine e uscita' },
            ] as ReadonlyArray<{ id: CustomizeTab; label: string }>
          ).map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setError(null);
                setTab(item.id);
              }}
              className={`py-2 px-2 rounded-lg transition-all cursor-pointer ${
                tab === item.id
                  ? 'bg-white text-blue-700 shadow-xs'
                  : 'text-gray-600 hover:text-gray-900'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        {tab === 'switch' && (
          <div className="space-y-4">
            <div>
              <label
                htmlFor="customize-edition-select"
                className="block text-xs font-bold text-gray-600 uppercase mb-1"
              >
                Edizione attiva ({editions.length})
              </label>
              <select
                id="customize-edition-select"
                value={selectedEditionId}
                onChange={(e) => setSelectedEditionId(Number(e.target.value))}
                className="w-full px-3 py-2.5 bg-white border border-gray-300 rounded-xl text-xs font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                {editions.map((ed) => (
                  <option key={ed.id} value={ed.id}>
                    {formatEditionOption(ed)}
                  </option>
                ))}
              </select>
            </div>

            {isLoadingPreview && (
              <div className="flex items-center gap-2 text-xs text-blue-600">
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>Calcolo posizione equivalente...</span>
              </div>
            )}

            {switchPreview && (
              <div className="p-3.5 rounded-xl bg-blue-50/70 border border-blue-200 space-y-2.5">
                <p className="text-xs text-blue-900 font-semibold">
                  Avanzamento attuale: {Math.round(switchPreview.current_percent)}%. Nessuna
                  sessione passata verrà modificata.
                </p>
                <div>
                  <label
                    htmlFor="switch-proposed-pos"
                    className="block text-[11px] font-bold text-blue-800 uppercase mb-1"
                  >
                    {switchPreview.to_format === 'audiobook'
                      ? 'Nuova posizione proposta (minuti)'
                      : 'Nuova pagina proposta (modificabile)'}
                  </label>
                  <input
                    id="switch-proposed-pos"
                    type="text"
                    inputMode="decimal"
                    value={proposedValueStr}
                    onChange={(e) => setProposedValueStr(sanitizeDecimalString(e.target.value))}
                    placeholder="0"
                    className="w-full px-3 py-2 bg-white border border-blue-300 rounded-xl text-sm font-bold text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                </div>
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
                type="button"
                disabled={isSaving || isLoadingPreview || selectedEditionId === tracking.edition_id}
                onClick={() => void handleConfirmSwitch()}
                className="px-4 py-2 text-sm font-bold text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded-xl cursor-pointer"
              >
                Conferma cambio edizione
              </button>
            </div>
          </div>
        )}

        {tab === 'add' && (
          <BookAddEditionForm
            workId={workId}
            isSaving={isSaving}
            onCancel={onClose}
            onSubmitEdition={onAddEdition}
            onCreated={(created) => {
              setSelectedEditionId(created.id);
              setTab('switch');
            }}
            onError={setError}
            setSaving={setIsSaving}
          />
        )}

        {tab === 'personal' && (
          <BookPersonalEditionForm
            workId={workId}
            tracking={tracking}
            isSaving={isSaving}
            onCancel={onClose}
            onSavePersonal={onPatchTracking}
            onSaved={onClose}
            onError={setError}
            setSaving={setIsSaving}
          />
        )}

        {error && (
          <div role="alert" className="p-2.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
            {error}
          </div>
        )}
      </div>
    </BaseModal>
  );
};
