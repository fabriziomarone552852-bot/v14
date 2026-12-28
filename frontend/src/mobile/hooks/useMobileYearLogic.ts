// src/mobile/hooks/useMobileYearLogic.ts
import { useState, useMemo, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';

// Contesti & Hooks Centralizzati
import { useDay } from '@/context/DayContext';
import { useYearPageLogic } from '@/hooks/uiYear/useYearPageLogic';
import { useMobileSwipeTransition } from './useMobileSwipeTransition';
import { useMobileHorizontalSlidePages } from './useMobileHorizontalSlidePages';
import type { PriorityLikeEntry } from '../components/MobileGoalsAndPrioritiesChips';

export const useMobileYearLogic = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { changeDate } = useDay();
  const { state, handlers, nav, apiData, highlights, bingo, review } = useYearPageLogic();

  // 1. STATO SLIDING CIRCOLARE & GESTURE TOUCH (0 = Calendario 12 Mesi, 1 = Bingo & Propositi)
  const { swipeDirection, triggerSwipeDown, triggerSwipeUp } = useMobileSwipeTransition();

  const handlePrevYear = useCallback(() => {
    triggerSwipeDown(() => {
      handlers.handlePrevYear();
    });
  }, [triggerSwipeDown, handlers]);

  const handleNextYear = useCallback(() => {
    triggerSwipeUp(() => {
      handlers.handleNextYear();
    });
  }, [triggerSwipeUp, handlers]);

  const {
    activePageIndex,
    setActivePageIndex,
    getSlideClass,
    handleTouchStart,
    handleTouchEnd,
    handleTouchCancel,
  } = useMobileHorizontalSlidePages<0 | 1>({
    pageCount: 2,
    initialPage: 0,
    circular: true,
    onVerticalSwipeDown: handlePrevYear,
    onVerticalSwipeUp: handleNextYear,
  });

  // 2. STATO MODALE BINGO
  const [isBingoModalOpen, setIsBingoModalOpen] = useState(false);

  // 3. MAPPATURA PRIORITÀ PER LE CHIPS
  const mappedPriorities: (PriorityLikeEntry | null)[] = useMemo(() => {
    return apiData.entries.priorita.map((p) =>
      p ? { id: p.id, testo: p.yearly_field ?? null } : null
    );
  }, [apiData.entries.priorita]);

  // Handlers Navigazione Calendario
  const handleMonthClick = (yr: number, monthIndex: number) => {
    const d = new Date(yr, monthIndex, 1);
    changeDate(d);
    const monthStr = String(monthIndex + 1).padStart(2, '0');
    navigate(`/mese?date=${yr}-${monthStr}-01`);
  };

  const handleSavePriority = (id: number | undefined, text: string, index?: number) => {
    const idx =
      typeof index === 'number'
        ? index
        : apiData.entries.priorita.findIndex((p) => p?.id === id);
    if (idx >= 0) {
      apiData.entries.handleSavePriority(idx, id, text);
    }
  };

  return {
    queryClient,
    state,
    handlers,
    nav,
    apiData,
    highlights,
    bingo,
    review,
    activePageIndex,
    setActivePageIndex,
    getSlideClass,
    isBingoModalOpen,
    setIsBingoModalOpen,
    mappedPriorities,
    handleMonthClick,
    handleSavePriority,
    handleTouchStart,
    handleTouchEnd,
    handleTouchCancel,
    swipeDirection,
    handlePrevYear,
    handleNextYear,
  };
};

export default useMobileYearLogic;
