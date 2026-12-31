// src/components/trackers/books/detail/useBookDetailModalLogic.ts
// Hook di stato, stack di navigazione e azioni per la scheda unificata BookDetailModal (Blocco 7B-1).
// Le query TanStack sono delegate a `useBookDetailQueries.ts`.
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useAuth } from '@/context/AuthContext';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { useBookMutations } from '@/hooks/mutations/useBookMutations';
import { bookKeys } from '@/hooks/queries/bookKeys';
import { booksApi } from '@/api/booksApi';
import { pickPreferredEdition } from '@/utils/bookDisplayUtils';
import { buildAddPayloadFromSearchResult } from '@/components/trackers/books/BookAddChoiceModal';
import type {
  BookDatePrecision,
  BookFormat,
  BookLogDetailItem,
  BookSearchResult,
  BookSearchVisualGroup,
  BookSessionPageItem,
  BookSummaryItem,
  BookWorkAddRequest,
  BookWorkDetailResponse,
  BookWorkRecommendationItem,
} from '@/types/books';
import type { BookDetailTabType } from './BookDetailSidebar';
import {
  mergeEnrichedBookDetail,
  seedBookDetailCacheFromPreview,
} from './bookDetailCacheUtils';
import { deriveBookDetailViewModel } from './bookDetailViewModel';
import { buildPreviewGroupFromRecommendation } from './bookRecommendationTargetUtils';
import { useBookDetailActions } from './useBookDetailActions';
import { useBookDetailQueries } from './useBookDetailQueries';

export type BookDetailTarget =
  | { mode: 'work'; workId: number; initialSummary?: BookSummaryItem | null }
  | { mode: 'preview'; group: BookSearchVisualGroup };

interface NavStackEntry {
  target: BookDetailTarget;
  activeTab: BookDetailTabType;
  scrollTop: number;
}

export interface UseBookDetailModalLogicParams {
  isOpen: boolean;
  initialTarget: BookDetailTarget | null;
  allUserBooks: ReadonlyArray<BookSummaryItem>;
  preferredFormats?: ReadonlyArray<BookFormat>;
  onCloseRoot: () => void;
  onSearchInVita?: (query: string) => void;
  onPreviouslyReadNotice?: (msg: string) => void;
}

