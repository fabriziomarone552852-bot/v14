// src/components/trackers/books/detail/useBookEditionAndSagaForm.ts
// Hook stato e diff della schermata unica "Personalizza edizione e saga".
// Delega il salvataggio incrementale anti-doppio-invio a editionAndSagaSaveRunner.ts.
import { useEffect, useMemo, useRef, useState } from 'react';
import { booksApi } from '@/api/booksApi';
import type {
  BookEditionDetailItem,
  BookEditionSwitchConfirmRequest,
  BookEditionSwitchPreviewResponse,
  BookFormat,
  BookSummarySagaBrief,
  BookTrackingDetailState,
  BookTrackingPatchRequest,
  BookWorkEditionCreateRequest,
} from '@/types/books';
import type {
  BookSagaCreateRequest,
  BookSagaMutationResponse,
  BookSagaSummaryItem,
  BookSagaLinkWorkRequest,
} from '@/types/bookSocial';
import {
  executeEditionAndSagaSave,
  type NewEditionDraftState,
  type PendingSagaLinkDraft,
} from './editionAndSagaSaveRunner';

export type { NewEditionDraftState, PendingSagaLinkDraft };

export interface UseBookEditionAndSagaFormParams {
  isOpen: boolean;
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
  onClose: () => void;
}

function buildInitialNewEditionDraft(
  currentEd: BookEditionDetailItem | null,
  workFirstYear: number | null
): NewEditionDraftState {
  return {
    format:
      currentEd?.format === 'ebook' || currentEd?.format === 'audiobook' ? currentEd.format : 'paper',
    bindingDetail: '',
    publisher: currentEd?.publisher ?? '',
    publishedYearStr:
      currentEd?.published_year != null
        ? String(currentEd.published_year)
        : workFirstYear != null
        ? String(workFirstYear)
        : '',
    language: currentEd?.language || 'it',
    pageCountStr: '',
    audioHoursStr: '',
    audioMinsStr: '',
    isbn13: '',
  };
}

