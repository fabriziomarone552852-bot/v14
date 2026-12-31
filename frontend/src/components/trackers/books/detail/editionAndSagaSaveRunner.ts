// src/components/trackers/books/detail/editionAndSagaSaveRunner.ts
// Orchestratore puro del salvataggio "Personalizza edizione e saga":
// - Invia SOLO le parti effettivamente cambiate.
// - Se una parte fallisce, segnala quali parti sono già riuscite e quale ha fallito,
//   evitando salvataggi doppi al retry successivo.
import { parseDecimalValue } from '@/utils/decimalUtils';
import { normalizeBookSearchText } from '@/utils/bookDisplayUtils';
import type {
  BookBindingDetail,
  BookEditionDetailItem,
  BookEditionSwitchConfirmRequest,
  BookFormat,
  BookTrackingPatchRequest,
  BookWorkEditionCreateRequest,
} from '@/types/books';
import type {
  BookSagaCreateRequest,
  BookSagaMutationResponse,
  BookSagaSummaryItem,
  BookSagaLinkWorkRequest,
} from '@/types/bookSocial';

export interface PendingSagaLinkDraft {
  draftId: string;
  sagaName: string;
  positionStr: string;
}

export interface NewEditionDraftState {
  format: BookFormat;
  bindingDetail: '' | BookBindingDetail;
  publisher: string;
  publishedYearStr: string;
  language: string;
  pageCountStr: string;
  audioHoursStr: string;
  audioMinsStr: string;
  isbn13: string;
}

export interface EditionAndSagaSaveInput {
  workId: number;
  workTitle: string;
  isSuperuser: boolean;
  isReadingFlow: boolean;
  isAddingNewEdition: boolean;
  isSwitchingExistingEdition: boolean;
  selectedEditionId: number | null;
  effectiveFormat: BookFormat;
  newEdition: NewEditionDraftState;
  createdEditionId: number | null;
  savedEditionDone: boolean;
  savedPersonalDone: boolean;
  proposedValueStr: string;
  personalPagesStr: string;
  personalMinutesStr: string;
  personalItalyDate: string;
  personalTotalsChanged: boolean;
  personalDateChanged: boolean;
  validPendingSagas: ReadonlyArray<PendingSagaLinkDraft>;
  adminChangedPositions: ReadonlyArray<{ sagaId: number; positionStr: string }>;
  adminUnlinkIds: ReadonlyArray<number>;
  availableSagas: ReadonlyArray<BookSagaSummaryItem>;
  callbacks: {
    onAddEdition: (workId: number, payload: BookWorkEditionCreateRequest) => Promise<BookEditionDetailItem>;
    onConfirmSwitchEdition: (workId: number, payload: BookEditionSwitchConfirmRequest) => Promise<unknown>;
    onPatchTracking: (workId: number, payload: BookTrackingPatchRequest) => Promise<unknown>;
    onCreateSaga: (payload: BookSagaCreateRequest) => Promise<BookSagaMutationResponse>;
    onLinkWorkToSaga: (sagaId: number, payload: BookSagaLinkWorkRequest) => Promise<BookSagaMutationResponse>;
    onUnlinkWorkAdmin: (sagaId: number, workId: number) => Promise<BookSagaMutationResponse>;
    onMarkCreatedEdition: (editionId: number) => void;
    onMarkEditionDone: () => void;
    onMarkPersonalDone: () => void;
    onRemovePendingSaga: (draftId: string) => void;
    onRemoveAdminPosEdit: (sagaId: number) => void;
    onRemoveAdminUnlink: (sagaId: number) => void;
  };
}

export interface EditionAndSagaSaveOutcome {
  ok: boolean;
  errorMessage: string | null;
  completedParts: string[];
}

function parseOptionalPositiveInt(raw: string): number | null {
  const n = parseDecimalValue(raw);
  if (n === null || !Number.isFinite(n) || n <= 0) return null;
  return Math.round(n);
}

