import React from 'react';
import { EmptyState } from '@/components/shared/utils/EmptyState';

export interface MobilePlatformItem {
  platform: string;
  percentage: number;
}

export interface MobileStatsPlatformsCardProps {
  title: string;
  emptyMessage?: string;
  platforms?: MobilePlatformItem[];
  limit?: number;
}

/**
 * Card riutilizzabile Mobile per la distribuzione piattaforme/network/cinema.
 */
export const MobileStatsPlatformsCard: React.FC<MobileStatsPlatformsCardProps> = ({
  title,
  emptyMessage = 'Nessuna piattaforma registrata.',
  platforms = [],
  limit = 6,
}) => {
  return (
    <div className="bg-white rounded-2xl p-4 shadow-sm border border-slate-200">
      <h3 className="text-xs font-black text-slate-800 uppercase tracking-wider mb-3 pb-2 border-b border-slate-100 flex items-center gap-2">
        <span>📺</span>
        <span>{title}</span>
      </h3>

      {platforms.length > 0 ? (
        <div className="grid grid-cols-2 gap-2.5">
          {platforms.slice(0, limit).map((p, i) => (
            <div
              key={i}
              className="bg-slate-50 border border-slate-100 rounded-xl p-2.5 flex flex-col justify-between"
            >
              <div className="flex items-center justify-between mb-1">
                <span className="text-xs font-bold text-slate-700 truncate">{p.platform}</span>
                <span className="text-[11px] font-black text-purple-600">{p.percentage}%</span>
              </div>
              <div className="w-full h-1.5 bg-slate-200 rounded-full overflow-hidden">
                <div
                  className="h-full bg-purple-500 rounded-full"
                  style={{ width: `${p.percentage}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      ) : (
        <EmptyState
          message={emptyMessage}
          icon={<span className="text-2xl not-italic">📺</span>}
        />
      )}
    </div>
  );
};

export default MobileStatsPlatformsCard;
