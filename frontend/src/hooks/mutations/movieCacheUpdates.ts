// src/hooks/mutations/movieCacheUpdates.ts
import type { QueryClient } from '@tanstack/react-query';
import { movieKeys } from '@/hooks/queries/movieKeys';
import { evictPersistedMovieDetails } from '@/offline/indexedDbPersister';
import type {
  Movie,
  MovieDetail,
  MovieSummary,
  MovieSummaryTagCount,
  UserMovieLog,
} from '@/types/movies';
import type { MediaCreditMember } from '@/types/people';

export function isOfflineQueuedMovieResponse(val: unknown): boolean {
  return Boolean(
    val &&
      typeof val === 'object' &&
      '_offlineQueued' in val &&
      (val as { _offlineQueued?: boolean })._offlineQueued
  );
}

export function sortMovieLogsNewestFirst(logs: ReadonlyArray<UserMovieLog>): UserMovieLog[] {
  return [...logs].sort((a, b) => {
    const aHasDate = Boolean(a.watched_at);
    const bHasDate = Boolean(b.watched_at);
    if (aHasDate && bHasDate) {
      const diff = new Date(b.watched_at!).getTime() - new Date(a.watched_at!).getTime();
      if (diff !== 0) return diff;
    } else if (aHasDate !== bHasDate) {
      return bHasDate ? 1 : -1;
    }
    const createdDiff =
      new Date(b.created_at || 0).getTime() - new Date(a.created_at || 0).getTime();
    if (createdDiff !== 0) return createdDiff;
    return (b.id || 0) - (a.id || 0);
  });
}

export function computeMovieAverageDbRating(
  logs: ReadonlyArray<Pick<UserMovieLog, 'rating'>> | undefined
): number | null {
  if (!logs || logs.length === 0) return null;
  let total = 0;
  let count = 0;
  for (const log of logs) {
    if (log.rating !== null && log.rating !== undefined) {
      const num = Number(log.rating);
      if (Number.isFinite(num) && num > 0) {
        total += num;
        count += 1;
      }
    }
  }
  return count > 0 ? total / count : null;
}

export function computeMovieLastWatchedIso(
  logs: ReadonlyArray<Pick<UserMovieLog, 'watched_at'>> | undefined
): string | null {
  if (!logs || logs.length === 0) return null;
  let bestIso: string | null = null;
  let bestMs = -Infinity;
  for (const log of logs) {
    if (!log.watched_at) continue;
    const ms = new Date(log.watched_at).getTime();
    if (!Number.isNaN(ms) && ms > bestMs) {
      bestMs = ms;
      bestIso = log.watched_at;
    }
  }
  return bestIso;
}

export function extractMovieSummaryPlatforms(
  logs: ReadonlyArray<Pick<UserMovieLog, 'viewing_platform_name'>> | undefined
): string[] {
  if (!logs || logs.length === 0) return [];
  const names = new Set<string>();
  for (const log of logs) {
    const trimmed = log.viewing_platform_name?.trim();
    if (trimmed) names.add(trimmed);
  }
  return Array.from(names).sort((a, b) => a.localeCompare(b, 'it'));
}

export function extractMovieSummaryTags(
  logs: ReadonlyArray<Pick<UserMovieLog, 'tags'>> | undefined
): MovieSummaryTagCount[] {
  if (!logs || logs.length === 0) return [];
  const map = new Map<number, MovieSummaryTagCount>();
  for (const log of logs) {
    for (const tag of log.tags || []) {
      const existing = map.get(tag.id);
      if (existing) {
        existing.count += 1;
      } else {
        map.set(tag.id, {
          id: tag.id,
          category_name: tag.category_name,
          colore: tag.colore,
          count: 1,
        });
      }
    }
  }
  return Array.from(map.values()).sort((a, b) =>
    a.category_name.localeCompare(b.category_name, 'it')
  );
}

