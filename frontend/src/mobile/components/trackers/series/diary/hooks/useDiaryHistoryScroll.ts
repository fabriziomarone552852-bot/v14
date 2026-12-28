// src/mobile/components/trackers/series/diary/hooks/useDiaryHistoryScroll.ts
import { useRef, useLayoutEffect, useEffect, useState, useCallback } from 'react';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import {
  APP_RESUME_REANCHOR_MS,
  INERTIA_SETTLE_MS,
  MIN_UPWARD_SCROLL_TRAVEL_PX,
  RECENT_USER_INPUT_WINDOW_MS,
  TOP_FETCH_THRESHOLD_PX,
  canPerformProgrammaticReanchor,
  isDiaryContainerScrollableUpwards,
  isGenuineManualDiaryScroll,
  shouldAutoFillDiaryOlderHistory,
  shouldReanchorOnAppResume,
  type DiaryAutoFillCheckParams,
  type GenuineManualScrollParams,
} from './diaryScrollRules';

export {
  APP_RESUME_REANCHOR_MS,
  INERTIA_SETTLE_MS,
  MIN_UPWARD_SCROLL_TRAVEL_PX,
  canPerformProgrammaticReanchor,
  isDiaryContainerScrollableUpwards,
  isGenuineManualDiaryScroll,
  shouldAutoFillDiaryOlderHistory,
  shouldReanchorOnAppResume,
  type DiaryAutoFillCheckParams,
  type GenuineManualScrollParams,
};

export interface UseDiaryHistoryScrollParams {
  activePageIndex: number;
  isDataReady: boolean;
  watchedCount: number;
  nextCount: number;
  onHoldCount: number;
  unstartedCount: number;
  hasOlderHistory: boolean;
  isFetchingOlderHistory: boolean;
  isFetchOlderHistoryError: boolean;
  onLoadOlderHistory: () => void;
  /** Incrementato al rientro nella Home Serie TV (escluse le eccezioni: dettaglio da storico e <60s). */
  reenterTrigger?: number;
}

