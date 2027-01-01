// src/components/trackers/books/detail/useBookDetailModalLogic.ts
// Hook di stato, stack di navigazione e azioni per la scheda unificata BookDetailModal (Blocco 7B-3-BIS).
// Le query TanStack sono delegate a `useBookDetailQueries.ts`.
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useAuth } from '@/context/AuthContext';
import { useBookMutations } from '@/hooks/mutations/useBookMutations';
import { bookKeys } from '@/hooks/queries/bookKeys';
import { booksApi } from '@/api/booksApi';
import { pickPreferredEdition } from '@/utils/bookDisplayUtils';
import { findBookSummaryMatch } from '@/utils/bookLibraryMembership';
import { buildAddPayloadFromSearchResult } from '@/components/trackers/books/BookAddChoiceModal';
import type {
  BookFormat,
  BookSearchResult,
  BookSearchVisualGroup,
  BookSummaryItem,
  BookWorkAddRequest,
  BookWorkDetailResponse,
  BookWorkRecommendationItem,
} from '@/types/books';
import type { BookSagaFullVolumeItem } from '@/types/bookSocial';
import type { BookDetailTabType } from './BookDetailSidebar';
import type { BookReviewFormPreset } from './useBookReviewTabLogic';
import {
  mergeEnrichedBookDetail,
  seedBookDetailCacheFromPreview,
} from './bookDetailCacheUtils';
import { deriveBookDetailViewModel } from './bookDetailViewModel';
import {
  buildPreviewGroupFromRecommendation,
  buildPreviewGroupFromSagaVolume,
} from './bookRecommendationTargetUtils';
import { useBookDetailActions } from './useBookDetailActions';
import { useBookDetailOverlayState } from './useBookDetailOverlayState';
import { useBookDetailQueries } from './useBookDetailQueries';

export type BookDetailTarget =
  | { mode: 'work'; workId: number; initialSummary?: BookSummaryItem | null }
  | { mode: 'preview'; group: BookSearchVisualGroup };

interface NavStackEntry {
  target: BookDetailTarget;
  activeTab: BookDetailTabType;
  scrollTop: number;
}

export interface BookReviewLaunchState {
  view?: 'main' | 'friends_reviews' | 'friend_detail';
  friendId?: number | null;
  logId?: number | null;
  formPreset?: BookReviewFormPreset | null;
  editLogId?: number | null;
  nonce?: number;
}

export interface UseBookDetailModalLogicParams {
  isOpen: boolean;
  initialTarget: BookDetailTarget | null;
  initialTab?: BookDetailTabType;
  initialReviewLogId?: number | null;
  initialReviewFormPreset?: BookReviewFormPreset | null;
  allUserBooks: ReadonlyArray<BookSummaryItem>;
  preferredFormats?: ReadonlyArray<BookFormat>;
  onCloseRoot: () => void;
  onSearchInVita?: (query: string) => void;
  onPreviouslyReadNotice?: (msg: string) => void;
}

const EMPTY_FORMATS: ReadonlyArray<BookFormat> = [];

function resolveInitialPreviewIndex(
  target: BookDetailTarget | null,
  preferredFormats: ReadonlyArray<BookFormat>
): number {
  if (target?.mode !== 'preview' || target.group.items.length === 0) return 0;
  const pref = pickPreferredEdition(target.group.items, preferredFormats);
  const idx = target.group.items.indexOf(pref);
  return idx >= 0 ? idx : 0;
}

