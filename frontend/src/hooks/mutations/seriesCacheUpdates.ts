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
} from '@/types/trackers';
import { seriesKeys } from '@/hooks/queries/seriesKeys';
import { evictPersistedSeriesDetails } from '@/offline/indexedDbPersister';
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
  upsertDiaryCardInOrder,
} from './seriesCachePatchHelpers';

export {
  countPendingEpisodeMutationsForSeries,
  enqueueSeriesEpisodeRequest,
  EPISODE_WATCH_MUTATION_KEY,
  hasSeriesRequestQueueEntry,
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
}

export interface SeriesEpisodeMutationContext {
  seriesTmdbId: number | undefined;
  tempLogId: number | null;
  removedLogIdHint: number | null;
  previousSummary: SeriesSummary[] | undefined;
  previousDetail: TMDBSeries | null | undefined;
  previousDiaryNext: DiaryEpisodeCard[] | undefined;
  previousDiaryHistory: InfiniteData<DiaryHistoryPage> | undefined;
  previousUpcoming: [readonly unknown[], UpcomingEpisode[] | undefined][];
  trackedInSeriesCounter: boolean;
}

function refetchSeriesAfterDirtyDrain(
  queryClient: QueryClient,
  seriesTmdbId: number | undefined
): void {
  void queryClient.invalidateQueries({ queryKey: seriesKeys.summary() });
  void queryClient.invalidateQueries({ queryKey: seriesKeys.diaryNext() });
  if (seriesTmdbId && queryClient.getQueryState(seriesKeys.detail(seriesTmdbId)) !== undefined) {
    void queryClient.invalidateQueries({ queryKey: seriesKeys.detail(seriesTmdbId) });
  }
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
  const trackedInSeriesCounter = incrementSeriesPending(queryClient, seriesTmdbId);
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
  const previousDiaryNext = queryClient.getQueryData<DiaryEpisodeCard[]>(
    seriesKeys.diaryNext()
  );
  const previousDiaryHistory = queryClient.getQueryData<InfiniteData<DiaryHistoryPage>>(
    seriesKeys.diaryHistory()
  );
  const previousUpcoming = queryClient.getQueriesData<UpcomingEpisode[]>({
    queryKey: ['trackers', 'upcoming'],
  });

  const watchedAtIso = normalizeWatchedAtIso(action.watchedAt, action.isHistoric, nowIso);
  const tempLogId = action.kind === 'watch' ? nextTempLogId() : null;
  let removedLogIdHint: number | null = action.logId ?? null;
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
  }

  if (!targetEpisodeLite && previousDiaryNext && action.episodeId) {
    const card = previousDiaryNext.find((c) => c.episode.id === action.episodeId);
    if (card) {
      targetSeriesLite = targetSeriesLite ?? card.series;
      const nextWc =
        action.kind === 'watch'
          ? (card.episode.watch_count || 0) + 1
          : Math.max(0, (card.episode.watch_count || 1) - 1);
      targetEpisodeLite = { ...card.episode, watch_count: nextWc, is_watched: nextWc > 0 };
    }
  }
  if (!targetEpisodeLite && previousDiaryHistory) {
    for (const p of previousDiaryHistory.pages) {
      const hit = p.items.find(
        (it) =>
          (action.logId !== undefined && it.log_id === action.logId) ||
          (action.episodeId !== undefined && it.episode.id === action.episodeId)
      );
      if (hit) {
        targetSeriesLite = targetSeriesLite ?? hit.series;
        const nextWc =
          action.kind === 'watch'
            ? (hit.episode.watch_count || 0) + 1
            : Math.max(0, (hit.episode.watch_count || 1) - 1);
        targetEpisodeLite = { ...hit.episode, watch_count: nextWc, is_watched: nextWc > 0 };
        break;
      }
    }
  }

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
      queryClient.setQueryData<SeriesSummary[]>(seriesKeys.summary(), (old) =>
        old?.map((s) => {
          if (s.tmdb_id !== seriesTmdbId) return s;
          const delta = action.kind === 'watch' ? 1 : -1;
          const nextWatched = Math.max(0, Math.min(s.episodes_total, s.episodes_watched + delta));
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
            last_watched_at:
              action.kind === 'watch' && watchedAtIso ? watchedAtIso : s.last_watched_at,
          };
        })
      );

      if (previousDiaryNext && action.kind === 'watch' && action.episodeId) {
        queryClient.setQueryData<DiaryEpisodeCard[]>(
          seriesKeys.diaryNext(),
          previousDiaryNext
            .map((c) => {
              if (c.series.tmdb_id !== seriesTmdbId || c.episode.id !== action.episodeId) {
                return c;
              }
              if (c.remaining_after <= 0) return null;
              return {
                ...c,
                section: 'next' as const,
                episode: {
                  ...c.episode,
                  episode_number: c.episode.episode_number + 1,
                  title: 'Caricamento prossimo episodio...',
                  watch_count: 0,
                  is_watched: false,
                },
                remaining_after: Math.max(0, c.remaining_after - 1),
                last_activity_at: watchedAtIso ?? nowIso,
              };
            })
            .filter((c): c is DiaryEpisodeCard => c !== null)
        );
      }
    }
  }

  if (previousDiaryHistory && previousDiaryHistory.pages.length > 0) {
    if (
      action.kind === 'watch' &&
      tempLogId !== null &&
      watchedAtIso !== null &&
      targetSeriesLite &&
      targetEpisodeLite
    ) {
      const optHistoryItem: DiaryHistoryItem = {
        log_id: tempLogId,
        watched_at: watchedAtIso,
        rating: action.rating ?? null,
        has_notes: Boolean(action.notes && action.notes.trim()),
        series: targetSeriesLite,
        episode: targetEpisodeLite,
      };
      const firstPage = previousDiaryHistory.pages[0];
      queryClient.setQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory(), {
        pageParams: previousDiaryHistory.pageParams,
        pages: [
          { ...firstPage, items: [...firstPage.items, optHistoryItem] },
          ...previousDiaryHistory.pages.slice(1),
        ],
      });
    } else if (action.kind === 'unwatch') {
      queryClient.setQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory(), {
        pageParams: previousDiaryHistory.pageParams,
        pages: previousDiaryHistory.pages.map((page) => ({
          ...page,
          items: page.items.filter((it) =>
            removedLogIdHint !== null ? it.log_id !== removedLogIdHint : true
          ),
        })),
      });
    }
  }

  if (action.episodeId !== undefined) {
    const isNowWatched =
      targetEpisodeLite !== null ? Boolean(targetEpisodeLite.is_watched) : action.kind === 'watch';
    queryClient.setQueriesData<UpcomingEpisode[]>({ queryKey: ['trackers', 'upcoming'] }, (old) =>
      old?.map((u) =>
        u.episode_id === action.episodeId ? { ...u, is_watched: isNowWatched } : u
      )
    );
  }

  return {
    seriesTmdbId,
    tempLogId,
    removedLogIdHint,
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
  response: EpisodeMutationResponse | null | undefined
): void {
  const seriesTmdbId = response?.series_tmdb_id ?? context?.seriesTmdbId;
  const hasValidCanonicalResponse = Boolean(response && !response._offlineQueued);

  const { pendingBefore, wasDirtyAfterError, shouldRefetchAfterDirtyDrain } =
    completeSeriesPendingOnSuccess(
      queryClient,
      seriesTmdbId,
      Boolean(context?.trackedInSeriesCounter),
      hasValidCanonicalResponse
    );

  if (shouldRefetchAfterDirtyDrain) {
    refetchSeriesAfterDirtyDrain(queryClient, seriesTmdbId);
  }

  if (!response || response._offlineQueued) return;

  if (seriesTmdbId) {
    queryClient.setQueryData<TMDBSeries | null>(seriesKeys.detail(seriesTmdbId), (old) => {
      if (!old?.episodes) return old;
      return {
        ...old,
        episodes: old.episodes.map((ep) =>
          ep.id === response.id
            ? {
                ...ep,
                is_watched: response.is_watched,
                watch_count: response.watch_count,
                logs: response.logs ?? ep.logs,
                quotes: response.quotes ?? ep.quotes,
              }
            : ep
        ),
      };
    });
  }

  queryClient.setQueryData<InfiniteData<DiaryHistoryPage>>(seriesKeys.diaryHistory(), (old) =>
    reconcileDiaryHistoryPages(old, context?.tempLogId ?? null, response)
  );

  // Applica `series_summary` e `diary_entry` SOLO se non ci sono altre mutazioni in volo per QUESTA serie
  if (seriesTmdbId && pendingBefore <= 1) {
    if (response.series_summary) {
      const canonicalSummary = response.series_summary;
      queryClient.setQueryData<SeriesSummary[]>(seriesKeys.summary(), (old) => {
        if (!old) return old;
        const exists = old.some((s) => s.tmdb_id === seriesTmdbId);
        if (!exists) return [canonicalSummary, ...old];
        return old.map((s) => (s.tmdb_id === seriesTmdbId ? canonicalSummary : s));
      });
    }

    if ('diary_entry' in response) {
      queryClient.setQueryData<DiaryEpisodeCard[]>(seriesKeys.diaryNext(), (old) => {
        if (!old) return old;
        return upsertDiaryCardInOrder(old, seriesTmdbId, response.diary_entry ?? null);
      });
    }

    if (
      wasDirtyAfterError &&
      queryClient.getQueryState(seriesKeys.detail(seriesTmdbId)) !== undefined
    ) {
      void queryClient.invalidateQueries({ queryKey: seriesKeys.detail(seriesTmdbId) });
    }
  }

  queryClient.setQueriesData<UpcomingEpisode[]>({ queryKey: ['trackers', 'upcoming'] }, (old) =>
    old?.map((u) =>
      u.episode_id === response.id ? { ...u, is_watched: Boolean(response.is_watched) } : u
    )
  );

  void queryClient.invalidateQueries({ queryKey: seriesKeys.stats(), refetchType: 'none' });
  void queryClient.invalidateQueries({ queryKey: seriesKeys.fullStatsAll(), refetchType: 'none' });
  void queryClient.invalidateQueries({
    queryKey: seriesKeys.watchCalendarAll(),
    refetchType: 'none',
  });
}

