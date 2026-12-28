import type { QueryClient, QueryKey } from '@tanstack/react-query';
import {
  DEFAULT_QUERY_IDLE_STALL_MS,
  DEFAULT_QUERY_SLOW_TIMEOUT_MS,
  computeQueryLoadGuardState,
  executeQueryRetry,
  getQueryLoadIssueMessage,
  useQueryLoadGuard,
  type QueryLoadGuardComputed,
  type QueryLoadIssueMessages,
  type QueryLoadIssueReason,
} from '@/hooks/ui/useQueryLoadGuard';

export type WatchCalendarLoadIssueReason = QueryLoadIssueReason;

export const DEFAULT_WATCH_CALENDAR_SLOW_TIMEOUT_MS = DEFAULT_QUERY_SLOW_TIMEOUT_MS;
export const DEFAULT_WATCH_CALENDAR_IDLE_STALL_MS = DEFAULT_QUERY_IDLE_STALL_MS;

const WATCH_CALENDAR_MESSAGES: QueryLoadIssueMessages = {
  error: 'Impossibile caricare le visioni del mese.',
  paused: 'Connessione in attesa. Tocca Riprova per caricare il mese.',
  timeout: 'Il caricamento del mese sta impiegando più del previsto.',
};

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

export type WatchCalendarLoadGuardComputed = QueryLoadGuardComputed;

export interface WatchCalendarLoadGuardState extends WatchCalendarLoadGuardComputed {
  retryMonth: () => Promise<void>;
}

export function getWatchCalendarLoadIssueMessage(
  reason: WatchCalendarLoadIssueReason | null
): string | null {
  return getQueryLoadIssueMessage(reason, WATCH_CALENDAR_MESSAGES);
}

export function computeWatchCalendarLoadGuardState(
  input: WatchCalendarLoadGuardInput
): WatchCalendarLoadGuardComputed {
  return computeQueryLoadGuardState({
    ...input,
    messages: WATCH_CALENDAR_MESSAGES,
  });
}

export async function executeWatchCalendarRetry(
  queryClient: QueryClient,
  queryKey: QueryKey,
  refetch: (options?: { cancelRefetch?: boolean }) => Promise<unknown>
): Promise<void> {
  await executeQueryRetry(queryClient, queryKey, refetch, true);
}

/**
 * Wrapper specializzato su `useQueryLoadGuard` per i Calendari Visioni (Film e Serie TV,
 * Mobile e Desktop) e compatibilità con i caller esistenti.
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
  const { retry, ...computed } = useQueryLoadGuard({
    enabled,
    queryKey,
    isPending,
    isFetching,
    isPlaceholderData,
    isError,
    isPaused,
    refetch,
    slowTimeoutMs,
    idleStallTimeoutMs,
    messages: WATCH_CALENDAR_MESSAGES,
  });

  return {
    ...computed,
    retryMonth: retry,
  };
}
