import React from 'react';
import { EmptyState } from '@/components/shared/utils/EmptyState';

export interface GenreDistributionItem {
  genre: string;
  percentage: number;
  count?: number;
}

export interface GenreDistributionListProps {
  distribution: GenreDistributionItem[];
  title?: string;
  headerRight?: React.ReactNode;
  limit?: number;
  barColorClass?: string;
  valueColorClass?: string;
  emptyMessage?: string;
  className?: string;
}

export const GenreDistributionList: React.FC<GenreDistributionListProps> = ({
  distribution = [],
  title = 'I Tuoi Generi Preferiti (Top 5)',
  headerRight,
  limit = 5,
  barColorClass = 'bg-blue-500',
  valueColorClass = 'text-blue-600',
  emptyMessage = 'Nessun dato sufficiente sui generi guardati.',
  className = '',
}) => {
  const items = typeof limit === 'number' && limit > 0 ? distribution.slice(0, limit) : distribution;

  return (
    <div
      className={`bg-white rounded-2xl p-5 shadow-sm border border-slate-200 flex flex-col h-full overflow-hidden text-left ${className}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5 mb-4 border-b border-slate-100 pb-2 shrink-0">
        <h3 className="text-base sm:text-lg font-extrabold text-slate-800 leading-snug">
          {title}
        </h3>
        {headerRight}
      </div>

      {items.length > 0 ? (
        <div className="flex-1 flex flex-col justify-around py-1">
          {items.map((g, i) => (
            <div key={`${g.genre}-${i}`} className="flex items-center gap-3">
              <span
                className="w-28 text-xs sm:text-sm font-bold text-slate-700 truncate"
                title={g.genre}
              >
                {g.genre}
              </span>
              <div className="flex-1 h-3 bg-slate-100 rounded-full overflow-hidden">
                <div
                  className={`h-full ${barColorClass} rounded-full transition-all duration-500`}
                  style={{ width: `${Math.min(100, Math.max(0, g.percentage))}%` }}
                />
              </div>
              <span className={`w-12 text-right text-xs sm:text-sm font-black ${valueColorClass} shrink-0 tabular-nums`}>
                {g.percentage}%
              </span>
            </div>
          ))}
        </div>
      ) : (
        <div className="flex-1 flex items-center justify-center p-6">
          <EmptyState
            message={emptyMessage}
            icon={<span className="text-3xl not-italic">🎭</span>}
          />
        </div>
      )}
    </div>
  );
};

export default GenreDistributionList;
