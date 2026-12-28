// src/mobile/components/trackers/movies/MobileMovieUpcomingSlide.tsx
import React, { useState, useEffect, useRef } from 'react';
import type { MovieDetailTarget, Movie } from '@/types/movies';
import { FilmIcon } from '@/components/shared/utils/Icons';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import {
  shouldAcceptSwipeEnd,
  shouldAcceptSwipeStart,
  type SwipeStartPoint,
} from '@/mobile/hooks/touchSwipeGuard';
import { MobileCinemaProvinceModal } from './cinema/MobileCinemaProvinceModal';
import { MobileMovieCinemaDetailModal } from './cinema/MobileMovieCinemaDetailModal';
import { MobileUserStreamingProvidersModal } from '../shared/MobileUserStreamingProvidersModal';
import { MobileMovieStreamingFallbackView } from './MobileMovieStreamingFallbackView';
import { MobileMovieNowInCinemaCard } from './MobileMovieNowInCinemaCard';
import {
  useMobileMovieUpcomingLogic,
  resolveMovieMediaUrl,
  formatDalDate,
} from './useMobileMovieUpcomingLogic';

export interface MobileMovieUpcomingSlideProps {
  activePageIndex?: number;
  className?: string;
  movies?: Movie[];
  onOpenMovieDetail: (movie: MovieDetailTarget) => void;
}

