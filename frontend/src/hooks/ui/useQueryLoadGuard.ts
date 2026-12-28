import { useCallback, useEffect, useState } from 'react';
import {
  onlineManager,
  useQueryClient,
  type QueryClient,
  type QueryKey,
} from '@tanstack/react-query';

export type QueryLoadIssueReason = 'error' | 'paused' | 'timeout';

export type QueryLoadIssueMessages = Partial<Record<QueryLoadIssueReason, string>>;

export const DEFAULT_QUERY_SLOW_TIMEOUT_MS = 7000;
export const DEFAULT_QUERY_IDLE_STALL_MS = 1500;

const DEFAULT_MESSAGES: Record<QueryLoadIssueReason, string> = {
  error: 'Impossibile completare il caricamento dei dati.',
  paused: 'Connessione in attesa. Tocca Riprova per ricaricare.',
  timeout: 'Il caricamento sta impiegando più del previsto.',
};

export interface QueryLoadGuardInput {
  enabled: boolean;
  isPending: boolean;
  isPlaceholderData: boolean;
  isError: boolean;
  isPaused: boolean;
  isTimedOut: boolean;
  messages?: QueryLoadIssueMessages;
}

export interface UseQueryLoadGuardParams {
  enabled: boolean;
  queryKey: QueryKey;
  isPending: boolean;
  isFetching: boolean;
  isPlaceholderData?: boolean;
  isError: boolean;
  isPaused: boolean;
  refetch: (options?: { cancelRefetch?: boolean }) => Promise<unknown>;
  slowTimeoutMs?: number;
  idleStallTimeoutMs?: number;
  exactCancel?: boolean;
  messages?: QueryLoadIssueMessages;
}

export interface QueryLoadGuardComputed {
  isLoading: boolean;
  hasLoadIssue: boolean;
  loadIssueReason: QueryLoadIssueReason | null;
  loadIssueMessage: string | null;
}

export interface QueryLoadGuardState extends QueryLoadGuardComputed {
  retry: () => Promise<void>;
}

export function getQueryLoadIssueMessage(
  reason: QueryLoadIssueReason | null,
  customMessages?: QueryLoadIssueMessages
): string | null {
  if (!reason) return null;
  return customMessages?.[reason] ?? DEFAULT_MESSAGES[reason];
}

export function computeQueryLoadGuardState({
  enabled,
  isPending,
  isPlaceholderData,
  isError,
  isPaused,
  isTimedOut,
  messages,
}: QueryLoadGuardInput): QueryLoadGuardComputed {
  const isWaitingForData = enabled && (isPending || isPlaceholderData);

  let loadIssueReason: QueryLoadIssueReason | null = null;
  if (enabled) {
    if (isError) {
      loadIssueReason = 'error';
    } else if (isPaused && (isPending || isPlaceholderData)) {
      loadIssueReason = 'paused';
    } else if (isTimedOut && isWaitingForData) {
      loadIssueReason = 'timeout';
    }
  }

  const hasLoadIssue = loadIssueReason !== null;
  return {
    isLoading: isWaitingForData && !hasLoadIssue,
    hasLoadIssue,
    loadIssueReason,
    loadIssueMessage: getQueryLoadIssueMessage(loadIssueReason, messages),
  };
}

export async function executeQueryRetry(
  queryClient: QueryClient,
  queryKey: QueryKey,
  refetch: (options?: { cancelRefetch?: boolean }) => Promise<unknown>,
  exactCancel: boolean = true
): Promise<void> {
  if (typeof navigator === 'undefined' || navigator.onLine !== false) {
    onlineManager.setOnline(true);
  }
  await queryClient.cancelQueries({ queryKey, exact: exactCancel });
  await refetch({ cancelRefetch: true });
}

/**
 * Guardia universale anti-caricamento infinito per React Query (`PERF-006`):
 * - se la query fallisce (`isError`), entra in pausa (`fetchStatus === 'paused'`),
 *   resta `idle` mentre è `pending` o supera `slowTimeoutMs`,
 *   spegne lo spinner ed espone messaggio chiaro + `retry()` che sblocca `onlineManager`.
 */
export function useQueryLoadGuard({
  enabled,
  queryKey,
  isPending,
  isFetching,
  isPlaceholderData = false,
  isError,
  isPaused,
  refetch,
  slowTimeoutMs = DEFAULT_QUERY_SLOW_TIMEOUT_MS,
  idleStallTimeoutMs = DEFAULT_QUERY_IDLE_STALL_MS,
  exactCancel = true,
  messages,
}: UseQueryLoadGuardParams): QueryLoadGuardState {
  const queryClient = useQueryClient();
  const [retryAttempt, setRetryAttempt] = useState<number>(0);
  const [timedOutToken, setTimedOutToken] = useState<string | null>(null);

  const keyHash = JSON.stringify(queryKey);
  const activeAttemptToken = `${keyHash}#${retryAttempt}`;
  const isWaitingForData = enabled && (isPending || isPlaceholderData);
  const isTimedOut = isWaitingForData && timedOutToken === activeAttemptToken;

  useEffect(() => {
    if (!isWaitingForData || isError || isPaused || timedOutToken === activeAttemptToken) {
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
    isWaitingForData,
    isError,
    isPaused,
    isFetching,
    slowTimeoutMs,
    idleStallTimeoutMs,
    activeAttemptToken,
    timedOutToken,
  ]);

  const computed = computeQueryLoadGuardState({
    enabled,
    isPending,
    isPlaceholderData,
    isError,
    isPaused,
    isTimedOut,
    messages,
  });

  const retry = useCallback(async () => {
    setRetryAttempt((prev) => prev + 1);
    setTimedOutToken(null);
    await executeQueryRetry(queryClient, queryKey, refetch, exactCancel);
  }, [queryClient, queryKey, refetch, exactCancel]);

  return {
    ...computed,
    retry,
  };
}
