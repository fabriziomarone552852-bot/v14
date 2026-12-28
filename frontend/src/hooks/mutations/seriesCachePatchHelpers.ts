// src/hooks/mutations/seriesCachePatchHelpers.ts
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
  computeSeriesProgressPure,
  extractLatestLogWatchedAt,
} from './seriesProgressUtils';

export interface PatchActionParams {
  episodeId?: number;
  logId?: number;
  kind: 'watch' | 'unwatch';
  rating?: number | null;
  notes?: string | null;
  reviewVisibility?: string;
  viewingPlatformName?: string | null;
}

export function resolveSeriesTmdbIdFromCaches(
  queryClient: QueryClient,
  params: { seriesTmdbId?: number; episodeId?: number; logId?: number }
): number | undefined {
  if (params.seriesTmdbId && params.seriesTmdbId > 0) return params.seriesTmdbId;

  const detailEntries = queryClient.getQueriesData<TMDBSeries | null>({
    queryKey: seriesKeys.detailsRoot,
  });
  for (const [, detail] of detailEntries) {
    if (!detail?.episodes) continue;
    for (const ep of detail.episodes) {
      if (params.episodeId && ep.id === params.episodeId) return detail.tmdb_id;
      if (params.logId && ep.logs?.some((l) => l.id === params.logId)) {
        return detail.tmdb_id;
      }
    }
  }

  const diaryNext = queryClient.getQueryData<DiaryEpisodeCard[]>(seriesKeys.diaryNext());
  if (diaryNext && params.episodeId) {
    const found = diaryNext.find((c) => c.episode.id === params.episodeId);
    if (found) return found.series.tmdb_id;
  }

  const diaryHistory = queryClient.getQueryData<InfiniteData<DiaryHistoryPage>>(
    seriesKeys.diaryHistory()
  );
  if (diaryHistory) {
    for (const page of diaryHistory.pages) {
      for (const item of page.items) {
        if (params.logId && item.log_id === params.logId) return item.series.tmdb_id;
        if (params.episodeId && item.episode.id === params.episodeId) {
          return item.series.tmdb_id;
        }
      }
    }
  }

  if (params.episodeId) {
    const upcomingEntries = queryClient.getQueriesData<UpcomingEpisode[]>({
      queryKey: ['trackers', 'upcoming'],
    });
    for (const [, list] of upcomingEntries) {
      const hit = list?.find((u) => u.episode_id === params.episodeId);
      if (hit) return hit.series_tmdb_id;
    }

    const summary = queryClient.getQueryData<SeriesSummary[]>(seriesKeys.summary());
    const sumHit = summary?.find((s) => s.next_episode_to_watch?.id === params.episodeId);
    if (sumHit) return sumHit.tmdb_id;
  }

  return undefined;
}

let tempCounter = 0;
export function nextTempLogId(): number {
  tempCounter = (tempCounter + 1) % 10000;
  return -(Date.now() * 10000 + tempCounter);
}

const BARE_ISO_DATE_REGEX = /^\d{4}-\d{2}-\d{2}$/;
export function normalizeWatchedAtIso(
  raw: string | null | undefined,
  isHistoric: boolean | undefined,
  nowIso: string
): string | null {
  if (isHistoric) return null;
  if (raw === null) return null;
  if (raw === undefined) return nowIso;
  if (BARE_ISO_DATE_REGEX.test(raw)) return `${raw}T00:00:00.000Z`;
  return raw;
}

export function buildDiarySeriesFromSummary(s: SeriesSummary): DiarySeriesLite {
  return {
    id: s.id,
    tmdb_id: s.tmdb_id,
    title: s.title,
    poster_path: s.poster_path,
    custom_poster_path: s.custom_poster_path,
    backdrop_path: s.backdrop_path,
    tmdb_status: s.tmdb_status,
    status: s.status,
    is_rewatching: Boolean(s.is_rewatching),
    added_at: s.added_at,
    updated_at: s.updated_at,
  };
}