export function useBookDetailModalLogic({
  isOpen,
  initialTarget,
  allUserBooks,
  preferredFormats = [],
  onCloseRoot,
  onSearchInVita,
  onPreviouslyReadNotice,
}: UseBookDetailModalLogicParams) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const mutations = useBookMutations();

  const [navStack, setNavStack] = useState<NavStackEntry[]>([]);
  const [currentTarget, setCurrentTarget] = useState<BookDetailTarget | null>(initialTarget);
  const [activeTab, setActiveTab] = useState<BookDetailTabType>('overview');
  const [selectedPreviewIdx, setSelectedPreviewIdx] = useState(0);
  const [pendingRestoreScroll, setPendingRestoreScroll] = useState<number | null>(null);
  const scrollContainerRef = useRef<HTMLDivElement>(null);

  // Stato effimero Big Book (scartato alla chiusura o cambio libro)
  const [similarLive, setSimilarLive] = useState<{
    items: BookWorkRecommendationItem[] | null;
    message: string | null;
    attrUrl: string | null;
  }>({ items: null, message: null, attrUrl: null });

  // Modali & Drawer secondari
  const [showListsPanel, setShowListsPanel] = useState(false);
  const [isListManagerOpen, setIsListManagerOpen] = useState(false);
  const [listDetailId, setListDetailId] = useState<number | null>(null);
  const [isImageModalOpen, setIsImageModalOpen] = useState(false);
  const [isOwnershipModalOpen, setIsOwnershipModalOpen] = useState(false);
  const [isEditionAndSagaOpen, setIsEditionAndSagaOpen] = useState(false);
  const [isRemoveConfirmOpen, setIsRemoveConfirmOpen] = useState(false);
  const [isProgressModalOpen, setIsProgressModalOpen] = useState(false);
  const [readCompleteState, setReadCompleteState] = useState<{ open: boolean; precision: BookDatePrecision }>({ open: false, precision: 'day' });
  const [editingSession, setEditingSession] = useState<BookSessionPageItem | null>(null);
  const [editingLog, setEditingLog] = useState<BookLogDetailItem | null>(null);
  const [addChoiceState, setAddChoiceState] = useState<{ group: BookSearchVisualGroup; initialItem: BookSearchResult } | null>(null);
  const [positionMismatchNotice, setPositionMismatchNotice] = useState<string | null>(null);
  const [isActionBusy, setIsActionBusy] = useState(false);
  const [isPressing, setIsPressing] = useState(false);
  const pressTimerRef = useRef<number | null>(null);
  const didLongPressRef = useRef(false);

  const resetEphemeralState = useCallback(() => {
    setSimilarLive({ items: null, message: null, attrUrl: null });
    setPositionMismatchNotice(null);
  }, []);

  useEffect(() => {
    setNavStack([]);
    setCurrentTarget(isOpen && initialTarget ? initialTarget : null);
    setActiveTab('overview');
    resetEphemeralState();
  }, [isOpen, initialTarget, resetEphemeralState]);

  useEffect(() => {
    if (currentTarget?.mode !== 'preview' || currentTarget.group.items.length === 0) {
      setSelectedPreviewIdx(0);
      return;
    }
    const pref = pickPreferredEdition(currentTarget.group.items, preferredFormats);
    const idx = currentTarget.group.items.indexOf(pref);
    setSelectedPreviewIdx(idx >= 0 ? idx : 0);
  }, [currentTarget, preferredFormats]);

  useLayoutEffect(() => {
    if (pendingRestoreScroll !== null && scrollContainerRef.current) {
      scrollContainerRef.current.scrollTop = pendingRestoreScroll;
      setPendingRestoreScroll(null);
    }
  }, [pendingRestoreScroll, currentTarget, activeTab]);

  const previewItem: BookSearchResult | null =
    currentTarget?.mode === 'preview'
      ? currentTarget.group.items[selectedPreviewIdx] ?? currentTarget.group.items[0] ?? null
      : null;

  const queries = useBookDetailQueries({
    isOpen,
    currentTarget,
    previewItem,
    activeTab,
    isSagaLinkOpen: isEditionAndSagaOpen,
    allUserBooks,
  });

  useEffect(() => {
    if (!queries.isTracked && activeTab === 'reading') {
      setActiveTab('overview');
    }
  }, [queries.isTracked, activeTab]);

  // Se il server ha avviato il completamento dei campi vuoti in sottofondo, aggiorna silenziosamente una sola volta
  // riempiendo solo i campi vuoti senza mai sostituire copertina o trama già visibili a schermo.
  useEffect(() => {
    const workId = queries.canonicalWorkId;
    if (!isOpen || !queries.detail?.enrichment_pending || !workId) return;
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      void booksApi
        .getWorkDetail(workId, ctrl.signal)
        .then((fresh: BookWorkDetailResponse) => {
          if (ctrl.signal.aborted) return;
          queryClient.setQueryData<BookWorkDetailResponse>(bookKeys.detail(workId), (prev) =>
            mergeEnrichedBookDetail(prev, fresh)
          );
        })
        .catch(() => {
          // Non interrompe mai la vista corrente se l'arricchimento differito fallisce o viene annullato
        });
    }, 2600);
    return () => {
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [isOpen, queries.detail?.enrichment_pending, queries.canonicalWorkId, queryClient]);

  const pushTarget = useCallback(
    (nextTarget: BookDetailTarget) => {
      if (currentTarget) {
        setNavStack((prev) => [
          ...prev,
          {
            target: currentTarget,
            activeTab,
            scrollTop: scrollContainerRef.current?.scrollTop ?? 0,
          },
        ]);
      }
      setCurrentTarget(nextTarget);
      setActiveTab('overview');
      resetEphemeralState();
      if (scrollContainerRef.current) scrollContainerRef.current.scrollTop = 0;
    },
    [currentTarget, activeTab, resetEphemeralState]
  );

  const handleCloseOrPop = useCallback(() => {
    if (navStack.length > 0) {
      const prevEntry = navStack[navStack.length - 1];
      setNavStack((prev) => prev.slice(0, -1));
      setCurrentTarget(prevEntry.target);
      setActiveTab(prevEntry.activeTab);
      setPendingRestoreScroll(prevEntry.scrollTop);
      resetEphemeralState();
      return;
    }
    onCloseRoot();
  }, [navStack, onCloseRoot, resetEphemeralState]);

  const executeAddFromPreview = useCallback(
    async (payload: BookWorkAddRequest) => {
      // Cattura i dati già visibili in anteprima PRIMA del cambio target per una transizione 0ms senza lampeggio
      const prevVm = deriveBookDetailViewModel({
        currentTarget,
        detail: queries.detail,
        summaryMatch: queries.summaryMatch,
        previewData: queries.previewQuery.data ?? null,
        previewItem,
        googleOverviewText: queries.googleOverviewQuery.data?.overview,
        googleOverviewMessage: queries.googleOverviewQuery.data?.message,
      });
      const prevRecs = queries.recsQuery.data ?? queries.previewRecsQuery.data ?? null;

      const res = await mutations.addBookWorkAsync(payload);
      if (res && typeof res === 'object' && 'work_id' in res) {
        if (res.previously_read) {
          const msg = res.previously_read_notice || `Hai già letto questo libro (${res.canonical_title}).`;
          onPreviouslyReadNotice?.(msg);
          showTrackerToast(msg, 'info', 5500);
        }
        // Seed sincrono della cache dettaglio & consigliati: nulla sparisce o si smonta premendo "+"!
        seedBookDetailCacheFromPreview({
          queryClient,
          ingest: res,
          vm: prevVm,
          previewItem,
          previewData: queries.previewQuery.data ?? null,
          prevRecs,
        });
        setCurrentTarget({ mode: 'work', workId: res.work_id });
      }
    },
    [currentTarget, queries, previewItem, mutations, onPreviouslyReadNotice, queryClient]
  );

  const handleClickTrack = useCallback(() => {
    if (didLongPressRef.current) {
      didLongPressRef.current = false;
      return;
    }
    if (queries.isTracked) {
      setIsRemoveConfirmOpen(true);
      return;
    }
    if (currentTarget?.mode === 'preview' && previewItem) {
      const hasCandidateChoice =
        previewItem.candidate_existing_work_id != null ||
        (currentTarget.group.existing_vita_work_id != null && previewItem.existing_edition_id == null);
      if (hasCandidateChoice) {
        setAddChoiceState({ group: currentTarget.group, initialItem: previewItem });
        return;
      }
      const payload = buildAddPayloadFromSearchResult(previewItem, {
        existingWorkId: previewItem.existing_work_id ?? undefined,
      });
      void executeAddFromPreview(payload);
      return;
    }
    if (queries.canonicalWorkId) {
      void executeAddFromPreview({ existing_work_id: queries.canonicalWorkId, status: 'to_read' });
    }
  }, [queries.isTracked, queries.canonicalWorkId, currentTarget, previewItem, executeAddFromPreview]);

  const clearPressTimer = useCallback(() => {
    if (pressTimerRef.current !== null) {
      window.clearTimeout(pressTimerRef.current);
      pressTimerRef.current = null;
    }
    setIsPressing(false);
  }, []);

  const startLongPress = useCallback(() => {
    if (!queries.isTracked || !queries.canonicalWorkId) return;
    didLongPressRef.current = false;
    setIsPressing(true);
    pressTimerRef.current = window.setTimeout(() => {
      didLongPressRef.current = true;
      setIsPressing(false);
      setReadCompleteState({ open: true, precision: 'day' });
    }, 650);
  }, [queries.isTracked, queries.canonicalWorkId]);

  useEffect(() => () => clearPressTimer(), [clearPressTimer]);

  const handleSelectRecommendation = useCallback(
    (rec: BookWorkRecommendationItem) => {
      if (rec.action_mode === 'search_in_vita') {
        const q = rec.search_query || `${rec.title} ${rec.authors[0] ?? ''}`.trim();
        onCloseRoot();
        onSearchInVita?.(q);
        return;
      }
      if (rec.open_work_id && rec.open_work_id > 0) {
        if (rec.open_work_id === queries.canonicalWorkId) return;
        pushTarget({ mode: 'work', workId: rec.open_work_id });
        return;
      }
      pushTarget({ mode: 'preview', group: buildPreviewGroupFromRecommendation(rec) });
    },
    [queries.canonicalWorkId, onCloseRoot, onSearchInVita, pushTarget]
  );

  const handleFetchSimilarLive = useCallback(async () => {
    if (!queries.canonicalWorkId) return;
    try {
      const res = await mutations.fetchSimilarLiveBigBookAsync({
        workId: queries.canonicalWorkId,
        limit: 6,
      });
      setSimilarLive({
        items: res.recommendations,
        message:
          res.message ||
          (res.recommendations.length === 0 ? 'Nessun altro libro simile trovato.' : null),
        attrUrl: res.attribution_url,
      });
    } catch (err: unknown) {
      setSimilarLive({
        items: [],
        message:
          err instanceof Error ? err.message : 'Impossibile cercare altri libri simili al momento.',
        attrUrl: null,
      });
    }
  }, [queries.canonicalWorkId, mutations]);

  const runBusyAction = useCallback(async (fn: () => Promise<void>) => {
    setIsActionBusy(true);
    try {
      await fn();
    } finally {
      setIsActionBusy(false);
    }
  }, []);

  const detailActions = useBookDetailActions({
    canonicalWorkId: queries.canonicalWorkId,
    mutations,
    setPositionMismatchNotice,
  });

  return {
    user,
    mutations,
    ...queries,
    ...detailActions,
    currentTarget,
    canGoBackInStack: navStack.length > 0,
    activeTab,
    setActiveTab,
    scrollContainerRef,
    selectedPreviewIdx,
    setSelectedPreviewIdx,
    previewItem,
    similarLiveItems: similarLive.items,
    similarLiveMessage: similarLive.message,
    similarLiveAttrUrl: similarLive.attrUrl,
    showListsPanel,
    setShowListsPanel,
    isListManagerOpen,
    setIsListManagerOpen,
    listDetailId,
    setListDetailId,
    isImageModalOpen,
    setIsImageModalOpen,
    isOwnershipModalOpen,
    setIsOwnershipModalOpen,
    isEditionAndSagaOpen,
    setIsEditionAndSagaOpen,
    isRemoveConfirmOpen,
    setIsRemoveConfirmOpen,
    isProgressModalOpen,
    setIsProgressModalOpen,
    readCompleteState,
    setReadCompleteState,
    editingSession,
    setEditingSession,
    editingLog,
    setEditingLog,
    addChoiceState,
    setAddChoiceState,
    positionMismatchNotice,
    setPositionMismatchNotice,
    isActionBusy,
    runBusyAction,
    isPressing,
    startLongPress,
    clearPressTimer,
    handleClickTrack,
    handleCloseOrPop,
    pushTarget,
    executeAddFromPreview,
    handleSelectRecommendation,
    handleFetchSimilarLive,
  };
}
