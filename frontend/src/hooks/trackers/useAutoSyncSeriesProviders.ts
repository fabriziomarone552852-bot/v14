// src/hooks/trackers/useAutoSyncSeriesProviders.ts
import { useEffect, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import type { SeriesSummary } from '@/types/trackers';
import { seriesKeys } from '@/hooks/queries/seriesKeys';

interface SyncSeriesProvidersUpdatedItem {
  watch_providers: SeriesSummary['watch_providers'];
  providers_synced_at: string;
}

interface SyncSeriesProvidersResponse {
  synced_count: number;
  remaining_count: number;
  updated_items?: Record<string, SyncSeriesProvidersUpdatedItem>;
}

const SERIES_SUMMARY_KEY = seriesKeys.summary();
const FOURTEEN_DAYS_MS = 14 * 24 * 60 * 60 * 1000;
const MAX_BATCHES_PER_MOUNT = 1;
const INITIAL_DELAY_MS = 3000;
const SESSION_COOLDOWN_KEY = 'vita_sync_series_providers_cooldown';

function isCooldownActive(): boolean {
  try {
    return sessionStorage.getItem(SESSION_COOLDOWN_KEY) === '1';
  } catch {
    return false;
  }
}

function setSessionCooldown(): void {
  try {
    sessionStorage.setItem(SESSION_COOLDOWN_KEY, '1');
  } catch {
    // Ignora errori storage in contesti ristretti
  }
}

export const useAutoSyncSeriesProviders = (series: SeriesSummary[] | undefined): void => {
  const queryClient = useQueryClient();
  const syncInFlightRef = useRef(false);
  const syncBatchesCountRef = useRef(0);

  useEffect(() => {
    if (!series || series.length === 0) return;
    if (syncInFlightRef.current || syncBatchesCountRef.current >= MAX_BATCHES_PER_MOUNT) return;
    if (isCooldownActive()) return;

    const nowMs = Date.now();
    const needsSync = series.some((s) => {
      if (s.id < 0) return false;
      if (s.watch_providers === null || s.watch_providers === undefined) return true;
      if (!s.providers_synced_at) return true;
      const syncedTime = new Date(s.providers_synced_at).getTime();
      return isNaN(syncedTime) || nowMs - syncedTime > FOURTEEN_DAYS_MS;
    });

    if (!needsSync) return;

    let cancelled = false;
    const timer = window.setTimeout(() => {
      if (cancelled || syncInFlightRef.current || syncBatchesCountRef.current >= MAX_BATCHES_PER_MOUNT) {
        return;
      }
      syncInFlightRef.current = true;
      syncBatchesCountRef.current += 1;

      api
        .post<SyncSeriesProvidersResponse>('/trackers/series/sync-providers', {})
        .then((res) => {
          if (cancelled || !res) return;
          const updatedItems = res.updated_items;
          if (updatedItems && Object.keys(updatedItems).length > 0) {
            queryClient.setQueryData<SeriesSummary[]>(SERIES_SUMMARY_KEY, (old) => {
              if (!old) return old;
              let changed = false;
              const next = old.map((item) => {
                const patch = updatedItems[String(item.tmdb_id)];
                if (!patch) return item;
                changed = true;
                return {
                  ...item,
                  watch_providers: patch.watch_providers,
                  providers_synced_at: patch.providers_synced_at,
                };
              });
              return changed ? next : old;
            });
          } else if (res.synced_count > 0) {
            // Fallback sicuro per deploy sfalsati (backend precedente senza updated_items)
            void queryClient.invalidateQueries({ queryKey: SERIES_SUMMARY_KEY });
          } else {
            setSessionCooldown();
          }
        })
        .catch(() => {
          setSessionCooldown();
        })
        .finally(() => {
          syncInFlightRef.current = false;
        });
    }, INITIAL_DELAY_MS);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [series, queryClient]);
};
