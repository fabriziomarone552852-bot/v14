// src/mobile/components/trackers/shared/stats/MobileTrackerRatingsSection.tsx
import React from 'react';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { roundRatingToHalfStar } from '@/utils/ratingUtils';
import { MobileStatsSectionHeader } from './MobileStatsSectionHeader';

export interface MobileRatingDistributionItem {
  rating: number;
  count: number;
}

export interface MobileTopMediaItem {
  title: string;
  rating: number;
}

export interface MobileGenreRatingItem {
  genre: string;
  average_rating: number;
}

export interface MobileTrackerRatingsSectionProps {
  distribution: MobileRatingDistributionItem[];
  topItems: MobileTopMediaItem[];
  ratingsByGenre: MobileGenreRatingItem[];
  distributionHeaderRight?: React.ReactNode;
  sectionTitle?: string;
  hallOfFameTitle?: string;
  topGenresTitle?: string;
  topGenresLimit?: number;
}

/**
 * Sezione Mobile condivisa "Valutazioni & Voti" per tutti i moduli tracker
 * (Film, Serie TV e futuri tracker): distribuzione 0.5-5 stelle, Hall of Fame e Top Generi.
 */
export const MobileTrackerRatingsSection: React.FC<MobileTrackerRatingsSectionProps> = ({
  distribution,
  topItems,
  ratingsByGenre,
  distributionHeaderRight,
  sectionTitle = 'Valutazioni & Voti',
  hallOfFameTitle = 'Hall of Fame (Top 10)',
  topGenresTitle = 'Top Generi',
  topGenresLimit = 4,
}) => {
  const safeDist = distribution || [];
  const maxCount = Math.max(1, ...safeDist.map((x) => x.count));
  const totalVotes = safeDist.reduce((acc, curr) => acc + curr.count, 0);

  const sortedGenres = (ratingsByGenre || [])
    .slice()
    .sort((a, b) => b.average_rating - a.average_rating)
    .slice(0, topGenresLimit);

  return (
    <div className="space-y-5">
      <MobileStatsSectionHeader title={sectionTitle} icon="⭐" />

      {/* 1. Il Profilo del Critico (Distribuzione Voti 0.5..5.0) */}
      <div className="bg-white rounded-2xl p-4 shadow-sm border border-slate-200">
        <div className="flex justify-between items-center mb-3 pb-2 border-b border-slate-100 gap-2">
          <h3 className="text-xs font-black text-slate-800 uppercase tracking-wider">
            Il Profilo del Critico
          </h3>
          {distributionHeaderRight}
        </div>

        {totalVotes === 0 ? (
          <EmptyState
            message="Nessuna valutazione registrata al momento."
            icon={<span className="text-2xl not-italic">📊</span>}
          />
        ) : (
          <div className="h-36 flex items-end justify-between gap-1 pt-4 pb-1 px-1">
            {safeDist.map((r) => {
              const pct = maxCount > 0 ? (r.count / maxCount) * 100 : 0;
              return (
                <div
                  key={r.rating}
                  className="flex flex-col items-center gap-1 flex-1 h-full justify-end"
                >
                  <span className="text-[10px] font-bold text-slate-400">
                    {r.count > 0 ? r.count : ''}
                  </span>
                  <div
                    className="w-full max-w-[20px] bg-amber-400 rounded-t transition-all duration-300"
                    style={{ height: `${Math.max(4, pct)}%` }}
                  />
                  <span className="text-[10px] font-extrabold text-slate-600 tabular-nums">
                    {r.rating}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* 2. Hall of Fame (Top 10) */}
      <div className="bg-white rounded-2xl p-4 shadow-sm border border-slate-200">
        <h3 className="text-xs font-black text-slate-800 uppercase tracking-wider mb-3 pb-2 border-b border-slate-100 flex items-center gap-2">
          <span>🏆</span>
          <span>{hallOfFameTitle}</span>
        </h3>

        {topItems && topItems.length > 0 ? (
          <div className="space-y-1.5">
            {topItems.map((item, i) => (
              <div
                key={`${item.title}-${i}`}
                className="flex items-center justify-between p-2 rounded-xl bg-slate-50 border border-slate-100"
              >
                <div className="flex items-center gap-2.5 min-w-0 pr-2">
                  <span
                    className={`text-xs font-black w-5 text-center ${
                      i === 0
                        ? 'text-amber-500'
                        : i === 1
                        ? 'text-slate-400'
                        : i === 2
                        ? 'text-amber-700'
                        : 'text-slate-300'
                    }`}
                  >
                    {i + 1}
                  </span>
                  <span className="font-bold text-xs text-slate-700 truncate">
                    {item.title}
                  </span>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  <StarRating
                    value={roundRatingToHalfStar(item.rating)}
                    readonly
                    hideNumber
                    iconClassName="w-3.5 h-3.5"
                  />
                  <span className="font-black text-amber-500 text-xs ml-1 tabular-nums">
                    {item.rating.toFixed(1)}
                  </span>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <EmptyState
            message="Nessun voto assegnato finora."
            icon={<span className="text-2xl not-italic">⭐</span>}
          />
        )}
      </div>

      {/* 3. Top Generi */}
      <div className="bg-white rounded-2xl p-4 shadow-sm border border-slate-200">
        <h3 className="text-xs font-black text-slate-800 uppercase tracking-wider mb-3 pb-2 border-b border-slate-100 flex items-center gap-2">
          <span>🎭</span>
          <span>{topGenresTitle}</span>
        </h3>

        {sortedGenres.length > 0 ? (
          <div className="grid grid-cols-2 gap-2">
            {sortedGenres.map((g, i) => (
              <div
                key={`${g.genre}-${i}`}
                className="bg-slate-50 border border-slate-200 rounded-xl p-2.5 flex flex-col items-center justify-center text-center"
              >
                <span className="font-bold text-xs text-slate-700 truncate max-w-full">
                  {g.genre}
                </span>
                <span className="font-black text-sm text-amber-500 mt-0.5 tabular-nums">
                  {g.average_rating.toFixed(1)} ★
                </span>
              </div>
            ))}
          </div>
        ) : (
          <EmptyState
            message="Nessun dato sufficiente sui generi."
            icon={<span className="text-2xl not-italic">🎭</span>}
          />
        )}
      </div>
    </div>
  );
};

export default MobileTrackerRatingsSection;
