// src/mobile/components/trackers/series/stats/MobileSeriesStatsRatingsSection.tsx
import React, { useState } from 'react';
import type { TVFullStats } from '@/types/trackers';
import { MobileTrackerRatingsSection } from '../../shared/stats/MobileTrackerRatingsSection';

interface MobileSeriesStatsRatingsSectionProps {
  stats: TVFullStats;
}

export const MobileSeriesStatsRatingsSection: React.FC<MobileSeriesStatsRatingsSectionProps> = ({
  stats,
}) => {
  const [ratingsType, setRatingsType] = useState<'series' | 'episodes'>('series');

  const distribution =
    ratingsType === 'series'
      ? stats.series_ratings_distribution || []
      : stats.episode_ratings_distribution || [];

  return (
    <MobileTrackerRatingsSection
      distribution={distribution}
      topItems={stats.top_10_series || []}
      ratingsByGenre={stats.ratings_by_genre || []}
      distributionHeaderRight={
        <div className="bg-slate-100 rounded-full p-0.5 flex">
          <button
            type="button"
            onClick={() => setRatingsType('series')}
            className={`px-2.5 py-1 rounded-full text-[11px] font-bold transition-all ${
              ratingsType === 'series'
                ? 'bg-white text-slate-800 shadow-sm'
                : 'text-slate-500'
            }`}
          >
            Serie
          </button>
          <button
            type="button"
            onClick={() => setRatingsType('episodes')}
            className={`px-2.5 py-1 rounded-full text-[11px] font-bold transition-all ${
              ratingsType === 'episodes'
                ? 'bg-white text-slate-800 shadow-sm'
                : 'text-slate-500'
            }`}
          >
            Episodi
          </button>
        </div>
      }
    />
  );
};

export default MobileSeriesStatsRatingsSection;
