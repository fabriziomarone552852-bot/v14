// frontend/src/hooks/uiYear/useYearNavigation.ts
import { useState, useCallback, useMemo, useEffect } from 'react';

export interface DayRolloverEventDetail {
  previousDay: string;
  currentDay: string;
}

export interface UseYearNavigationResult {
  selectedYear: number;
  setSelectedYear: (year: number) => void;
  handlePrevYear: () => void;
  handleNextYear: () => void;
  handleResetCurrentYear: () => void;
  isCurrentYear: boolean;
}

export const useYearNavigation = (): UseYearNavigationResult => {
  const [selectedYear, setSelectedYear] = useState<number>(new Date().getFullYear());

  // Precisazione 12: al passaggio di anno (31/12 -> 01/01) avanza solo se la vista era sull'anno precedente
  useEffect(() => {
    if (typeof window === 'undefined') return;
    const handleDayRollover = (event: Event) => {
      const detail = (event as CustomEvent<DayRolloverEventDetail>).detail;
      if (!detail?.previousDay || !detail?.currentDay) return;
      const prevYear = Number(detail.previousDay.slice(0, 4));
      const nextYear = Number(detail.currentDay.slice(0, 4));
      if (!Number.isFinite(prevYear) || !Number.isFinite(nextYear) || prevYear === nextYear) {
        return;
      }
      setSelectedYear((current) => (current === prevYear ? nextYear : current));
    };
    window.addEventListener('vita-day-rollover', handleDayRollover);
    return () => {
      window.removeEventListener('vita-day-rollover', handleDayRollover);
    };
  }, []);

  const handlePrevYear = useCallback(() => {
    setSelectedYear((prev) => prev - 1);
  }, []);

  const handleNextYear = useCallback(() => {
    setSelectedYear((prev) => prev + 1);
  }, []);

  const handleResetCurrentYear = useCallback(() => {
    setSelectedYear(new Date().getFullYear());
  }, []);

  const isCurrentYear = useMemo(() => {
    return selectedYear === new Date().getFullYear();
  }, [selectedYear]);

  return {
    selectedYear,
    setSelectedYear,
    handlePrevYear,
    handleNextYear,
    handleResetCurrentYear,
    isCurrentYear,
  };
};
