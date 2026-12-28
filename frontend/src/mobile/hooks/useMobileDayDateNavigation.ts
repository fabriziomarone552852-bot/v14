// src/mobile/hooks/useMobileDayDateNavigation.ts
import { useMemo, useCallback, useEffect } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { format, addDays } from 'date-fns';
import { it } from 'date-fns/locale';
import { useDay } from '@/context/DayContext';
import { formatDateString, getAgendaDateLabels } from '@/utils/dateUtils';
import { useMobileSwipeTransition } from './useMobileSwipeTransition';
import { useMobileHorizontalSlidePages } from './useMobileHorizontalSlidePages';

export function useMobileDayDateNavigation() {
  const navigate = useNavigate();
  const location = useLocation();

  // 1. STATO DATA
  const { dataRiferimento: targetDate, changeDate: setTargetDate } = useDay();
  const { isToday } = getAgendaDateLabels(targetDate);
  const weekdayName = useMemo(
    () => format(targetDate, 'EEEE', { locale: it }).toUpperCase(),
    [targetDate]
  );
  const formattedDateStr = useMemo(
    () => format(targetDate, 'd MMMM yyyy', { locale: it }),
    [targetDate]
  );

  // Intercetta eventuale navigazione con state
  useEffect(() => {
    const state = location.state as { selectedDate?: string } | null;
    if (state?.selectedDate) {
      const [y, m, d] = state.selectedDate.split('-').map(Number);
      setTargetDate(new Date(y, m - 1, d));
      navigate(location.pathname, { replace: true, state: {} });
    }
  }, [location.state, setTargetDate, navigate, location.pathname]);

  const targetDateStr = useMemo(() => formatDateString(targetDate), [targetDate]);

  // 2. STATO VISTA SLIDING CIRCOLARE & TOUCH SWIPE (Orizzontale = Slide, Verticale = Giorno)
  const { swipeDirection, triggerSwipeDown, triggerSwipeUp } = useMobileSwipeTransition();

  const handlePrevDay = useCallback(() => {
    triggerSwipeDown(() => {
      setTargetDate(addDays(targetDate, -1));
    });
  }, [triggerSwipeDown, setTargetDate, targetDate]);

  const handleNextDay = useCallback(() => {
    triggerSwipeUp(() => {
      setTargetDate(addDays(targetDate, 1));
    });
  }, [triggerSwipeUp, setTargetDate, targetDate]);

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
    onVerticalSwipeDown: handlePrevDay,
    onVerticalSwipeUp: handleNextDay,
  });

  const handleResetToday = useCallback(() => {
    setTargetDate(new Date());
  }, [setTargetDate]);

  return {
    targetDate,
    setTargetDate,
    isToday,
    weekdayName,
    formattedDateStr,
    targetDateStr,
    handleResetToday,
    activePageIndex,
    setActivePageIndex,
    getSlideClass,
    handleTouchStart,
    handleTouchEnd,
    handleTouchCancel,
    swipeDirection,
    handlePrevDay,
    handleNextDay,
  };
}
