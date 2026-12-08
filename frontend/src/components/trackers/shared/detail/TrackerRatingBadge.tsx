import React from 'react';
import { StarRating } from './StarRating';
import {
  dbRatingToStars,
  formatRatingHalfStep,
  roundRatingToHalfStar,
} from '@/utils/ratingUtils';

export interface TrackerRatingBadgeProps {
  /** Voto grezzo (DB 1..10 se scale='db10', altrimenti già 0.5..5.0 se scale='stars5'). */
  rating: number | null | undefined;
  scale?: 'db10' | 'stars5';
  iconClassName?: string;
  className?: string;
}

/**
 * Badge unificato per mostrare un voto in scala 0.5-5.0 stelle con mezzi voti
 * (condiviso tra Calendari Visioni Mobile/Desktop e futuri moduli tracker).
 */
export const TrackerRatingBadge: React.FC<TrackerRatingBadgeProps> = ({
  rating,
  scale = 'db10',
  iconClassName = 'w-3 h-3',
  className = '',
}) => {
  const stars =
    scale === 'db10'
      ? dbRatingToStars(rating)
      : typeof rating === 'number' && Number.isFinite(rating) && rating > 0
      ? rating
      : null;

  if (stars === null) return null;

  const formatted = formatRatingHalfStep(stars);
  const roundedStars = roundRatingToHalfStar(stars);

  return (
    <span
      className={`inline-flex items-center gap-1.5 bg-amber-50 px-1.5 py-0.5 rounded-md border border-amber-200 ${className}`}
      title={formatted ? `${formatted} su 5 stelle` : undefined}
    >
      <StarRating
        value={roundedStars}
        readonly
        hideNumber
        iconClassName={iconClassName}
        gapClassName="gap-0.5"
      />
      {formatted && (
        <span className="text-[10px] font-black text-amber-700 tabular-nums leading-none">
          {formatted}
        </span>
      )}
    </span>
  );
};

export default TrackerRatingBadge;