function compactCredits(
  credits: ReadonlyArray<MediaCreditMember> | null | undefined
): MediaCreditMember[] | null | undefined {
  if (credits === null || credits === undefined) return credits;
  return credits
    .filter((c) => typeof c.id === 'number' && Boolean(c.name?.trim()))
    .map((c) => ({ id: c.id, name: c.name }));
}

/**
 * Proietta in modo deterministico un `Movie` / `MovieDetail` completo restituito dal backend
 * nella riga leggera `MovieSummary` (senza `overview`, `logs` o `quotes`).
 */
export function toMovieSummary(
  movie: MovieDetail | Movie,
  prevSummary?: MovieSummary
): MovieSummary {
  const hasLogsArray = Array.isArray(movie.logs);
  const logs = movie.logs || [];

  const watchCount = hasLogsArray ? logs.length : movie.watch_count ?? prevSummary?.watch_count ?? 0;
  const myRating = hasLogsArray
    ? computeMovieAverageDbRating(logs)
    : movie.my_rating ?? prevSummary?.my_rating ?? null;
  const myLastWatched = hasLogsArray
    ? computeMovieLastWatchedIso(logs)
    : movie.my_last_watched_at ?? prevSummary?.my_last_watched_at ?? null;
  const viewingPlatforms = hasLogsArray
    ? extractMovieSummaryPlatforms(logs)
    : movie.viewing_platforms ?? prevSummary?.viewing_platforms ?? [];
  const reviewTags = hasLogsArray
    ? extractMovieSummaryTags(logs)
    : movie.review_tags ?? prevSummary?.review_tags ?? [];

  const summary: MovieSummary = {
    id: movie.id,
    tmdb_id: movie.tmdb_id,
    title: movie.title,
    original_title: movie.original_title ?? null,
    poster_path: movie.poster_path ?? null,
    backdrop_path: movie.backdrop_path ?? null,
    custom_poster_path: movie.custom_poster_path ?? null,
    custom_backdrop_path: movie.custom_backdrop_path ?? null,
    genres: movie.genres ?? null,
    runtime: movie.runtime ?? null,
    release_date: movie.release_date ?? null,
    italy_release_date: movie.italy_release_date ?? null,
    vote_average: movie.vote_average ?? null,
    collection_id: movie.collection_id ?? null,
    collection_name: movie.collection_name ?? null,
    collection_poster_path: movie.collection_poster_path ?? null,
    watch_providers: movie.watch_providers ?? prevSummary?.watch_providers ?? null,
    providers_synced_at: movie.providers_synced_at ?? prevSummary?.providers_synced_at ?? null,
    credits_summary: compactCredits(movie.credits_summary ?? prevSummary?.credits_summary),
    status: movie.status,
    is_rewatching: Boolean(movie.is_rewatching),
    obtained_at: movie.obtained_at ?? null,
    is_obtained: Boolean(movie.obtained_at ?? movie.is_obtained),
    added_at: movie.added_at ?? prevSummary?.added_at ?? null,
    updated_at: movie.updated_at ?? null,
    watch_count: watchCount,
    reviews_count: watchCount,
    my_rating: myRating,
    my_last_watched_at: myLastWatched,
    viewing_platforms: viewingPlatforms,
    review_tags: reviewTags,
  };
  return summary;
}

export function recomputeMovieDetailAggregates(
  detail: MovieDetail,
  nextLogs: ReadonlyArray<UserMovieLog>
): MovieDetail {
  const ordered = sortMovieLogsNewestFirst(nextLogs);
  return {
    ...detail,
    status: ordered.length > 0 ? 'watched' : 'to_watch',
    watch_count: ordered.length,
    reviews_count: ordered.length,
    my_rating: computeMovieAverageDbRating(ordered),
    my_last_watched_at: computeMovieLastWatchedIso(ordered),
    viewing_platforms: extractMovieSummaryPlatforms(ordered),
    review_tags: extractMovieSummaryTags(ordered),
    logs: ordered,
  };
}

/**
 * Applica la risposta canonica del server sia a `movie-detail` sia a `movies/summary`
 * senza alcun refetch GET (`0 GET` per catalogo e scheda dettaglio).
 */
