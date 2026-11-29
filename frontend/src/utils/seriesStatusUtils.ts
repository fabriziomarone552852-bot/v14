// src/utils/seriesStatusUtils.ts
import type { TMDBEpisode } from '@/types/trackers';

export type ComputedSeriesWatchStatus = 'to_watch' | 'watching' | 'watched';

/**
 * Restituisce solo gli episodi delle stagioni regolari (esclude gli Episodi Speciali, Stagione 0).
 */
export const getRegularEpisodes = (episodes?: TMDBEpisode[] | null): TMDBEpisode[] =>
  (episodes || []).filter((ep) => (ep.season_number || 0) > 0);

/**
 * Calcola lo stato di visione di una serie basandosi esclusivamente sulle stagioni regolari (Stagione >= 1).
 */
export const computeSeriesStatusFromEpisodes = (
  episodes?: TMDBEpisode[] | null
): ComputedSeriesWatchStatus => {
  const regularEpisodes = getRegularEpisodes(episodes);
  if (regularEpisodes.length === 0) return 'to_watch';

  const watchedCount = regularEpisodes.filter(
    (ep) => ep.is_watched || (ep.watch_count ?? 0) > 0
  ).length;

  if (watchedCount === 0) return 'to_watch';
  if (watchedCount >= regularEpisodes.length) return 'watched';
  return 'watching';
};
