// src/utils/trackerReviewSortUtils.ts
import type { SeriesSummary, TVSeries } from '@/types/trackers';
import type { Movie } from '@/types/movies';
import { getSeriesAddedTimestamp } from './seriesStatusUtils';

const parseTimestampMs = (raw?: string | null): number => {
  if (!raw) return 0;
  const parsed = new Date(raw).getTime();
  return Number.isNaN(parsed) ? 0 : parsed;
};

/**
 * Restituisce il timestamp di aggiunta in libreria di un film (`added_at` con fallback `updated_at`).
 */
export const getMovieAddedTimestamp = (
  movie: Partial<Pick<Movie, 'added_at' | 'updated_at'>> | null | undefined
): number => parseTimestampMs(movie?.added_at || movie?.updated_at);

/**
 * Restituisce il timestamp dell'ultima recensione personale di una serie TV (0 se assente).
 * In `UserSeriesLog` la data recensione scelta dall'utente è salvata in `updated_at` (con fallback `watched_at`).
 */
export const getSeriesLatestReviewTimestamp = (
  series: Pick<TVSeries, 'logs'> | null | undefined
): number => {
  if (!series?.logs || series.logs.length === 0) return 0;

  let latestMs = 0;
  for (const log of series.logs) {
    const ms = parseTimestampMs(log.updated_at || log.watched_at);
    if (ms > latestMs) {
      latestMs = ms;
    }
  }
  return latestMs;
};

/**
 * Restituisce il timestamp dell'ultima recensione/visione datata di un film (0 se assente o solo storico senza data).
 */
export const getMovieLatestReviewTimestamp = (
  movie: Pick<Movie, 'logs' | 'my_last_watched_at'> | null | undefined
): number => {
  if (!movie) return 0;

  let latestMs = 0;
  for (const log of movie.logs || []) {
    const ms = parseTimestampMs(log.watched_at);
    if (ms > latestMs) {
      latestMs = ms;
    }
  }
  if (latestMs > 0) return latestMs;

  return parseTimestampMs(movie.my_last_watched_at);
};

/**
 * Comparatore condiviso per l'ordinamento "Data ultima recensione":
 * - Gli elementi con almeno una recensione datata compaiono prima, dal più recente al meno recente.
 * - Gli elementi privi di recensione (es. in lista, in visione, abbandonate o solo storici senza data)
 *   vengono ordinati in base alla data di aggiunta in lista (più recenti prima).
 * - A parità di data di recensione, prevale l'elemento aggiunto più di recente.
 */
export const compareByLastReviewOrAddedDesc = (
  aReviewMs: number,
  bReviewMs: number,
  aAddedMs: number,
  bAddedMs: number
): number => {
  const aHasReview = aReviewMs > 0 ? 1 : 0;
  const bHasReview = bReviewMs > 0 ? 1 : 0;

  if (bHasReview !== aHasReview) {
    return bHasReview - aHasReview;
  }

  if (aHasReview && bHasReview) {
    const reviewDiff = bReviewMs - aReviewMs;
    if (reviewDiff !== 0) return reviewDiff;
  }

  return bAddedMs - aAddedMs;
};

export const compareSeriesByLastReviewDesc = (
  a: SeriesSummary | TVSeries,
  b: SeriesSummary | TVSeries,
  aFallbackAddedMs?: number,
  bFallbackAddedMs?: number
): number =>
  compareByLastReviewOrAddedDesc(
    getSeriesLatestReviewTimestamp(a),
    getSeriesLatestReviewTimestamp(b),
    aFallbackAddedMs ?? getSeriesAddedTimestamp(a),
    bFallbackAddedMs ?? getSeriesAddedTimestamp(b)
  );

export const compareMoviesByLastReviewDesc = (
  a: Movie,
  b: Movie,
  aFallbackAddedMs?: number,
  bFallbackAddedMs?: number
): number =>
  compareByLastReviewOrAddedDesc(
    getMovieLatestReviewTimestamp(a),
    getMovieLatestReviewTimestamp(b),
    aFallbackAddedMs ?? getMovieAddedTimestamp(a),
    bFallbackAddedMs ?? getMovieAddedTimestamp(b)
  );
