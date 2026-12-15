import { useEffect, useRef } from 'react';
import { useQueryClient, type QueryKey } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import type { MediaCreditMember } from '@/types/people';

interface SyncCreditsUpdatedItem {
  credits_summary: MediaCreditMember[];
  creators?: string | null;
}

interface SyncCreditsResult {
  synced_count: number;
  remaining_count: number;
  updated_items?: Record<string, SyncCreditsUpdatedItem>;
}

interface TrackerItemWithCredits {
  id?: number;
  tmdb_id: number;
  credits_summary?: MediaCreditMember[] | null;
  creators?: string | null;
}

const MAX_CREDITS_BATCHES_PER_MOUNT = 1;
const INITIAL_DELAY_MS = 3000;

function getCooldownKey(endpoint: string): string {
  return `vita_sync_credits_cooldown:${endpoint}`;
}

function isCooldownActive(endpoint: string): boolean {
  try {
    return sessionStorage.getItem(getCooldownKey(endpoint)) === '1';
  } catch {
    return false;
  }
}

function setSessionCooldown(endpoint: string): void {
  try {
    sessionStorage.setItem(getCooldownKey(endpoint), '1');
  } catch {
    // Ignora errori storage in contesti ristretti
  }
}

/**
 * Hook condiviso per il backfill silenzioso in background di `credits_summary`
 * su film o serie tracciate già presenti in libreria.
 * Applica le patch in RAM tramite `setQueryData` senza riscaricare l'intero catalogo.
 */
export function useAutoSyncTrackerCredits<T extends TrackerItemWithCredits>(
  items: T[] | undefined,
  endpoint: '/trackers/movies/sync-credits' | '/trackers/series/sync-credits',
  invalidateQueryKey: QueryKey,
  enabled: boolean,
  options?: { compactCredits?: boolean }
): void {
  const compactCredits = options?.compactCredits ?? false;
  const queryClient = useQueryClient();
  const syncInFlightRef = useRef(false);
  const completedAllRef = useRef(false);
  const batchesRunRef = useRef(0);

  // Distingue esplicitamente null/undefined ("mai sincronizzato") da [] ("nessun dato su TMDB")
  const missingCount = items
    ? items.filter((item) => (item.id === undefined || item.id >= 0) && item.credits_summary == null).length
    : 0;

  useEffect(() => {
    if (!enabled) return;
    if (missingCount === 0) {
      completedAllRef.current = true;
      return;
    }
    if (completedAllRef.current) return;
    if (syncInFlightRef.current) return;
    if (batchesRunRef.current >= MAX_CREDITS_BATCHES_PER_MOUNT) return;
    if (isCooldownActive(endpoint)) return;

    let cancelled = false;
    const timer = window.setTimeout(() => {
      if (
        cancelled ||
        completedAllRef.current ||
        syncInFlightRef.current ||
        batchesRunRef.current >= MAX_CREDITS_BATCHES_PER_MOUNT
      ) {
        return;
      }

      syncInFlightRef.current = true;
      batchesRunRef.current += 1;

      api
        .post<SyncCreditsResult>(endpoint, {})
        .then((res) => {
          if (cancelled || !res) return;
          const { synced_count, remaining_count, updated_items } = res;
          if (remaining_count === 0) {
            completedAllRef.current = true;
          }
          if (updated_items && Object.keys(updated_items).length > 0) {
            queryClient.setQueryData<T[]>(invalidateQueryKey, (old) => {
              if (!old) return old;
              let changed = false;
              const next = old.map((item) => {
                const patch = updated_items[String(item.tmdb_id)];
                if (!patch) return item;
                changed = true;
                const nextCredits = compactCredits
                  ? patch.credits_summary.map((c) => ({ id: c.id, name: c.name }))
                  : patch.credits_summary;
                return {
                  ...item,
                  credits_summary: nextCredits,
                  ...(patch.creators !== undefined ? { creators: patch.creators } : {}),
                };
              });
              return changed ? next : old;
            });
          } else if (synced_count > 0) {
            // Fallback sicuro per deploy sfalsati (backend precedente senza updated_items)
            void queryClient.invalidateQueries({ queryKey: invalidateQueryKey });
          } else {
            setSessionCooldown(endpoint);
          }
        })
        .catch(() => {
          setSessionCooldown(endpoint);
        })
        .finally(() => {
          syncInFlightRef.current = false;
        });
    }, INITIAL_DELAY_MS);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [enabled, missingCount, endpoint, invalidateQueryKey, queryClient, compactCredits]);
}
