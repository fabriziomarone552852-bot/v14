import React, { useEffect, useState } from 'react';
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
  /** Facoltativo: etichetta avanzamento/formato mostrata sotto il sottotitolo (es. Libri). */
  progressMetaLabel?: string | null;
  /** Facoltativo: badge in alto a sinistra/destra sopra la copertina (es. formato, voto, posseduto). */
  topBadges?: React.ReactNode;
  /** Facoltativo: segnaposto tipografico con titolo e autore per copertine libri assenti o non caricate. */
  useBookCoverFallback?: boolean;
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
  progressMetaLabel,
  topBadges,
  useBookCoverFallback = false,
  onClick,
  overrideBorderColor,
}) => {
  const borderColor = overrideBorderColor || getMediaBorderClass(status, externalStatus);
  const finalPoster = customPosterPath
    ? resolveTrackerImageUrl(customPosterPath, 'w500')
    : resolveTrackerImageUrl(posterPath, 'w500');
  const [imgFailed, setImgFailed] = useState(false);

  useEffect(() => {
    setImgFailed(false);
  }, [finalPoster]);

  const clampedProgress =
    typeof progressPercent === 'number' && progressPercent > 0
      ? Math.max(0, Math.min(100, progressPercent))
      : null;

  const showImage = Boolean(finalPoster) && !imgFailed;

  return (
    <div
      role={onClick ? 'button' : undefined}
      tabIndex={onClick ? 0 : undefined}
      onKeyDown={
        onClick
          ? (e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                onClick();
              }
            }
          : undefined
      }
      className="flex flex-col group cursor-pointer w-full relative z-0 hover:z-20 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-400 rounded-lg"
      onClick={onClick}
    >
      <div
        className={`relative aspect-[2/3] w-full rounded-lg overflow-hidden bg-gray-100 shadow-sm border-[3px] transition-all duration-300 group-hover:scale-105 ${borderColor}`}
      >
        {showImage ? (
          <img
            src={finalPoster!}
            alt={title}
            loading="lazy"
            decoding="async"
            onError={() => setImgFailed(true)}
            className="w-full h-full object-cover"
          />
        ) : useBookCoverFallback ? (
          <div
            data-testid="book-cover-fallback"
            className="w-full h-full bg-gradient-to-br from-slate-700 via-slate-800 to-slate-900 flex flex-col items-center justify-center relative select-none"
          >
            <div className="absolute inset-y-0 left-0 w-2.5 bg-black/25 border-r border-white/10" />
            <svg
              className="w-10 h-10 text-slate-400/50 -mt-10"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              aria-hidden="true"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={1.5}
                d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253"
              />
            </svg>
          </div>
        ) : (
          <img src="/no-poster.png" alt="No Image" className="w-full h-full object-cover opacity-50" />
        )}

        {topBadges && (
          <div className="absolute top-1.5 inset-x-1.5 z-10 flex items-start justify-between gap-1 pointer-events-none">
            {topBadges}
          </div>
        )}

        <div className="absolute inset-0 bg-gradient-to-t from-black/90 via-black/20 to-transparent pointer-events-none" />
        <div className="absolute bottom-0 inset-x-0 p-3">
          <h4 className="font-bold text-white line-clamp-2 text-sm leading-tight drop-shadow-md">
            {title}
          </h4>
          {subtitle && (
            <p className="text-[11px] text-white/80 truncate mt-0.5 drop-shadow-sm">{subtitle}</p>
          )}
          {progressMetaLabel && (
            <p className="text-[10px] font-semibold text-amber-200 truncate mt-0.5 drop-shadow-sm">
              {progressMetaLabel}
            </p>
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
