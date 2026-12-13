// src/hooks/trackers/useBookFilterOptions.ts
import { useMemo } from 'react';
import type { Book, BookFilters } from '@/types/books';
import { EMPTY_GENRE_FILTER, isGenreFilterActive } from '@/utils/trackerFilterUtils';

export const DEFAULT_BOOK_FILTERS: BookFilters = {
  keyword: '',
  globalSearch: false,
  status: 'all',
  genres: { ...EMPTY_GENRE_FILTER },
  authors: [],
  formats: [],
  years: [],
  listId: null,
  sortBy: 'last_review_date',
};

export function hasActiveBookFilters(filters: BookFilters): boolean {
  return Boolean(
    filters.keyword.trim() ||
      filters.globalSearch ||
      filters.status !== 'all' ||
      isGenreFilterActive(filters.genres) ||
      filters.authors.length > 0 ||
      filters.formats.length > 0 ||
      filters.years.length > 0 ||
      filters.listId !== null ||
      filters.sortBy !== 'last_review_date'
  );
}

export function useBookFilterOptions(books: Book[] | undefined) {
  return useMemo(() => {
    const genreSet = new Set<string>();
    const authorSet = new Set<string>();
    const yearSet = new Set<string>();

    for (const b of books || []) {
      if (b.genres) {
        for (const g of b.genres.split(',')) {
          const clean = g.trim();
          if (clean) genreSet.add(clean);
        }
      }
      for (const a of b.authors || []) {
        const clean = a.trim();
        if (clean) authorSet.add(clean);
      }
      if (b.published_year) {
        yearSet.add(String(b.published_year));
      }
    }

    return {
      availableGenres: Array.from(genreSet).sort((a, b) => a.localeCompare(b, 'it')),
      availableAuthors: Array.from(authorSet).sort((a, b) => a.localeCompare(b, 'it')),
      availableYears: Array.from(yearSet).sort((a, b) => Number(b) - Number(a)),
    };
  }, [books]);
}