const MobileMovieUpcomingSlideComponent: React.FC<MobileMovieUpcomingSlideProps> = ({
  activePageIndex = 0,
  className = '',
  movies = [],
  onOpenMovieDetail,
}) => {
  const {
    provinces,
    selectedProvinceSlug,
    currentProvince,
    isLoadingCinema,
    isFetchingCinema,
    isCinemaUnavailable,
    cinemaStale,
    cinemaCachedAt,
    refetchCinema,
    isProvinceModalOpen,
    setIsProvinceModalOpen,
    handleSelectProvince,
    selectedCinemaModalMovie,
    setSelectedCinemaModalMovie,
    isPlatformsModalOpen,
    setIsPlatformsModalOpen,
    streamingProvidersState,
    nowInCinemaMovies,
    upcomingMovies,
    streamingCatalogMovies,
    showStreamingFallback,
  } = useMobileMovieUpcomingLogic(movies);

  const [currentCinemaIndex, setCurrentCinemaIndex] = useState(0);
  const { handleScroll, scrollbarClass } = useFadeScrollbar();

  // Rotazione automatica ogni 10 secondi nella vetrina "Ora al cinema"
  useEffect(() => {
    if (nowInCinemaMovies.length <= 1) return;

    const timer = setInterval(() => {
      setCurrentCinemaIndex((prev) => (prev + 1) % nowInCinemaMovies.length);
    }, 10000);

    return () => clearInterval(timer);
  }, [nowInCinemaMovies.length, currentCinemaIndex]);

  useEffect(() => {
    if (currentCinemaIndex >= nowInCinemaMovies.length && nowInCinemaMovies.length > 0) {
      setCurrentCinemaIndex(0);
    }
  }, [nowInCinemaMovies.length, currentCinemaIndex]);

  // Gestione Touch Swipe orizzontale e Tap sulla finestrella vetrina cinema
  const touchStartPos = useRef<SwipeStartPoint | null>(null);
  const isSwiping = useRef(false);

  const handleWindowTouchStart = (e: React.TouchEvent) => {
    isSwiping.current = false;
    touchStartPos.current = shouldAcceptSwipeStart(e);
  };

  const handleWindowTouchCancel = () => {
    touchStartPos.current = null;
    isSwiping.current = false;
  };

  const handleWindowTouchEnd = (e: React.TouchEvent) => {
    const start = touchStartPos.current;
    touchStartPos.current = null;
    if (!start || nowInCinemaMovies.length <= 1) {
      return;
    }
    const delta = shouldAcceptSwipeEnd(e, start);
    if (!delta) return;
    const { deltaX, deltaY } = delta;

    if (Math.abs(deltaX) > 30 && Math.abs(deltaX) > Math.abs(deltaY)) {
      isSwiping.current = true;
      e.stopPropagation();
      if (deltaX < 0) {
        setCurrentCinemaIndex((prev) => (prev + 1) % nowInCinemaMovies.length);
      } else {
        setCurrentCinemaIndex(
          (prev) => (prev - 1 + nowInCinemaMovies.length) % nowInCinemaMovies.length
        );
      }
    }
  };

  const handleCardClick = () => {
    if (isSwiping.current) {
      isSwiping.current = false;
      return;
    }
    const targetMovie = nowInCinemaMovies[currentCinemaIndex] || nowInCinemaMovies[0];
    if (targetMovie) {
      setSelectedCinemaModalMovie(targetMovie);
    }
  };

  return (
    <div
      className={`absolute inset-0 w-full h-full flex flex-col overflow-hidden p-3 gap-3 text-left ${
        className ||
        (activePageIndex === 0
          ? 'translate-x-0 pointer-events-auto z-10'
          : '-translate-x-full pointer-events-none z-0')
      }`}
    >
      {showStreamingFallback ? (
        <MobileMovieStreamingFallbackView
          items={streamingCatalogMovies}
          onOpenMovieDetail={onOpenMovieDetail}
          onOpenPlatformsModal={() => setIsPlatformsModalOpen(true)}
        />
      ) : (
        <div
          onScroll={handleScroll}
          className={`flex-1 min-h-0 overflow-y-auto space-y-4 pb-14 pr-0.5 ${scrollbarClass}`}
        >
          {/* FINESTRA VETRINA BLU: ORA AL CINEMA & PROVINCIA */}
          <MobileMovieNowInCinemaCard
            currentProvinceName={currentProvince.name}
            nowInCinemaMovies={nowInCinemaMovies}
            currentCinemaIndex={currentCinemaIndex}
            isLoadingCinema={isLoadingCinema}
            isFetchingCinema={isFetchingCinema}
            isCinemaUnavailable={isCinemaUnavailable}
            cinemaStale={cinemaStale}
            cinemaCachedAt={cinemaCachedAt}
            onSelectIndex={setCurrentCinemaIndex}
            onOpenProvinceModal={() => setIsProvinceModalOpen(true)}
            onRetryCinema={() => void refetchCinema()}
            onCardClick={handleCardClick}
            onTouchStart={handleWindowTouchStart}
            onTouchEnd={handleWindowTouchEnd}
            onTouchCancel={handleWindowTouchCancel}
          />

          {/* PROSSIMAMENTE IN USCITA */}
          <div className="space-y-2.5 pt-1">
            <div className="px-1">
              <h3 className="font-extrabold text-xs uppercase tracking-wider text-gray-700">
                Prossimamente in Uscita
              </h3>
            </div>

            <div className="space-y-2">
              {upcomingMovies.length === 0 ? (
                <div className="text-center py-8 text-xs text-gray-400 italic">
                  Nessun film in uscita programmato nel tuo catalogo.
                </div>
              ) : (
                upcomingMovies.map((item) => {
                  const itemPoster = resolveMovieMediaUrl(
                    item.movie.custom_poster_path || item.movie.poster_path,
                    'w200'
                  );
                  const dalText = formatDalDate(item.releaseDateStr, true);

                  return (
                    <div
                      key={item.movie.tmdb_id}
                      onClick={() =>
                        onOpenMovieDetail({
                          tmdb_id: item.movie.tmdb_id,
                          title: item.movie.title,
                          poster_path: item.movie.poster_path,
                        })
                      }
                      className="flex items-center gap-3 p-2.5 rounded-2xl bg-white border border-gray-200/90 shadow-2xs transition-all active:scale-[0.98] cursor-pointer hover:border-blue-300"
                    >
                      <div className="w-12 h-16 rounded-xl overflow-hidden bg-gray-100 shrink-0 border border-gray-200 relative shadow-2xs">
                        {itemPoster ? (
                          <img
                            src={itemPoster}
                            alt={item.movie.title}
                            className="w-full h-full object-cover"
                            loading="lazy"
                          />
                        ) : (
                          <div className="w-full h-full flex items-center justify-center text-gray-400">
                            <FilmIcon className="w-5 h-5" />
                          </div>
                        )}
                      </div>

                      <div className="flex-1 min-w-0 flex flex-col justify-center gap-1">
                        <h4 className="font-extrabold text-xs text-gray-900 truncate leading-tight">
                          {item.movie.title}
                        </h4>

                        {dalText && (
                          <span className="text-[10px] font-bold text-gray-500">
                            {dalText}
                          </span>
                        )}
                      </div>

                      <div className="shrink-0 text-gray-300">
                        <svg
                          className="w-4 h-4"
                          fill="none"
                          viewBox="0 0 24 24"
                          stroke="currentColor"
                        >
                          <path
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            strokeWidth={2.5}
                            d="M9 5l7 7-7 7"
                          />
                        </svg>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
      )}

      {/* MODALE SCELTA PROVINCIA CINEMA */}
      <MobileCinemaProvinceModal
        isOpen={isProvinceModalOpen}
        onClose={() => setIsProvinceModalOpen(false)}
        provinces={provinces}
        selectedSlug={selectedProvinceSlug}
        onSelectProvince={handleSelectProvince}
      />

      {/* MODALE SCELTA PIATTAFORME STREAMING UTENTE */}
      <MobileUserStreamingProvidersModal
        isOpen={isPlatformsModalOpen}
        onClose={() => setIsPlatformsModalOpen(false)}
        allProviders={streamingProvidersState.allCatalogProviders}
        selectedProviderIds={streamingProvidersState.userProviderIds}
        onToggleProvider={streamingProvidersState.toggleProvider}
        onClearAll={streamingProvidersState.clearProviders}
        isLoading={streamingProvidersState.isLoadingProviders}
      />

      {/* MODALE A TUTTO SCHERMO DETTAGLIO CINEMA */}
      {selectedCinemaModalMovie && (
        <MobileMovieCinemaDetailModal
          isOpen={Boolean(selectedCinemaModalMovie)}
          onClose={() => setSelectedCinemaModalMovie(null)}
          movie={selectedCinemaModalMovie.movie}
          selectedProvinceSlug={selectedProvinceSlug}
          selectedProvinceName={currentProvince.name}
          cinemaSummary={selectedCinemaModalMovie.cinemaSummary}
          onChangeProvince={handleSelectProvince}
          onSelectRecommendation={(rec) => onOpenMovieDetail(rec)}
        />
      )}
    </div>
  );
};

export const MobileMovieUpcomingSlide = React.memo(MobileMovieUpcomingSlideComponent);
