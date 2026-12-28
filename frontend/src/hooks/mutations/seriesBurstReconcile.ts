// src/hooks/mutations/seriesBurstReconcile.ts
import type { InfiniteData, QueryClient } from '@tanstack/react-query';
import type {
  DiaryEpisodeCard,
  DiaryHistoryItem,
  DiaryHistoryPage,
  SeriesSummary,
  TMDBSeries,
  UpcomingEpisode,
  UserEpisodeLog,
} from '@/types/trackers';
import { seriesKeys } from '@/hooks/queries/seriesKeys';
import { evictPersistedSeriesDetails } from '@/offline/indexedDbPersister';
import {
  clearAllInterruptedSeriesBurstsPersistent,
  readInterruptedSeriesBurstsPersistent,
} from './seriesEpisodeQueue';
import { patchSummaryAndDiaryWithDetail } from './seriesCachePatchHelpers';

export interface SurgicalRollbackContext {
  seriesTmdbId: number | undefined;
  episodeId: number | undefined;
  kind: 'watch' | 'unwatch';
  tempLogId: number | null;
  removedEpisodeLog: UserEpisodeLog | null;
  removedHistoryItem: DiaryHistoryItem | null;
  previousUpcomingWatched: boolean | undefined;
}

/**
 * Riporta indietro SOLO la spunta dell'episodio fallito dentro un burst multiplo,
 * preservando intatte tutte le altre spunte riuscite o ancora in coda sulla stessa serie.
 */
export function surgicallyRollbackSingleEpisodeCache(
  queryClient: QueryClient,
  context: SurgicalRollbackContext
): void {
  const {
    seriesTmdbId,
    episodeId,
    kind,
    tempLogId,
    removedEpisodeLog,
    removedHistoryItem,
    previousUpcomingWatched,
  } = context;
  const nowIso = new Date().toISOString();

  let revertedIsWatched: boolean | null = null;
  let updatedDetail: TMDBSeries | null = null;

  if (seriesTmdbId && episodeId !== undefined) {
    const currentDetail = queryClient.getQueryData<TMDBSeries | null>(seriesKeys.detail(seriesTmdbId));
    if (currentDetail?.episodes) {
      const nextEpisodes = currentDetail.episodes.map((ep) => {
        if (ep.id !== episodeId) return ep;
        let nextLogs = [...(ep.logs || [])];
        let nextCount = ep.watch_count || 0;

        if (kind === 'watch') {
          if (tempLogId !== null) {
            const beforeLen = nextLogs.length;
            nextLogs = nextLogs.filter((l) => l.id !== tempLogId);
            if (nextLogs.length < beforeLen || nextCount > 0) {
              nextCount = Math.max(0, nextCount - 1);
            }
          } else {
            nextCount = Math.max(0, nextCount - 1);
          }
        } else {
          if (removedEpisodeLog && !nextLogs.some((l) => l.id === removedEpisodeLog.id)) {
            nextLogs = [removedEpisodeLog, ...nextLogs];
          }
          nextCount += 1;
        }

        revertedIsWatched = nextCount > 0;
        return {
          ...ep,
          watch_count: nextCount,
          is_watched: nextCount > 0,
          logs: nextLogs,
        };
      });

      updatedDetail = { ...currentDetail, episodes: nextEpisodes };
      queryClient.setQueryData<TMDBSeries | null>(seriesKeys.detail(seriesTmdbId), updatedDetail);
    }

    const currentSummary = queryClient.getQueryData<SeriesSummary[]>(seriesKeys.summary());
    const summaryRow = currentSummary?.find((s) => s.tmdb_id === seriesTmdbId);
    const currentDiaryNext = queryClient.getQueryData<DiaryEpisodeCard[]>(seriesKeys.diaryNext());

    if (updatedDetail?.episodes && summaryRow) {
      patchSummaryAndDiaryWithDetail({
        queryClient,
        seriesTmdbId,
        summaryRow,
        updatedDetail,
        previousDiaryNext: currentDiaryNext,
        nowIso,
      });
    } else {
      const inverseDelta = kind === 'watch' ? -1 : 1;
      queryClient.setQueryData<SeriesSummary[]>(seriesKeys.summary(), (old) =>
        old?.map((s) => {
          if (s.tmdb_id !== seriesTmdbId) return s;
          const nextWatched = Math.max(
            0,
            Math.min(s.episodes_total, s.episodes_watched + inverseDelta)
          );
          const nextStatus =
            s.status === 'dropped'
              ? 'dropped'
              : nextWatched === 0
              ? 'to_watch'
              : s.episodes_aired > 0 && nextWatched >= s.episodes_aired
              ? 'watched'
              : 'watching';
          return {
            ...s,
            status: nextStatus,
            episodes_watched: nextWatched,
          };
        })
      );
    }
  }

  // Rimuove solo il log ottimistico fallito dallo storico (o ripristina quello rimosso se unwatch fallito)
  if (kind === 'watch' && tempLogId !== null) {
    queryClient.setQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory(), (old) => {
      if (!old) return old;
      return {
        pageParams: old.pageParams,
        pages: old.pages.map((page) => ({
          ...page,
          items: page.items.filter((it) => it.log_id !== tempLogId),
        })),
      };
    });
  } else if (kind === 'unwatch' && removedHistoryItem) {
    queryClient.setQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory(), (old) => {
      if (!old || old.pages.length === 0) return old;
      const alreadyThere = old.pages.some((p) =>
        p.items.some((it) => it.log_id === removedHistoryItem.log_id)
      );
      if (alreadyThere) return old;
      return {
        pageParams: old.pageParams,
        pages: [
          { ...old.pages[0], items: [...old.pages[0].items, removedHistoryItem] },
          ...old.pages.slice(1),
        ],
      };
    });
  }

  if (episodeId !== undefined) {
    const targetWatched =
      revertedIsWatched !== null
        ? revertedIsWatched
        : previousUpcomingWatched !== undefined
        ? previousUpcomingWatched
        : kind !== 'watch';
    queryClient.setQueriesData<UpcomingEpisode[]>({ queryKey: ['trackers', 'upcoming'] }, (old) =>
      old?.map((u) => (u.episode_id === episodeId ? { ...u, is_watched: targetWatched } : u))
    );
  }
}

