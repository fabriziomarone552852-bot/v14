import React from 'react';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';
import { getMediaBorderClass } from '@/utils/mediaStatusTheme';

export interface TrackerCardProps {
  id?: number | string;
  title: string;
  subtitle?: string | null;
  posterPath?: string | null;
  customPosterPath?: string | null;
  status?: string;
  externalStatus?: string | null;
  /** Avanzamento percentuale 0..100 (es. libri in lettura) */
  progressPercent?: number | null;
  onClick?: () => void;
  // Fallback if status logic changes or wants to be overwritten
  overrideBorderColor?: string;
}

export const TrackerCard: React.FC<TrackerCardProps> = ({
  title,
  subtitle,
  posterPath,
  customPosterPath,
  status,
  externalStatus,
  progressPercent,
  onClick,
  overrideBorderColor
}) => {
  const borderColor = overrideBorderColor || getMediaBorderClass(status, externalStatus);
  const finalPoster = customPosterPath
    ? resolveTrackerImageUrl(customPosterPath, 'w500')
    : resolveTrackerImageUrl(posterPath, 'w500');
  const clampedProgress =
    typeof progressPercent === 'number' && progressPercent > 0
      ? Math.max(0, Math.min(100, progressPercent))
      : null;

  return (
    <div className="flex flex-col group cursor-pointer w-full relative z-0 hover:z-20" onClick={onClick}>
       <div className={`relative aspect-[2/3] w-full rounded-lg overflow-hidden bg-gray-100 shadow-sm border-[3px] transition-all duration-300 group-hover:scale-105 ${borderColor}`}>
          {finalPoster ? (
            <img src={finalPoster} alt={title} className="w-full h-full object-cover" />
          ) : (
            <img src="/no-poster.png" alt="No Image" className="w-full h-full object-cover opacity-50" />
          )}
          <div className="absolute inset-0 bg-gradient-to-t from-black/90 via-black/20 to-transparent pointer-events-none" />
          <div className="absolute bottom-0 inset-x-0 p-3">
             <h4 className="font-bold text-white line-clamp-2 text-sm leading-tight drop-shadow-md">{title}</h4>
             {subtitle && (
               <p className="text-[11px] text-white/80 truncate mt-0.5 drop-shadow-sm">{subtitle}</p>
             )}
             {clampedProgress !== null && (
               <div className="mt-1.5 w-full h-1.5 rounded-full bg-white/30 overflow-hidden">
                 <div
                   className="h-full bg-amber-400 rounded-full transition-all duration-300"
                   style={{ width: `${clampedProgress}%` }}
                 />
               </div>
             )}
          </div>
       </div>
    </div>
  );
};

export { TrackerCard as MediaCard };
export default TrackerCard;
