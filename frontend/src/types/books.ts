// src/types/books.ts
import type { ReviewComment, TrackerReviewTagItem } from './trackers';
import type { GenreFilterRule } from '@/utils/trackerFilterUtils';

export type BookStatus = 'to_read' | 'reading' | 'read' | 'on_hold' | 'dropped';
export type BookReadingFormat = 'paperback' | 'hardcover' | 'ebook' | 'audiobook';
export type BookProgressUnit = 'pages' | 'percent';

export const BOOK_FORMAT_OPTIONS: { value: BookReadingFormat; label: string; shortLabel: string }[] = [
  { value: 'paperback', label: 'Brossura', shortLabel: 'Brossura' },
  { value: 'hardcover', label: 'Copertina rigida', shortLabel: 'Rigida' },
  { value: 'ebook', label: 'eBook', shortLabel: 'eBook' },
  { value: 'audiobook', label: 'Audiolibro', shortLabel: 'Audio' },
];

export const BOOK_FORMAT_LABELS: Record<BookReadingFormat, string> = {
  paperback: 'Brossura',
  hardcover: 'Copertina rigida',
  ebook: 'eBook',
  audiobook: 'Audiolibro',
};

export function getBookFormatLabel(format?: string | null): string {
  if (!format) return '';
  return BOOK_FORMAT_LABELS[format as BookReadingFormat] || format;
}

export interface UserBookReadingSession {
  id: number;
  user_id: number;
  book_id: number;
  session_date: string;
  from_page?: number | null;
  to_page?: number | null;
  pages_read: number;
  from_percent?: number | null;
  to_percent?: number | null;
  percent_delta?: number | null;
  duration_minutes?: number | null;
  note?: string | null;
  created_at: string;
}

export interface UserBookLog {
  id: number;
  user_id: number;
  book_id: number;
  /** Scala DB 1..10 (0.5..5.0 stelle * 2) */
  rating?: number | null;
  notes?: string | null;
  review_visibility: string;
  reading_format?: BookReadingFormat | string | null;
  started_at?: string | null;
  finished_at?: string | null;
  created_at: string;
  updated_at: string;
  comments: ReviewComment[];
  tags?: TrackerReviewTagItem[];
}

export interface FriendBookLog {
  id: number;
  friend_id: number;
  friend_name: string;
  friend_avatar?: string | null;
  status: string;
  rating?: number | null;
  notes?: string | null;
  review_visibility: string;
  reading_format?: BookReadingFormat | string | null;
  finished_at?: string | null;
  comments: ReviewComment[];
  tags?: TrackerReviewTagItem[];
}

export interface BookQuote {
  id: number;
  user_id: number;
  book_id: number;
  quote_text: string;
  page_number?: number | null;
  created_at: string;
  book_title?: string | null;
  book_cover_url?: string | null;
  book_authors?: string | null;
}

export interface Book {
  id: number;
  book_id: number;
  google_books_id?: string | null;
  open_library_key?: string | null;
  isbn_10?: string | null;
  isbn_13?: string | null;
  source: 'google_books' | 'open_library' | 'manual' | string;

  title: string;
  subtitle?: string | null;
  original_title?: string | null;
  authors: string[];
  authors_text?: string | null;
  overview?: string | null;
  publisher?: string | null;
  published_date?: string | null;
  italy_release_date?: string | null;
  published_year?: number | null;
  page_count?: number | null;
  effective_page_count?: number | null;
  language?: string | null;
  genres?: string | null;
  cover_url?: string | null;
  /** Alias di compatibilità con componenti shared (TrackerCard, RandomTrackerModal, ecc.) */
  poster_path?: string | null;
  average_rating?: number | null;
  series_name?: string | null;
  series_position?: number | null;

  // Tracking utente
  status: BookStatus | string;
  current_page: number;
  progress_percent: number;
  progress_unit: BookProgressUnit | string;
  total_pages_override?: number | null;
  preferred_format?: BookReadingFormat | string | null;
  is_rereading: boolean;
  obtained_at?: string | null;
  is_obtained?: boolean;
  custom_poster_path?: string | null;
  custom_backdrop_path?: string | null;
  custom_title?: string | null;
  custom_authors?: string[] | null;
  custom_series_name?: string | null;
  custom_series_position?: number | null;
  started_at?: string | null;
  added_at?: string | null;
  updated_at?: string | null;

  read_count: number;
  my_rating?: number | null;
  my_last_finished_at?: string | null;

  logs: UserBookLog[];
  reading_sessions: UserBookReadingSession[];
  quotes: BookQuote[];
}

export interface BookSearchResult {
  external_id: string;
  google_books_id?: string | null;
  open_library_key?: string | null;
  isbn_10?: string | null;
  isbn_13?: string | null;
  source: string;
  title: string;
  subtitle?: string | null;
  authors: string[];
  overview?: string | null;
  publisher?: string | null;
  published_date?: string | null;
  italy_release_date?: string | null;
  published_year?: number | null;
  page_count?: number | null;
  language?: string | null;
  genres?: string | null;
  cover_url?: string | null;
  average_rating?: number | null;
  existing_book_id?: number | null;
}

