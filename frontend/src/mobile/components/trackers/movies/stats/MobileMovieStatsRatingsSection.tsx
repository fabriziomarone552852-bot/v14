// src/mobile/components/trackers/movies/stats/MobileMovieStatsRatingsSection.tsx
import React from 'react';
import type { MovieFullStats } from '@/types/movies';
import { MobileTrackerRatingsSection } from '../../shared/stats/MobileTrackerRatingsSection';

interface MobileMovieStatsRatingsSectionProps {
  stats: MovieFullStats;
}

export const MobileMovieStatsRatingsSection: React.FC<MobileMovieStatsRatingsSectionProps> = ({
  stats,
}) => {
  return (
    <MobileTrackerRatingsSection
      distribution={stats.ratings_distribution || []}
      topItems={stats.top_10_movies || []}
      ratingsByGenre={stats.ratings_by_genre || []}
    />
  );
};

export default MobileMovieStatsRatingsSection;