export async function executeEditionAndSagaSave(
  input: EditionAndSagaSaveInput
): Promise<EditionAndSagaSaveOutcome> {
  const {
    workId,
    workTitle,
    isSuperuser,
    isReadingFlow,
    isAddingNewEdition,
    isSwitchingExistingEdition,
    selectedEditionId,
    effectiveFormat,
    newEdition,
    createdEditionId,
    savedEditionDone,
    savedPersonalDone,
    proposedValueStr,
    personalPagesStr,
    personalMinutesStr,
    personalItalyDate,
    personalTotalsChanged,
    personalDateChanged,
    validPendingSagas,
    adminChangedPositions,
    adminUnlinkIds,
    availableSagas,
    callbacks,
  } = input;

  const completedParts: string[] = [];
  const fail = (partLabel: string, err: unknown): EditionAndSagaSaveOutcome => {
    const detail = err instanceof Error ? err.message : 'Errore imprevisto.';
    const prefix =
      completedParts.length > 0
        ? `Salvato: ${completedParts.join(', ')}. Errore in ${partLabel}: `
        : `Errore in ${partLabel}: `;
    return { ok: false, errorMessage: `${prefix}${detail}`, completedParts };
  };

  let targetEditionId: number | null = isSwitchingExistingEdition ? selectedEditionId : null;
  const targetFormat: BookFormat = effectiveFormat;

  // 1. Aggiunta nuova edizione (saltata se già creata in un tentativo precedente)
  if (isAddingNewEdition && !savedEditionDone) {
    if (createdEditionId != null) {
      targetEditionId = createdEditionId;
    } else {
      try {
        const payload: BookWorkEditionCreateRequest = {
          title: workTitle,
          format: newEdition.format,
          binding_detail:
            newEdition.format === 'paper' && newEdition.bindingDetail
              ? newEdition.bindingDetail
              : null,
          publisher: newEdition.publisher.trim() || null,
          published_year: parseOptionalPositiveInt(newEdition.publishedYearStr),
          language: newEdition.language.trim() || 'it',
          isbn_13: newEdition.isbn13.trim() || null,
        };
        if (newEdition.format === 'audiobook') {
          const h = parseDecimalValue(newEdition.audioHoursStr) ?? 0;
          const m = parseDecimalValue(newEdition.audioMinsStr) ?? 0;
          const totalMins = Math.round(h * 60 + m);
          if (totalMins > 0) payload.audio_duration_minutes = totalMins;
        } else {
          const p = parseOptionalPositiveInt(newEdition.pageCountStr);
          if (p) payload.page_count = p;
        }
        const created = await callbacks.onAddEdition(workId, payload);
        targetEditionId = created.id;
        callbacks.onMarkCreatedEdition(created.id);
        completedParts.push('nuova edizione');
      } catch (err: unknown) {
        return fail('aggiunta edizione', err);
      }
    }
  }

  // 2. Cambio edizione
  let personalTotalsAppliedInSwitch = false;
  if (targetEditionId != null && !savedEditionDone) {
    try {
      const overridePages =
        targetFormat !== 'audiobook' && personalPagesStr.trim()
          ? parseOptionalPositiveInt(personalPagesStr)
          : null;
      const overrideMins =
        targetFormat === 'audiobook' && personalMinutesStr.trim()
          ? parseOptionalPositiveInt(personalMinutesStr)
          : null;

      if (isReadingFlow) {
        const parsedProposed = proposedValueStr.trim() ? parseDecimalValue(proposedValueStr) : null;
        await callbacks.onConfirmSwitchEdition(workId, {
          to_edition_id: targetEditionId,
          preferred_format: targetFormat,
          new_page:
            targetFormat !== 'audiobook' && parsedProposed !== null
              ? Math.max(0, Math.round(parsedProposed))
              : undefined,
          new_minutes:
            targetFormat === 'audiobook' && parsedProposed !== null
              ? Math.max(0, Math.round(parsedProposed))
              : undefined,
          total_pages_override: overridePages ?? undefined,
          total_minutes_override: overrideMins ?? undefined,
        });
        if (overridePages != null || overrideMins != null) {
          personalTotalsAppliedInSwitch = true;
        }
      } else {
        await callbacks.onPatchTracking(workId, {
          edition_id: targetEditionId,
          preferred_format: targetFormat,
        });
      }
      callbacks.onMarkEditionDone();
      completedParts.push('edizione');
    } catch (err: unknown) {
      return fail('cambio edizione', err);
    }
  }

  // 3. Totali personali & uscita italiana personale (solo campi cambiati)
  const needsPatchPersonal =
    !savedPersonalDone &&
    ((personalTotalsChanged && !personalTotalsAppliedInSwitch) || personalDateChanged);
  if (needsPatchPersonal) {
    try {
      const patch: BookTrackingPatchRequest = {};
      if (personalTotalsChanged && !personalTotalsAppliedInSwitch) {
        if (targetFormat === 'audiobook') {
          patch.total_minutes_override = parseOptionalPositiveInt(personalMinutesStr);
        } else {
          patch.total_pages_override = parseOptionalPositiveInt(personalPagesStr);
        }
      }
      if (personalDateChanged) {
        patch.personal_italy_release_date = personalItalyDate.trim() || null;
      }
      await callbacks.onPatchTracking(workId, patch);
      callbacks.onMarkPersonalDone();
      completedParts.push('pagine/uscita');
    } catch (err: unknown) {
      return fail('pagine e uscita italiana', err);
    }
  }

  // 4. Scollegamenti Admin
  if (isSuperuser && adminUnlinkIds.length > 0) {
    for (const sagaId of [...adminUnlinkIds]) {
      try {
        await callbacks.onUnlinkWorkAdmin(sagaId, workId);
        callbacks.onRemoveAdminUnlink(sagaId);
        completedParts.push('rimozione saga');
      } catch (err: unknown) {
        return fail('scollegamento saga', err);
      }
    }
  }

  // 5. Modifiche posizione Admin
  if (isSuperuser && adminChangedPositions.length > 0) {
    for (const item of adminChangedPositions) {
      try {
        const parsedPos = item.positionStr ? parseDecimalValue(item.positionStr) : null;
        await callbacks.onLinkWorkToSaga(item.sagaId, {
          work_id: workId,
          position: parsedPos,
        });
        callbacks.onRemoveAdminPosEdit(item.sagaId);
        completedParts.push('posizione saga');
      } catch (err: unknown) {
        return fail('aggiornamento posizione saga', err);
      }
    }
  }

  // 6. Nuovi collegamenti saga
  const knownSagas = [...availableSagas];
  for (const draft of validPendingSagas) {
    try {
      const cleanName = draft.sagaName.trim();
      const norm = normalizeBookSearchText(cleanName);
      const existing = knownSagas.find((s) => normalizeBookSearchText(s.name) === norm);
      let sagaId: number;
      if (existing) {
        sagaId = existing.saga_id;
      } else {
        const created = await callbacks.onCreateSaga({ name: cleanName });
        sagaId = created.saga?.saga_id ?? 0;
        if (!sagaId) throw new Error('Impossibile creare la saga.');
        if (created.saga) knownSagas.push(created.saga);
      }
      const parsedPos = draft.positionStr.trim() ? parseDecimalValue(draft.positionStr) : null;
      await callbacks.onLinkWorkToSaga(sagaId, {
        work_id: workId,
        position: parsedPos,
      });
      callbacks.onRemovePendingSaga(draft.draftId);
      completedParts.push(`saga "${cleanName}"`);
    } catch (err: unknown) {
      return fail(`saga "${draft.sagaName.trim()}"`, err);
    }
  }

  return { ok: true, errorMessage: null, completedParts };
}
