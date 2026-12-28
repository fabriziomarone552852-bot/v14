// src/hooks/mutations/seriesCacheUpdates.ts
import type { InfiniteData, QueryClient } from '@tanstack/react-query';
import type {
  DiaryEpisodeCard,
  DiaryEpisodeLite,
  DiaryHistoryItem,
  DiaryHistoryPage,
  DiarySeriesLite,
  EpisodeMutationResponse,
  SeriesSummary,
  TMDBSeries,
  UpcomingEpisode,
  UserEpisodeLog,
} from '@/types/trackers';
import { seriesKeys } from '@/hooks/queries/seriesKeys';
import {
  completeSeriesPendingOnError,
  completeSeriesPendingOnSuccess,
  countPendingEpisodeMutationsForSeries,
  enqueueSeriesEpisodeRequest,
  EPISODE_WATCH_MUTATION_KEY,
  hasSeriesRequestQueueEntry,
  incrementSeriesPending,
} from './seriesEpisodeQueue';
import {
  buildDiarySeriesFromSummary,
  nextTempLogId,
  normalizeWatchedAtIso,
  patchDetailCacheOptimistically,
  patchSummaryAndDiaryWithDetail,
  reconcileDiaryHistoryPages,
  resolveSeriesTmdbIdFromCaches,
} from './seriesCachePatchHelpers';
import {
  applyCanonicalDetailAndSummary,
  patchDiaryHistoryOptimistically,
  patchSummaryAndDiaryFallbackOptimistically,
  patchUpcomingOptimistically,
} from './seriesOptimisticHelpers';
import {
  reconcileInterruptedSeriesBurstsOnStartup,
  reconcileSeriesOnceAfterBurst,
  resetAndInvalidateSeriesBulk,
  surgicallyRollbackSingleEpisodeCache,
} from './seriesBurstReconcile';

export {
  countPendingEpisodeMutationsForSeries,
  enqueueSeriesEpisodeRequest,
  EPISODE_WATCH_MUTATION_KEY,
  hasSeriesRequestQueueEntry,
  reconcileInterruptedSeriesBurstsOnStartup,
  reconcileSeriesOnceAfterBurst,
  resetAndInvalidateSeriesBulk,
  resolveSeriesTmdbIdFromCaches,
};

export interface EpisodeWatchDelta {
  episode_id: number;
  watched: boolean;
  is_historic?: boolean;
  seriesTmdbId?: number;
}

export interface EpisodeOptimisticAction {
  seriesTmdbId?: number;
  episodeId?: number;
  logId?: number;
  kind: 'watch' | 'unwatch';
  watchedAt?: string | null;
  isHistoric?: boolean;
  rating?: number | null;
  notes?: string | null;
  reviewVisibility?: string;
  viewingPlatformName?: string | null;
  requiresFinalReconcile?: boolean;
}

export interface SeriesEpisodeMutationContext {
  seriesTmdbId: number | undefined;
  episodeId: number | undefined;
  kind: 'watch' | 'unwatch';
  tempLogId: number | null;
  removedLogIdHint: number | null;
  removedEpisodeLog: UserEpisodeLog | null;
  removedHistoryItem: DiaryHistoryItem | null;
  previousUpcomingWatched: boolean | undefined;
  previousSummary: SeriesSummary[] | undefined;
  previousDetail: TMDBSeries | null | undefined;
  previousDiaryNext: DiaryEpisodeCard[] | undefined;
  previousDiaryHistory: InfiniteData<DiaryHistoryPage> | undefined;
  previousUpcoming: [readonly unknown[], UpcomingEpisode[] | undefined][];
  trackedInSeriesCounter: boolean;
}

