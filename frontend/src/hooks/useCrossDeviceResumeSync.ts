import { useEffect, useRef } from 'react';
import { Capacitor } from '@capacitor/core';
import { App as CapApp } from '@capacitor/app';
import { onlineManager, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { useDayOptional } from '@/context/DayContext';
import { useOutboxStore } from '@/offline/outboxStore';
import { useNetworkStore } from '@/offline/networkManager';
import type { OutboxItem } from '@/offline/types';
import { formatDateString } from '@/utils/dateUtils';
import type { DayRolloverEventDetail } from '@/hooks/uiYear/useYearNavigation';

export const DEFAULT_RESUME_REFETCH_THRESHOLD_MS = 60_000;
export const DEFAULT_DAY_CHECK_INTERVAL_MS = 30_000;

export interface UseCrossDeviceResumeSyncOptions {
  resumeThresholdMs?: number;
  dayCheckIntervalMs?: number;
  now?: () => number;
}

export interface CrossDeviceResumeControllerDeps {
  queryClient: QueryClient;
  resumeThresholdMs?: number;
  now?: () => number;
  isOnline?: () => boolean;
  getSelectedDate?: () => Date | null;
  onAdvanceSelectedDate?: (newDate: Date) => void;
  onDayRollover?: (detail: DayRolloverEventDetail) => void;
}

export interface CrossDeviceResumeController {
  handleHide: () => void;
  handleShow: () => void;
  tryFlushResumeRefetch: () => boolean;
  checkDayRollover: () => boolean;
  isResumeRefetchDeferred: () => boolean;
}

export function hasPendingOutboxOperations(items: ReadonlyArray<OutboxItem>): boolean {
  return items.some(
    (item) =>
      !item.supersededByBulkId &&
      (item.status === 'pending' || item.status === 'syncing')
  );
}

export function hasActiveWriteWork(queryClient: QueryClient): boolean {
  if (queryClient.isMutating() > 0) return true;
  if (hasPendingOutboxOperations(useOutboxStore.getState().items)) return true;
  if (useNetworkStore.getState().syncState === 'syncing') return true;
  return false;
}

function parseLocalNoonDate(isoDateStr: string): Date {
  const [y, m, d] = isoDateStr.split('-').map(Number);
  return new Date(y, m - 1, d, 12, 0, 0);
}

/**
 * Motore deterministico del rientro selettivo dopo `>= 60s` e del cambio giorno a mezzanotte
 * (`PERF-006`, Precisazioni 11 e 12).
 */
export function createCrossDeviceResumeController({
  queryClient,
  resumeThresholdMs = DEFAULT_RESUME_REFETCH_THRESHOLD_MS,
  now = Date.now,
  isOnline = () => typeof navigator === 'undefined' || navigator.onLine !== false,
  getSelectedDate,
  onAdvanceSelectedDate,
  onDayRollover,
}: CrossDeviceResumeControllerDeps): CrossDeviceResumeController {
  let hiddenSince: number | null = null;
  let pendingResumeRefetch = false;
  let lastKnownTodayStr = formatDateString(new Date(now()));

  const tryFlushResumeRefetch = (): boolean => {
    if (!pendingResumeRefetch) return false;
    if (!isOnline()) return false;
    if (hasActiveWriteWork(queryClient)) return false;

    pendingResumeRefetch = false;
    onlineManager.setOnline(true);
    void queryClient.refetchQueries({ type: 'active', stale: true });
    return true;
  };

  const checkDayRollover = (): boolean => {
    const currentTodayStr = formatDateString(new Date(now()));
    const prevTodayStr = lastKnownTodayStr;
    if (currentTodayStr === prevTodayStr) return false;

    lastKnownTodayStr = currentTodayStr;

    const currentSelected = getSelectedDate?.() ?? null;
    if (currentSelected && formatDateString(currentSelected) === prevTodayStr) {
      onAdvanceSelectedDate?.(parseLocalNoonDate(currentTodayStr));
    }

    onDayRollover?.({ previousDay: prevTodayStr, currentDay: currentTodayStr });
    return true;
  };

  const handleHide = (): void => {
    if (hiddenSince === null) {
      hiddenSince = now();
    }
  };

  const handleShow = (): void => {
    checkDayRollover();
    const hiddenAt = hiddenSince;
    hiddenSince = null;

    if (hiddenAt !== null && now() - hiddenAt >= resumeThresholdMs) {
      pendingResumeRefetch = true;
    }
    tryFlushResumeRefetch();
  };

  return {
    handleHide,
    handleShow,
    tryFlushResumeRefetch,
    checkDayRollover,
    isResumeRefetchDeferred: () => pendingResumeRefetch,
  };
}

/**
 * Collega `createCrossDeviceResumeController` agli eventi di visibilità Web/Capacitor,
 * allo svuotamento di outbox/mutazioni e al controllo periodico del cambio giorno.
 */
export function useCrossDeviceResumeSync(
  options: UseCrossDeviceResumeSyncOptions = {}
): void {
  const {
    resumeThresholdMs = DEFAULT_RESUME_REFETCH_THRESHOLD_MS,
    dayCheckIntervalMs = DEFAULT_DAY_CHECK_INTERVAL_MS,
    now = Date.now,
  } = options;

  const queryClient = useQueryClient();
  const dayContext = useDayOptional();
  const latestDayRef = useRef(dayContext);
  latestDayRef.current = dayContext;

  useEffect(() => {
    if (typeof window === 'undefined') return;

    const controller = createCrossDeviceResumeController({
      queryClient,
      resumeThresholdMs,
      now,
      getSelectedDate: () => latestDayRef.current?.dataRiferimento ?? null,
      onAdvanceSelectedDate: (nextDate) => latestDayRef.current?.changeDate(nextDate),
      onDayRollover: (detail) => {
        window.dispatchEvent(
          new CustomEvent<DayRolloverEventDetail>('vita-day-rollover', { detail })
        );
      },
    });

    const handleVisibilityChange = () => {
      if (typeof document === 'undefined') return;
      if (document.visibilityState === 'hidden') {
        controller.handleHide();
      } else if (document.visibilityState === 'visible') {
        controller.handleShow();
      }
    };

    const handleWindowFocus = () => {
      controller.checkDayRollover();
      controller.tryFlushResumeRefetch();
    };

    const handleOnlineOrSyncCompleted = () => {
      controller.tryFlushResumeRefetch();
    };

    if (typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', handleVisibilityChange);
    }
    window.addEventListener('focus', handleWindowFocus);
    window.addEventListener('online', handleOnlineOrSyncCompleted);
    window.addEventListener('offline-sync-completed', handleOnlineOrSyncCompleted);

    const unsubscribeOutbox = useOutboxStore.subscribe(() => {
      controller.tryFlushResumeRefetch();
    });
    const unsubscribeNetwork = useNetworkStore.subscribe(() => {
      controller.tryFlushResumeRefetch();
    });
    const unsubscribeMutations = queryClient.getMutationCache().subscribe(() => {
      controller.tryFlushResumeRefetch();
    });

    const dayIntervalId = window.setInterval(() => {
      controller.checkDayRollover();
    }, dayCheckIntervalMs);

    let disposed = false;
    let removeCapListener: (() => void) | null = null;
    if (Capacitor.isNativePlatform()) {
      CapApp.addListener('appStateChange', ({ isActive }) => {
        if (!isActive) {
          controller.handleHide();
        } else {
          controller.handleShow();
        }
      })
        .then((handle) => {
          if (disposed) {
            void handle.remove();
            return;
          }
          removeCapListener = () => {
            void handle.remove();
          };
        })
        .catch(() => undefined);
    }

    return () => {
      disposed = true;
      if (typeof document !== 'undefined') {
        document.removeEventListener('visibilitychange', handleVisibilityChange);
      }
      window.removeEventListener('focus', handleWindowFocus);
      window.removeEventListener('online', handleOnlineOrSyncCompleted);
      window.removeEventListener('offline-sync-completed', handleOnlineOrSyncCompleted);
      unsubscribeOutbox();
      unsubscribeNetwork();
      unsubscribeMutations();
      window.clearInterval(dayIntervalId);
      if (removeCapListener) {
        removeCapListener();
      }
    };
  }, [queryClient, resumeThresholdMs, dayCheckIntervalMs, now]);
}

export function CrossDeviceResumeSyncHost(): null {
  useCrossDeviceResumeSync();
  return null;
}