export function upsertDiaryCardInOrder(
  list: DiaryEpisodeCard[],
  seriesTmdbId: number,
  nextCard: DiaryEpisodeCard | null
): DiaryEpisodeCard[] {
  const without = list.filter((c) => c.series.tmdb_id !== seriesTmdbId);
  if (!nextCard) return without;
  return [nextCard, ...without];
}

export function patchDetailCacheOptimistically(params: {
  queryClient: QueryClient;
  seriesTmdbId: number;
  previousDetail: TMDBSeries;
  action: PatchActionParams;
  tempLogId: number | null;
  watchedAtIso: string | null;
  nowIso: string;
}): {
  updatedDetail: TMDBSeries;
  targetEpisodeLite: DiaryEpisodeLite | null;
  removedLogIdHint: number | null;
  removedEpisodeLog: UserEpisodeLog | null;
  resolvedEpisodeId: number | undefined;
} {
  const { queryClient, seriesTmdbId, previousDetail, action, tempLogId, watchedAtIso, nowIso } =
    params;
  let targetEpisodeLite: DiaryEpisodeLite | null = null;
  let removedLogIdHint: number | null = action.logId ?? null;
  let removedEpisodeLog: UserEpisodeLog | null = null;
  let resolvedEpisodeId: number | undefined = action.episodeId;

  const nextEpisodes = (previousDetail.episodes || []).map((ep) => {
    const isMatch =
      (action.episodeId !== undefined && ep.id === action.episodeId) ||
      (action.logId !== undefined && ep.logs?.some((l) => l.id === action.logId));
    if (!isMatch) return ep;
    resolvedEpisodeId = ep.id;

    let nextLogs = [...(ep.logs || [])];
    let nextCount = ep.watch_count || 0;

    if (action.kind === 'watch' && tempLogId !== null) {
      const optLog: UserEpisodeLog = {
        id: tempLogId,
        user_id: 0,
        episode_id: ep.id,
        rating: action.rating ?? null,
        notes: action.notes ?? null,
        review_visibility: action.reviewVisibility || 'friends_only',
        viewing_platform_name: action.viewingPlatformName ?? null,
        watched_at: watchedAtIso,
        comments: [],
        created_at: nowIso,
      };
      nextCount += 1;
      nextLogs = [optLog, ...nextLogs];
    } else {
      if (action.logId !== undefined) {
        removedEpisodeLog = nextLogs.find((l) => l.id === action.logId) ?? null;
        nextLogs = nextLogs.filter((l) => l.id !== action.logId);
      } else if (nextLogs.length > 0) {
        removedEpisodeLog = nextLogs[0];
        removedLogIdHint = nextLogs[0].id;
        nextLogs = nextLogs.slice(1);
      }
      nextCount = Math.max(0, nextCount - 1);
    }

    targetEpisodeLite = {
      id: ep.id,
      series_tmdb_id: seriesTmdbId,
      season_number: ep.season_number,
      episode_number: ep.episode_number,
      title: ep.title,
      air_date: ep.air_date,
      still_path: ep.still_path,
      watch_count: nextCount,
      is_watched: nextCount > 0,
    };

    return {
      ...ep,
      watch_count: nextCount,
      is_watched: nextCount > 0,
      logs: nextLogs,
    };
  });

  const updatedDetail: TMDBSeries = { ...previousDetail, episodes: nextEpisodes };
  queryClient.setQueryData<TMDBSeries | null>(seriesKeys.detail(seriesTmdbId), updatedDetail);
  return {
    updatedDetail,
    targetEpisodeLite,
    removedLogIdHint,
    removedEpisodeLog,
    resolvedEpisodeId,
  };
}

