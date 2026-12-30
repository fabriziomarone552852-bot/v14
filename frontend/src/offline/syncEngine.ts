// src/offline/syncEngine.ts
import type { QueryClient } from '@tanstack/react-query';
import axios from 'axios';
import { getApiBaseUrl } from '@/api/client';
import { useOutboxStore } from './outboxStore';
import { useNetworkStore } from './networkManager';
import type { OutboxItem } from './types';
import { invalidateAllViews } from '@/utils/queryCacheUtils';
import { resetAndInvalidateSeriesBulk } from '@/hooks/mutations/seriesCacheUpdates';
import { resetAndInvalidateMoviesBulk } from '@/hooks/mutations/movieCacheUpdates';
import { resetAndInvalidateBooksBulk } from '@/hooks/mutations/bookCacheUpdates';
import { useBookSyncConflictStore } from './bookSyncConflictStore';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import {
  isStaleProgressConflictDetail,
  type BookProgressUpdateRequest,
  type BookStaleProgressConflictDetail,
} from '@/types/bookMutations';

export interface OfflineSyncRejectionDetail {
  id: string;
  url: string;
  method: string;
  status: number;
  message: string;
}

let isSyncing = false;
let queryClientRef: QueryClient | null = null;

export function registerQueryClientForSync(qc: QueryClient) {
  queryClientRef = qc;
}

function extractTouchedSeriesTargets(item: OutboxItem): {
  seriesTmdbId?: number;
  episodeId?: number;
  movieTmdbId?: number;
  bookWorkId?: number;
} {
  const seriesMatch = item.url.match(/\/trackers\/series\/(\d+)/);
  const episodeMatch = item.url.match(/\/trackers\/episodes\/(\d+)/);
  const movieMatch = item.url.match(/\/trackers\/movies\/(\d+)/);
  const bookMatch = item.url.match(/\/trackers\/books\/(\d+)/);
  let seriesTmdbId = seriesMatch ? Number(seriesMatch[1]) : undefined;
  let episodeId = episodeMatch ? Number(episodeMatch[1]) : undefined;
  let movieTmdbId = movieMatch ? Number(movieMatch[1]) : undefined;
  let bookWorkId = bookMatch ? Number(bookMatch[1]) : undefined;

  if (typeof item.data === 'object' && item.data !== null) {
    const payload = item.data as {
      series_tmdb_id?: unknown;
      movie_tmdb_id?: unknown;
      tmdb_id?: unknown;
      episode_id?: unknown;
      work_id?: unknown;
      existing_work_id?: unknown;
    };
    if (!seriesTmdbId && typeof payload.series_tmdb_id === 'number') {
      seriesTmdbId = payload.series_tmdb_id;
    }
    if (!seriesTmdbId && item.url.includes('/trackers/series') && typeof payload.tmdb_id === 'number') {
      seriesTmdbId = payload.tmdb_id;
    }
    if (!movieTmdbId && typeof payload.movie_tmdb_id === 'number') {
      movieTmdbId = payload.movie_tmdb_id;
    }
    if (!movieTmdbId && item.url.includes('/trackers/movies') && typeof payload.tmdb_id === 'number') {
      movieTmdbId = payload.tmdb_id;
    }
    if (!episodeId && typeof payload.episode_id === 'number') {
      episodeId = payload.episode_id;
    }
    if (!bookWorkId && typeof payload.work_id === 'number') {
      bookWorkId = payload.work_id;
    }
    if (!bookWorkId && typeof payload.existing_work_id === 'number') {
      bookWorkId = payload.existing_work_id;
    }
  }

  return { seriesTmdbId, episodeId, movieTmdbId, bookWorkId };
}

/**
 * Esegue lo svuotamento sequenziale (FIFO) della coda delle mutazioni accumulate offline
 */
