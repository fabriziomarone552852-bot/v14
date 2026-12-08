import { useCallback, useEffect, useMemo, useState } from 'react';
import type { StatsPeriodPreset, StatsPeriodRange } from '@/types/statsPeriod';

export const DEFAULT_STATS_PERIOD: StatsPeriodRange = {
  preset: 'all',
  startDate: null,
  endDate: null,
};

function padTwo(n: number): string {
  return String(n).padStart(2, '0');
}

export function formatLocalYmd(d: Date): string {
  return `${d.getFullYear()}-${padTwo(d.getMonth() + 1)}-${padTwo(d.getDate())}`;
}

export function formatYmdToItalian(ymd: string | null): string {
  if (!ymd) return '';
  const parts = ymd.split('-');
  if (parts.length !== 3) return ymd;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

export function resolvePresetDateRange(
  preset: StatsPeriodPreset,
  referenceDate: Date = new Date()
): StatsPeriodRange {
  if (preset === 'all') {
    return DEFAULT_STATS_PERIOD;
  }

  const today = new Date(
    referenceDate.getFullYear(),
    referenceDate.getMonth(),
    referenceDate.getDate()
  );
  const endYmd = formatLocalYmd(today);

  if (preset === 'this_month') {
    const start = new Date(today.getFullYear(), today.getMonth(), 1);
    return { preset, startDate: formatLocalYmd(start), endDate: endYmd };
  }

  if (preset === 'this_year') {
    const start = new Date(today.getFullYear(), 0, 1);
    return { preset, startDate: formatLocalYmd(start), endDate: endYmd };
  }

  if (preset === 'last_30_days') {
    const start = new Date(today);
    start.setDate(start.getDate() - 29);
    return { preset, startDate: formatLocalYmd(start), endDate: endYmd };
  }

  if (preset === 'last_365_days') {
    const start = new Date(today);
    start.setDate(start.getDate() - 364);
    return { preset, startDate: formatLocalYmd(start), endDate: endYmd };
  }

  return {
    preset: 'custom',
    startDate: endYmd,
    endDate: endYmd,
  };
}

export function formatStatsPeriodLabel(period: StatsPeriodRange): string {
  switch (period.preset) {
    case 'all':
      return 'Generale';
    case 'this_month':
      return 'Questo mese';
    case 'this_year':
      return "Quest'anno";
    case 'last_30_days':
      return 'Ultimi 30 giorni';
    case 'last_365_days':
      return 'Ultimi 365 giorni';
    case 'custom': {
      const start = formatYmdToItalian(period.startDate);
      const end = formatYmdToItalian(period.endDate);
      if (start && end) return `${start} – ${end}`;
      if (start) return `Dal ${start}`;
      if (end) return `Fino al ${end}`;
      return 'Periodo personalizzato';
    }
  }
}

export function useStatsPeriodState(isOpen: boolean) {
  const [periodRange, setPeriodRange] = useState<StatsPeriodRange>(DEFAULT_STATS_PERIOD);

  useEffect(() => {
    if (!isOpen) {
      setPeriodRange(DEFAULT_STATS_PERIOD);
    }
  }, [isOpen]);

  const resetPeriod = useCallback(() => {
    setPeriodRange(DEFAULT_STATS_PERIOD);
  }, []);

  const isPeriodFiltered = useMemo(
    () => Boolean(periodRange.startDate || periodRange.endDate),
    [periodRange.startDate, periodRange.endDate]
  );

  const periodLabel = useMemo(() => formatStatsPeriodLabel(periodRange), [periodRange]);

  return {
    periodRange,
    setPeriodRange,
    resetPeriod,
    isPeriodFiltered,
    periodLabel,
  };
}
