// src/mobile/hooks/useMobileHorizontalSlidePages.ts
import { useState, useCallback, useEffect, useRef } from 'react';
import type React from 'react';
import {
  shouldAcceptSwipeEnd,
  shouldAcceptSwipeStart,
  type SwipeStartPoint,
} from './touchSwipeGuard';

export type HorizontalSlideDirection = 'next' | 'prev';

interface SlideTransitionState<TPage extends number> {
  activePage: TPage;
  prevPage: TPage | null;
  direction: HorizontalSlideDirection | null;
}

export interface UseMobileHorizontalSlidePagesOptions<TPage extends number> {
  pageCount: number;
  initialPage: TPage;
  circular?: boolean;
  minSwipeDeltaPx?: number;
  axisDominanceRatio?: number;
  onVerticalSwipeDown?: () => void;
  onVerticalSwipeUp?: () => void;
}

export interface UseMobileHorizontalSlidePagesReturn<TPage extends number> {
  activePageIndex: TPage;
  setActivePageIndex: React.Dispatch<React.SetStateAction<TPage>>;
  getSlideClass: (pageIdx: TPage) => string;
  handleTouchStart: (e: React.TouchEvent) => void;
  handleTouchEnd: (e: React.TouchEvent) => void;
  handleTouchCancel: () => void;
}

const SLIDE_ANIMATION_RESET_MS = 320;

export const useMobileHorizontalSlidePages = <TPage extends number>({
  pageCount,
  initialPage,
  circular = true,
  minSwipeDeltaPx = 45,
  axisDominanceRatio,
  onVerticalSwipeDown,
  onVerticalSwipeUp,
}: UseMobileHorizontalSlidePagesOptions<TPage>): UseMobileHorizontalSlidePagesReturn<TPage> => {
  const [slideState, setSlideState] = useState<SlideTransitionState<TPage>>({
    activePage: initialPage,
    prevPage: null,
    direction: null,
  });

  const touchStartRef = useRef<SwipeStartPoint | null>(null);
  const hasVerticalHandlers = Boolean(onVerticalSwipeDown || onVerticalSwipeUp);
  const resolvedRatio = axisDominanceRatio ?? (hasVerticalHandlers ? 1.5 : 1);

  // Ripristina le classi statiche al termine dell'animazione keyframe (300ms)
  useEffect(() => {
    if (slideState.direction === null) return;
    const timer = window.setTimeout(() => {
      setSlideState((prev) =>
        prev.direction === null
          ? prev
          : {
              activePage: prev.activePage,
              prevPage: null,
              direction: null,
            }
      );
    }, SLIDE_ANIMATION_RESET_MS);
    return () => window.clearTimeout(timer);
  }, [slideState.activePage, slideState.direction]);

  const setActivePageIndex: React.Dispatch<React.SetStateAction<TPage>> = useCallback(
    (action) => {
      setSlideState((prev) => {
        const nextPage =
          typeof action === 'function'
            ? (action as (prevState: TPage) => TPage)(prev.activePage)
            : action;
        if (nextPage === prev.activePage) {
          return prev;
        }
        const direction: HorizontalSlideDirection =
          nextPage > prev.activePage ? 'next' : 'prev';
        return {
          activePage: nextPage,
          prevPage: prev.activePage,
          direction,
        };
      });
    },
    []
  );

  const stepPage = useCallback(
    (direction: HorizontalSlideDirection) => {
      if (pageCount <= 1) return;
      setSlideState((prev) => {
        const nextNumeric =
          direction === 'next'
            ? circular
              ? (prev.activePage + 1) % pageCount
              : Math.min(pageCount - 1, prev.activePage + 1)
            : circular
            ? (prev.activePage - 1 + pageCount) % pageCount
            : Math.max(0, prev.activePage - 1);
        const nextPage = nextNumeric as TPage;
        if (nextPage === prev.activePage) {
          return prev;
        }
        return {
          activePage: nextPage,
          prevPage: prev.activePage,
          direction,
        };
      });
    },
    [circular, pageCount]
  );

  const getSlideClass = useCallback(
    (pageIdx: TPage): string => {
      if (pageIdx === slideState.activePage) {
        if (slideState.direction === 'next') {
          return 'animate-slide-in-right pointer-events-auto z-10 opacity-100';
        }
        if (slideState.direction === 'prev') {
          return 'animate-slide-in-left pointer-events-auto z-10 opacity-100';
        }
        return 'translate-x-0 pointer-events-auto z-10 opacity-100';
      }

      if (pageIdx === slideState.prevPage && slideState.direction !== null) {
        if (slideState.direction === 'next') {
          return 'animate-slide-out-left pointer-events-none z-0';
        }
        return 'animate-slide-out-right pointer-events-none z-0';
      }

      return 'translate-x-full pointer-events-none z-0 opacity-0';
    },
    [slideState.activePage, slideState.prevPage, slideState.direction]
  );

  const handleTouchStart = useCallback((e: React.TouchEvent) => {
    touchStartRef.current = shouldAcceptSwipeStart(e);
  }, []);

  const handleTouchCancel = useCallback(() => {
    touchStartRef.current = null;
  }, []);

  const handleTouchEnd = useCallback(
    (e: React.TouchEvent) => {
      const start = touchStartRef.current;
      touchStartRef.current = null;
      const delta = shouldAcceptSwipeEnd(e, start);
      if (!delta) return;

      const { deltaX, deltaY } = delta;
      if (
        Math.abs(deltaX) >= minSwipeDeltaPx &&
        Math.abs(deltaX) > Math.abs(deltaY) * resolvedRatio
      ) {
        stepPage(deltaX < 0 ? 'next' : 'prev');
        return;
      }

      if (
        hasVerticalHandlers &&
        Math.abs(deltaY) >= minSwipeDeltaPx &&
        Math.abs(deltaY) > Math.abs(deltaX) * resolvedRatio
      ) {
        if (deltaY > 0) {
          onVerticalSwipeDown?.();
        } else if (deltaY < 0) {
          onVerticalSwipeUp?.();
        }
      }
    },
    [
      minSwipeDeltaPx,
      resolvedRatio,
      stepPage,
      hasVerticalHandlers,
      onVerticalSwipeDown,
      onVerticalSwipeUp,
    ]
  );

  return {
    activePageIndex: slideState.activePage,
    setActivePageIndex,
    getSlideClass,
    handleTouchStart,
    handleTouchEnd,
    handleTouchCancel,
  };
};

export default useMobileHorizontalSlidePages;
