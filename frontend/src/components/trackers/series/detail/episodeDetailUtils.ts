// src/components/trackers/series/detail/episodeDetailUtils.ts
import type {
  TMDBEpisode,
  TMDBSeries,
  UserEpisodeLog,
  FriendEpisodeLog,
  UnifiedReviewData,
} from '@/types/trackers';
import { roundRatingToHalfStar } from '@/utils/ratingUtils';

export { getTodayIsoDate } from './seasonDetailUtils';

export const computeMyEpisodeAverage = (logs: UserEpisodeLog[]): number | null => {
  const ratedLogs = logs.filter((l) => typeof l.rating === 'number');
  if (ratedLogs.length === 0) return null;
  const sum = ratedLogs.reduce((acc, l) => acc + (l.rating || 0) / 2, 0);
  return sum / ratedLogs.length;
};

export const computeFriendsEpisodeAverage = (
  friendsLogsData: FriendEpisodeLog[]
): number | null => {
  const userMap: Record<string, number[]> = {};
  friendsLogsData.forEach((log) => {
    if (typeof log.rating === 'number') {
      if (!userMap[log.friend_id]) userMap[log.friend_id] = [];
      userMap[log.friend_id].push(log.rating / 2);
    }
  });
  const userAverages = Object.values(userMap).map(
    (ratings) => ratings.reduce((a, b) => a + b, 0) / ratings.length
  );
  if (userAverages.length === 0) return null;
  const totalAvg = userAverages.reduce((a, b) => a + b, 0) / userAverages.length;
  return roundRatingToHalfStar(totalAvg);
};

export const getEpisodeImagePlaceholder = (
  episode: TMDBEpisode,
  tmdbSeries?: TMDBSeries
): string => {
  if (episode.still_path) return `https://image.tmdb.org/t/p/w500${episode.still_path}`;
  if (tmdbSeries?.backdrop_path) {
    return `https://image.tmdb.org/t/p/w1280${tmdbSeries.backdrop_path}`;
  }
  if (tmdbSeries?.poster_path) {
    return `https://image.tmdb.org/t/p/w500${tmdbSeries.poster_path}`;
  }
  return `https://placehold.co/600x338/e2e8f0/64748b?text=S${episode.season_number}E${episode.episode_number}`;
};

export const toMyEpisodeUnifiedReview = (
  log: UserEpisodeLog,
  currentUserId?: number
): UnifiedReviewData => ({
  id: log.id,
  author_id: String(currentUserId || log.user_id || ''),
  author_name: 'Tu',
  rating: (log.rating || 0) / 2,
  notes: log.notes || '',
  updated_at: log.watched_at,
  comments: log.comments || [],
  is_mine: true,
  review_visibility: log.review_visibility,
  viewing_platform_name: log.viewing_platform_name ?? null,
  original_log: log,
});

export const toFriendEpisodeUnifiedReview = (log: FriendEpisodeLog): UnifiedReviewData => ({
  id: log.id,
  author_id: String(log.friend_id),
  author_name: log.friend_name,
  author_avatar: log.friend_avatar || undefined,
  rating: (log.rating || 0) / 2,
  notes: log.notes || '',
  updated_at: log.watched_at,
  comments: log.comments || [],
  is_mine: false,
  review_visibility: log.review_visibility,
  viewing_platform_name: log.viewing_platform_name ?? null,
  original_log: log,
});
