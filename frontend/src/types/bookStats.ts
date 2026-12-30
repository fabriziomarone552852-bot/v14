// src/types/bookStats.ts
// Tipi TypeScript definitivi per Statistiche, Calendario Mensile e Obiettivi Libri (Blocco 5 / 6).

export type BookGoalMode = 'books' | 'pages' | 'both';
export type BookGoalStatus = 'not_set' | 'in_progress' | 'completed' | 'exceeded';

export interface BookYearlyGoalUpdateRequest {
  year: number;
  mode?: BookGoalMode | null;
  books_target?: number | null;
  pages_target?: number | null;
  clear_books_target?: boolean;
  clear_pages_target?: boolean;
}

export interface BookYearlyGoalResponse {
  year: number;
  mode: BookGoalMode;
  books_target: number | null;
  books_current: number;
  books_percentage: number | null;
  books_remaining: number | null;
  books_exceeded_by: number;
  pages_target: number | null;
  pages_current: number;
  pages_percentage: number | null;
  pages_remaining: number | null;
  pages_exceeded_by: number;
  is_configured: boolean;
  status: BookGoalStatus;
}

export interface BookDashboardStatsResponse {
  year: number;
  books_read_this_year: number;
  rereads_this_year: number;
  pages_read_this_year: number;
  audio_minutes_this_year: number;
  total_books_read_all_time: number;
  total_distinct_works_read_all_time: number;
  total_rereads_all_time: number;
  total_pages_read_all_time: number;
  total_audio_minutes_all_time: number;
  total_books_tracked: number;
  books_currently_reading: number;
  books_to_read: number;
  books_on_hold: number;
  books_dropped: number;
  books_read_status_count: number;
  reading_streak_days: number;
  best_streak_days: number;
  last_added_book: string | null;
  last_read_book: string | null;
  goal: BookYearlyGoalResponse;
}

export interface BookDailyPagesAverageResponse {
  avg_pages_per_day: number | null;
  included_pages: number;
  distinct_active_days: number;
  excluded_residual_pages_no_start_date: number;
  has_sufficient_data: boolean;
}

export interface BookMonthlyTrendItem {
  period: string;
  books: number;
  new_reads: number;
  rereads: number;
  pages: number;
  audio_minutes: number;
}

export interface BookDistributionItem {
  key: string;
  label: string;
  count: number;
  percentage: number;
}

export interface BookAuthorStatItem {
  author: string;
  count: number;
  pages: number;
  average_rating: number | null;
}

export interface BookRatingDistributionItem {
  rating: number;
  count: number;
}

export interface BookGenreRatingItem {
  genre: string;
  average_rating: number;
  count: number;
}

export interface BookHighlightItem {
  work_id: number;
  title: string;
  authors: string[];
  cover_url: string | null;
  pages: number | null;
  rating: number | null;
  stars: number | null;
}

export interface BookRereadItem {
  work_id: number;
  title: string;
  reads_count: number;
  rereads_count: number;
  average_stars: number | null;
}

export interface BookWeekdayHabitItem {
  sessions: number;
  pages: number;
  audio_minutes: number;
  avg_pages: number;
}

export interface BookReadingHabitsResponse {
  by_weekday: Record<string, BookWeekdayHabitItem>;
  by_hour: Record<string, number>;
  sessions_with_known_hour_count: number;
  sessions_without_known_hour_count: number;
}

export interface BookRatingsStatsResponse {
  average: number | null;
  rated_count: number;
  unrated_count: number;
  distribution: BookRatingDistributionItem[];
  by_genre: BookGenreRatingItem[];
  top_rated_books: BookHighlightItem[];
}

export interface BookRereadStatsResponse {
  total_new_reads: number;
  total_rereads: number;
  most_reread: BookRereadItem[];
}

export interface BookHighlightsResponse {
  longest_book: BookHighlightItem | null;
  highest_rated_book: BookHighlightItem | null;
}

export interface BookAudioTimeBreakdown {
  days: number;
  hours: number;
  minutes: number;
  total_minutes: number;
}

export interface BookCompletionRate {
  percentage: number;
  read: number;
  reading: number;
  to_read: number;
  on_hold: number;
  dropped: number;
  total_tracked: number;
}

export interface BookFullStatsResponse {
  is_period_filtered: boolean;
  filter_start_date: string | null;
  filter_end_date: string | null;
  total_books_read: number;
  distinct_works_read: number;
  new_reads_count: number;
  rereads_count: number;
  books_without_month_count: number;
  books_year_only_count: number;
  books_unknown_date_count: number;
  books_without_page_total_count: number;
  total_pages_read: number;
  total_audio_minutes: number;
  total_audio_time: BookAudioTimeBreakdown | Record<string, number>;
  avg_pages_per_book: number | null;
  avg_pages_per_day: number | null;
  daily_pages_average: BookDailyPagesAverageResponse;
  reading_streak_days: number;
  best_streak_days: number;
  completion_rate: BookCompletionRate | Record<string, number>;
  status_breakdown: Record<string, number>;
  monthly_trend: BookMonthlyTrendItem[];
  habits: BookReadingHabitsResponse;
  format_distribution: BookDistributionItem[];
  language_distribution: BookDistributionItem[];
  genres_distribution: BookDistributionItem[];
  genres_multi_count_note: string;
  top_authors: BookAuthorStatItem[];
  authors_multi_count_note: string;
  ratings: BookRatingsStatsResponse;
  reread: BookRereadStatsResponse;
  highlights: BookHighlightsResponse;
  goal: BookYearlyGoalResponse;
}

export interface BookCalendarSessionItem {
  session_id: number;
  work_id: number;
  book_title: string;
  cover_url: string | null;
  reading_format: string;
  pages_read: number;
  audio_minutes_delta: number;
  session_rome_hour: number | null;
}

export interface BookCalendarCompletedBookItem {
  log_id: number;
  work_id: number;
  book_title: string;
  cover_url: string | null;
  reading_format: string | null;
  rating: number | null;
  stars: number | null;
  residual_pages: number;
  residual_audio_minutes: number;
  is_reread: boolean;
}

export interface BookReadingCalendarDayResponse {
  date_str: string;
  sessions_count: number;
  session_pages: number;
  residual_pages: number;
  pages_read: number;
  session_audio_minutes: number;
  residual_audio_minutes: number;
  audio_minutes: number;
  books_completed_count: number;
  sessions: BookCalendarSessionItem[];
  completed_books: BookCalendarCompletedBookItem[];
}

export interface BookReadingCalendarMonthResponse {
  year: number;
  month: number;
  start_date: string;
  end_date: string;
  today_rome: string;
  total_sessions: number;
  total_pages: number;
  total_audio_minutes: number;
  total_books_completed: number;
  days: BookReadingCalendarDayResponse[];
}