export function rollbackSeriesEpisodeMutation(
  queryClient: QueryClient,
  context: SeriesEpisodeMutationContext | undefined
): void {
  if (!context) return;
  const { shouldRestoreSnapshot, shouldRefetchOnDrain } = completeSeriesPendingOnError(
    queryClient,
    context.seriesTmdbId,
    context.trackedInSeriesCounter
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

  if (shouldRefetchOnDrain) {
    refetchSeriesAfterDirtyDrain(queryClient, context.seriesTmdbId);
  }
}

export async function resetAndInvalidateSeriesBulk(
  queryClient: QueryClient,
  seriesTmdbIds?: number | ReadonlyArray<number>,
  episodeIds?: ReadonlyArray<number>
): Promise<void> {
  void queryClient.resetQueries({ queryKey: seriesKeys.diaryHistory() });
  void queryClient.invalidateQueries({ queryKey: seriesKeys.summary() });
  void queryClient.invalidateQueries({ queryKey: seriesKeys.diaryNext() });
  void queryClient.invalidateQueries({ queryKey: seriesKeys.stats() });
  void queryClient.invalidateQueries({ queryKey: seriesKeys.fullStatsAll() });
  void queryClient.invalidateQueries({ queryKey: seriesKeys.watchCalendarAll() });
  void queryClient.invalidateQueries({ queryKey: ['trackers', 'upcoming'] });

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
