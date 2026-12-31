// src/components/trackers/books/detail/BookEditionAndSagaModal.tsx
// Unica schermata compatta "Personalizza edizione e saga" (Blocco 7B-1-BIS):
// - Elenco a discesa delle edizioni con quella in uso già scelta + sezione espandibile "La mia edizione non c'è".
// - Se il libro è in lettura e cambia edizione, mostra subito la nuova pagina/minuto proposta modificabile.
// - Totale personale (pagine o minuti secondo il formato) + uscita italiana personale.
// - Sezione Saga (suggerimenti, nuova saga, volume decimale, più saghe, slot pronto per proposta automatica).
// - Un solo pulsante "Salva" disabilitato senza modifiche, invio solo dei campi cambiati, protezione Esc.
import React from 'react';
import { Loader2, Plus } from 'lucide-react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import DatePicker from '@/components/shared/utils/DatePicker/DatePicker';
import { sanitizeDecimalString } from '@/utils/decimalUtils';
import {
  getBookFormatLabel,
  type BookEditionDetailItem,
  type BookEditionSwitchConfirmRequest,
  type BookSummarySagaBrief,
  type BookTrackingDetailState,
  type BookTrackingPatchRequest,
  type BookWorkEditionCreateRequest,
} from '@/types/books';
import type {
  BookSagaCreateRequest,
  BookSagaMutationResponse,
  BookSagaSummaryItem,
  BookSagaLinkWorkRequest,
} from '@/types/bookSocial';
import { formatAudioMinutes, getBookLanguageCode3 } from '@/utils/bookDisplayUtils';
import { BookInlineNewEditionFields } from './BookInlineNewEditionFields';
import { BookSagaSectionFields } from './BookSagaSectionFields';
import { useBookEditionAndSagaForm } from './useBookEditionAndSagaForm';

export interface BookEditionAndSagaModalProps {
  isOpen: boolean;
  onClose: () => void;
  workId: number;
  workTitle: string;
  workFirstYear: number | null;
  editions: ReadonlyArray<BookEditionDetailItem>;
  tracking: BookTrackingDetailState;
  currentBookSagas: ReadonlyArray<BookSummarySagaBrief>;
  availableSagas: ReadonlyArray<BookSagaSummaryItem>;
  isSuperuser: boolean;
  onConfirmSwitchEdition: (workId: number, payload: BookEditionSwitchConfirmRequest) => Promise<unknown>;
  onAddEdition: (workId: number, payload: BookWorkEditionCreateRequest) => Promise<BookEditionDetailItem>;
  onPatchTracking: (workId: number, payload: BookTrackingPatchRequest) => Promise<unknown>;
  onCreateSaga: (payload: BookSagaCreateRequest) => Promise<BookSagaMutationResponse>;
  onLinkWorkToSaga: (sagaId: number, payload: BookSagaLinkWorkRequest) => Promise<BookSagaMutationResponse>;
  onUnlinkWorkAdmin: (sagaId: number, workId: number) => Promise<BookSagaMutationResponse>;
  /** Slot opzionale predisposto per la futura proposta automatica saga (Blocco 7B-2). */
  autoSagaSuggestionSlot?: React.ReactNode;
}

function formatEditionSelectOption(ed: BookEditionDetailItem): string {
  const fmt = getBookFormatLabel(ed.format) || 'Carta';
  const lang = getBookLanguageCode3(ed.language);
  const length =
    ed.format === 'audiobook'
      ? ed.audio_duration_minutes
        ? formatAudioMinutes(ed.audio_duration_minutes)
        : null
      : ed.page_count
      ? `${ed.page_count} pag.`
      : null;

  return [
    lang ? `${fmt} - ${lang}` : fmt,
    ed.publisher || null,
    ed.published_year ? String(ed.published_year) : null,
    length,
  ]
    .filter(Boolean)
    .join(' · ');
}

