// src/components/trackers/shared/detail/TrackerRecommendationCard.tsx
// Componente condiviso unico per le card Consigliati in Film, Serie TV e Libri:
// - Titolo sovrapposto in basso sopra l'immagine con leggera sfumatura scura (massimo 2 righe).
// - Spunta verde facoltativa in alto a destra per i titoli già in libreria.
import React, { useEffect, useState } from 'react';
import { Check } from 'lucide-react';

export interface TrackerRecommendationCardProps {
  title: string;
  imageUrl?: string | null;
  aspectClass?: 'aspect-video' | 'aspect-[2/3]';
  isInLibrary?: boolean;
  inLibraryBadge?: string | null;
  fallbackIcon?: React.ReactNode;
  onClick: () => void;
}

export const TrackerRecommendationCard: React.FC<TrackerRecommendationCardProps> = ({
  title,
  imageUrl,
  aspectClass = 'aspect-video',
  isInLibrary = false,
  inLibraryBadge,
  fallbackIcon,
  onClick,
}) => {
  const [imgFailed, setImgFailed] = useState(false);

  useEffect(() => {
    setImgFailed(false);
  }, [imageUrl]);

  const showImage = Boolean(imageUrl) && !imgFailed;

  return (
    <button
      type="button"
      onClick={onClick}
      className="w-full shrink-0 flex flex-col cursor-pointer group text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-400 rounded-lg"
      title={isInLibrary ? `${title} (${inLibraryBadge || 'Nella tua libreria'})` : title}
    >
      <div
        className={`w-full ${aspectClass} rounded-lg overflow-hidden bg-gray-200 shadow-sm border border-gray-200/80 group-hover:shadow-md group-hover:border-blue-400 transition-all relative`}
      >
        {showImage ? (
          <img
            src={imageUrl!}
            alt={title}
            loading="lazy"
            decoding="async"
            onError={() => setImgFailed(true)}
            className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
          />
        ) : (
          <div className="w-full h-full flex flex-col items-center justify-center bg-gradient-to-br from-slate-700 via-slate-800 to-slate-900 text-slate-300/70">
            {fallbackIcon ?? (
              <span className="text-slate-300/80 text-[10px] font-medium leading-tight px-2 text-center">
                Nessuna immagine
              </span>
            )}
          </div>
        )}

        {isInLibrary && (
          <div
            className="absolute top-1.5 right-1.5 z-10 w-5 h-5 rounded-full bg-emerald-600 text-white flex items-center justify-center shadow-sm border border-white"
            title={inLibraryBadge || 'Nella tua libreria'}
          >
            <Check className="w-3 h-3 stroke-[3]" />
          </div>
        )}

        {/* Leggera sfumatura scura in basso per leggibilità del titolo */}
        <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/20 to-transparent opacity-90 group-hover:opacity-100 transition-opacity pointer-events-none" />

        {/* Titolo sovrapposto in basso, massimo due righe */}
        <div className="absolute bottom-0 left-0 right-0 p-2 flex items-end pointer-events-none">
          <p className="font-bold text-white text-xs leading-tight line-clamp-2 drop-shadow-sm">
            {title}
          </p>
        </div>
      </div>
    </button>
  );
};

export default TrackerRecommendationCard;