export function useBookEditionAndSagaForm(params: UseBookEditionAndSagaFormParams) {
  const {
    isOpen,
    workId,
    workTitle,
    workFirstYear,
    editions,
    tracking,
    currentBookSagas,
    availableSagas,
    isSuperuser,
    onConfirmSwitchEdition,
    onAddEdition,
    onPatchTracking,
    onCreateSaga,
    onLinkWorkToSaga,
    onUnlinkWorkAdmin,
    onClose,
  } = params;

  const currentEdition = useMemo(
    () => editions.find((e) => e.id === tracking.edition_id) ?? editions[0] ?? null,
    [editions, tracking.edition_id]
  );

  const [selectedEditionId, setSelectedEditionId] = useState<number | null>(
    tracking.edition_id ?? editions[0]?.id ?? null
  );
  const [isAddingNewEdition, setIsAddingNewEdition] = useState(false);
  const [newEdition, setNewEdition] = useState<NewEditionDraftState>(() =>
    buildInitialNewEditionDraft(currentEdition, workFirstYear)
  );
  const [createdEditionId, setCreatedEditionId] = useState<number | null>(null);

  const [switchPreview, setSwitchPreview] = useState<BookEditionSwitchPreviewResponse | null>(null);
  const [isPreviewLoading, setIsPreviewLoading] = useState(false);
  const [proposedValueStr, setProposedValueStr] = useState('');

  const [personalPagesStr, setPersonalPagesStr] = useState(
    tracking.total_pages_override != null ? String(tracking.total_pages_override) : ''
  );
  const [personalMinutesStr, setPersonalMinutesStr] = useState(
    tracking.total_minutes_override != null ? String(tracking.total_minutes_override) : ''
  );
  const [personalItalyDate, setPersonalItalyDate] = useState(
    tracking.personal_italy_release_date ?? ''
  );
  const [isDatePickerOpen, setIsDatePickerOpen] = useState(false);

  const [pendingSagas, setPendingSagas] = useState<PendingSagaLinkDraft[]>([]);
  const [autoSagaNotice, setAutoSagaNotice] = useState<string | null>(null);
  const [adminPosEdits, setAdminPosEdits] = useState<Record<number, string>>({});
  const [adminUnlinkIds, setAdminUnlinkIds] = useState<number[]>([]);

  const [isSaving, setIsSaving] = useState(false);
  const savingLockRef = useRef(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [savedEditionDone, setSavedEditionDone] = useState(false);
  const [savedPersonalDone, setSavedPersonalDone] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    setSelectedEditionId(tracking.edition_id ?? editions[0]?.id ?? null);
    setIsAddingNewEdition(false);
    setNewEdition(buildInitialNewEditionDraft(currentEdition, workFirstYear));
    setCreatedEditionId(null);
    setSwitchPreview(null);
    setProposedValueStr('');
    setPersonalPagesStr(
      tracking.total_pages_override != null ? String(tracking.total_pages_override) : ''
    );
    setPersonalMinutesStr(
      tracking.total_minutes_override != null ? String(tracking.total_minutes_override) : ''
    );
    setPersonalItalyDate(tracking.personal_italy_release_date ?? '');
    setIsDatePickerOpen(false);
    setPendingSagas([]);
    setAutoSagaNotice(null);
    setAdminPosEdits({});
    setAdminUnlinkIds([]);
    setIsSaving(false);
    savingLockRef.current = false;
    setSaveError(null);
    setSavedEditionDone(false);
    setSavedPersonalDone(false);
  }, [isOpen, workId]); // eslint-disable-line react-hooks/exhaustive-deps

  const isReadingFlow =
    tracking.status === 'reading' || tracking.status === 'on_hold' || tracking.status === 'dropped';

  const selectedEditionObj = useMemo(
    () => editions.find((e) => e.id === selectedEditionId) ?? null,
    [editions, selectedEditionId]
  );

  const effectiveFormat: BookFormat = isAddingNewEdition
    ? newEdition.format
    : selectedEditionObj?.format === 'ebook' || selectedEditionObj?.format === 'audiobook'
    ? selectedEditionObj.format
    : tracking.preferred_format === 'ebook' || tracking.preferred_format === 'audiobook'
    ? tracking.preferred_format
    : 'paper';

  const isSwitchingExistingEdition =
    !isAddingNewEdition && selectedEditionId != null && selectedEditionId !== tracking.edition_id;

  useEffect(() => {
    if (!isOpen || !isReadingFlow || !isSwitchingExistingEdition || !selectedEditionId) {
      setSwitchPreview(null);
      setProposedValueStr('');
      setIsPreviewLoading(false);
      return;
    }
    const ctrl = new AbortController();
    setIsPreviewLoading(true);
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
        setSwitchPreview(null);
      })
      .finally(() => setIsPreviewLoading(false));
    return () => ctrl.abort();
  }, [isOpen, isReadingFlow, isSwitchingExistingEdition, selectedEditionId, workId]);

  // Proposta automatica saga da Wikidata: parte SOLO all'apertura di questa schermata, mai salvata da sola
  useEffect(() => {
    if (!isOpen || !workId) return;
    const ctrl = new AbortController();
    booksApi
      .getSagaSuggestion(workId, ctrl.signal)
      .then((res) => {
        if (!res.available || !res.suggestion) return;
        const sug = res.suggestion;
        setPendingSagas((prev) => {
          if (prev.some((p) => p.sagaName.trim().length > 0)) return prev;
          return [
            {
              draftId: `auto-saga-${workId}`,
              sagaName: sug.saga_name,
              positionStr: sug.position ?? '',
            },
          ];
        });
        setAutoSagaNotice(sug.notice || 'Proposta trovata online');
      })
      .catch(() => {
        // Fonte spenta o richiesta annullata: nessun errore né rallentamento
      });
    return () => ctrl.abort();
  }, [isOpen, workId]);

  const origPagesStr =
    tracking.total_pages_override != null ? String(tracking.total_pages_override) : '';
  const origMinutesStr =
    tracking.total_minutes_override != null ? String(tracking.total_minutes_override) : '';
  const origItalyDate = tracking.personal_italy_release_date ?? '';

  const personalTotalsChanged =
    effectiveFormat === 'audiobook'
      ? personalMinutesStr.trim() !== origMinutesStr
      : personalPagesStr.trim() !== origPagesStr;
  const personalDateChanged = personalItalyDate.trim() !== origItalyDate;

  const validPendingSagas = useMemo(
    () => pendingSagas.filter((s) => s.sagaName.trim().length > 0),
    [pendingSagas]
  );

  const adminChangedPositions = useMemo(() => {
    if (!isSuperuser) return [] as Array<{ sagaId: number; positionStr: string }>;
    const out: Array<{ sagaId: number; positionStr: string }> = [];
    for (const s of currentBookSagas) {
      if (adminUnlinkIds.includes(s.saga_id)) continue;
      if (s.saga_id in adminPosEdits) {
        const orig = s.position != null ? String(s.position) : '';
        if (adminPosEdits[s.saga_id].trim() !== orig) {
          out.push({ sagaId: s.saga_id, positionStr: adminPosEdits[s.saga_id].trim() });
        }
      }
    }
    return out;
  }, [isSuperuser, currentBookSagas, adminPosEdits, adminUnlinkIds]);

  const hasChanges =
    (!savedEditionDone && (isAddingNewEdition || isSwitchingExistingEdition)) ||
    (!savedPersonalDone && (personalTotalsChanged || personalDateChanged)) ||
    validPendingSagas.length > 0 ||
    adminChangedPositions.length > 0 ||
    adminUnlinkIds.length > 0;

  const handleSave = async () => {
    if (savingLockRef.current || !hasChanges) return;
    savingLockRef.current = true;
    setIsSaving(true);
    setSaveError(null);
    try {
      const outcome = await executeEditionAndSagaSave({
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
        callbacks: {
          onAddEdition,
          onConfirmSwitchEdition,
          onPatchTracking,
          onCreateSaga,
          onLinkWorkToSaga,
          onUnlinkWorkAdmin,
          onMarkCreatedEdition: (id) => setCreatedEditionId(id),
          onMarkEditionDone: () => setSavedEditionDone(true),
          onMarkPersonalDone: () => setSavedPersonalDone(true),
          onRemovePendingSaga: (draftId) =>
            setPendingSagas((prev) => prev.filter((p) => p.draftId !== draftId)),
          onRemoveAdminPosEdit: (sagaId) =>
            setAdminPosEdits((prev) => {
              const next = { ...prev };
              delete next[sagaId];
              return next;
            }),
          onRemoveAdminUnlink: (sagaId) =>
            setAdminUnlinkIds((prev) => prev.filter((id) => id !== sagaId)),
        },
      });
      if (outcome.ok) {
        onClose();
      } else {
        setSaveError(outcome.errorMessage);
      }
    } finally {
      savingLockRef.current = false;
      setIsSaving(false);
    }
  };

  return {
    selectedEditionId,
    setSelectedEditionId,
    isAddingNewEdition,
    setIsAddingNewEdition,
    newEdition,
    setNewEdition,
    effectiveFormat,
    isReadingFlow,
    isSwitchingExistingEdition,
    switchPreview,
    isPreviewLoading,
    proposedValueStr,
    setProposedValueStr,
    personalPagesStr,
    setPersonalPagesStr,
    personalMinutesStr,
    setPersonalMinutesStr,
    personalItalyDate,
    setPersonalItalyDate,
    isDatePickerOpen,
    setIsDatePickerOpen,
    pendingSagas,
    setPendingSagas,
    autoSagaNotice,
    adminPosEdits,
    setAdminPosEdits,
    adminUnlinkIds,
    setAdminUnlinkIds,
    hasChanges,
    isSaving,
    saveError,
    handleSave,
  };
}
