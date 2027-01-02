// src/types/bookStats.ts
// Tipi TypeScript definitivi per Statistiche, Calendario Mensile e Obiettivi Libri (Blocco 7C-BIS).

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
  books_target: number;
  books_current: number;
  books_percentage: number;
  books_remaining: number;
  books_exceeded_by: number;
  pages_target: number;
  pages_current: number;
  pages_percentage: number;
  pages_remaining: number;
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

export interface BookReadingSpeedResponse {
  pages_per_day: number | null;
  pages_in_window: number;
  window_days: number;
  is_clamped_since_first_read: boolean;
  is_period_average?: boolean;
}

export interface BookWatchlistForecastResponse {
  estimated_date: string | null;
  remaining_pages: number;
  daily_pace: number | null;
}

export interface BookBingeRecordResponse {
  max_pages: number;
  best_day: string | null;
}

export interface BookRecentWindowsResponse {
  books_last_30_days: number;
  pages_last_30_days: number;
  books_last_365_days: number;
  pages_last_365_days: number;
}

export interface BookGraveyardItem {
  work_id: number;
  title: string;
  date: string | null;
}

export interface BookGraveyardResponse {
  abandoned: BookGraveyardItem[];
  on_hold: BookGraveyardItem[];
}

export interface BookHabitDayItem {
  label: string;
  pages: number;
  audio_minutes: number;
}

export interface BookMonthlyTrendItem {
  period: string;
  books: number;
  new_reads: number;
  rereads: number;
  pages: number;
  audio_minutes: number;
}

export interface BookTimeTrendItem {
  period: string;
  pages: number;
  books: number;
  audio_minutes: number;
}

export interface BookDistributionItem {
  key: string;
  label: string;
  count: number;
  percentage: number;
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

export interface BookGuiltyPleasureItem {
  work_id: number;
  title: string;
  reads_count: number;
  average_stars: number;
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
  guilty_pleasures: BookGuiltyPleasureItem[];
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
  avg_pages_per_book: number | null;
  avg_pages_per_day: number | null;
  daily_pages_average: BookDailyPagesAverageResponse;
  reading_speed_30d: BookReadingSpeedResponse;
  watchlist_forecast: BookWatchlistForecastResponse;
  binge_record: BookBingeRecordResponse;
  recent_windows: BookRecentWindowsResponse;
  graveyard: BookGraveyardResponse;
  reading_streak_days: number;
  best_streak_days: number;
  completion_rate: BookCompletionRate | Record<string, number>;
  status_breakdown: Record<string, number>;
  recent_7_days: BookHabitDayItem[];
  time_is_audiobook_only: boolean;
  monthly_trend: BookMonthlyTrendItem[];
  time_trend: Record<string, BookTimeTrendItem[]>;
  format_distribution: BookDistributionItem[];
  genres_distribution: BookDistributionItem[];
  genres_completed_distribution: BookDistributionItem[];
  ratings: BookRatingsStatsResponse;
  reread: BookRereadStatsResponse;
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

export interface BookAuthorStatItem {
  author_key: string;
  display_name: string;
  photo_url: string | null;
  books_count: number;
  percentage: number;
  last_read_date: string | null;
  context_work_id: number | null;
}

export interface BookSagaStatItem {
  saga_id: number;
  name: string;
  cover_url: string | null;
  read_volumes: number;
  total_volumes: number | null;
  total_reliable: boolean;
  percentage: number | null;
  is_completed: boolean;
  next_volume_title: string | null;
  next_volume_position: string | null;
  last_read_work_id: number;
  last_read_date: string | null;
}

export interface BookAuthorsSagasStatsResponse {
  is_period_filtered: boolean;
  filter_start_date: string | null;
  filter_end_date: string | null;
  total_distinct_books_read: number;
  authors: BookAuthorStatItem[];
  in_progress_sagas: BookSagaStatItem[];
  completed_sagas: BookSagaStatItem[];
}