export const useDiaryHistoryScroll = ({
  activePageIndex,
  isDataReady,
  watchedCount,
  nextCount,
  onHoldCount,
  unstartedCount,
  hasOlderHistory,
  isFetchingOlderHistory,
  isFetchOlderHistoryError,
  onLoadOlderHistory,
  reenterTrigger = 0,
}: UseDiaryHistoryScrollParams) => {
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const historySectionRef = useRef<HTMLDivElement>(null);
  const anchorRef = useRef<HTMLDivElement>(null);

  const mountedContainerRef = useRef<HTMLDivElement | null>(null);
  const prevAnchorTopRef = useRef<number | null>(null);
  const lastProgrammaticScrollTopRef = useRef<number | null>(null);
  const isInitialAlignDoneRef = useRef<boolean>(false);
  const isAnchoredToNextRef = useRef<boolean>(true);
  const isProgrammaticScrollRef = useRef<boolean>(false);
  const userHasScrolledManuallyRef = useRef<boolean>(false);
  const isPointerActiveRef = useRef<boolean>(false);
  const isUserScrollingOrInertiaRef = useRef<boolean>(false);
  const lastUserInputAtRef = useRef<number>(0);
  const inertiaTimerRef = useRef<number | null>(null);
  const lastHandledReenterRef = useRef<number>(reenterTrigger);
  const isFetchingOlderLockRef = useRef<boolean>(false);

  const [isAlignedReady, setIsAlignedReady] = useState<boolean>(false);
  const [showBackToAnchor, setShowBackToAnchor] = useState<boolean>(false);
  const [isAnchorBelow, setIsAnchorBelow] = useState<boolean>(true);

  const { handleScroll: notifyFadeScrollbar, scrollbarClass } = useFadeScrollbar();

  useEffect(() => {
    if (!isFetchingOlderHistory) {
      isFetchingOlderLockRef.current = false;
    }
  }, [isFetchingOlderHistory, watchedCount, isFetchOlderHistoryError, hasOlderHistory]);

  const triggerSingleOlderFetch = useCallback(() => {
    if (isFetchingOlderHistory || isFetchingOlderLockRef.current) return;
    if (!hasOlderHistory && !isFetchOlderHistoryError) return;
    isFetchingOlderLockRef.current = true;
    onLoadOlderHistory();
  }, [hasOlderHistory, isFetchOlderHistoryError, isFetchingOlderHistory, onLoadOlderHistory]);

  const alignToAnchor = useCallback(() => {
    const container = scrollContainerRef.current;
    const anchor = anchorRef.current;
    if (!container || !anchor) return;
    if (
      !canPerformProgrammaticReanchor({
        isPointerActive: isPointerActiveRef.current,
        isUserScrollingOrInertia: isUserScrollingOrInertiaRef.current,
      })
    ) {
      return;
    }

    const targetTop = anchor.offsetTop;
    isProgrammaticScrollRef.current = true;
    lastProgrammaticScrollTopRef.current = targetTop;
    container.scrollTop = targetTop;
    prevAnchorTopRef.current = targetTop;
    setShowBackToAnchor(false);
    requestAnimationFrame(() => {
      isProgrammaticScrollRef.current = false;
    });
  }, []);

  // Listener passivi per input utente e fine inerzia (`scrollend` + fallback timer 350ms)
  useEffect(() => {
    const container = scrollContainerRef.current;
    if (!container) return;

    const onPointerStart = () => {
      isPointerActiveRef.current = true;
      lastUserInputAtRef.current = Date.now();
    };
    const onPointerEnd = () => {
      isPointerActiveRef.current = false;
      lastUserInputAtRef.current = Date.now();
    };
    const onWheel = () => {
      lastUserInputAtRef.current = Date.now();
    };
    const onScrollEnd = () => {
      isUserScrollingOrInertiaRef.current = false;
      if (inertiaTimerRef.current !== null) {
        window.clearTimeout(inertiaTimerRef.current);
        inertiaTimerRef.current = null;
      }
    };

    const startEvents = ['touchstart', 'pointerdown'] as const;
    const endEvents = ['touchend', 'touchcancel', 'pointerup', 'pointercancel'] as const;
    const opts: AddEventListenerOptions = { passive: true };

    startEvents.forEach((ev) => container.addEventListener(ev, onPointerStart, opts));
    endEvents.forEach((ev) => container.addEventListener(ev, onPointerEnd, opts));
    container.addEventListener('wheel', onWheel, opts);
    container.addEventListener('scrollend', onScrollEnd, opts);

    return () => {
      startEvents.forEach((ev) => container.removeEventListener(ev, onPointerStart));
      endEvents.forEach((ev) => container.removeEventListener(ev, onPointerEnd));
      container.removeEventListener('wheel', onWheel);
      container.removeEventListener('scrollend', onScrollEnd);
      if (inertiaTimerRef.current !== null) {
        window.clearTimeout(inertiaTimerRef.current);
        inertiaTimerRef.current = null;
      }
    };
  }, [isDataReady]);

  // 1. Ancoraggio su "I prossimi da guardare" (montaggio, rimontaggio DOM dopo skeleton, rientro)
  useLayoutEffect(() => {
    const container = scrollContainerRef.current;
    if (container !== mountedContainerRef.current) {
      mountedContainerRef.current = container;
      if (container !== null) {
        isInitialAlignDoneRef.current = false;
        isAnchoredToNextRef.current = true;
        userHasScrolledManuallyRef.current = false;
        prevAnchorTopRef.current = null;
      }
    }

    if (activePageIndex !== 1 || !isDataReady || !container) return;

    const isReenterRequested = reenterTrigger !== lastHandledReenterRef.current;
    if (isReenterRequested) {
      lastHandledReenterRef.current = reenterTrigger;
      if (
        canPerformProgrammaticReanchor({
          isPointerActive: isPointerActiveRef.current,
          isUserScrollingOrInertia: isUserScrollingOrInertiaRef.current,
        })
      ) {
        userHasScrolledManuallyRef.current = false;
        isAnchoredToNextRef.current = true;
        isInitialAlignDoneRef.current = false;
      }
    }

    if (isInitialAlignDoneRef.current) return;

    alignToAnchor();
    const frameId = requestAnimationFrame(() => {
      if (isAnchoredToNextRef.current) {
        alignToAnchor();
      }
    });
    const timer = window.setTimeout(() => {
      if (isAnchoredToNextRef.current && !userHasScrolledManuallyRef.current) {
        alignToAnchor();
      }
      isInitialAlignDoneRef.current = true;
      setIsAlignedReady(true);
    }, 120);

    return () => {
      cancelAnimationFrame(frameId);
      window.clearTimeout(timer);
    };
  }, [activePageIndex, isDataReady, reenterTrigger, alignToAnchor]);

  // 2. Compensazione pre-paint + ResizeObserver sulla fascia storico sopra l'ancora
  const syncAnchorAfterHistoryHeightChange = useCallback(() => {
    const container = scrollContainerRef.current;
    const anchor = anchorRef.current;
    if (!container || !anchor) return;

    const currentAnchorTop = anchor.offsetTop;
    if (
      isAnchoredToNextRef.current &&
      !userHasScrolledManuallyRef.current &&
      canPerformProgrammaticReanchor({
        isPointerActive: isPointerActiveRef.current,
        isUserScrollingOrInertia: isUserScrollingOrInertiaRef.current,
      })
    ) {
      if (Math.abs(container.scrollTop - currentAnchorTop) > 1) {
        isProgrammaticScrollRef.current = true;
        lastProgrammaticScrollTopRef.current = currentAnchorTop;
        container.scrollTop = currentAnchorTop;
        requestAnimationFrame(() => {
          isProgrammaticScrollRef.current = false;
        });
      }
      prevAnchorTopRef.current = currentAnchorTop;
      return;
    }

    if (prevAnchorTopRef.current !== null && isInitialAlignDoneRef.current) {
      const diff = currentAnchorTop - prevAnchorTopRef.current;
      if (diff !== 0) {
        isProgrammaticScrollRef.current = true;
        const nextTop = container.scrollTop + diff;
        lastProgrammaticScrollTopRef.current = nextTop;
        container.scrollTop = nextTop;
        requestAnimationFrame(() => {
          isProgrammaticScrollRef.current = false;
        });
      }
    }
    prevAnchorTopRef.current = currentAnchorTop;
  }, []);

  useLayoutEffect(() => {
    syncAnchorAfterHistoryHeightChange();
  }, [
    watchedCount,
    nextCount,
    onHoldCount,
    unstartedCount,
    isFetchingOlderHistory,
    isFetchOlderHistoryError,
    hasOlderHistory,
    syncAnchorAfterHistoryHeightChange,
  ]);

  useEffect(() => {
    const historyEl = historySectionRef.current;
    if (!historyEl || typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(() => {
      syncAnchorAfterHistoryHeightChange();
    });
    ro.observe(historyEl);
    return () => {
      ro.disconnect();
    };
  }, [isDataReady, watchedCount, syncAnchorAfterHistoryHeightChange]);

  // 3. Auto-riempimento (SOLO se gli episodi caricati non riempiono lo schermo)
  useEffect(() => {
    const container = scrollContainerRef.current;
    const anchor = anchorRef.current;
    if (!container || !anchor) return;

    if (
      shouldAutoFillDiaryOlderHistory({
        activePageIndex,
        isDataReady,
        isAlignedReady,
        hasOlderHistory,
        isFetchingOlderHistory,
        isFetchOlderHistoryError,
        scrollHeight: container.scrollHeight,
        clientHeight: container.clientHeight,
        anchorOffsetTop: anchor.offsetTop,
      })
    ) {
      triggerSingleOlderFetch();
    }
  }, [
    activePageIndex,
    isDataReady,
    isAlignedReady,
    watchedCount,
    hasOlderHistory,
    isFetchingOlderHistory,
    isFetchOlderHistoryError,
    triggerSingleOlderFetch,
  ]);

  const handleScroll = useCallback(() => {
    const container = scrollContainerRef.current;
    const anchor = anchorRef.current;
    if (!container || !anchor) return;

    notifyFadeScrollbar();

    const currentScroll = container.scrollTop;
    const hasRecentUserInput = Date.now() - lastUserInputAtRef.current < RECENT_USER_INPUT_WINDOW_MS;
    const isManual = isGenuineManualDiaryScroll({
      isProgrammaticScroll: isProgrammaticScrollRef.current,
      isPointerActive: isPointerActiveRef.current,
      hasRecentUserInput,
      currentScrollTop: currentScroll,
      lastProgrammaticScrollTop: lastProgrammaticScrollTopRef.current,
    });

    if (isManual) {
      userHasScrolledManuallyRef.current = true;
      isInitialAlignDoneRef.current = true;
      isAnchoredToNextRef.current = false;
      isUserScrollingOrInertiaRef.current = true;
      if (inertiaTimerRef.current !== null) {
        window.clearTimeout(inertiaTimerRef.current);
      }
      inertiaTimerRef.current = window.setTimeout(() => {
        isUserScrollingOrInertiaRef.current = false;
        inertiaTimerRef.current = null;
      }, INERTIA_SETTLE_MS);
    }

    const anchorTop = anchor.offsetTop;
    if (currentScroll < anchorTop - 120) {
      setShowBackToAnchor(true);
      setIsAnchorBelow(true);
    } else if (currentScroll > anchorTop + 450) {
      setShowBackToAnchor(true);
      setIsAnchorBelow(false);
    } else {
      setShowBackToAnchor(false);
    }

    if (
      !isInitialAlignDoneRef.current ||
      isProgrammaticScrollRef.current ||
      !userHasScrolledManuallyRef.current
    ) {
      return;
    }

    if (
      currentScroll <= TOP_FETCH_THRESHOLD_PX &&
      hasOlderHistory &&
      !isFetchingOlderHistory &&
      !isFetchOlderHistoryError
    ) {
      triggerSingleOlderFetch();
    }
  }, [
    hasOlderHistory,
    isFetchOlderHistoryError,
    isFetchingOlderHistory,
    notifyFadeScrollbar,
    triggerSingleOlderFetch,
  ]);

  const scrollToAnchor = useCallback(() => {
    if (anchorRef.current && scrollContainerRef.current) {
      const targetTop = anchorRef.current.offsetTop;
      isAnchoredToNextRef.current = true;
      userHasScrolledManuallyRef.current = false;
      lastProgrammaticScrollTopRef.current = targetTop;
      scrollContainerRef.current.scrollTo({
        top: targetTop,
        behavior: 'smooth',
      });
    }
  }, []);

  return {
    scrollContainerRef,
    historySectionRef,
    anchorRef,
    scrollbarClass,
    showBackToAnchor,
    isAnchorBelow,
    handleScroll,
    scrollToAnchor,
    handleRetryOlderHistory: triggerSingleOlderFetch,
  };
};
