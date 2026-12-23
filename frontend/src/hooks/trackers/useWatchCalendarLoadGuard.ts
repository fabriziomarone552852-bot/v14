import { useCallback, useEffect, useState } from 'react';
import {
  onlineManager,
  useQueryClient,
  type QueryClient,
  type QueryKey,
} from '@tanstack/react-query';

export type WatchCalendarLoadIssueReason = 'error' | 'paused' | 'timeout';

export const DEFAULT_WATCH_CALENDAR_SLOW_TIMEOUT_MS = 7000;
export const DEFAULT_WATCH_CALENDAR_IDLE_STALL_MS = 1500;

export interface WatchCalendarLoadGuardInput {
  enabled: boolean;
  isPending: boolean;
  isPlaceholderData: boolean;
  isError: boolean;
  isPaused: boolean;
  isTimedOut: boolean;
}

export interface UseWatchCalendarLoadGuardParams {
  enabled: boolean;
  queryKey: QueryKey;
  isPending: boolean;
  isFetching: boolean;
  isPlaceholderData: boolean;
  isError: boolean;
  isPaused: boolean;
  refetch: (options?: { cancelRefetch?: boolean }) => Promise<unknown>;
  slowTimeoutMs?: number;
  idleStallTimeoutMs?: number;
}

export interface WatchCalendarLoadGuardComputed {
  isLoading: boolean;
  hasLoadIssue: boolean;
  loadIssueReason: WatchCalendarLoadIssueReason | null;
  loadIssueMessage: string | null;
}

export interface WatchCalendarLoadGuardState extends WatchCalendarLoadGuardComputed {
  retryMonth: () => Promise<void>;
}

export function getWatchCalendarLoadIssueMessage(
  reason: WatchCalendarLoadIssueReason | null
): string | null {
  if (reason === 'error') {
    return 'Impossibile caricare le visioni del mese.';
  }
  if (reason === 'paused') {
    return 'Connessione in attesa. Tocca Riprova per caricare il mese.';
  }
  if (reason === 'timeout') {
    return 'Il caricamento del mese sta impiegando più del previsto.';
  }
  return null;
}

export function computeWatchCalendarLoadGuardState({
  enabled,
  isPending,
  isPlaceholderData,
  isError,
  isPaused,
  isTimedOut,
}: WatchCalendarLoadGuardInput): WatchCalendarLoadGuardComputed {
  const isWaitingForMonth = enabled && (isPending || isPlaceholderData);

  let loadIssueReason: WatchCalendarLoadIssueReason | null = null;
  if (enabled) {
    if (isError) {
      loadIssueReason = 'error';
    } else if (isPaused && (isPending || isPlaceholderData)) {
      loadIssueReason = 'paused';
    } else if (isTimedOut && isWaitingForMonth) {
      loadIssueReason = 'timeout';
    }
  }

  const hasLoadIssue = loadIssueReason !== null;
  return {
    isLoading: isWaitingForMonth && !hasLoadIssue,
    hasLoadIssue,
    loadIssueReason,
    loadIssueMessage: getWatchCalendarLoadIssueMessage(loadIssueReason),
  };
}

export async function executeWatchCalendarRetry(
  queryClient: QueryClient,
  queryKey: QueryKey,
  refetch: (options?: { cancelRefetch?: boolean }) => Promise<unknown>
): Promise<void> {
  if (typeof navigator === 'undefined' || navigator.onLine !== false) {
    onlineManager.setOnline(true);
  }
  await queryClient.cancelQueries({ queryKey, exact: true });
  await refetch({ cancelRefetch: true });
}

/**
 * Garantisce che l'indicatore `"Caricamento..."` dei Calendari Visioni (Film e Serie TV,
 * Mobile e Desktop) NON possa mai restare bloccato all'infinito:
 * - se la query fallisce (`isError`), entra in pausa (`fetchStatus === 'paused'`),
 *   non parte (`fetchStatus === 'idle'` mentre è `pending`) oppure supera `slowTimeoutMs`,
 *   spegne `"Caricamento..."` ed espone messaggio + azione `retryMonth()` (`"Riprova"`).
 */
export function useWatchCalendarLoadGuard({
  enabled,
  queryKey,
  isPending,
  isFetching,
  isPlaceholderData,
  isError,
  isPaused,
  refetch,
  slowTimeoutMs = DEFAULT_WATCH_CALENDAR_SLOW_TIMEOUT_MS,
  idleStallTimeoutMs = DEFAULT_WATCH_CALENDAR_IDLE_STALL_MS,
}: UseWatchCalendarLoadGuardParams): WatchCalendarLoadGuardState {
  const queryClient = useQueryClient();
  const [retryAttempt, setRetryAttempt] = useState<number>(0);
  const [timedOutToken, setTimedOutToken] = useState<string | null>(null);

  const keyHash = JSON.stringify(queryKey);
  const activeAttemptToken = `${keyHash}#${retryAttempt}`;
  const isWaitingForMonth = enabled && (isPending || isPlaceholderData);
  const isTimedOut = isWaitingForMonth && timedOutToken === activeAttemptToken;

  useEffect(() => {
    if (!isWaitingForMonth || isError || isPaused || timedOutToken === activeAttemptToken) {
      return;
    }

    const delayMs = isFetching ? slowTimeoutMs : Math.min(idleStallTimeoutMs, slowTimeoutMs);
    const timerId = setTimeout(() => {
      setTimedOutToken(activeAttemptToken);
    }, delayMs);

    return () => {
      clearTimeout(timerId);
    };
  }, [
    isWaitingForMonth,
    isError,
    isPaused,
    isFetching,
    slowTimeoutMs,
    idleStallTimeoutMs,
    activeAttemptToken,
    timedOutToken,
  ]);

  const computed = computeWatchCalendarLoadGuardState({
    enabled,
    isPending,
    isPlaceholderData,
    isError,
    isPaused,
    isTimedOut,
  });

  const retryMonth = useCallback(async () => {
    setRetryAttempt((prev) => prev + 1);
    setTimedOutToken(null);
    await executeWatchCalendarRetry(queryClient, queryKey, refetch);
  }, [queryClient, queryKey, refetch]);

  return {
    ...computed,
    retryMonth,
  };
}
