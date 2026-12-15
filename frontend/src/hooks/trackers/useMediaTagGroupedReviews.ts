// src/hooks/trackers/useMediaTagGroupedReviews.ts
import { useMemo } from 'react';
import type { Movie, UserMovieLog } from '@/types/movies';
import type { SeriesSummary, TVSeries, TrackerReviewTagItem, UserSeriesLog } from '@/types/trackers';
import type { FilterSelectOption } from '@/utils/trackerFilterUtils';
import { resolveImageUrl } from '@/utils/imageUtils';

export interface MediaTagReviewEntry {
  logId: number;
  rating: number;
  notes: string;
  updatedAt: string | null;
  reviewVisibility: string;
  viewingPlatformName?: string | null;
  tags: TrackerReviewTagItem[];
}

export interface MediaTagTitleGroup {
  mediaType: 'movie' | 'tv';
  tmdbId: number;
  title: string;
  year: string | null;
  posterUrl: string | null;
  status: string | null;
  tmdbStatus: string | null;
  reviews: MediaTagReviewEntry[];
}

const resolvePosterUrl = (
  customPoster?: string | null,
  tmdbPoster?: string | null
): string | null => {
  const raw = customPoster || tmdbPoster;
  if (!raw) return null;
  if (raw.startsWith('http') || raw.startsWith('data:')) return raw;
  if (raw.startsWith('/uploads')) return resolveImageUrl(raw);
  return `https://image.tmdb.org/t/p/w300${raw}`;
};

const extractYear = (dateStr?: string | null): string | null =>
  dateStr && dateStr.length >= 4 ? dateStr.slice(0, 4) : null;

const getTimestamp = (dateStr?: string | null): number =>
  dateStr ? new Date(dateStr).getTime() : 0;

/**
 * Estrae le opzioni filtro dei tag effettivamente utilizzati nelle recensioni
 * di una lista di Film o Serie TV.
 */
export function extractUsedMediaTagOptions(
  logsCollections: ReadonlyArray<ReadonlyArray<{ tags?: TrackerReviewTagItem[] }> | undefined>
): FilterSelectOption[] {
  const tagMap = new Map<string, string>();
  for (const logs of logsCollections) {
    if (!logs) continue;
    for (const log of logs) {
      if (!log.tags) continue;
      for (const tag of log.tags) {
        const key = String(tag.id);
        if (!tagMap.has(key)) {
          tagMap.set(key, `#${tag.category_name}`);
        }
      }
    }
  }
  return Array.from(tagMap.entries())
    .map(([value, label]) => ({ value, label }))
    .sort((a, b) => a.label.localeCompare(b.label, 'it'));
}

/**
 * Estrae tutti gli ID dei tag presenti nelle recensioni di un singolo titolo.
 */
export function collectLogTagIds(
  logs?: ReadonlyArray<{ tags?: TrackerReviewTagItem[] }>
): string[] {
  if (!logs || logs.length === 0) return [];
  const ids = new Set<string>();
  for (const log of logs) {
    if (!log.tags) continue;
    for (const tag of log.tags) {
      ids.add(String(tag.id));
    }
  }
  return Array.from(ids);
}

const matchesQuery = (
  title: string,
  reviews: readonly MediaTagReviewEntry[],
  normalizedQuery: string
): boolean => {
  if (!normalizedQuery) return true;
  if (title.toLowerCase().includes(normalizedQuery)) return true;
  return reviews.some((rev) => rev.notes.toLowerCase().includes(normalizedQuery));
};

/**
 * Aggrega e raggruppa in RAM tutte le recensioni di Film e Serie TV
 * associate a un determinato tag, senza duplicare le locandine per lo stesso titolo.
 */
export function useMediaTagGroupedReviews(
  tagId: number | null,
  movies: Movie[] | undefined,
  series: ReadonlyArray<SeriesSummary | TVSeries> | undefined,
  searchQuery = ''
) {
  return useMemo(() => {
    const normalizedQuery = searchQuery.trim().toLowerCase();
    const movieGroups: MediaTagTitleGroup[] = [];
    const seriesGroups: MediaTagTitleGroup[] = [];

    if (!tagId) {
      return {
        movieGroups,
        seriesGroups,
        totalReviewsCount: 0,
      };
    }

    let totalReviewsCount = 0;

    if (movies) {
      for (const movie of movies) {
        const matchingLogs = (movie.logs || []).filter((log: UserMovieLog) =>
          log.tags?.some((t) => t.id === tagId)
        );
        if (matchingLogs.length === 0) continue;

        const reviews: MediaTagReviewEntry[] = matchingLogs
          .map((log) => ({
            logId: log.id,
            rating: (log.rating || 0) / 2,
            notes: log.notes || '',
            updatedAt: log.updated_at || log.watched_at || null,
            reviewVisibility: log.review_visibility,
            viewingPlatformName: log.viewing_platform_name,
            tags: log.tags || [],
          }))
          .sort((a, b) => getTimestamp(b.updatedAt) - getTimestamp(a.updatedAt));

        if (!matchesQuery(movie.title, reviews, normalizedQuery)) continue;

        totalReviewsCount += reviews.length;
        movieGroups.push({
          mediaType: 'movie',
          tmdbId: movie.tmdb_id,
          title: movie.title,
          year: extractYear(movie.italy_release_date || movie.release_date),
          posterUrl: resolvePosterUrl(movie.custom_poster_path, movie.poster_path),
          status: movie.status ?? null,
          tmdbStatus: null,
          reviews,
        });
      }
    }

    if (series) {
      for (const s of series) {
        const matchingLogs = (s.logs || []).filter((log: UserSeriesLog) =>
          log.tags?.some((t) => t.id === tagId)
        );
        if (matchingLogs.length === 0) continue;

        const reviews: MediaTagReviewEntry[] = matchingLogs
          .map((log) => ({
            logId: log.id,
            rating: (log.rating || 0) / 2,
            notes: log.notes || '',
            updatedAt: log.updated_at || log.watched_at || null,
            reviewVisibility: log.review_visibility,
            tags: log.tags || [],
          }))
          .sort((a, b) => getTimestamp(b.updatedAt) - getTimestamp(a.updatedAt));

        if (!matchesQuery(s.title, reviews, normalizedQuery)) continue;

        totalReviewsCount += reviews.length;
        seriesGroups.push({
          mediaType: 'tv',
          tmdbId: s.tmdb_id,
          title: s.title,
          year: extractYear(s.first_air_date),
          posterUrl: resolvePosterUrl(s.custom_poster_path, s.poster_path),
          status: s.status ?? null,
          tmdbStatus: s.tmdb_status ?? null,
          reviews,
        });
      }
    }

    movieGroups.sort((a, b) => a.title.localeCompare(b.title, 'it'));
    seriesGroups.sort((a, b) => a.title.localeCompare(b.title, 'it'));

    return {
      movieGroups,
      seriesGroups,
      totalReviewsCount,
    };
  }, [tagId, movies, series, searchQuery]);
}
