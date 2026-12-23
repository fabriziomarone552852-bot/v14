// src/hooks/useMediaTagArchiveData.ts
import { useMemo } from 'react';
import { CategoryGenre, type Category } from '@/types/categories';
import type { Movie } from '@/types/movies';
import type { SeriesSummary, TVSeries } from '@/types/trackers';
import { paginate } from '@/utils/paginationUtils';
import type {
  EnrichedTagItem,
  TagArchiveDataResult,
  TagSortDirection,
  TagSortField,
} from './useTagArchiveData';

interface UseMediaTagArchiveDataOptions {
  categories: Category[];
  movies: Movie[];
  series: ReadonlyArray<SeriesSummary | TVSeries>;
  searchQuery: string;
  currentPage: number;
  pageSize?: number;
  sortField?: TagSortField;
  sortDirection?: TagSortDirection;
}

/**
 * Elabora in RAM i tag media (CategoryGenre.MEDIA_TAG = 6) calcolando i conteggi
 * di utilizzo nelle recensioni Film (monthlyCount) e Serie TV (yearlyCount)
 * per riutilizzare i componenti di archivio TagCloudBoard e TagsTableContainer.
 */
export function useMediaTagArchiveData({
  categories,
  movies,
  series,
  searchQuery,
  currentPage,
  pageSize = 8,
  sortField = 'name',
  sortDirection = 'asc',
}: UseMediaTagArchiveDataOptions): TagArchiveDataResult {
  return useMemo(() => {
    const mediaTags = categories.filter(
      (c) => c.genre === CategoryGenre.MEDIA_TAG || c.genre === 6
    );

    const movieCountByTag = new Map<number, number>();
    const seriesCountByTag = new Map<number, number>();

    for (const m of movies) {
      if (Array.isArray(m.review_tags)) {
        for (const tag of m.review_tags) {
          movieCountByTag.set(
            tag.id,
            (movieCountByTag.get(tag.id) || 0) + (tag.count || 1)
          );
        }
      } else {
        for (const log of m.logs || []) {
          for (const tag of log.tags || []) {
            movieCountByTag.set(tag.id, (movieCountByTag.get(tag.id) || 0) + 1);
          }
        }
      }
    }

    for (const s of series) {
      for (const log of s.logs || []) {
        for (const tag of log.tags || []) {
          seriesCountByTag.set(tag.id, (seriesCountByTag.get(tag.id) || 0) + 1);
        }
      }
    }

    const enrichedList: EnrichedTagItem[] = mediaTags.map((cat) => {
      const movieCount = movieCountByTag.get(cat.id) || 0;
      const seriesCount = seriesCountByTag.get(cat.id) || 0;
      return {
        id: cat.id,
        name: cat.category_name,
        color: cat.colore || '#3B82F6',
        genre: cat.genre,
        totalUsage: movieCount + seriesCount,
        monthlyCount: movieCount,
        yearlyCount: seriesCount,
        associatedReviews: [],
        scale: 1,
      };
    });

    let maxUsageFound = 0;
    for (const item of enrichedList) {
      if (item.totalUsage > maxUsageFound) {
        maxUsageFound = item.totalUsage;
      }
    }

    for (const item of enrichedList) {
      if (maxUsageFound > 0 && item.totalUsage > 0) {
        item.scale = Math.min(
          5,
          Math.max(1, 1 + Math.round((item.totalUsage / maxUsageFound) * 4))
        );
      } else {
        item.scale = 1;
      }
    }

    const query = searchQuery.trim().toLowerCase();
    const filtered = enrichedList.filter((item) => {
      if (!query) return true;
      return item.name.toLowerCase().includes(query);
    });

    const sorted = [...filtered].sort((a, b) => {
      let comparison = 0;
      switch (sortField) {
        case 'totalUsage':
          comparison = a.totalUsage - b.totalUsage;
          break;
        case 'monthlyCount':
          comparison = a.monthlyCount - b.monthlyCount;
          break;
        case 'yearlyCount':
          comparison = a.yearlyCount - b.yearlyCount;
          break;
        case 'name':
        default:
          comparison = a.name.localeCompare(b.name, undefined, { sensitivity: 'base' });
          break;
      }
      return sortDirection === 'asc' ? comparison : -comparison;
    });

    const { paginatedItems: paginated, totalPages } = paginate(
      sorted,
      currentPage,
      pageSize
    );

    const cloudTags = [...enrichedList].sort((a, b) =>
      a.name.localeCompare(b.name, undefined, { sensitivity: 'base' })
    );

    return {
      allTags: cloudTags,
      filteredTags: sorted,
      paginatedTags: paginated,
      totalPages,
      totalCount: sorted.length,
      maxUsage: maxUsageFound,
    };
  }, [categories, movies, series, searchQuery, currentPage, pageSize, sortField, sortDirection]);
}
