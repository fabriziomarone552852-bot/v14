// src/utils/seriesStatusUtils.ts
import type { SeriesSummary, TMDBEpisode, TVSeries } from '@/types/trackers';
import { normalizeMediaStatus } from './mediaStatusTheme';

export type ComputedSeriesWatchStatus = 'to_watch' | 'watching' | 'watched';

export interface TopSeriesHighlights<T extends SeriesSummary | TVSeries = SeriesSummary> {
  lastAdded: T | null;
  lastWatched: T | null;
  lastCompleted: T | null;
}

/**
 * Restituisce solo gli episodi delle stagioni regolari (esclude gli Episodi Speciali, Stagione 0).
 */
export const getRegularEpisodes = (episodes?: TMDBEpisode[] | null): TMDBEpisode[] =>
  (episodes || []).filter((ep) => (ep.season_number || 0) > 0);

/**
 * Calcola lo stato di visione di una serie basandosi esclusivamente sulle stagioni regolari (Stagione >= 1).
 * Usato solo nella scheda dettaglio quando gli episodi della singola serie sono caricati.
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

const toTimestamp = (raw?: string | null): number => {
  if (!raw) return 0;
  const parsed = new Date(raw).getTime();
  return Number.isNaN(parsed) ? 0 : parsed;
};

/**
 * Restituisce il timestamp di aggiunta in libreria della serie (`added_at` con fallback legacy `created_at`).
 */
export const getSeriesAddedTimestamp = (
  s: Partial<SeriesSummary> | Partial<TVSeries>
): number => toTimestamp(s.added_at || s.created_at || s.updated_at);

/**
 * Restituisce il massimo timestamp `watched_at` reale della serie leggendo direttamente
 * `last_watched_at` dal riepilogo calcolato dal server (con fallback sui log se chiamato su un dettaglio).
 */
export const getSeriesLatestWatchTimestamp = (s: SeriesSummary | TVSeries): number => {
  if ('last_watched_at' in s && s.last_watched_at) {
    return toTimestamp(s.last_watched_at);
  }
  if ('episodes' in s && Array.isArray(s.episodes)) {
    let latestEpisodeWatchMs = 0;
    for (const ep of s.episodes) {
      for (const log of ep.logs || []) {
        const logMs = toTimestamp(log.watched_at);
        if (logMs > latestEpisodeWatchMs) {
          latestEpisodeWatchMs = logMs;
        }
      }
    }
    return latestEpisodeWatchMs;
  }
  return 0;
};

/**
 * Calcola il timestamp dell'ultima attività di visione su una serie (`last_watched_at`,
 * con fallback su `updated_at` e poi `added_at` per log storici senza data).
 */
export const getSeriesLastActivityTimestamp = (s: SeriesSummary | TVSeries): number => {
  const latestEpisodeWatchMs = getSeriesLatestWatchTimestamp(s);
  if (latestEpisodeWatchMs > 0) return latestEpisodeWatchMs;
  return toTimestamp(s.updated_at || s.added_at || s.created_at);
};

/**
 * Calcola le 3 serie in evidenza ("Ultima aggiunta", "Continua a guardare", "Completata!"),
 * includendo in "Completata!" sia le serie concluse sia quelle giunte "In attesa" di nuove stagioni.
 */
export const getTopSeriesHighlights = <T extends SeriesSummary | TVSeries = SeriesSummary>(
  series?: T[]
): TopSeriesHighlights<T> => {
  if (!series || series.length === 0) {
    return { lastAdded: null, lastWatched: null, lastCompleted: null };
  }

  const byAddedDesc = [...series].sort((a, b) => {
    const diff = getSeriesAddedTimestamp(b) - getSeriesAddedTimestamp(a);
    return diff !== 0 ? diff : (b.id || 0) - (a.id || 0);
  });

  const sortByRecentActivity = (list: T[]) =>
    [...list].sort((a, b) => {
      const aWatchMs = getSeriesLatestWatchTimestamp(a);
      const bWatchMs = getSeriesLatestWatchTimestamp(b);
      const aHasRealWatch = aWatchMs > 0 ? 1 : 0;
      const bHasRealWatch = bWatchMs > 0 ? 1 : 0;

      if (bHasRealWatch !== aHasRealWatch) {
        return bHasRealWatch - aHasRealWatch;
      }
      if (aHasRealWatch && bHasRealWatch) {
        const watchDiff = bWatchMs - aWatchMs;
        if (watchDiff !== 0) return watchDiff;
      }

      const fallbackDiff =
        toTimestamp(b.updated_at || b.added_at || b.created_at) -
        toTimestamp(a.updated_at || a.added_at || a.created_at);
      if (fallbackDiff !== 0) return fallbackDiff;

      const addedDiff = getSeriesAddedTimestamp(b) - getSeriesAddedTimestamp(a);
      return addedDiff !== 0 ? addedDiff : (b.id || 0) - (a.id || 0);
    });

  const watchingSeries = sortByRecentActivity(
    series.filter((s) => normalizeMediaStatus(s.status, s.tmdb_status) === 'watching')
  );

  const completedOrWaitingSeries = sortByRecentActivity(
    series.filter((s) => {
      const normalized = normalizeMediaStatus(s.status, s.tmdb_status);
      return normalized === 'completed' || normalized === 'waiting';
    })
  );

  return {
    lastAdded: byAddedDesc[0] || null,
    lastWatched: watchingSeries[0] || null,
    lastCompleted: completedOrWaitingSeries[0] || null,
  };
};