export function beginSeriesEpisodeMutation(
  queryClient: QueryClient,
  action: EpisodeOptimisticAction
): SeriesEpisodeMutationContext {
  const seriesTmdbId = resolveSeriesTmdbIdFromCaches(queryClient, {
    seriesTmdbId: action.seriesTmdbId,
    episodeId: action.episodeId,
    logId: action.logId,
  });
  const nowIso = new Date().toISOString();

  void queryClient.cancelQueries({ queryKey: seriesKeys.summary(), exact: true });
  void queryClient.cancelQueries({ queryKey: seriesKeys.diaryNext(), exact: true });
  void queryClient.cancelQueries({ queryKey: seriesKeys.diaryHistory(), exact: true });
  if (seriesTmdbId) {
    void queryClient.cancelQueries({ queryKey: seriesKeys.detail(seriesTmdbId), exact: true });
  }

  const previousSummary = queryClient.getQueryData<SeriesSummary[]>(seriesKeys.summary());
  const previousDetail = seriesTmdbId
    ? queryClient.getQueryData<TMDBSeries | null>(seriesKeys.detail(seriesTmdbId))
    : undefined;
  const previousDiaryNext = queryClient.getQueryData<DiaryEpisodeCard[]>(seriesKeys.diaryNext());
  const previousDiaryHistory = queryClient.getQueryData<InfiniteData<DiaryHistoryPage>>(
    seriesKeys.diaryHistory()
  );
  const previousUpcoming = queryClient.getQueriesData<UpcomingEpisode[]>({
    queryKey: ['trackers', 'upcoming'],
  });

  const watchedAtIso = normalizeWatchedAtIso(action.watchedAt, action.isHistoric, nowIso);
  const tempLogId = action.kind === 'watch' ? nextTempLogId() : null;
  let removedLogIdHint: number | null = action.logId ?? null;
  let removedEpisodeLog: UserEpisodeLog | null = null;
  let resolvedEpisodeId: number | undefined = action.episodeId;
  let targetEpisodeLite: DiaryEpisodeLite | null = null;
  let targetSeriesLite: DiarySeriesLite | null = null;

  const summaryRow = seriesTmdbId
    ? previousSummary?.find((s) => s.tmdb_id === seriesTmdbId)
    : undefined;
  if (summaryRow) {
    targetSeriesLite = buildDiarySeriesFromSummary(summaryRow);
  }

  let updatedDetail: TMDBSeries | null | undefined = previousDetail;
  if (seriesTmdbId && previousDetail?.episodes) {
    const patched = patchDetailCacheOptimistically({
      queryClient,
      seriesTmdbId,
      previousDetail,
      action,
      tempLogId,
      watchedAtIso,
      nowIso,
    });
    updatedDetail = patched.updatedDetail;
    targetEpisodeLite = patched.targetEpisodeLite;
    removedLogIdHint = patched.removedLogIdHint;
    removedEpisodeLog = patched.removedEpisodeLog;
    resolvedEpisodeId = patched.resolvedEpisodeId ?? resolvedEpisodeId;
  }

  if (!targetEpisodeLite && previousDiaryNext && resolvedEpisodeId) {
    const card = previousDiaryNext.find((c) => c.episode.id === resolvedEpisodeId);
    if (card) {
      targetSeriesLite = targetSeriesLite ?? card.series;
      const nextWc =
        action.kind === 'watch'
          ? (card.episode.watch_count || 0) + 1
          : Math.max(0, (card.episode.watch_count || 1) - 1);
      targetEpisodeLite = { ...card.episode, watch_count: nextWc, is_watched: nextWc > 0 };
    }
  }

  let removedHistoryItem: DiaryHistoryItem | null = null;
  if (previousDiaryHistory) {
    for (const p of previousDiaryHistory.pages) {
      const hit = p.items.find(
        (it) =>
          (action.logId !== undefined && it.log_id === action.logId) ||
          (removedLogIdHint !== null && it.log_id === removedLogIdHint) ||
          (resolvedEpisodeId !== undefined && it.episode.id === resolvedEpisodeId)
      );
      if (hit) {
        if (action.kind === 'unwatch' && removedHistoryItem === null) {
          removedHistoryItem = hit;
          if (removedLogIdHint === null) removedLogIdHint = hit.log_id;
          if (resolvedEpisodeId === undefined) resolvedEpisodeId = hit.episode.id;
        }
        if (!targetEpisodeLite) {
          targetSeriesLite = targetSeriesLite ?? hit.series;
          const nextWc =
            action.kind === 'watch'
              ? (hit.episode.watch_count || 0) + 1
              : Math.max(0, (hit.episode.watch_count || 1) - 1);
          targetEpisodeLite = { ...hit.episode, watch_count: nextWc, is_watched: nextWc > 0 };
        }
        break;
      }
    }
  }

  const trackedInSeriesCounter = incrementSeriesPending(
    queryClient,
    seriesTmdbId,
    resolvedEpisodeId !== undefined ? [resolvedEpisodeId] : undefined,
    { requiresFinalReconcile: action.requiresFinalReconcile }
  );

  if (seriesTmdbId) {
    if (updatedDetail?.episodes && summaryRow) {
      patchSummaryAndDiaryWithDetail({
        queryClient,
        seriesTmdbId,
        summaryRow,
        updatedDetail,
        previousDiaryNext,
        nowIso,
      });
    } else {
      patchSummaryAndDiaryFallbackOptimistically({
        queryClient,
        seriesTmdbId,
        resolvedEpisodeId,
        kind: action.kind,
        watchedAtIso,
        nowIso,
        previousDiaryNext,
      });
    }
  }

  patchDiaryHistoryOptimistically({
    queryClient,
    previousDiaryHistory,
    kind: action.kind,
    tempLogId,
    removedLogIdHint,
    watchedAtIso,
    rating: action.rating,
    notes: action.notes,
    targetSeriesLite,
    targetEpisodeLite,
  });

  const previousUpcomingWatched = patchUpcomingOptimistically({
    queryClient,
    previousUpcoming,
    resolvedEpisodeId,
    targetEpisodeLite,
    kind: action.kind,
  });

  return {
    seriesTmdbId,
    episodeId: resolvedEpisodeId,
    kind: action.kind,
    tempLogId,
    removedLogIdHint,
    removedEpisodeLog,
    removedHistoryItem,
    previousUpcomingWatched,
    previousSummary,
    previousDetail,
    previousDiaryNext,
    previousDiaryHistory,
    previousUpcoming,
    trackedInSeriesCounter,
  };
}

