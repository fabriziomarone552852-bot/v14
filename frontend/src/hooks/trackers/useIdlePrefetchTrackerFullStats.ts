import { useEffect } from 'react';
import { useQueryClient, type FetchQueryOptions, type QueryKey } from '@tanstack/react-query';

const IDLE_DELAY_MS = 350;

/**
 * Precarica silenziosamente in idle `full-stats` generale quando l'utente si porta
 * sulla Slide Dashboard mobile (Serie TV o Film), così l'apertura del modale
 * Statistiche al tocco sulla barra obiettivo avviene a `0 ms` senza attese di rete.
 */
export function useIdlePrefetchTrackerFullStats<
  TQueryFnData,
  TQueryKey extends QueryKey = QueryKey,
>(
  isDashboardSlideActive: boolean,
  isCatalogReady: boolean,
  getOptions: () => FetchQueryOptions<TQueryFnData, Error, TQueryFnData, TQueryKey>
): void {
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!isDashboardSlideActive || !isCatalogReady) return;

    let cancelled = false;
    let idleHandle: number | null = null;

    const triggerPrefetch = () => {
      if (cancelled) return;
      void queryClient.prefetchQuery(getOptions());
    };

    const timerId = setTimeout(() => {
      if (cancelled) return;
      if (typeof window !== 'undefined' && typeof window.requestIdleCallback === 'function') {
        idleHandle = window.requestIdleCallback(triggerPrefetch, { timeout: 1200 });
      } else {
        triggerPrefetch();
      }
    }, IDLE_DELAY_MS);

    return () => {
      cancelled = true;
      clearTimeout(timerId);
      if (
        idleHandle !== null &&
        typeof window !== 'undefined' &&
        typeof window.cancelIdleCallback === 'function'
      ) {
        window.cancelIdleCallback(idleHandle);
      }
    };
  }, [isDashboardSlideActive, isCatalogReady, queryClient, getOptions]);
}