/**
 * Unico riallineamento finale al termine della coda della serie (zero `resetQueries` su `diaryHistory`,
 * cosi' la lista dello storico non smonta mai il DOM e non salta la posizione di scorrimento).
 */
export function reconcileSeriesOnceAfterBurst(
  queryClient: QueryClient,
  seriesTmdbId: number | undefined
): void {
  void queryClient.invalidateQueries({ queryKey: seriesKeys.summary() });
  void queryClient.invalidateQueries({ queryKey: seriesKeys.diaryNext() });
  void queryClient.invalidateQueries({
    queryKey: seriesKeys.diaryHistory(),
    refetchType: 'active',
  });
  void queryClient.invalidateQueries({
    queryKey: ['trackers', 'upcoming'],
    refetchType: 'active',
  });
  if (seriesTmdbId && queryClient.getQueryState(seriesKeys.detail(seriesTmdbId)) !== undefined) {
    void queryClient.invalidateQueries({
      queryKey: seriesKeys.detail(seriesTmdbId),
      refetchType: 'active',
    });
  }
  if (seriesTmdbId && seriesTmdbId > 0) {
    void evictPersistedSeriesDetails({ seriesTmdbIds: [seriesTmdbId] });
  }
  void queryClient.invalidateQueries({ queryKey: seriesKeys.stats(), refetchType: 'none' });
  void queryClient.invalidateQueries({ queryKey: seriesKeys.fullStatsAll(), refetchType: 'none' });
  void queryClient.invalidateQueries({
    queryKey: seriesKeys.watchCalendarAll(),
    refetchType: 'none',
  });
}

export async function resetAndInvalidateSeriesBulk(
  queryClient: QueryClient,
  seriesTmdbIds?: number | ReadonlyArray<number>,
  episodeIds?: ReadonlyArray<number>
): Promise<void> {
  // Usa invalidateQueries (mai resetQueries) su diaryHistory per preservare DOM e posizione scroll
  void queryClient.invalidateQueries({
    queryKey: seriesKeys.diaryHistory(),
    refetchType: 'active',
  });
  void queryClient.invalidateQueries({ queryKey: seriesKeys.summary() });
  void queryClient.invalidateQueries({ queryKey: seriesKeys.diaryNext() });
  void queryClient.invalidateQueries({ queryKey: seriesKeys.stats(), refetchType: 'none' });
  void queryClient.invalidateQueries({ queryKey: seriesKeys.fullStatsAll(), refetchType: 'none' });
  void queryClient.invalidateQueries({
    queryKey: seriesKeys.watchCalendarAll(),
    refetchType: 'none',
  });
  void queryClient.invalidateQueries({
    queryKey: ['trackers', 'upcoming'],
    refetchType: 'active',
  });

  const resolvedTmdbIds = new Set<number>();
  if (typeof seriesTmdbIds === 'number' && seriesTmdbIds > 0) {
    resolvedTmdbIds.add(seriesTmdbIds);
  } else if (Array.isArray(seriesTmdbIds)) {
    for (const id of seriesTmdbIds) {
      if (typeof id === 'number' && id > 0) resolvedTmdbIds.add(id);
    }
  }

  if (episodeIds && episodeIds.length > 0) {
    const epIdSet = new Set<number>(episodeIds);
    const cachedDetails = queryClient.getQueriesData<TMDBSeries | null>({
      queryKey: seriesKeys.detailsRoot,
    });
    for (const [, detail] of cachedDetails) {
      if (!detail) continue;
      const matchesEp = detail.episodes?.some(
        (ep) => epIdSet.has(ep.id) || ep.logs?.some((l) => l.id < 0)
      );
      if (matchesEp) resolvedTmdbIds.add(detail.tmdb_id);
    }
  }

  if (resolvedTmdbIds.size > 0) {
    for (const id of resolvedTmdbIds) {
      void queryClient.invalidateQueries({
        queryKey: seriesKeys.detail(id),
        refetchType: 'active',
      });
    }
    await evictPersistedSeriesDetails({
      seriesTmdbIds: Array.from(resolvedTmdbIds),
      episodeIds,
    });
  } else {
    void queryClient.invalidateQueries({
      queryKey: seriesKeys.detailsRoot,
      refetchType: 'active',
    });
    await evictPersistedSeriesDetails(
      episodeIds && episodeIds.length > 0 ? { episodeIds } : undefined
    );
  }
}

/**
 * Riallinea una sola volta all'avvio le serie interrotte da una chiusura forzata dell'app
 * avvenuta a meta' di una raffica di spunte (`vita_series_pending_reconcile_v1`).
 */
export async function reconcileInterruptedSeriesBurstsOnStartup(
  queryClient: QueryClient
): Promise<number[]> {
  const interruptedIds = readInterruptedSeriesBurstsPersistent();
  if (interruptedIds.length === 0) return [];
  clearAllInterruptedSeriesBurstsPersistent();
  await resetAndInvalidateSeriesBulk(queryClient, interruptedIds);
  return interruptedIds;
}