export function useBookDetailModalLogic({
  isOpen,
  initialTarget,
  initialTab = 'overview',
  initialReviewLogId = null,
  initialReviewFormPreset = null,
  allUserBooks,
  preferredFormats = EMPTY_FORMATS,
  onCloseRoot,
  onSearchInVita,
  onPreviouslyReadNotice,
}: UseBookDetailModalLogicParams) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const mutations = useBookMutations();

  const [navStack, setNavStack] = useState<NavStackEntry[]>([]);
  const [currentTarget, setCurrentTarget] = useState<BookDetailTarget | null>(initialTarget);
  const [activeTab, setActiveTab] = useState<BookDetailTabType>(
    initialReviewLogId || initialReviewFormPreset ? 'review' : initialTab
  );
  const launchNonceRef = useRef(0);
  const [reviewLaunchState, setReviewLaunchState] = useState<BookReviewLaunchState>(() => {
    if (initialReviewLogId) return { logId: initialReviewLogId };
    if (initialReviewFormPreset) return { formPreset: initialReviewFormPreset, nonce: 1 };
    return {};
  });
  const [selectedPreviewIdx, setSelectedPreviewIdx] = useState(() =>
    resolveInitialPreviewIndex(initialTarget, preferredFormats)
  );
  const [pendingRestoreScroll, setPendingRestoreScroll] = useState<number | null>(null);
  const scrollContainerRef = useRef<HTMLDivElement>(null);

  const [similarLive, setSimilarLive] = useState<{
    items: BookWorkRecommendationItem[] | null;
    message: string | null;
    attrUrl: string | null;
  }>({ items: null, message: null, attrUrl: null });

  const [positionMismatchNotice, setPositionMismatchNotice] = useState<string | null>(null);
  const [isEditionAndSagaOpen, setIsEditionAndSagaOpen] = useState(false);

  const resetEphemeralState = useCallback(() => {
    setSimilarLive({ items: null, message: null, attrUrl: null });
    setPositionMismatchNotice(null);
  }, []);

  const openInlineReviewForm = useCallback(
    (preset: BookReviewFormPreset, editLogId: number | null = null) => {
      launchNonceRef.current += 1;
      setReviewLaunchState({
        formPreset: editLogId ? null : preset,
        editLogId,
        nonce: launchNonceRef.current,
      });
      setActiveTab('review');
      if (scrollContainerRef.current) scrollContainerRef.current.scrollTop = 0;
    },
    []
  );

  useEffect(() => {
    setNavStack([]);
    setCurrentTarget(isOpen && initialTarget ? initialTarget : null);
    setActiveTab(initialReviewLogId || initialReviewFormPreset ? 'review' : initialTab);
    if (initialReviewLogId) {
      setReviewLaunchState({ logId: initialReviewLogId });
    } else if (initialReviewFormPreset) {
      launchNonceRef.current += 1;
      setReviewLaunchState({ formPreset: initialReviewFormPreset, nonce: launchNonceRef.current });
    } else {
      setReviewLaunchState({});
    }
    resetEphemeralState();
  }, [isOpen, initialTarget, initialTab, initialReviewLogId, initialReviewFormPreset, resetEphemeralState]);

  useEffect(() => {
    setSelectedPreviewIdx(resolveInitialPreviewIndex(currentTarget, preferredFormats));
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

  const overlays = useBookDetailOverlayState({
    isTracked: queries.isTracked,
    canonicalWorkId: queries.canonicalWorkId,
    onLongPressMarkRead: () => openInlineReviewForm('standard'),
  });

  useEffect(() => {
    const resolvedId = queries.summaryMatch?.work_id ?? null;
    if (!isOpen || !resolvedId || resolvedId <= 0) return;
    if (
      currentTarget?.mode === 'preview' ||
      (currentTarget?.mode === 'work' && currentTarget.workId < 0)
    ) {
      setCurrentTarget({ mode: 'work', workId: resolvedId, initialSummary: queries.summaryMatch });
    }
  }, [isOpen, currentTarget, queries.summaryMatch]);

  useEffect(() => {
    if (!queries.isTracked && activeTab === 'reading') {
      setActiveTab('overview');
    }
  }, [queries.isTracked, activeTab]);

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
        .catch(() => undefined);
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
          { target: currentTarget, activeTab, scrollTop: scrollContainerRef.current?.scrollTop ?? 0 },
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
        }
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
    if (overlays.didLongPressRef.current) {
      overlays.didLongPressRef.current = false;
      return;
    }
    if (queries.isTracked) {
      overlays.setIsRemoveConfirmOpen(true);
      return;
    }
    if (currentTarget?.mode === 'preview' && previewItem) {
      const hasCandidateChoice =
        previewItem.candidate_existing_work_id != null ||
        (currentTarget.group.existing_vita_work_id != null && previewItem.existing_edition_id == null);
      if (hasCandidateChoice) {
        overlays.setAddChoiceState({ group: currentTarget.group, initialItem: previewItem });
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
  }, [queries.isTracked, queries.canonicalWorkId, currentTarget, previewItem, executeAddFromPreview, overlays]);

  const handleSelectRecommendation = useCallback(
    (rec: BookWorkRecommendationItem) => {
      const liveMatch = findBookSummaryMatch(allUserBooks, {
        workId: rec.open_work_id, title: rec.title, authors: rec.authors, isbn13: rec.isbn_13,
      });
      if (liveMatch && liveMatch.work_id > 0) {
        if (liveMatch.work_id !== queries.canonicalWorkId) pushTarget({ mode: 'work', workId: liveMatch.work_id, initialSummary: liveMatch });
        return;
      }
      if (rec.action_mode === 'search_in_vita') {
        onCloseRoot();
        onSearchInVita?.(rec.search_query || `${rec.title} ${rec.authors[0] ?? ''}`.trim());
        return;
      }
      if (rec.open_work_id && rec.open_work_id > 0) {
        if (rec.open_work_id !== queries.canonicalWorkId) pushTarget({ mode: 'work', workId: rec.open_work_id });
        return;
      }
      pushTarget({ mode: 'preview', group: buildPreviewGroupFromRecommendation(rec) });
    },
    [allUserBooks, queries.canonicalWorkId, onCloseRoot, onSearchInVita, pushTarget]
  );

  const handleSelectSagaVolume = useCallback(
    (vol: BookSagaFullVolumeItem) => {
      const liveMatch = findBookSummaryMatch(allUserBooks, {
        workId: vol.work_id, title: vol.title, authors: vol.authors,
        isbn13: vol.isbn_13, appleTrackId: vol.apple_track_id, openLibraryWorkId: vol.openlibrary_work_id,
      });
      if (liveMatch && liveMatch.work_id > 0) {
        if (liveMatch.work_id !== queries.canonicalWorkId) pushTarget({ mode: 'work', workId: liveMatch.work_id, initialSummary: liveMatch });
        return;
      }
      if (vol.work_id && vol.work_id > 0) {
        if (vol.work_id !== queries.canonicalWorkId) pushTarget({ mode: 'work', workId: vol.work_id });
        return;
      }
      pushTarget({ mode: 'preview', group: buildPreviewGroupFromSagaVolume(vol) });
    },
    [allUserBooks, queries.canonicalWorkId, pushTarget]
  );

  const handleQuickAddSagaVolume = useCallback(
    (vol: BookSagaFullVolumeItem) => {
      if (vol.work_id && vol.work_id > 0) {
        void mutations.addBookWorkAsync({ existing_work_id: vol.work_id, status: 'to_read' });
        return;
      }
      void mutations.addBookWorkAsync(buildAddPayloadFromSearchResult(buildPreviewGroupFromSagaVolume(vol).items[0]));
    },
    [mutations]
  );

  const handleFetchSimilarLive = useCallback(async () => {
    if (!queries.canonicalWorkId) return;
    try {
      const res = await mutations.fetchSimilarLiveBigBookAsync({ workId: queries.canonicalWorkId, limit: 6 });
      setSimilarLive({
        items: res.recommendations,
        message: res.message || (res.recommendations.length === 0 ? 'Nessun altro libro simile trovato.' : null),
        attrUrl: res.attribution_url,
      });
    } catch (err: unknown) {
      setSimilarLive({
        items: [],
        message: err instanceof Error ? err.message : 'Impossibile cercare altri libri simili al momento.',
        attrUrl: null,
      });
    }
  }, [queries.canonicalWorkId, mutations]);

  const detailActions = useBookDetailActions({
    canonicalWorkId: queries.canonicalWorkId,
    mutations,
    setPositionMismatchNotice,
  });

  return {
    user, mutations, ...queries, ...detailActions, ...overlays,
    currentTarget, canGoBackInStack: navStack.length > 0,
    activeTab, setActiveTab, reviewLaunchState, setReviewLaunchState, openInlineReviewForm,
    scrollContainerRef, selectedPreviewIdx, setSelectedPreviewIdx, previewItem,
    similarLiveItems: similarLive.items, similarLiveMessage: similarLive.message, similarLiveAttrUrl: similarLive.attrUrl,
    isEditionAndSagaOpen, setIsEditionAndSagaOpen, positionMismatchNotice, setPositionMismatchNotice,
    handleClickTrack, handleCloseOrPop, pushTarget, executeAddFromPreview,
    handleSelectRecommendation, handleSelectSagaVolume, handleQuickAddSagaVolume, handleFetchSimilarLive,
  };
}