export const BookEditionAndSagaModal: React.FC<BookEditionAndSagaModalProps> = (props) => {
  const { isOpen, onClose, editions, currentBookSagas, availableSagas, isSuperuser, autoSagaSuggestionSlot } =
    props;

  const form = useBookEditionAndSagaForm(props);
  const isAudio = form.effectiveFormat === 'audiobook';

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title="Personalizza edizione e saga"
      maxWidthClass="max-w-lg"
      zIndexClass="z-[10050]"
      isLoading={form.isSaving}
      loadingText="Salvataggio..."
      hasUnsavedChanges={form.hasChanges}
      onConfirm={() => void form.handleSave()}
      onCancel={onClose}
      confirmText="Salva"
      cancelText="Annulla"
      isConfirmDisabled={!form.hasChanges || form.isSaving || form.isPreviewLoading}
    >
      <div className="space-y-4 text-left">
        {/* 1. EDIZIONE */}
        <div className="space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <label
              htmlFor="book-edition-select"
              className="text-xs font-extrabold uppercase tracking-wider text-gray-700"
            >
              Edizione
            </label>
            <button
              type="button"
              disabled={form.isSaving}
              onClick={() => form.setIsAddingNewEdition((v) => !v)}
              className="inline-flex items-center gap-1 text-xs font-bold text-blue-600 hover:text-blue-800 cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>{form.isAddingNewEdition ? 'Scegli tra le esistenti' : "La mia edizione non c'è"}</span>
            </button>
          </div>

          {!form.isAddingNewEdition ? (
            <select
              id="book-edition-select"
              value={form.selectedEditionId ?? ''}
              disabled={form.isSaving || editions.length === 0}
              onChange={(e) => form.setSelectedEditionId(Number(e.target.value) || null)}
              className="w-full px-3 py-2 rounded-xl border border-gray-300 bg-white text-sm text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 cursor-pointer"
            >
              {editions.map((ed) => (
                <option key={ed.id} value={ed.id}>
                  {formatEditionSelectOption(ed)}
                </option>
              ))}
            </select>
          ) : (
            <BookInlineNewEditionFields
              draft={form.newEdition}
              onChange={form.setNewEdition}
              disabled={form.isSaving}
            />
          )}

          {form.isReadingFlow && (form.isSwitchingExistingEdition || form.isAddingNewEdition) && (
            <div className="p-3 rounded-xl bg-blue-50/70 border border-blue-200 space-y-1.5">
              {form.isPreviewLoading ? (
                <div className="flex items-center gap-2 text-xs text-blue-700">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  <span>Calcolo nuova posizione...</span>
                </div>
              ) : (
                <div className="flex items-center justify-between gap-3">
                  <label
                    htmlFor="book-proposed-position-input"
                    className="text-xs font-bold text-blue-900"
                  >
                    {isAudio ? 'Nuovo minuto proposto' : 'Nuova pagina proposta'}
                    {form.switchPreview && (
                      <span className="font-normal text-blue-700 ml-1">
                        ({Math.round(form.switchPreview.current_percent)}%)
                      </span>
                    )}
                  </label>
                  <input
                    id="book-proposed-position-input"
                    type="text"
                    inputMode="decimal"
                    value={form.proposedValueStr}
                    onChange={(e) =>
                      form.setProposedValueStr(sanitizeDecimalString(e.target.value))
                    }
                    placeholder={isAudio ? 'Minuti' : 'Pagina'}
                    className="w-24 px-2.5 py-1.5 rounded-xl border border-blue-300 bg-white text-xs font-bold text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                </div>
              )}
            </div>
          )}
        </div>

        {/* 2. TOTALE PERSONALE & USCITA ITALIANA */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-3 border-t border-gray-200">
          <div>
            <label
              htmlFor="book-personal-total-input"
              className="block text-xs font-bold text-gray-600 uppercase mb-1"
            >
              {isAudio ? 'Durata personale (minuti)' : 'Pagine personali'}
            </label>
            <input
              id="book-personal-total-input"
              type="text"
              inputMode="decimal"
              value={isAudio ? form.personalMinutesStr : form.personalPagesStr}
              disabled={form.isSaving}
              onChange={(e) => {
                const clean = sanitizeDecimalString(e.target.value);
                if (isAudio) form.setPersonalMinutesStr(clean);
                else form.setPersonalPagesStr(clean);
              }}
              placeholder={isAudio ? 'Es. 600' : 'Es. 420'}
              className="w-full px-3 py-2 rounded-xl border border-gray-300 bg-white text-sm text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>

          <div>
            <span className="block text-xs font-bold text-gray-600 uppercase mb-1">
              Uscita italiana personale
            </span>
            <div className="flex items-center gap-1.5">
              <div className="flex-1">
                <DatePicker
                  value={form.personalItalyDate}
                  onChange={(d) => form.setPersonalItalyDate(d)}
                  isOpen={form.isDatePickerOpen}
                  onClose={() => form.setIsDatePickerOpen(false)}
                  onToggle={() => form.setIsDatePickerOpen((v) => !v)}
                  placeholder="Nessuna data"
                  usePortal={true}
                />
              </div>
              {form.personalItalyDate && (
                <button
                  type="button"
                  onClick={() => form.setPersonalItalyDate('')}
                  className="px-2 py-2 text-xs font-semibold text-gray-500 hover:text-red-600 cursor-pointer"
                  title="Rimuovi data"
                >
                  ×
                </button>
              )}
            </div>
          </div>
        </div>

        {/* 3. SAGA */}
        <BookSagaSectionFields
          currentBookSagas={currentBookSagas}
          availableSagas={availableSagas}
          isSuperuser={isSuperuser}
          pendingSagas={form.pendingSagas}
          onChangePendingSagas={form.setPendingSagas}
          adminPosEdits={form.adminPosEdits}
          onChangeAdminPosEdits={form.setAdminPosEdits}
          adminUnlinkIds={form.adminUnlinkIds}
          onToggleAdminUnlink={(sagaId) =>
            form.setAdminUnlinkIds((prev) =>
              prev.includes(sagaId) ? prev.filter((id) => id !== sagaId) : [...prev, sagaId]
            )
          }
          disabled={form.isSaving}
          autoSagaSuggestionSlot={
            autoSagaSuggestionSlot ??
            (form.autoSagaNotice && form.pendingSagas.length > 0 ? (
              <p className="text-[11px] font-medium text-blue-600">{form.autoSagaNotice}</p>
            ) : null)
          }
        />

        {form.saveError && (
          <div
            role="alert"
            className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 font-medium"
          >
            {form.saveError}
          </div>
        )}
      </div>
    </BaseModal>
  );
};
