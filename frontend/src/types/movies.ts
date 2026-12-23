// src/types/movies.ts
import type { ReviewComment, TrackerReviewTagItem } from './trackers';
import type { GenreFilterRule } from '@/utils/trackerFilterUtils';
import type {
  MediaCreditMember,
  MediaCreditPerson,
  PeopleFilterMode,
  ResolvedPersonRef,
} from './people';

export interface MovieWatchProvider {
  provider_id: number;
  provider_name: string;
  logo_path?: string | null;
}

export interface MovieSummaryCredit {
  id: number;
  name: string;
}

export interface MovieSummaryTagCount extends TrackerReviewTagItem {
  count: number;
}

export interface TMDBMovie {
  tmdb_id: number;
  title: string;
  original_title?: string | null;
  overview?: string | null;
  poster_path?: string | null;
  backdrop_path?: string | null;
  genres?: string | null;
  runtime?: number | null;
  release_date?: string | null;
  italy_release_date?: string | null;
  vote_average?: number | null;
  collection_id?: number | null;
  collection_name?: string | null;
  collection_poster_path?: string | null;
  collection_backdrop_path?: string | null;
  watch_providers?: MovieWatchProvider[] | null;
  providers_synced_at?: string | null;
  credits_summary?: MediaCreditMember[] | null;
  last_sync_at?: string;
}

export interface UserMovieLog {
  id: number;
  user_id: number;
  movie_tmdb_id: number;
  /** Scala DB 1..10 (0.5..5.0 stelle * 2). Usare dbRatingToStars / calculateMovieRating per la UI. */
  rating?: number | null;
  notes?: string | null;
  review_visibility: string;
  viewing_platform_id?: number | null;
  viewing_platform_name?: string | null;
  watched_at?: string | null;
  created_at: string;
  updated_at: string;
  comments: ReviewComment[];
  tags?: TrackerReviewTagItem[];
}

export interface MovieQuote {
  id: number;
  user_id: number;
  movie_tmdb_id: number;
  quote_text: string;
  created_at: string;
  movie_title?: string | null;
  movie_poster_path?: string | null;
}

export interface UserMovieTracking {
  id: number;
  movie_tmdb_id?: number;
  status: 'to_watch' | 'watched' | string;
  is_rewatching: boolean;
  obtained_at?: string | null;
  is_obtained?: boolean;
  custom_poster_path?: string | null;
  custom_backdrop_path?: string | null;
  added_at?: string | null;
  updated_at?: string | null;
  watch_count: number;
  reviews_count?: number;
  /** Media dei voti validi in scala DB 1..10. Usare calculateMovieRating / dbRatingToStars per la scala UI 0.5..5.0. */
  my_rating?: number | null;
  my_last_watched_at?: string | null;
  viewing_platforms?: string[];
  review_tags?: MovieSummaryTagCount[];
  logs?: UserMovieLog[];
  quotes?: MovieQuote[];
}

export type Movie = TMDBMovie & UserMovieTracking;
export type MovieSummary = Movie;

export interface MovieDetail extends Movie {
  logs: UserMovieLog[];
  quotes: MovieQuote[];
}

export interface MediaTagReviewItemResponse {
  log_id: number;
  rating?: number | null;
  notes: string;
  updated_at?: string | null;
  review_visibility: string;
  viewing_platform_name?: string | null;
  tags: TrackerReviewTagItem[];
}

export interface MediaTagGroupResponse {
  media_type: 'movie' | 'tv';
  tmdb_id: number;
  title: string;
  year?: string | null;
  poster_path?: string | null;
  custom_poster_path?: string | null;
  status?: string | null;
  tmdb_status?: string | null;
  reviews: MediaTagReviewItemResponse[];
}

export interface MediaTagGroupedReviewsPayload {
  tag_id: number;
  movie_groups: MediaTagGroupResponse[];
  series_groups: MediaTagGroupResponse[];
  total_reviews_count: number;
}

export interface MovieCastMember {
  id: number;
  name: string;
  character?: string | null;
  profile_path?: string | null;
}

export interface MovieRecommendation {
  id: number;
  title: string;
  poster_path?: string | null;
  backdrop_path?: string | null;
  vote_average?: number | null;
  release_date?: string | null;
}

export interface MovieCollectionPart {
  id: number;
  title: string;
  overview?: string | null;
  poster_path?: string | null;
  backdrop_path?: string | null;
  release_date?: string | null;
  vote_average?: number | null;
  status?: string | null;
  in_watchlist: boolean;
  is_watched: boolean;
  my_rating?: number | null;
}

export interface MovieCollectionDetail {
  id: number;
  name: string;
  overview?: string | null;
  poster_path?: string | null;
  backdrop_path?: string | null;
  parts: MovieCollectionPart[];
}

