// src/mobile/components/trackers/series/diary/hooks/useDiaryHistoryScroll.ts
import { useRef, useLayoutEffect, useEffect, useState, useCallback } from 'react';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';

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
}

const TOP_FETCH_THRESHOLD_PX = 80;
export const MIN_UPWARD_SCROLL_TRAVEL_PX = 48;

/**
 * Controlla se il contenitore del Diario puo' effettivamente scorrere verso l'alto
 * a partire dalla posizione iniziale ancorata (`Math.min(anchorOffsetTop, scrollHeight - clientHeight)`):
 * - se la lista non riempie lo schermo (`scrollHeight <= clientHeight`) o lascia meno di 48px di corsa
 *   sopra l'ancora, `onScroll` non scatterebbe mai (o non avrebbe margine di trascinamento touch).
 */
export function isDiaryContainerScrollableUpwards(
  scrollHeight: number,
  clientHeight: number,
  anchorOffsetTop: number
): boolean {
  const maxScrollTop = scrollHeight - clientHeight;
  const availableUpwardTravel = Math.min(anchorOffsetTop, maxScrollTop);
  return availableUpwardTravel >= MIN_UPWARD_SCROLL_TRAVEL_PX;
}

export interface DiaryAutoFillCheckParams {
  activePageIndex: number;
  isDataReady: boolean;
  isAlignedReady: boolean;
  hasOlderHistory: boolean;
  isFetchingOlderHistory: boolean;
  isFetchOlderHistoryError: boolean;
  scrollHeight: number;
  clientHeight: number;
  anchorOffsetTop: number;
}

/**
 * Regola pura di auto-riempimento (1 pagina alla volta): restituisce `true` SOLO quando la slide Diario
 * e' visibile e pronta, c'e' altro storico senza richieste in volo o errori, e il contenuto attuale
 * non consente ancora lo scorrimento manuale verso l'alto.
 */
export function shouldAutoFillDiaryOlderHistory(params: DiaryAutoFillCheckParams): boolean {
  if (params.activePageIndex !== 1 || !params.isDataReady || !params.isAlignedReady) {
    return false;
  }
  if (
    !params.hasOlderHistory ||
    params.isFetchingOlderHistory ||
    params.isFetchOlderHistoryError
  ) {
    return false;
  }
  return !isDiaryContainerScrollableUpwards(
    params.scrollHeight,
    params.clientHeight,
    params.anchorOffsetTop
  );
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
}: UseDiaryHistoryScrollParams) => {
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const anchorRef = useRef<HTMLDivElement>(null);

  const prevAnchorTopRef = useRef<number | null>(null);
  const isInitialAlignDoneRef = useRef<boolean>(false);
  const isProgrammaticScrollRef = useRef<boolean>(false);
  const userHasScrolledManuallyRef = useRef<boolean>(false);
  const isFetchingOlderLockRef = useRef<boolean>(false);

  const [isAlignedReady, setIsAlignedReady] = useState<boolean>(false);
  const [showBackToAnchor, setShowBackToAnchor] = useState<boolean>(false);
  const [isAnchorBelow, setIsAnchorBelow] = useState<boolean>(true);

  const { handleScroll: notifyFadeScrollbar, scrollbarClass } = useFadeScrollbar();

  // Sblocca il lock sincrono non appena TanStack Query aggiorna lo stato della pagina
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

    isProgrammaticScrollRef.current = true;
    container.scrollTop = anchor.offsetTop;
    prevAnchorTopRef.current = anchor.offsetTop;
    requestAnimationFrame(() => {
      isProgrammaticScrollRef.current = false;
    });
  }, []);

  // 1. Ancoraggio iniziale su "I prossimi da guardare" all'apertura della slide Diario
  useLayoutEffect(() => {
    if (activePageIndex !== 1) return;
    if (isInitialAlignDoneRef.current) return;
    if (!isDataReady) return;

    alignToAnchor();
    const frameId = requestAnimationFrame(alignToAnchor);
    const timer = setTimeout(() => {
      if (!userHasScrolledManuallyRef.current) {
        alignToAnchor();
      }
      isInitialAlignDoneRef.current = true;
      setIsAlignedReady(true);
    }, 120);

    return () => {
      cancelAnimationFrame(frameId);
      clearTimeout(timer);
    };
  }, [activePageIndex, isDataReady, alignToAnchor]);

  // 2. Compensazione pre-paint (0ms, zero salti anche durante scorrimento veloce per inerzia):
  //    compensa sia l'arrivo di 50 nuovi episodi sia la comparsa/scomparsa del loader/errore/fine elenco in cima.
  useLayoutEffect(() => {
    const container = scrollContainerRef.current;
    const anchor = anchorRef.current;
    if (!container || !anchor) return;

    const currentAnchorTop = anchor.offsetTop;
    if (prevAnchorTopRef.current !== null && isInitialAlignDoneRef.current) {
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
  }, [
    watchedCount,
    nextCount,
    onHoldCount,
    unstartedCount,
    isFetchingOlderHistory,
    isFetchOlderHistoryError,
    hasOlderHistory,
  ]);

  // 3. Auto-riempimento (SOLO se gli episodi caricati non riempiono lo schermo e onScroll non potrebbe mai scattare):
  //    carica una pagina alla volta finche' la lista diventa scorrevole verso l'alto o lo storico termina.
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

    if (!isProgrammaticScrollRef.current) {
      userHasScrolledManuallyRef.current = true;
      isInitialAlignDoneRef.current = true;
    }

    const anchorTop = anchor.offsetTop;
    const currentScroll = container.scrollTop;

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

    // Scorrendo verso l'alto vicino alla cima: 1 sola richiesta alla volta, stop a fine elenco o in errore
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
      scrollContainerRef.current.scrollTo({
        top: anchorRef.current.offsetTop,
        behavior: 'smooth',
      });
    }
  }, []);

  return {
    scrollContainerRef,
    anchorRef,
    scrollbarClass,
    showBackToAnchor,
    isAnchorBelow,
    handleScroll,
    scrollToAnchor,
    handleRetryOlderHistory: triggerSingleOlderFetch,
  };
};
