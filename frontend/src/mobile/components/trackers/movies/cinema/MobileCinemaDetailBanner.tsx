// src/mobile/components/trackers/movies/cinema/MobileCinemaDetailBanner.tsx
import React from 'react';
import { Clock, Info, Layers, Star } from 'lucide-react';
import { CloseIcon } from '@/components/shared/utils/Icons';
import type { MobileTrackerBottomBarTab } from '@/mobile/components/trackers/shared/detail/MobileTrackerDetailBottomBar';
import { StatusBarPhotoScrim } from '@/mobile/components/common/MobileFullscreenModalShell';

export type CinemaModalTab = 'overview' | 'showtimes' | 'saga' | 'review';

export interface MobileCinemaDetailBannerProps {
  title: string;
  backdropUrl: string | null;
  genresList: string[];
  onGenreClick?: (genre: string) => void;
  onClose: () => void;
}

export const MobileCinemaDetailBanner: React.FC<MobileCinemaDetailBannerProps> = ({
  title,
  backdropUrl,
  genresList,
  onGenreClick,
  onClose,
}) => {
  const hasBackdrop = Boolean(backdropUrl);

  return (
    <div
      className={`relative w-full h-[calc(14rem+var(--vita-safe-top))] shrink-0 select-none overflow-hidden ${
        hasBackdrop ? 'bg-gray-900' : 'bg-slate-100'
      }`}
    >
      {hasBackdrop ? (
        <>
          <img
            src={backdropUrl!}
            alt={title}
            className="w-full h-full object-cover"
          />
          <StatusBarPhotoScrim />
        </>
      ) : (
        <div className="w-full h-full bg-gradient-to-b from-slate-100 via-slate-200 to-slate-700" />
      )}

      <div className="absolute inset-0 bg-gradient-to-t from-gray-950/95 via-gray-950/30 to-transparent pointer-events-none" />

      {genresList.length > 0 && (
        <div className="absolute top-[calc(var(--vita-safe-top)+12px)] left-[calc(var(--vita-safe-left)+12px)] max-w-[calc(100%-var(--vita-safe-left)-var(--vita-safe-right)-84px)] z-20 flex flex-wrap gap-1.5 items-center">
          {genresList.map((g: string) => (
            <span
              key={g}
              onClick={() => onGenreClick && onGenreClick(g)}
              className={`px-3 py-1 bg-black/40 text-white text-xs font-bold rounded-full backdrop-blur-md border border-white/20 shadow-lg ${
                onGenreClick ? 'cursor-pointer hover:bg-black/60 transition-colors' : ''
              }`}
            >
              {g}
            </span>
          ))}
        </div>
      )}

      <div className="absolute top-[calc(var(--vita-safe-top)+12px)] right-[calc(var(--vita-safe-right)+12px)] flex items-center gap-2 z-30">
        <button
          type="button"
          onClick={onClose}
          className="w-8 h-8 rounded-full bg-black/40 hover:bg-black/60 backdrop-blur-md border border-white/20 text-white flex items-center justify-center cursor-pointer transition-colors active:scale-90 shadow-lg"
          title="Chiudi"
          aria-label="Chiudi dettaglio film"
        >
          <CloseIcon className="w-4 h-4" />
        </button>
      </div>

      <div className="absolute bottom-3 left-[calc(var(--vita-safe-left)+14px)] right-[calc(var(--vita-safe-right)+16px)] z-20 flex items-center gap-2.5">
        <h1 className="font-black text-white text-lg sm:text-xl drop-shadow-md leading-tight line-clamp-2">
          {title}
        </h1>
      </div>
    </div>
  );
};

export function buildCinemaModalTabs(
  activeTab: CinemaModalTab,
  hasCollection: boolean,
  reviewsCount: number
): MobileTrackerBottomBarTab<CinemaModalTab>[] {
  const list: MobileTrackerBottomBarTab<CinemaModalTab>[] = [
    {
      id: 'overview',
      label: 'Informazioni',
      icon: (
        <Info
          className={`w-5 h-5 ${
            activeTab === 'overview' ? 'stroke-[2.5]' : 'stroke-2'
          }`}
        />
      ),
    },
    {
      id: 'showtimes',
      label: 'Orari Cinema',
      icon: (
        <Clock
          className={`w-5 h-5 ${
            activeTab === 'showtimes' ? 'stroke-[2.5]' : 'stroke-2'
          }`}
        />
      ),
    },
  ];

  if (hasCollection) {
    list.push({
      id: 'saga',
      label: 'Saga',
      icon: (
        <Layers
          className={`w-5 h-5 ${
            activeTab === 'saga' ? 'stroke-[2.5]' : 'stroke-2'
          }`}
        />
      ),
    });
  }

  list.push({
    id: 'review',
    label: 'Recensioni',
    icon: (
      <Star
        className={`w-5 h-5 ${
          activeTab === 'review'
            ? 'fill-blue-500 text-blue-600 stroke-[2.5]'
            : 'stroke-2'
        }`}
      />
    ),
    badge: reviewsCount > 0 ? reviewsCount : undefined,
  });

  return list;
}