export function applyCanonicalEpisodeMutationSuccess(
  queryClient: QueryClient,
  context: SeriesEpisodeMutationContext | undefined,
  response: EpisodeMutationResponse | null | undefined,
  options?: { requiresFinalReconcile?: boolean }
): void {
  const seriesTmdbId = response?.series_tmdb_id ?? context?.seriesTmdbId;
  const targetEpisodeId = response?.id ?? context?.episodeId;
  const isOfflineQueued = Boolean(response?._offlineQueued);
  const hasValidCanonicalResponse = Boolean(response && !isOfflineQueued);

  const { remainingPending, episodePendingAfter, shouldRefetchAfterDirtyDrain } =
    completeSeriesPendingOnSuccess(
      queryClient,
      seriesTmdbId,
      Boolean(context?.trackedInSeriesCounter),
      hasValidCanonicalResponse,
      targetEpisodeId !== undefined ? [targetEpisodeId] : undefined,
      {
        requiresFinalReconcile: options?.requiresFinalReconcile,
        isOfflineQueued,
      }
    );

  if (response && !isOfflineQueued) {
    applyCanonicalDetailAndSummary({
      queryClient,
      seriesTmdbId,
      response,
      episodePendingAfter,
      remainingPending,
    });

    if (episodePendingAfter === 0 || context?.tempLogId !== null) {
      queryClient.setQueryData<InfiniteData<DiaryHistoryPage>>(
        seriesKeys.diaryHistory(),
        (old) => reconcileDiaryHistoryPages(old, context?.tempLogId ?? null, response)
      );
    }
  }

  // UNO e UN SOLO ricaricamento finale solo allo svuotamento completo della coda della serie
  if (shouldRefetchAfterDirtyDrain) {
    reconcileSeriesOnceAfterBurst(queryClient, seriesTmdbId);
    return;
  }

  if (remainingPending === 0 && hasValidCanonicalResponse) {
    void queryClient.invalidateQueries({ queryKey: seriesKeys.stats(), refetchType: 'none' });
    void queryClient.invalidateQueries({ queryKey: seriesKeys.fullStatsAll(), refetchType: 'none' });
    void queryClient.invalidateQueries({
      queryKey: seriesKeys.watchCalendarAll(),
      refetchType: 'none',
    });
  }
}

export function rollbackSeriesEpisodeMutation(
  queryClient: QueryClient,
  context: SeriesEpisodeMutationContext | undefined
): void {
  if (!context) return;
  const {
    shouldRestoreSnapshot,
    shouldSurgicalRollbackEpisode,
    shouldRefetchOnDrain,
  } = completeSeriesPendingOnError(
    queryClient,
    context.seriesTmdbId,
    context.trackedInSeriesCounter,
    context.episodeId !== undefined ? [context.episodeId] : undefined
  );

  if (shouldRestoreSnapshot) {
    if (context.previousSummary !== undefined) {
      queryClient.setQueryData(seriesKeys.summary(), context.previousSummary);
    }
    if (context.seriesTmdbId && context.previousDetail !== undefined) {
      queryClient.setQueryData(seriesKeys.detail(context.seriesTmdbId), context.previousDetail);
    }
    if (context.previousDiaryNext !== undefined) {
      queryClient.setQueryData(seriesKeys.diaryNext(), context.previousDiaryNext);
    }
    if (context.previousDiaryHistory !== undefined) {
      queryClient.setQueryData(seriesKeys.diaryHistory(), context.previousDiaryHistory);
    }
    for (const [key, data] of context.previousUpcoming) {
      queryClient.setQueryData(key, data);
    }
    return;
  }

  if (shouldSurgicalRollbackEpisode) {
    surgicallyRollbackSingleEpisodeCache(queryClient, context);
  }

  if (shouldRefetchOnDrain) {
    reconcileSeriesOnceAfterBurst(queryClient, context.seriesTmdbId);
  }
}