export function applyCanonicalMovieResponse(
  queryClient: QueryClient,
  updatedMovie?: MovieDetail | Movie | null
): void {
  if (!updatedMovie || isOfflineQueuedMovieResponse(updatedMovie)) return;

  const fullDetail: MovieDetail = {
    ...updatedMovie,
    logs: sortMovieLogsNewestFirst(updatedMovie.logs ?? []),
    quotes: updatedMovie.quotes ?? [],
  };

  queryClient.setQueryData<MovieDetail | null>(
    movieKeys.detail(updatedMovie.tmdb_id),
    fullDetail
  );

  queryClient.setQueryData<MovieSummary[]>(movieKeys.summary(), (old) => {
    if (!old) return [toMovieSummary(fullDetail)];
    const prev = old.find((m) => m.tmdb_id === fullDetail.tmdb_id);
    const nextSummary = toMovieSummary(fullDetail, prev);
    if (prev) {
      return old.map((m) => (m.tmdb_id === fullDetail.tmdb_id ? nextSummary : m));
    }
    return [nextSummary, ...old];
  });
}

/**
 * Invalida solo le query aggregate derivate (statistiche, calendario, prossime uscite),
 * lasciando intatti `movies/summary` e `movie-detail` (`0 GET` sul catalogo!).
 */
export function invalidateMovieDerivedStats(
  queryClient: QueryClient,
  options?: { includePlatforms?: boolean; includeTags?: boolean }
): void {
  void queryClient.invalidateQueries({ queryKey: movieKeys.stats(), refetchType: 'active' });
  void queryClient.invalidateQueries({ queryKey: movieKeys.fullStatsAll(), refetchType: 'active' });
  void queryClient.invalidateQueries({
    queryKey: movieKeys.watchCalendarAll(),
    refetchType: 'active',
  });
  void queryClient.invalidateQueries({ queryKey: movieKeys.upcomingAll(), refetchType: 'active' });
  if (options?.includePlatforms) {
    void queryClient.invalidateQueries({ queryKey: ['trackers', 'platforms'], refetchType: 'active' });
  }
  if (options?.includeTags) {
    void queryClient.invalidateQueries({ queryKey: movieKeys.tagReviewsAll, refetchType: 'active' });
  }
}

export function findCachedMovieDetailByLogId(
  queryClient: QueryClient,
  logId: number
): MovieDetail | undefined {
  const entries = queryClient.getQueriesData<MovieDetail | null>({
    queryKey: movieKeys.detailsRoot,
  });
  for (const [, detail] of entries) {
    if (detail?.logs?.some((l) => l.id === logId)) {
      return detail;
    }
  }
  return undefined;
}

export function findCachedMovieDetailByQuoteId(
  queryClient: QueryClient,
  quoteId: number
): MovieDetail | undefined {
  const entries = queryClient.getQueriesData<MovieDetail | null>({
    queryKey: movieKeys.detailsRoot,
  });
  for (const [, detail] of entries) {
    if (detail?.quotes?.some((q) => q.id === quoteId)) {
      return detail;
    }
  }
  return undefined;
}

export async function resetAndInvalidateMoviesBulk(
  queryClient: QueryClient,
  movieTmdbIds?: ReadonlyArray<number>
): Promise<void> {
  await evictPersistedMovieDetails(
    movieTmdbIds && movieTmdbIds.length > 0 ? { movieTmdbIds } : undefined
  );
  if (movieTmdbIds && movieTmdbIds.length > 0) {
    for (const id of movieTmdbIds) {
      await queryClient.invalidateQueries({
        queryKey: movieKeys.detail(id),
        refetchType: 'active',
      });
    }
  } else {
    await queryClient.invalidateQueries({
      queryKey: movieKeys.detailsRoot,
      refetchType: 'active',
    });
  }
  await queryClient.invalidateQueries({ queryKey: movieKeys.catalogRoot });
}