export interface BookPreviewEnrichment {
  cover_url?: string | null;
  italy_release_date?: string | null;
  publisher?: string | null;
  isbn_13?: string | null;
  isbn_10?: string | null;
  page_count?: number | null;
  genres?: string | null;
}

export interface BookPaginatedSearch {
  page: number;
  results: BookSearchResult[];
  total_pages: number;
  total_results: number;
  provider: string;
}

export interface BookRecommendationItem {
  id: string;
  big_book_id?: number | null;
  google_books_id?: string | null;
  open_library_key?: string | null;
  isbn_10?: string | null;
  isbn_13?: string | null;
  title: string;
  subtitle?: string | null;
  authors: string[];
  overview?: string | null;
  publisher?: string | null;
  published_date?: string | null;
  published_year?: number | null;
  page_count?: number | null;
  language?: string | null;
  genres?: string | null;
  cover_url?: string | null;
  average_rating?: number | null;
  source: 'big_book_api' | 'apple_books' | 'google_books' | 'open_library' | string;
  existing_book_id?: number | null;
}

export interface BookRecommendationsResponse {
  book_id: number;
  provider:
    | 'big_book_api'
    | 'genre_cascade_preview'
    | 'genre_cascade_fallback'
    | 'genre_cascade_no_key'
    | 'genre_cascade_quota_fallback'
    | 'google_books_fallback'
    | 'google_books_no_key'
    | 'google_books_quota_fallback'
    | 'none'
    | string;
  recommendations: BookRecommendationItem[];
  cached: boolean;
}

export interface BookManualCreatePayload {
  title: string;
  subtitle?: string | null;
  authors: string[];
  overview?: string | null;
  publisher?: string | null;
  published_date?: string | null;
  italy_release_date?: string | null;
  page_count?: number | null;
  isbn_10?: string | null;
  isbn_13?: string | null;
  language?: string | null;
  genres?: string | null;
  cover_url?: string | null;
  series_name?: string | null;
  series_position?: number | null;
  status: BookStatus;
  preferred_format?: BookReadingFormat | null;
}

export interface BookUpdatePayload {
  status?: BookStatus;
  current_page?: number;
  progress_percent?: number;
  progress_unit?: BookProgressUnit;
  total_pages_override?: number | null;
  preferred_format?: BookReadingFormat | null;
  is_rereading?: boolean;
  obtained_at?: string | null;
  is_obtained?: boolean;
  custom_poster_path?: string | null;
  custom_backdrop_path?: string | null;
  custom_title?: string | null;
  custom_authors?: string[] | null;
  custom_series_name?: string | null;
  custom_series_position?: number | null;
  started_at?: string | null;
  italy_release_date?: string | null;
}

export interface BookProgressPayload {
  current_page?: number;
  progress_percent?: number;
  progress_unit?: BookProgressUnit;
  duration_minutes?: number | null;
  note?: string | null;
  session_date?: string | null;
  mark_as_read?: boolean;
}

export interface BookLogCreatePayload {
  rating?: number | null;
  notes?: string | null;
  review_visibility?: string;
  reading_format?: BookReadingFormat | null;
  started_at?: string | null;
  finished_at?: string | null;
  tag_ids?: number[];
  is_historic?: boolean;
}

export interface BookLogUpdatePayload {
  rating?: number | null;
  notes?: string | null;
  review_visibility?: string;
  reading_format?: BookReadingFormat | null;
  started_at?: string | null;
  finished_at?: string | null;
  tag_ids?: number[];
}

export interface BookFilters {
  keyword: string;
  globalSearch: boolean;
  status: 'all' | BookStatus;
  genres: GenreFilterRule;
  authors: string[];
  formats: BookReadingFormat[];
  years: string[];
  listId: number | null;
  sortBy:
    | 'last_review_date'
    | 'added_desc'
    | 'title_asc'
    | 'rating_desc'
    | 'year_desc'
    | 'pages_desc'
    | 'progress_desc';
}

export interface BookDashboardStats {
  books_read_this_year: number;
  pages_read_this_year: number;
  total_books_tracked: number;
  books_currently_reading: number;
  books_to_read: number;
  last_added_book?: string | null;
  last_read_book?: string | null;
}

export interface BookCalendarDayEntry {
  type: 'session' | 'completed';
  book_id: number;
  title: string;
  poster_path?: string | null;
  pages_read?: number;
  to_page?: number | null;
  to_percent?: number | null;
  duration_minutes?: number | null;
  rating?: number | null;
}

