// src/mobile/hooks/useMobileTVEpisodesTimeline.ts
import { useRef, useEffect, useLayoutEffect, useState, useCallback } from 'react';
import type { SeriesSummary, TVSeries } from '@/types/trackers';
import { getCleanAirDate } from './tvEpisodesTimelineUtils';
import { useMobileTVTimelineData } from './useMobileTVTimelineData';

export interface UseMobileTVEpisodesTimelineProps {
  series?: ReadonlyArray<SeriesSummary | TVSeries>;
  activePageIndex?: number;
}

/**
 * Gestisce scorrimento continuo, ancoraggio iniziale (Oggi/Prossimo oppure EmptyState in fondo)
 * e compensazione pre-paint a 0ms per la Timeline Uscite Serie TV Mobile.
 */
export function useMobileTVEpisodesTimeline({
  series,
  activePageIndex,
}: UseMobileTVEpisodesTimelineProps) {
  const {
    episodes,
    todayStr,
    todayAnchorId,
    hasFutureEpisodes,
    hasReachedStartOfHistory,
    hasReachedEndOfFuture,
    isFetchingEarlier,
    isFetchingLater,
    isLoading,
    isError,
    customPosterMap,
    fetchEarlier,
    fetchLater,
    handleToggleWatch,
    quickWatchTarget,
    handleCloseQuickWatch,
    handleConfirmQuickWatch,
    resetData,
  } = useMobileTVTimelineData(series);

  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const todayAnchorRef = useRef<HTMLDivElement>(null);
  const emptyStateAnchorRef = useRef<HTMLDivElement>(null);

  const hasInitialAlignedRef = useRef<boolean>(false);
  const userHasScrolledManuallyRef = useRef<boolean>(false);
  const isProgrammaticScrollRef = useRef<boolean>(false);
  const prevAnchorTopRef = useRef<number | null>(null);
  const scrollTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const [showBackToToday, setShowBackToToday] = useState<boolean>(false);
  const [isTodayAnchorBelow, setIsTodayAnchorBelow] = useState<boolean>(false);
  const [isScrolling, setIsScrolling] = useState<boolean>(false);
  const [bottomPadding, setBottomPadding] = useState<number>(32);

  useEffect(() => {
    return () => {
      if (scrollTimeoutRef.current) {
        clearTimeout(scrollTimeoutRef.current);
      }
    };
  }, []);

  const alignToActiveAnchor = useCallback(() => {
    const container = scrollContainerRef.current;
    const anchorEl = hasFutureEpisodes ? todayAnchorRef.current : emptyStateAnchorRef.current;
    if (!container || !anchorEl) return;

    if (hasFutureEpisodes) {
      const lastCard = container.querySelector(
        '[data-episode-card]:last-of-type'
      ) as HTMLElement | null;
      if (lastCard) {
        const lastCardBottom = lastCard.offsetTop + lastCard.offsetHeight;
        const contentHeightBelowAnchor = lastCardBottom - anchorEl.offsetTop;
        const neededPadding = Math.max(
          32,
          Math.ceil(container.clientHeight - contentHeightBelowAnchor + 32)
        );
        setBottomPadding(neededPadding);
      }
    } else {
      setBottomPadding(0);
    }

    isProgrammaticScrollRef.current = true;
    const targetTop = hasFutureEpisodes ? Math.max(0, anchorEl.offsetTop - 4) : anchorEl.offsetTop;
    container.scrollTop = targetTop;
    prevAnchorTopRef.current = anchorEl.offsetTop;

    requestAnimationFrame(() => {
      isProgrammaticScrollRef.current = false;
    });
  }, [hasFutureEpisodes]);

  // Ancoraggio iniziale: su Oggi/Prossima uscita oppure sull'EmptyState a schermo intero in fondo
  useLayoutEffect(() => {
    if (isLoading || episodes.length === 0) return;
    if (userHasScrolledManuallyRef.current) return;

    alignToActiveAnchor();
    const rafId = requestAnimationFrame(alignToActiveAnchor);
    const timer = setTimeout(() => {
      if (!userHasScrolledManuallyRef.current) {
        alignToActiveAnchor();
        hasInitialAlignedRef.current = true;
      }
    }, 120);

    return () => {
      cancelAnimationFrame(rafId);
      clearTimeout(timer);
    };
  }, [isLoading, episodes.length, hasFutureEpisodes, activePageIndex, alignToActiveAnchor]);

  // Compensazione pre-paint (0ms): quando fetchEarlier aggiunge puntate sopra l'ancora,
  // mantiene fermo al pixel il viewport evitando salti di scorrimento.
  useLayoutEffect(() => {
    const container = scrollContainerRef.current;
    const anchorEl = hasFutureEpisodes ? todayAnchorRef.current : emptyStateAnchorRef.current;
    if (!container || !anchorEl) return;

    const currentAnchorTop = anchorEl.offsetTop;
    if (prevAnchorTopRef.current !== null && hasInitialAlignedRef.current) {
      const diff = currentAnchorTop - prevAnchorTopRef.current;
      if (diff !== 0) {
        isProgrammaticScrollRef.current = true;
        container.scrollTop += diff;
        requestAnimationFrame(() => {
          isProgrammaticScrollRef.current = false;
        });
      }
    }

    prevAnchorTopRef.current = currentAnchorTop;
  }, [episodes, isFetchingEarlier, hasReachedStartOfHistory, hasFutureEpisodes]);

  const handleScroll = () => {
    const container = scrollContainerRef.current;
    if (!container) return;

    if (!isProgrammaticScrollRef.current) {
      userHasScrolledManuallyRef.current = true;
      hasInitialAlignedRef.current = true;
    }

    setIsScrolling(true);
    if (scrollTimeoutRef.current) {
      clearTimeout(scrollTimeoutRef.current);
    }
    scrollTimeoutRef.current = setTimeout(() => {
      setIsScrolling(false);
    }, 900);

    const { scrollTop, scrollHeight, clientHeight } = container;
    const anchorEl = hasFutureEpisodes ? todayAnchorRef.current : emptyStateAnchorRef.current;

    if (anchorEl) {
      if (hasFutureEpisodes) {
        const containerRect = container.getBoundingClientRect();
        const targetRect = anchorEl.getBoundingClientRect();
        const diff = targetRect.top - containerRect.top;
        setShowBackToToday(Math.abs(diff) > 40);
        setIsTodayAnchorBelow(diff > 40);
      } else {
        const hasScrolledIntoPast = scrollTop < anchorEl.offsetTop - 80;
        setShowBackToToday(hasScrolledIntoPast);
        setIsTodayAnchorBelow(true);
      }
    }

    if (!hasInitialAlignedRef.current || isProgrammaticScrollRef.current) return;

    // Passato sempre in alto: tirando verso il basso vicino alla cima carica episodi precedenti
    if (scrollTop <= 20) {
      void fetchEarlier();
    }

    // Futuro solo quando presente: scorrendo verso il fondo carica episodi successivi
    if (hasFutureEpisodes && scrollHeight - scrollTop - clientHeight <= bottomPadding + 60) {
      void fetchLater();
    }
  };

  const handleScrollToToday = () => {
    const container = scrollContainerRef.current;
    const anchorEl = hasFutureEpisodes ? todayAnchorRef.current : emptyStateAnchorRef.current;
    if (!container || !anchorEl) return;

    const targetTop = hasFutureEpisodes ? Math.max(0, anchorEl.offsetTop - 4) : anchorEl.offsetTop;
    container.scrollTo({
      top: targetTop,
      behavior: 'smooth',
    });
  };

  const handleResetTimeline = useCallback(() => {
    hasInitialAlignedRef.current = false;
    userHasScrolledManuallyRef.current = false;
    prevAnchorTopRef.current = null;
    resetData();
  }, [resetData]);

  return {
    scrollContainerRef,
    todayAnchorRef,
    emptyStateAnchorRef,
    todayAnchorId,
    episodes,
    hasFutureEpisodes,
    hasReachedStartOfHistory,
    hasReachedEndOfFuture,
    isFetchingEarlier,
    isFetchingLater,
    isLoading,
    isError,
    todayStr,
    bottomPadding,
    isScrolling,
    showBackToToday,
    isTodayAnchorBelow,
    customPosterMap,
    getCleanDate: getCleanAirDate,
    handleScroll,
    handleScrollToToday,
    handleToggleWatch,
    quickWatchTarget,
    handleCloseQuickWatch,
    handleConfirmQuickWatch,
    handleResetTimeline,
  };
}