export interface MovieExtras {
  cast: MovieCastMember[];
  director?: string | null;
  directors?: MediaCreditPerson[];
  recommendations: MovieRecommendation[];
  collection?: MovieCollectionDetail | null;
}

export interface FriendMovieLog {
  id: number;
  friend_id: number;
  friend_name: string;
  friend_avatar?: string | null;
  status: string;
  rating?: number | null;
  notes?: string | null;
  review_visibility: string;
  watched_at?: string | null;
  viewing_platform_name?: string | null;
  comments: ReviewComment[];
  tags?: TrackerReviewTagItem[];
}

export interface TMDBMovieSearchResult {
  id: number;
  title: string;
  original_title?: string | null;
  overview?: string | null;
  poster_path?: string | null;
  backdrop_path?: string | null;
  release_date?: string | null;
  italy_release_date?: string | null;
  vote_average?: number | null;
}

export interface TMDBPaginatedMovieSearch {
  page: number;
  results: TMDBMovieSearchResult[];
  total_pages: number;
  total_results: number;
  resolved_people?: ResolvedPersonRef[];
}

export interface UpcomingMovie {
  movie_tmdb_id: number;
  title: string;
  poster_path?: string | null;
  backdrop_path?: string | null;
  release_date?: string | null;
  italy_release_date?: string | null;
  is_recent_release: boolean;
  days_since_release?: number | null;
  is_watched: boolean;
}

export interface MovieDashboardStats {
  movies_watched_this_year: number;
  total_movies_tracked: number;
  movies_in_watchlist: number;
  last_added_movie?: string | null;
  last_watched_movie?: string | null;
}

export interface MovieWatchCalendarItem {
  log_id: number;
  date_str: string;
  movie_tmdb_id: number;
  movie_title: string;
  poster_path?: string | null;
  watched_at: string;
  rating?: number | null;
  notes?: string | null;
  platform_name?: string | null;
}

export interface MovieCollectionSummaryItem {
  collection_id: number;
  part_ids: number[];
  poster_path?: string | null;
}

export type MovieCollectionsSummaryMap = Record<string, MovieCollectionSummaryItem>;

export interface MovieFullStats {
  total_watch_time: {
    days: number;
    hours: number;
    minutes: number;
    total_minutes: number;
  };
  completion_rate: {
    percentage: number;
    watched: number;
    to_watch: number;
  };
  watchlist_forecast: {
    estimated_date: string | null;
  };
  personal_records: {
    max_movies_in_day: string;
    max_movies_day: string | null;
  };
  general_stats: {
    movies_last_month: number;
    movies_last_year: number;
    hours_last_month: number;
    hours_last_year: number;
    minutes_last_month?: number;
    minutes_last_year?: number;
    movies_watched_total: number;
    movies_to_watch_total: number;
  };
  ratings_distribution: { rating: number; count: number }[];
  ratings_by_genre: { genre: string; average_rating: number }[];
  top_10_movies: { title: string; rating: number }[];
  most_rewatched: { title: string; rewatch_count: number; rating?: number | null }[];
  rewatch_comparison?: {
    first_watch_hours: number;
    rewatch_hours: number;
  };
  guilty_pleasures?: { title: string; rewatch_count: number; rating: number }[];
  platform_distribution: { platform: string; percentage: number }[];
  viewing_habits: {
    by_day: Record<string, number>;
    by_hour: Record<string, number>;
  };
  genres_distribution?: { genre: string; percentage: number; count?: number }[];
  genres_in_list_distribution?: { genre: string; percentage: number; count?: number }[];
  time_trend?: Record<
    string,
    { period: string; hours: number; movies?: number; episodes?: number }[]
  >;
  is_period_filtered?: boolean;
  watched_movie_ids_in_period?: number[] | null;
}

export type MovieDetailTarget =
  | Movie
  | TMDBMovie
  | MovieRecommendation
  | TMDBMovieSearchResult
  | MovieCollectionPart
  | Partial<Movie>;

export function extractMovieTmdbId(item: MovieDetailTarget | null | undefined): number | undefined {
  if (!item) return undefined;
  if ('tmdb_id' in item && typeof item.tmdb_id === 'number') {
    return item.tmdb_id;
  }
  if ('movie_tmdb_id' in item && typeof item.movie_tmdb_id === 'number') {
    return item.movie_tmdb_id;
  }
  if ('id' in item && typeof item.id === 'number') {
    return item.id;
  }
  return undefined;
}

export interface MovieFilters {
  keyword: string;
  people?: string;
  peopleMode?: PeopleFilterMode;
  genres: GenreFilterRule;
  tags?: GenreFilterRule;
  platforms: string[];
  years: string[];
  sagas: string[];
  ratings: string[];
  sortBy: string;
  listIds: number[];
  obtainedFilter?: 'all' | 'obtained' | 'not_obtained';
  globalSearch?: boolean;
}
