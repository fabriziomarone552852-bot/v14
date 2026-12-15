// src/hooks/queries/useBookQueries.ts
import { useQuery, useInfiniteQuery } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import type {
  Book,
  BookDashboardStats,
  BookFullStats,
  BookPaginatedSearch,
  BookPreviewEnrichment,
  BookQuote,
  BookRecommendationItem,
  BookRecommendationsResponse,
  BookSearchResult,
  FriendBookLog,
} from '@/types/books';
import type { StatsPeriodRange } from '@/types/statsPeriod';

export const BOOKS_QUERY_KEY = ['trackers', 'books'] as const;
export const BOOK_STATS_QUERY_KEY = ['trackers', 'books', 'stats'] as const;
export const BOOK_FULL_STATS_QUERY_KEY = ['trackers', 'books', 'full-stats'] as const;
export const BOOK_QUOTES_QUERY_KEY = ['trackers', 'books', 'quotes'] as const;

export const useMyBooks = () => {
  return useQuery<Book[]>({
    queryKey: BOOKS_QUERY_KEY,
    queryFn: async () => {
      const res = await api.get<Book[]>('/trackers/books');
      return res || [];
    },
    staleTime: 1000 * 60 * 15, // 15 minuti (le mutazioni aggiornano ottimisticamente a 0ms)
    refetchOnWindowFocus: false,
  });
};

export const useBookDetail = (bookId: number | null | undefined, enabled = true) => {
  return useQuery<Book>({
    queryKey: ['trackers', 'books', 'detail', bookId],
    queryFn: async () => {
      const res = await api.get<Book>(`/trackers/books/${bookId}`);
      if (!res) throw new Error('Libro non trovato');
      return res;
    },
    enabled: Boolean(bookId) && enabled,
    staleTime: 1000 * 60 * 2,
  });
};

export const useBookDashboardStats = () => {
  return useQuery<BookDashboardStats>({
    queryKey: BOOK_STATS_QUERY_KEY,
    queryFn: async () => {
      const res = await api.get<BookDashboardStats>('/trackers/books/stats');
      return (
        res || {
          books_read_this_year: 0,
          pages_read_this_year: 0,
          total_books_tracked: 0,
          books_currently_reading: 0,
          books_to_read: 0,
        }
      );
    },
    staleTime: 1000 * 60 * 2,
  });
};

export const useBookFullStats = (period?: StatsPeriodRange) => {
  const startDate = period?.startDate ?? null;
  const endDate = period?.endDate ?? null;

  return useQuery<BookFullStats>({
    queryKey: [...BOOK_FULL_STATS_QUERY_KEY, startDate, endDate],
    queryFn: async () => {
      const params = new URLSearchParams();
      if (startDate) params.set('start_date', startDate);
      if (endDate) params.set('end_date', endDate);
      const qs = params.toString();
      const res = await api.get<BookFullStats>(`/trackers/books/full-stats${qs ? `?${qs}` : ''}`);
      if (!res) throw new Error('Errore caricamento statistiche libri');
      return res;
    },
    staleTime: 1000 * 60 * 2,
  });
};

export const useBookQuotes = () => {
  return useQuery<BookQuote[]>({
    queryKey: BOOK_QUOTES_QUERY_KEY,
    queryFn: async () => {
      const res = await api.get<BookQuote[]>('/trackers/books/quotes');
      return res || [];
    },
    staleTime: 1000 * 60 * 5,
  });
};

export const useBookFriendsReviews = (bookId: number | null | undefined, enabled = true) => {
  return useQuery<FriendBookLog[]>({
    queryKey: ['trackers', 'books', 'friends-reviews', bookId],
    queryFn: async () => {
      const res = await api.get<FriendBookLog[]>(`/trackers/books/${bookId}/friends-reviews`);
      return res || [];
    },
    enabled: Boolean(bookId) && enabled,
    staleTime: 1000 * 60 * 2,
  });
};

export const useInfiniteSearchBooks = (query: string, enabled = true) => {
  const trimmed = query.trim();
  return useInfiniteQuery<BookPaginatedSearch>({
    queryKey: ['trackers', 'books', 'search', trimmed],
    initialPageParam: 1,
    queryFn: async ({ pageParam }) => {
      const params = new URLSearchParams();
      params.set('query', trimmed);
      params.set('page', String(pageParam || 1));
      params.set('lang', 'it');
      const res = await api.get<BookPaginatedSearch>(`/trackers/books/search?${params.toString()}`);
      return (
        res || {
          page: 1,
          results: [],
          total_pages: 0,
          total_results: 0,
          provider: 'google_books',
        }
      );
    },
    getNextPageParam: (lastPage) =>
      lastPage.page < lastPage.total_pages ? lastPage.page + 1 : undefined,
    enabled: enabled && trimmed.length >= 2,
    staleTime: 1000 * 60 * 5,
  });
};

