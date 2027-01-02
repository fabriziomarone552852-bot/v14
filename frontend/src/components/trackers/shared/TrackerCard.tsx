import React, { useEffect, useState } from 'react';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';
import { getMediaBorderClass } from '@/utils/mediaStatusTheme';
import {
  isKnownPlaceholderBookCoverUrl,
  isPlaceholderBookImage,
} from '@/utils/bookCoverGuard';

export interface TrackerCardProps {
  id?: number | string;
  title: string;
  subtitle?: string | null;
  posterPath?: string | null;
  customPosterPath?: string | null;
  status?: string;
  externalStatus?: string | null;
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

  const isBookCard = useBookCoverFallback || externalStatus === 'Book';
  const showImage =
    Boolean(finalPoster) &&
    !imgFailed &&
    (!isBookCard || !isKnownPlaceholderBookCoverUrl(finalPoster));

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
            onLoad={(e) => {
              if (isBookCard && isPlaceholderBookImage(e.currentTarget, finalPoster)) {
                setImgFailed(true);
              }
            }}
            className="w-full h-full object-cover"
          />
        ) : useBookCoverFallback ? (
          <div data-testid="book-cover-fallback" className="w-full h-full">
            <img
              src="/no-poster.png"
              alt={title}
              className="w-full h-full object-cover opacity-50"
            />
          </div>
        ) : (
          <img src="/no-poster.png" alt="No Image" className="w-full h-full object-cover opacity-50" />
        )}

        <div className="absolute inset-0 bg-gradient-to-t from-black/90 via-black/20 to-transparent pointer-events-none" />
        <div className="absolute bottom-0 inset-x-0 p-3">
          <h4 className="font-bold text-white line-clamp-2 text-sm leading-tight drop-shadow-md">
            {title}
          </h4>
          {subtitle && (
            <p className="text-[11px] text-white/80 truncate mt-0.5 drop-shadow-sm">{subtitle}</p>
          )}
        </div>
      </div>
    </div>
  );
};

export { TrackerCard as MediaCard };
export default TrackerCard;
