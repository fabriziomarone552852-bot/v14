// src/hooks/mutations/seriesOptimisticHelpers.ts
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
import { upsertDiaryCardInOrder } from './seriesCachePatchHelpers';

export function patchSummaryAndDiaryFallbackOptimistically(params: {
  queryClient: QueryClient;
  seriesTmdbId: number;
  resolvedEpisodeId: number | undefined;
  kind: 'watch' | 'unwatch';
  watchedAtIso: string | null;
  nowIso: string;
  previousDiaryNext: DiaryEpisodeCard[] | undefined;
}): void {
  const {
    queryClient,
    seriesTmdbId,
    resolvedEpisodeId,
    kind,
    watchedAtIso,
    nowIso,
    previousDiaryNext,
  } = params;

  queryClient.setQueryData<SeriesSummary[]>(seriesKeys.summary(), (old) =>
    old?.map((s) => {
      if (s.tmdb_id !== seriesTmdbId) return s;
      const delta = kind === 'watch' ? 1 : -1;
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
        last_watched_at: kind === 'watch' && watchedAtIso ? watchedAtIso : s.last_watched_at,
      };
    })
  );

  if (previousDiaryNext && kind === 'watch' && resolvedEpisodeId) {
    queryClient.setQueryData<DiaryEpisodeCard[]>(
      seriesKeys.diaryNext(),
      previousDiaryNext
        .map((c) => {
          if (c.series.tmdb_id !== seriesTmdbId || c.episode.id !== resolvedEpisodeId) {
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

export function patchDiaryHistoryOptimistically(params: {
  queryClient: QueryClient;
  previousDiaryHistory: InfiniteData<DiaryHistoryPage> | undefined;
  kind: 'watch' | 'unwatch';
  tempLogId: number | null;
  removedLogIdHint: number | null;
  watchedAtIso: string | null;
  rating?: number | null;
  notes?: string | null;
  targetSeriesLite: DiarySeriesLite | null;
  targetEpisodeLite: DiaryEpisodeLite | null;
}): void {
  const {
    queryClient,
    previousDiaryHistory,
    kind,
    tempLogId,
    removedLogIdHint,
    watchedAtIso,
    rating,
    notes,
    targetSeriesLite,
    targetEpisodeLite,
  } = params;
  if (!previousDiaryHistory || previousDiaryHistory.pages.length === 0) return;

  if (
    kind === 'watch' &&
    tempLogId !== null &&
    watchedAtIso !== null &&
    targetSeriesLite &&
    targetEpisodeLite
  ) {
    const optHistoryItem: DiaryHistoryItem = {
      log_id: tempLogId,
      watched_at: watchedAtIso,
      rating: rating ?? null,
      has_notes: Boolean(notes && notes.trim()),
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
  } else if (kind === 'unwatch') {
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

export function patchUpcomingOptimistically(params: {
  queryClient: QueryClient;
  previousUpcoming: [readonly unknown[], UpcomingEpisode[] | undefined][];
  resolvedEpisodeId: number | undefined;
  targetEpisodeLite: DiaryEpisodeLite | null;
  kind: 'watch' | 'unwatch';
}): boolean | undefined {
  const { queryClient, previousUpcoming, resolvedEpisodeId, targetEpisodeLite, kind } = params;
  if (resolvedEpisodeId === undefined) return undefined;

  let previousUpcomingWatched: boolean | undefined;
  for (const [, list] of previousUpcoming) {
    const hit = list?.find((u) => u.episode_id === resolvedEpisodeId);
    if (hit) {
      previousUpcomingWatched = Boolean(hit.is_watched);
      break;
    }
  }
  const isNowWatched =
    targetEpisodeLite !== null ? Boolean(targetEpisodeLite.is_watched) : kind === 'watch';
  queryClient.setQueriesData<UpcomingEpisode[]>({ queryKey: ['trackers', 'upcoming'] }, (old) =>
    old?.map((u) =>
      u.episode_id === resolvedEpisodeId ? { ...u, is_watched: isNowWatched } : u
    )
  );
  return previousUpcomingWatched;
}

export function applyCanonicalDetailAndSummary(params: {
  queryClient: QueryClient;
  seriesTmdbId: number | undefined;
  response: EpisodeMutationResponse;
  episodePendingAfter: number;
  remainingPending: number;
}): void {
  const { queryClient, seriesTmdbId, response, episodePendingAfter, remainingPending } = params;

  if (episodePendingAfter === 0) {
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

    queryClient.setQueriesData<UpcomingEpisode[]>({ queryKey: ['trackers', 'upcoming'] }, (old) =>
      old?.map((u) =>
        u.episode_id === response.id ? { ...u, is_watched: Boolean(response.is_watched) } : u
      )
    );
  }

  if (seriesTmdbId && remainingPending === 0) {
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
  }
}