export function patchSummaryAndDiaryWithDetail(params: {
  queryClient: QueryClient;
  seriesTmdbId: number;
  summaryRow: SeriesSummary;
  updatedDetail: TMDBSeries;
  previousDiaryNext: DiaryEpisodeCard[] | undefined;
  nowIso: string;
}): void {
  const { queryClient, seriesTmdbId, summaryRow, updatedDetail, previousDiaryNext, nowIso } =
    params;
  const episodes = updatedDetail.episodes || [];
  const computed = computeSeriesProgressPure(
    {
      tmdb_id: seriesTmdbId,
      tmdb_status: summaryRow.tmdb_status,
      first_air_date: summaryRow.first_air_date,
      tracking_status: summaryRow.status,
      is_rewatching: summaryRow.is_rewatching,
      added_at: summaryRow.added_at,
      updated_at: summaryRow.updated_at,
    },
    episodes.map((e) => ({
      id: e.id,
      season_number: e.season_number,
      episode_number: e.episode_number,
      air_date: e.air_date,
      runtime: null,
      watch_count: e.watch_count || 0,
      last_watched_at: extractLatestLogWatchedAt(e),
    })),
    nowIso
  );

  const nextEpFull = computed.next_episode_id
    ? episodes.find((e) => e.id === computed.next_episode_id)
    : null;

  queryClient.setQueryData<SeriesSummary[]>(seriesKeys.summary(), (old) =>
    old?.map((s) =>
      s.tmdb_id === seriesTmdbId
        ? {
            ...s,
            status: computed.status,
            episodes_total: computed.episodes_total,
            episodes_aired: computed.episodes_aired,
            episodes_watched: computed.episodes_watched,
            last_watched_at: computed.last_watched_at ?? s.last_watched_at,
            next_episode_to_watch: nextEpFull
              ? {
                  id: nextEpFull.id,
                  series_tmdb_id: seriesTmdbId,
                  season_number: nextEpFull.season_number,
                  episode_number: nextEpFull.episode_number,
                  title: nextEpFull.title,
                  air_date: nextEpFull.air_date,
                  still_path: nextEpFull.still_path,
                  vote_average: nextEpFull.vote_average,
                  is_watched: false,
                  watch_count: 0,
                }
              : null,
          }
        : s
    )
  );

  if (previousDiaryNext) {
    const diaryEp = computed.diary
      ? episodes.find((e) => e.id === computed.diary!.episode_id)
      : null;
    const optCard: DiaryEpisodeCard | null =
      computed.diary && diaryEp
        ? {
            section: computed.diary.section,
            series: {
              ...buildDiarySeriesFromSummary(summaryRow),
              status: computed.status,
            },
            episode: {
              id: diaryEp.id,
              series_tmdb_id: seriesTmdbId,
              season_number: diaryEp.season_number,
              episode_number: diaryEp.episode_number,
              title: diaryEp.title,
              air_date: diaryEp.air_date,
              still_path: diaryEp.still_path,
              watch_count: diaryEp.watch_count || 0,
              is_watched: (diaryEp.watch_count || 0) > 0,
            },
            remaining_after: computed.diary.remaining_after,
            last_activity_at: computed.diary.last_activity_at,
            is_new_release: computed.diary.is_new_release,
          }
        : null;
    queryClient.setQueryData<DiaryEpisodeCard[]>(
      seriesKeys.diaryNext(),
      upsertDiaryCardInOrder(previousDiaryNext, seriesTmdbId, optCard)
    );
  }
}

export function reconcileDiaryHistoryPages(
  old: InfiniteData<DiaryHistoryPage> | undefined,
  tempId: number | null,
  response: EpisodeMutationResponse
): InfiniteData<DiaryHistoryPage> | undefined {
  if (!old || old.pages.length === 0) return old;
  const removedId = response.removed_log_id ?? null;
  const realEntry = response.history_entry ?? null;

  let replaced = false;
  const nextPages = old.pages.map((page) => {
    const nextItems: DiaryHistoryItem[] = [];
    for (const item of page.items) {
      if (removedId !== null && item.log_id === removedId) continue;
      if (tempId !== null && item.log_id === tempId) {
        if (realEntry) {
          nextItems.push(realEntry);
          replaced = true;
        }
        continue;
      }
      if (realEntry && item.log_id === realEntry.log_id) {
        nextItems.push(realEntry);
        replaced = true;
        continue;
      }
      nextItems.push(item);
    }
    return { ...page, items: nextItems };
  });

  if (realEntry && !replaced) {
    nextPages[0] = {
      ...nextPages[0],
      items: [...nextPages[0].items, realEntry],
    };
  }

  return { pageParams: old.pageParams, pages: nextPages };
}