export const useBookRecommendations = (bookId: number | null | undefined, enabled = true) => {
  return useQuery<BookRecommendationsResponse>({
    queryKey: ['trackers', 'books', 'recommendations', bookId],
    queryFn: async () => {
      const res = await api.get<BookRecommendationsResponse>(
        `/trackers/books/${bookId}/recommendations`
      );
      return (
        res || {
          book_id: bookId || 0,
          provider: 'none',
          recommendations: [],
          cached: false,
        }
      );
    },
    enabled: Boolean(bookId) && enabled,
    staleTime: 1000 * 60 * 30,
  });
};

export const usePreviewBookRecommendations = (
  target: BookSearchResult | null,
  enabled = true
) => {
  const title = target?.title?.trim() || '';
  const genres = target?.genres?.trim() || '';
  const author = target?.authors?.[0]?.trim() || '';

  return useQuery<BookRecommendationsResponse>({
    queryKey: [
      'trackers',
      'books',
      'recommendations-preview',
      target?.external_id ?? null,
      title,
      genres,
    ],
    queryFn: async () => {
      const params = new URLSearchParams();
      params.set('title', title);
      if (genres) params.set('genres', genres);
      if (author) params.set('author', author);
      if (target?.google_books_id) params.set('google_books_id', target.google_books_id);
      if (target?.isbn_13) params.set('isbn_13', target.isbn_13);
      const res = await api.get<BookRecommendationsResponse>(
        `/trackers/books/recommendations/preview?${params.toString()}`
      );
      return (
        res || {
          book_id: 0,
          provider: 'genre_cascade_preview',
          recommendations: [],
          cached: false,
        }
      );
    },
    enabled: Boolean(target && title) && enabled,
    staleTime: 1000 * 60 * 30,
  });
};

const GENERIC_GENRE_TOKENS = new Set([
  'fiction',
  'juvenile fiction',
  'general',
  'nonfiction',
  'non-fiction',
  'juvenile nonfiction',
  'books',
  'libri',
  'ebook',
  'ebooks',
]);

const hasGenericOrMissingGenres = (genres?: string | null): boolean => {
  if (!genres || !genres.trim()) return true;
  const parts = genres
    .split(/[,/]/)
    .map((p) => p.trim().toLowerCase())
    .filter(Boolean);
  return parts.length === 0 || parts.every((p) => GENERIC_GENRE_TOKENS.has(p));
};

export const useEnrichBookPreview = (
  target: BookSearchResult | null,
  enabled = true
) => {
  const hasHdCover = Boolean(
    target?.cover_url &&
      (target.cover_url.includes('mzstatic.com') || target.cover_url.includes('covers.openlibrary.org'))
  );
  const needsGenres = hasGenericOrMissingGenres(target?.genres);
  const needsEnrichment = Boolean(
    target &&
      (!hasHdCover ||
        !target.page_count ||
        !target.publisher ||
        !target.italy_release_date ||
        !target.isbn_13 ||
        needsGenres)
  );

  return useQuery<BookPreviewEnrichment | null>({
    queryKey: [
      'trackers',
      'books',
      'enrich-preview',
      target?.external_id ?? null,
      target?.title ?? '',
      target?.isbn_13 ?? null,
      target?.genres ?? null,
    ],
    queryFn: async () => {
      if (!target) return null;
      const params = new URLSearchParams();
      params.set('title', target.title);
      if (target.authors?.[0]) params.set('author', target.authors[0]);
      if (target.isbn_13) params.set('isbn_13', target.isbn_13);
      if (target.isbn_10) params.set('isbn_10', target.isbn_10);
      if (target.cover_url) params.set('cover_url', target.cover_url);
      if (target.published_date) params.set('published_date', target.published_date);
      if (target.publisher) params.set('publisher', target.publisher);
      if (target.page_count) params.set('page_count', String(target.page_count));
      if (target.genres) params.set('genres', target.genres);
      const res = await api.get<BookPreviewEnrichment>(
        `/trackers/books/enrich-preview?${params.toString()}`
      );
      return res || null;
    },
    enabled: Boolean(target) && enabled && needsEnrichment,
    staleTime: 1000 * 60 * 30,
  });
};

export const useResolveBookPreview = (
  rec: BookRecommendationItem | null,
  enabled = true
) => {
  const needsRemoteHydration = Boolean(
    rec &&
      (!rec.overview ||
        rec.authors.length === 0 ||
        !rec.page_count ||
        !rec.publisher ||
        !rec.cover_url)
  );

  return useQuery<BookSearchResult | null>({
    queryKey: [
      'trackers',
      'books',
      'resolve-preview',
      rec?.id ?? null,
      rec?.title ?? '',
      rec?.google_books_id ?? null,
      rec?.isbn_13 ?? null,
    ],
    queryFn: async () => {
      if (!rec) return null;
      const params = new URLSearchParams();
      params.set('title', rec.title);
      if (rec.authors.length > 0) params.set('author', rec.authors[0]);
      if (rec.isbn_13) params.set('isbn_13', rec.isbn_13);
      if (rec.google_books_id) params.set('google_books_id', rec.google_books_id);
      const res = await api.get<BookSearchResult | null>(
        `/trackers/books/resolve-preview?${params.toString()}`
      );
      return res || null;
    },
    enabled: Boolean(rec) && enabled && needsRemoteHydration,
    staleTime: 1000 * 60 * 30,
  });
};
