// src/hooks/trackers/useMediaTagGroupedReviews.ts
import { useMemo } from 'react';
import type {
  MediaTagGroupResponse,
  MediaTagGroupedReviewsPayload,
  Movie,
} from '@/types/movies';
import type { TrackerReviewTagItem } from '@/types/trackers';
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

/**
 * Estrae le opzioni filtro dei tag effettivamente utilizzati nelle recensioni
 * di una lista di Serie TV (dai `logs`) o Film (da `review_tags` con fallback `logs`).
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

export function extractUsedMovieTagOptions(movies: ReadonlyArray<Movie>): FilterSelectOption[] {
  const tagMap = new Map<string, string>();
  for (const movie of movies) {
    if (Array.isArray(movie.review_tags) && movie.review_tags.length > 0) {
      for (const tag of movie.review_tags) {
        const key = String(tag.id);
        if (!tagMap.has(key)) {
          tagMap.set(key, `#${tag.category_name}`);
        }
      }
      continue;
    }
    for (const log of movie.logs || []) {
      for (const tag of log.tags || []) {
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
 * Estrae tutti gli ID dei tag presenti nelle recensioni di un singolo titolo Serie TV.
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

/**
 * Estrae tutti gli ID dei tag presenti su un Film (`MovieSummary.review_tags` con fallback su `logs`).
 */
export function collectMovieTagIds(movie?: Pick<Movie, 'review_tags' | 'logs'> | null): string[] {
  if (!movie) return [];
  if (Array.isArray(movie.review_tags) && movie.review_tags.length > 0) {
    return movie.review_tags.map((t) => String(t.id));
  }
  return collectLogTagIds(movie.logs);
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

function mapServerGroupToUi(
  group: MediaTagGroupResponse,
  normalizedQuery: string
): MediaTagTitleGroup | null {
  const reviews: MediaTagReviewEntry[] = group.reviews.map((rev) => ({
    logId: rev.log_id,
    rating: (rev.rating || 0) / 2,
    notes: rev.notes || '',
    updatedAt: rev.updated_at || null,
    reviewVisibility: rev.review_visibility,
    viewingPlatformName: rev.viewing_platform_name,
    tags: rev.tags || [],
  }));
  if (!matchesQuery(group.title, reviews, normalizedQuery)) return null;
  return {
    mediaType: group.media_type,
    tmdbId: group.tmdb_id,
    title: group.title,
    year: group.year ?? null,
    posterUrl: resolvePosterUrl(group.custom_poster_path, group.poster_path),
    status: group.status ?? null,
    tmdbStatus: group.tmdb_status ?? null,
    reviews,
  };
}

/**
 * Filtra in RAM (a 0ms durante la digitazione) la risposta on-demand di `GET /trackers/tags/{id}/reviews`.
 */
export function useFilteredTagReviewsPayload(
  payload: MediaTagGroupedReviewsPayload | undefined,
  searchQuery = ''
) {
  return useMemo(() => {
    const normalizedQuery = searchQuery.trim().toLowerCase();
    const movieGroups: MediaTagTitleGroup[] = [];
    const seriesGroups: MediaTagTitleGroup[] = [];

    if (!payload) {
      return { movieGroups, seriesGroups, totalReviewsCount: 0 };
    }

    let totalReviewsCount = 0;
    for (const grp of payload.movie_groups) {
      const mapped = mapServerGroupToUi(grp, normalizedQuery);
      if (mapped) {
        totalReviewsCount += mapped.reviews.length;
        movieGroups.push(mapped);
      }
    }
    for (const grp of payload.series_groups) {
      const mapped = mapServerGroupToUi(grp, normalizedQuery);
      if (mapped) {
        totalReviewsCount += mapped.reviews.length;
        seriesGroups.push(mapped);
      }
    }

    return {
      movieGroups,
      seriesGroups,
      totalReviewsCount,
    };
  }, [payload, searchQuery]);
}
