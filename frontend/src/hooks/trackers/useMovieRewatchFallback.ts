import { useMemo } from 'react';
import type { Movie, MovieFullStats } from '@/types/movies';
import { calculateMovieRating } from '@/utils/ratingUtils';

export interface MovieRewatchEntry {
  title: string;
  rewatch_count: number;
  rating?: number | null;
}

export interface MovieGuiltyPleasureEntry {
  title: string;
  rewatch_count: number;
  rating: number;
}

/**
 * Calcolo di fallback in RAM per la sezione Rewatch dei Film (Regola del "Mazzo di Carte")
 * condiviso tra vista Desktop e Mobile, con voti normalizzati su scala 0.5..5.0 stelle.
 */
export function useMovieRewatchFallback(
  myMovies: Movie[],
  stats: MovieFullStats,
  disableFallback = false
) {
  const hasServerRewatchStats = Boolean(stats.rewatch_comparison);

  const fallbackData = useMemo(() => {
    if (disableFallback || hasServerRewatchStats) {
      return {
        rewatched: [] as MovieRewatchEntry[],
        guilty: [] as MovieGuiltyPleasureEntry[],
        firstWatchHours: 0,
        rewatchHours: 0,
      };
    }
    let firstMins = 0;
    let rewatchMins = 0;
    const rewatchedList: MovieRewatchEntry[] = [];
    const guiltyList: MovieGuiltyPleasureEntry[] = [];

    myMovies.forEach((m) => {
      const watchCount = m.watch_count || (m.status === 'watched' ? 1 : 0);
      const runtime = m.runtime || 100;

      if (watchCount > 0) {
        firstMins += runtime;
      }

      if (watchCount > 1) {
        rewatchMins += (watchCount - 1) * runtime;
        const avgStars = calculateMovieRating(m);
        const rating = avgStars > 0 ? Math.round(avgStars * 10) / 10 : null;

        rewatchedList.push({
          title: m.title,
          rewatch_count: watchCount,
          rating,
        });

        if (rating !== null) {
          guiltyList.push({
            title: m.title,
            rewatch_count: watchCount,
            rating,
          });
        }
      }
    });

    rewatchedList.sort((a, b) => b.rewatch_count - a.rewatch_count);
    guiltyList.sort((a, b) => a.rating - b.rating);

    return {
      rewatched: rewatchedList.slice(0, 10),
      guilty: guiltyList.slice(0, 5),
      firstWatchHours: Math.round((firstMins / 60) * 10) / 10,
      rewatchHours: Math.round((rewatchMins / 60) * 10) / 10,
    };
  }, [myMovies, disableFallback, hasServerRewatchStats]);

  const rewatchList: MovieRewatchEntry[] = useMemo(() => {
    if (disableFallback || hasServerRewatchStats) {
      return stats.most_rewatched || [];
    }
    if (stats.most_rewatched && stats.most_rewatched.length > 0) {
      return stats.most_rewatched;
    }
    return fallbackData.rewatched;
  }, [stats.most_rewatched, fallbackData.rewatched, disableFallback]);

  const guiltyPleasures: MovieGuiltyPleasureEntry[] = useMemo(() => {
    if (disableFallback) {
      return stats.guilty_pleasures || [];
    }
    if (stats.guilty_pleasures && stats.guilty_pleasures.length > 0) {
      return stats.guilty_pleasures;
    }
    return fallbackData.guilty;
  }, [stats.guilty_pleasures, fallbackData.guilty, disableFallback]);

  const explorationHours =
    stats.rewatch_comparison?.first_watch_hours ?? fallbackData.firstWatchHours;
  const nostalgiaHours =
    stats.rewatch_comparison?.rewatch_hours ?? fallbackData.rewatchHours;

  return {
    rewatchList,
    guiltyPleasures,
    explorationHours,
    nostalgiaHours,
  };
}