export interface BookFullStats {
  total_pages_read: number;
  total_books_read: number;
  avg_pages_per_book: number;
  avg_pages_per_day: number;
  reading_streak_days: number;
  best_streak_days: number;
  completion_rate: {
    percentage: number;
    read: number;
    reading: number;
    to_read: number;
    total: number;
  };
  status_breakdown: Record<BookStatus, number>;
  genres_distribution: { genre: string; count: number; percentage: number }[];
  format_distribution: { platform: string; count: number; percentage: number }[];
  top_authors: { author: string; count: number }[];
  monthly_trend: { month: string; count: number; pages: number }[];
  habits: {
    by_day_of_week: Record<string, number>;
    avg_pages_by_day_of_week: Record<string, number>;
    by_hour: Record<number, number>;
    reading_streak_days: number;
    best_streak_days: number;
  };
  ratings: {
    average: number | null;
    total_rated: number;
    distribution: { rating: number; count: number }[];
    top_books: {
      id: number;
      title: string;
      poster_path?: string | null;
      rating: number;
      subtitle?: string;
    }[];
    avg_by_genre: { genre: string; avg_rating: number; count: number }[];
  };
  reread: {
    total_rereads: number;
    exploration_percentage: number;
    nostalgia_percentage: number;
    most_reread: {
      id: number;
      title: string;
      poster_path?: string | null;
      watch_count: number;
    }[];
  };
  calendar: {
    days: Record<string, BookCalendarDayEntry[]>;
  };
}

export type BookDetailTarget =
  | Book
  | BookSearchResult
  | { id: number; book_id?: number; title?: string; cover_url?: string | null };

export function isBookSearchResult(target: BookDetailTarget): target is BookSearchResult {
  return 'external_id' in target && !('logs' in target);
}

export function extractBookId(target: BookDetailTarget): number {
  if (isBookSearchResult(target)) {
    return target.existing_book_id ?? 0;
  }
  return 'book_id' in target && target.book_id ? target.book_id : target.id;
}

function normBookKey(value?: string | null): string {
  if (!value) return '';
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]/g, '');
}

export function findMatchingTrackedBook(
  allBooks: Book[],
  target: BookDetailTarget | null | undefined
): Book | undefined {
  if (!target) return undefined;
  const targetId = extractBookId(target);
  if (targetId > 0) {
    const byId = allBooks.find((b) => b.book_id === targetId);
    if (byId) return byId;
  }
  if (isBookSearchResult(target)) {
    const byExtId = allBooks.find(
      (b) =>
        (target.google_books_id && b.google_books_id === target.google_books_id) ||
        (target.open_library_key && b.open_library_key === target.open_library_key) ||
        (target.isbn_13 && b.isbn_13 === target.isbn_13) ||
        (target.isbn_10 && b.isbn_10 === target.isbn_10)
    );
    if (byExtId) return byExtId;

    if (target.cover_url) {
      const targetCover = target.cover_url.trim();
      const byCover = allBooks.find((b) => b.cover_url && b.cover_url.trim() === targetCover);
      if (byCover) return byCover;
    }

    // Do NOT collide distinct editions (different ISBN / Google ID / Apple cover) by title alone.
    const hasEditionIdentifier = Boolean(
      target.google_books_id ||
        target.open_library_key ||
        target.isbn_13 ||
        target.isbn_10 ||
        target.cover_url
    );
    if (hasEditionIdentifier) return undefined;

    const targetNormTitle = normBookKey(target.title);
    if (!targetNormTitle) return undefined;
    const targetFirstAuthor = normBookKey(target.authors?.[0]);
    return allBooks.find((b) => {
      if (normBookKey(b.title) !== targetNormTitle) return false;
      if (!targetFirstAuthor || !b.authors?.length) return true;
      return b.authors.some((a) => normBookKey(a) === targetFirstAuthor);
    });
  }
  return undefined;
}

export function searchResultToPreviewBook(res: BookSearchResult): Book {
  return {
    id: res.existing_book_id ?? 0,
    book_id: res.existing_book_id ?? 0,
    google_books_id: res.google_books_id ?? null,
    open_library_key: res.open_library_key ?? null,
    isbn_10: res.isbn_10 ?? null,
    isbn_13: res.isbn_13 ?? null,
    source: res.source,
    title: res.title,
    subtitle: res.subtitle ?? null,
    original_title: null,
    authors: res.authors || [],
    authors_text: (res.authors || []).join(', ') || null,
    overview: res.overview ?? null,
    publisher: res.publisher ?? null,
    published_date: res.published_date ?? null,
    italy_release_date: res.italy_release_date ?? null,
    published_year: res.published_year ?? null,
    page_count: res.page_count ?? null,
    effective_page_count: res.page_count ?? null,
    language: res.language ?? null,
    genres: res.genres ?? null,
    cover_url: res.cover_url ?? null,
    poster_path: res.cover_url ?? null,
    average_rating: res.average_rating ?? null,
    series_name: null,
    series_position: null,
    status: 'untracked',
    current_page: 0,
    progress_percent: 0,
    progress_unit: res.page_count && res.page_count > 0 ? 'pages' : 'percent',
    total_pages_override: null,
    preferred_format: null,
    is_rereading: false,
    obtained_at: null,
    is_obtained: false,
    custom_poster_path: null,
    custom_backdrop_path: null,
    custom_title: null,
    custom_authors: null,
    custom_series_name: null,
    custom_series_position: null,
    started_at: null,
    added_at: null,
    updated_at: null,
    read_count: 0,
    my_rating: null,
    my_last_finished_at: null,
    logs: [],
    reading_sessions: [],
    quotes: [],
  };
}