export async function processOutboxQueue(customQueryClient?: QueryClient): Promise<{
  processed: number;
  succeeded: number;
  failed: number;
}> {
  if (isSyncing) {
    return { processed: 0, succeeded: 0, failed: 0 };
  }

  const outboxStore = useOutboxStore.getState();
  const networkStore = useNetworkStore.getState();
  const qc = customQueryClient || queryClientRef;

  if (!outboxStore.isInitialized) {
    await outboxStore.init();
  }

  const initialPending = outboxStore.items.filter(
    (item) => !item.supersededByBulkId && (item.status === 'pending' || item.status === 'failed')
  );

  networkStore.setPendingCount(initialPending.length);

  if (initialPending.length === 0) {
    networkStore.setSyncState('idle');
    return { processed: 0, succeeded: 0, failed: 0 };
  }

  const isReachable = await networkStore.checkReachability();
  if (!isReachable) {
    networkStore.setSyncState('offline');
    return { processed: 0, succeeded: 0, failed: 0 };
  }

  isSyncing = true;
  networkStore.setSyncState('syncing');

  let processed = 0;
  let succeeded = 0;
  let failed = 0;
  const rejectedItems: OfflineSyncRejectionDetail[] = [];

  const baseUrl = getApiBaseUrl();
  const token =
    typeof localStorage !== 'undefined' ? localStorage.getItem('token') : null;

  let touchedTrackers = false;
  let touchedBooks = false;
  let authExpired = false;
  const touchedSeriesTmdbIds = new Set<number>();
  const touchedEpisodeIds = new Set<number>();
  const touchedMovieTmdbIds = new Set<number>();
  const touchedBookWorkIds = new Set<number>();

  const attemptedIds = new Set<string>();

  while (true) {
    const item = useOutboxStore
      .getState()
      .items.find(
        (cand) =>
          !cand.supersededByBulkId &&
          !attemptedIds.has(cand.id) &&
          (cand.status === 'pending' || cand.status === 'failed')
      );
    if (!item) break;
    attemptedIds.add(item.id);
    const isBulkDelete = item.url.includes('/shopping/items/bulk-delete');

    await outboxStore.updateItem(item.id, { status: 'syncing' });

    try {
      const fullUrl = item.url.startsWith('http') ? item.url : `${baseUrl}${item.url}`;
      const headers: Record<string, string> = {
        'Content-Type': 'application/json',
        ...(item.headers || {}),
      };
      if (token) {
        headers.Authorization = `Bearer ${token}`;
      }

      await axios({
        url: fullUrl,
        method: item.method,
        data: item.data,
        headers,
        timeout: 15000,
      });

      if (isBulkDelete) {
        await outboxStore.commitSupersededByBulkId(item.id);
      } else {
        await outboxStore.dequeue(item.id);
      }
      succeeded++;
      processed++;
      if (item.url.includes('/trackers/')) {
        touchedTrackers = true;
        const { seriesTmdbId, episodeId, movieTmdbId, bookWorkId } = extractTouchedSeriesTargets(item);
        if (seriesTmdbId && seriesTmdbId > 0) touchedSeriesTmdbIds.add(seriesTmdbId);
        if (episodeId && episodeId > 0) touchedEpisodeIds.add(episodeId);
        if (movieTmdbId && movieTmdbId > 0) touchedMovieTmdbIds.add(movieTmdbId);
        if (item.url.includes('/trackers/books')) {
          touchedBooks = true;
          if (bookWorkId && bookWorkId > 0) touchedBookWorkIds.add(bookWorkId);
        }
      } else if (qc) {
        // Per i Trackers (spunte in raffica offline) rimandiamo l'unico riallineamento alla fine del loop
        // per evitare ricaricamenti intermedi durante lo svuotamento della coda.
        if (item.queryKeysToInvalidate && item.queryKeysToInvalidate.length > 0) {
          for (const key of item.queryKeysToInvalidate) {
            void qc.invalidateQueries({ queryKey: [key] });
          }
        } else {
          invalidateAllViews(qc);
        }
      }
    } catch (err: unknown) {
      processed++;
      const isAxiosError = axios.isAxiosError(err);
      const isNetworkIssue =
        !err ||
        (isAxiosError &&
          (!err.response || err.code === 'ERR_NETWORK' || err.code === 'ECONNABORTED'));

      if (isNetworkIssue) {
        await outboxStore.updateItem(item.id, {
          status: 'pending',
          retryCount: item.retryCount + 1,
          errorMessage: 'Connessione interrotta durante la sincronizzazione',
        });
        networkStore.setServerReachable(false);
        networkStore.setSyncState('offline');
        break;
      } else {
        failed++;
        const status = isAxiosError && err.response ? err.response.status : 0;
        const rawDetail =
          isAxiosError &&
          err.response?.data &&
          typeof err.response.data === 'object' &&
          'detail' in err.response.data
            ? (err.response.data as { detail: unknown }).detail
            : undefined;
        const errMsg =
          typeof rawDetail === 'string'
            ? rawDetail
            : rawDetail &&
                typeof rawDetail === 'object' &&
                'message' in rawDetail &&
                typeof (rawDetail as { message?: unknown }).message === 'string'
              ? String((rawDetail as { message: string }).message)
              : 'Errore durante la richiesta';

        // 401 Sessione scaduta: NON cancellare le azioni offline in coda!
        // Rimetti in stato pending, notifica l'utente di riaccedere e ferma il loop.
        if (status === 401) {
          authExpired = true;
          await outboxStore.updateItem(item.id, {
            status: 'pending',
            errorMessage: 'Sessione scaduta: accedi di nuovo per sincronizzare.',
          });
          showTrackerToast(
            'Sessione scaduta: accedi di nuovo per inviare le modifiche salvate offline.',
            'warning',
            5000
          );
          if (typeof window !== 'undefined') {
            window.dispatchEvent(new Event('offline-sync-auth-expired'));
          }
          break;
        }

        // 409 STALE_PROGRESS_CONFLICT (Libri multi-dispositivo):
        // Rimuovi dalla coda per evitare retry infiniti e registra la scelta per l'utente.
        if (status === 409 && isStaleProgressConflictDetail(rawDetail)) {
          await outboxStore.dequeue(item.id);
          const conflictDetail: BookStaleProgressConflictDetail = rawDetail;
          const origPayload =
            item.data && typeof item.data === 'object'
              ? (item.data as BookProgressUpdateRequest)
              : { unit: conflictDetail.client_unit, value: conflictDetail.client_value };
          useBookSyncConflictStore.getState().addConflict({
            id: item.id,
            workId: conflictDetail.work_id,
            conflict: conflictDetail,
            originalPayload: origPayload,
          });
          touchedTrackers = true;
          touchedBooks = true;
          touchedBookWorkIds.add(conflictDetail.work_id);
          showTrackerToast(conflictDetail.message, 'warning', 5000);
          if (typeof window !== 'undefined') {
            window.dispatchEvent(
              new CustomEvent<BookStaleProgressConflictDetail>('offline-book-progress-conflict', {
                detail: conflictDetail,
              })
            );
          }
          continue;
        }

        const isInventoryBatchUrl = /\/shopping\/inventory-batches\//.test(item.url);
        const hasNegativeTempIdInUrl =
          !isInventoryBatchUrl && /\/-\d+(?:[/?#]|$)/.test(item.url);
        if ((status >= 400 && status < 500) || (hasNegativeTempIdInUrl && status >= 500)) {
          console.warn(
            `[SyncEngine] Richiesta irrecuperabile (${status}: ${errMsg}). Rimuovo dalla coda per evitare loop.`
          );
          if (isBulkDelete) {
            await outboxStore.restoreSupersededByBulkId(item.id);
          } else {
            await outboxStore.dequeue(item.id);
          }
          if (status >= 400 && status < 500) {
            const detail: OfflineSyncRejectionDetail = {
              id: item.id,
              url: item.url,
              method: item.method,
              status,
              message: errMsg,
            };
            rejectedItems.push(detail);
            const toastText =
              status === 403
                ? `Operazione non consentita: ${errMsg}`
                : errMsg;
            showTrackerToast(toastText, 'warning', 4500);
            if (typeof window !== 'undefined') {
              window.dispatchEvent(
                new CustomEvent<OfflineSyncRejectionDetail>('offline-sync-rejected', {
                  detail,
                })
              );
            }
          }
        } else {
          await outboxStore.updateItem(item.id, {
            status: 'failed',
            retryCount: item.retryCount + 1,
            errorMessage: errMsg,
          });
        }
      }
    }
  }

  isSyncing = false;
  const remainingPending = useOutboxStore
    .getState()
    .items.filter(
      (i) => !i.supersededByBulkId && (i.status === 'pending' || i.status === 'failed')
    );
  networkStore.setPendingCount(remainingPending.length);

  if (succeeded > 0 || rejectedItems.length > 0) {
    if (succeeded > 0) {
      networkStore.setLastSyncedAt(Date.now());
    }
    if (qc) {
      invalidateAllViews(qc);
      if (touchedTrackers) {
        await resetAndInvalidateSeriesBulk(
          qc,
          Array.from(touchedSeriesTmdbIds),
          Array.from(touchedEpisodeIds)
        );
        await resetAndInvalidateMoviesBulk(qc, Array.from(touchedMovieTmdbIds));
        if (touchedBooks || touchedBookWorkIds.size > 0) {
          await resetAndInvalidateBooksBulk(qc, Array.from(touchedBookWorkIds));
        }
      }
    }
    if (succeeded > 0 && typeof window !== 'undefined') {
      window.dispatchEvent(
        new CustomEvent('offline-sync-completed', {
          detail: { succeeded, failed, total: processed, rejected: rejectedItems.length },
        })
      );
    }
  }

  if (authExpired) {
    networkStore.setSyncState(
      'error',
      'Sessione scaduta: accedi di nuovo per sincronizzare le modifiche in attesa'
    );
  } else if (remainingPending.length > 0) {
    const hasOnlyFailed = remainingPending.every((i) => i.status === 'failed');
    networkStore.setSyncState(
      hasOnlyFailed ? 'error' : 'idle',
      hasOnlyFailed ? 'Alcune modifiche non sono state sincronizzate' : null
    );
  } else {
    networkStore.setSyncState('idle');
  }

  return { processed, succeeded, failed };
}
