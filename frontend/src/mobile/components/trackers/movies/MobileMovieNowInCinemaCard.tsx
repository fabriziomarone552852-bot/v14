// src/mobile/components/trackers/movies/MobileMovieNowInCinemaCard.tsx
import React from 'react';
import { FilmIcon } from '@/components/shared/utils/Icons';
import { formatItalianCacheTimestamp } from '@/utils/externalCacheUtils';
import {
  formatDalDate,
  resolveMovieMediaUrl,
  type ProcessedCinemaMovieItem,
} from './useMobileMovieUpcomingLogic';

export interface MobileMovieNowInCinemaCardProps {
  currentProvinceName: string;
  nowInCinemaMovies: ProcessedCinemaMovieItem[];
  currentCinemaIndex: number;
  isLoadingCinema: boolean;
  isFetchingCinema: boolean;
  isCinemaUnavailable: boolean;
  cinemaStale: boolean;
  cinemaCachedAt: string | null;
  onSelectIndex: (index: number) => void;
  onOpenProvinceModal: () => void;
  onRetryCinema: () => void;
  onCardClick: () => void;
  onTouchStart: (e: React.TouchEvent) => void;
  onTouchEnd: (e: React.TouchEvent) => void;
  onTouchCancel: () => void;
}

export const MobileMovieNowInCinemaCard: React.FC<MobileMovieNowInCinemaCardProps> = ({
  currentProvinceName,
  nowInCinemaMovies,
  currentCinemaIndex,
  isLoadingCinema,
  isFetchingCinema,
  isCinemaUnavailable,
  cinemaStale,
  cinemaCachedAt,
  onSelectIndex,
  onOpenProvinceModal,
  onRetryCinema,
  onCardClick,
  onTouchStart,
  onTouchEnd,
  onTouchCancel,
}) => {
  const activeItem = nowInCinemaMovies[currentCinemaIndex] || nowInCinemaMovies[0];
  const fullBackdrop = resolveMovieMediaUrl(
    activeItem?.movie.custom_backdrop_path || activeItem?.movie.backdrop_path,
    'w780'
  );
  const fullPoster = resolveMovieMediaUrl(
    activeItem?.movie.custom_poster_path || activeItem?.movie.poster_path,
    'w200'
  );

  return (
    <div
      onTouchStart={onTouchStart}
      onTouchEnd={onTouchEnd}
      onTouchCancel={onTouchCancel}
      onClick={onCardClick}
      className="h-52 w-full rounded-3xl bg-gradient-to-br from-blue-700 via-indigo-700 to-blue-800 text-white shadow-md relative overflow-hidden flex flex-col justify-between border border-blue-400/30 select-none shrink-0 cursor-pointer"
    >
      {fullBackdrop && (
        <div className="absolute inset-0 z-0 pointer-events-none">
          <img
            src={fullBackdrop}
            alt=""
            className="w-full h-full object-cover transition-opacity duration-700 ease-in-out"
          />
          <div className="absolute inset-0 bg-gradient-to-r from-blue-950/95 via-blue-900/85 to-indigo-950/80 backdrop-blur-[1px]" />
        </div>
      )}

      <div className="relative z-10 flex items-center justify-between px-3.5 pt-3 shrink-0 gap-2">
        <div className="flex items-center gap-1.5 min-w-0">
          <span className="text-sm">🍿</span>
          <h3 className="text-xs font-black uppercase tracking-wider text-white drop-shadow-xs truncate">
            ORA AL CINEMA
          </h3>
          {cinemaStale && cinemaCachedAt && (
            <span className="px-1.5 py-0.5 rounded-md bg-amber-400/25 border border-amber-200/50 text-[9.5px] font-bold text-amber-100 whitespace-nowrap">
              Agg. {formatItalianCacheTimestamp(cinemaCachedAt)}
            </span>
          )}
        </div>

        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onOpenProvinceModal();
          }}
          className="flex items-center px-2.5 py-1 rounded-full bg-white/20 hover:bg-white/30 text-white font-extrabold text-[11px] backdrop-blur-xs border border-white/25 shadow-2xs transition-all active:scale-[0.98] cursor-pointer shrink-0"
        >
          <span>📍 {currentProvinceName}</span>
        </button>
      </div>

      {isLoadingCinema && nowInCinemaMovies.length === 0 ? (
        <div className="relative z-10 flex-1 flex items-center justify-center text-xs text-blue-100 italic">
          Verifica programmazione in corso...
        </div>
      ) : isCinemaUnavailable && nowInCinemaMovies.length === 0 ? (
        <div className="relative z-10 flex-1 flex flex-col items-center justify-center text-xs text-blue-100 gap-2 px-4 text-center">
          <span className="font-bold">Orari di oggi non disponibili</span>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onRetryCinema();
            }}
            disabled={isFetchingCinema}
            className="px-3 py-1 rounded-xl bg-white/20 hover:bg-white/30 border border-white/30 text-white font-extrabold text-[11px] transition cursor-pointer disabled:opacity-50"
          >
            {isFetchingCinema ? 'Aggiornamento...' : 'Riprova'}
          </button>
        </div>
      ) : nowInCinemaMovies.length === 0 ? (
        <div className="relative z-10 flex-1 flex flex-col items-center justify-center text-xs text-blue-100/90 italic gap-1.5 px-4 text-center">
          <FilmIcon className="w-6 h-6 opacity-60" />
          <span>Nessun film del tuo catalogo è attualmente in sala.</span>
        </div>
      ) : activeItem ? (
        <div
          onClick={(e) => {
            e.stopPropagation();
            onCardClick();
          }}
          className="relative z-10 flex-1 min-h-0 flex items-center gap-3.5 px-3.5 py-1 cursor-pointer active:scale-[0.99] transition-transform"
        >
          <div className="w-20 h-30 rounded-2xl overflow-hidden bg-blue-950/60 shrink-0 border border-white/30 shadow-md relative">
            {fullPoster ? (
              <img
                src={fullPoster}
                alt={activeItem.movie.title}
                className="w-full h-full object-cover"
                loading="lazy"
              />
            ) : (
              <div className="w-full h-full flex items-center justify-center text-white/50">
                <FilmIcon className="w-6 h-6" />
              </div>
            )}
          </div>

          <div className="flex-1 min-w-0 flex flex-col justify-center gap-1.5 text-left">
            <h4 className="font-black text-sm sm:text-base text-white line-clamp-2 leading-snug drop-shadow-xs">
              {activeItem.movie.title}
            </h4>
            <p className="text-[11px] font-bold text-blue-100/90 tracking-wide drop-shadow-xs">
              {formatDalDate(activeItem.releaseDateStr)}
            </p>
          </div>
        </div>
      ) : null}

      {nowInCinemaMovies.length > 1 && (
        <div className="relative z-10 flex items-center justify-center gap-1 pb-2">
          {nowInCinemaMovies.map((_, idx) => (
            <button
              key={idx}
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onSelectIndex(idx);
              }}
              className={`h-1.5 rounded-full transition-all duration-300 cursor-pointer ${
                idx === currentCinemaIndex ? 'w-4 bg-white shadow-xs' : 'w-1.5 bg-white/40'
              }`}
            />
          ))}
        </div>
      )}
    </div>
  );
};
