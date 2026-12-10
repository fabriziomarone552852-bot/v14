// src/mobile/components/trackers/movies/cinema/MobileMovieCinemaDetailModal.tsx
import React, { useState, useMemo, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { extractMovieTmdbId, type Movie, type MovieDetailTarget } from '@/types/movies';
import type { MovieInCinemaSummary } from '@/types/cinema';
import {
  useMovieExtras,
  useMovieProviders,
  useMyMovies,
} from '@/hooks/queries/useMovieQueries';
import { useCinemaProvinces } from '@/hooks/queries/useCinemaQueries';
import { useMovieMutations } from '@/hooks/mutations/useMovieMutations';
import { useTrackerPersonNavigation } from '@/hooks/trackers/useTrackerPersonNavigation';
import { useBackHandler } from '@/utils/backButtonManager';
import { resolveImageUrl } from '@/utils/imageUtils';
import { MobileTrackerDetailBottomBar } from '@/mobile/components/trackers/shared/detail/MobileTrackerDetailBottomBar';
import { MobileMovieSagaTab } from '@/mobile/components/trackers/movies/detail/MobileMovieSagaTab';
import { MobileMovieReviewTab } from '@/mobile/components/trackers/movies/detail/MobileMovieReviewTab';
import { MobileCinemaOverviewView } from './MobileCinemaOverviewView';
import { MobileCinemaShowtimesView } from './MobileCinemaShowtimesView';
import { MobileCinemaProvinceModal } from './MobileCinemaProvinceModal';
import {
  MobileCinemaDetailBanner,
  buildCinemaModalTabs,
  type CinemaModalTab,
} from './MobileCinemaDetailBanner';

export type { CinemaModalTab };

export interface MobileMovieCinemaDetailModalProps {
  isOpen: boolean;
  onClose: () => void;
  movie: Movie;
  selectedProvinceSlug: string;
  selectedProvinceName: string;
  cinemaSummary?: MovieInCinemaSummary;
  onChangeProvince?: (slug: string) => void;
  onToggleTrack?: (tmdbId: number, isTracked: boolean) => void;
  onSelectRecommendation?: (movie: MovieDetailTarget) => void;
  onGenreClick?: (genre: string) => void;
  onPlatformClick?: (platform: string) => void;
  zIndexClass?: string;
}

export const MobileMovieCinemaDetailModal: React.FC<MobileMovieCinemaDetailModalProps> = ({
  isOpen,
  onClose,
  movie,
  selectedProvinceSlug,
  selectedProvinceName,
  cinemaSummary,
  onChangeProvince,
  onToggleTrack,
  onSelectRecommendation,
  onGenreClick,
  onPlatformClick,
  zIndexClass = 'z-[10030]',
}) => {
  const [activeTab, setActiveTab] = useState<CinemaModalTab>('overview');
  const [isProvinceModalOpen, setIsProvinceModalOpen] = useState(false);
  const { openMovieInStack } = useTrackerPersonNavigation({ surface: 'mobile' });

  useEffect(() => {
    if (isOpen) {
      setActiveTab('overview');
    }
  }, [isOpen]);

  const tmdbId = movie?.tmdb_id;

  const { data: myMovies } = useMyMovies();
  const { data: provinces = [] } = useCinemaProvinces();
  const userMovie = useMemo(() => {
    if (!tmdbId || !myMovies) return movie;
    return myMovies.find((m) => m.tmdb_id === tmdbId) || movie;
  }, [myMovies, tmdbId, movie]);

  const { data: extras, isLoading: isExtrasLoading } = useMovieExtras(tmdbId, isOpen);
  const { data: providersData } = useMovieProviders(tmdbId, isOpen);
  const { addMovieMutation, deleteMovieMutation } = useMovieMutations();

  const handleToggleLibrary = () => {
    if (!tmdbId) return;
    const isCurrentlyTracked = Boolean(myMovies?.some((m) => m.tmdb_id === tmdbId));
    if (isCurrentlyTracked) {
      deleteMovieMutation.mutate(tmdbId);
      if (onToggleTrack) onToggleTrack(tmdbId, false);
    } else {
      addMovieMutation.mutate({
        tmdb_id: tmdbId,
        status: 'to_watch',
        movieDetails: {
          title: movie.title,
          poster_path: movie.poster_path || undefined,
          backdrop_path: movie.backdrop_path || undefined,
        },
      });
      if (onToggleTrack) onToggleTrack(tmdbId, true);
    }
  };

  const handleSelectSagaMovie = (selected: MovieDetailTarget) => {
    const targetTmdbId = extractMovieTmdbId(selected);
    if (targetTmdbId && targetTmdbId === tmdbId) {
      return;
    }
    if (targetTmdbId) {
      openMovieInStack(targetTmdbId);
      return;
    }
    onSelectRecommendation?.(selected);
  };

  const hasCollection = Boolean(
    extras?.collection?.parts && extras.collection.parts.length > 0
  );

  useEffect(() => {
    if (activeTab === 'saga' && !hasCollection) {
      setActiveTab('overview');
    }
  }, [activeTab, hasCollection]);

  useBackHandler(
    isOpen,
    () => {
      onClose();
      return true;
    },
    10
  );

  const backdropUrl = useMemo(() => {
    const custom = userMovie?.custom_backdrop_path || movie.custom_backdrop_path;
    if (custom) return resolveImageUrl(custom);
    const raw = userMovie?.backdrop_path || movie.backdrop_path;
    if (raw) {
      if (raw.startsWith('http://') || raw.startsWith('https://') || raw.startsWith('data:')) {
        return raw;
      }
      return `https://image.tmdb.org/t/p/original${raw}`;
    }
    return null;
  }, [userMovie, movie]);

  const genresList: string[] = useMemo(() => {
    const raw = movie.genres || userMovie?.genres;
    if (raw) {
      return raw.split(',').map((g) => g.trim()).filter(Boolean);
    }
    if (cinemaSummary?.genre) {
      return [cinemaSummary.genre];
    }
    return [];
  }, [movie.genres, userMovie?.genres, cinemaSummary?.genre]);

  const title = movie.title || userMovie?.title || cinemaSummary?.title || 'Dettaglio Film';
  const originalTitle = movie.original_title || userMovie?.original_title || undefined;
  const releaseDateStr =
    movie.italy_release_date ||
    movie.release_date ||
    userMovie?.italy_release_date ||
    userMovie?.release_date;
  const runtime = movie.runtime || userMovie?.runtime || null;
  const overview = movie.overview || userMovie?.overview || null;
  const userLogs = userMovie?.logs || [];

  const tabs = useMemo(
    () => buildCinemaModalTabs(activeTab, hasCollection, userLogs.length),
    [activeTab, hasCollection, userLogs.length]
  );

  if (!isOpen || !movie) return null;

  const content = (
    <div
      className={`fixed inset-0 ${
        zIndexClass || 'z-[10030]'
      } bg-gray-50 flex flex-col h-[100dvh] w-full overflow-hidden pointer-events-auto animate-fadeIn select-none`}
    >
      <MobileCinemaDetailBanner
        title={title}
        backdropUrl={backdropUrl}
        genresList={genresList}
        onGenreClick={onGenreClick}
        onClose={onClose}
      />

      <div className="flex-1 min-h-0 overflow-y-auto p-4 scrollbar-none [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none] flex flex-col relative">
        {activeTab === 'overview' && (
          <MobileCinemaOverviewView
            title={title}
            originalTitle={originalTitle}
            releaseDateStr={releaseDateStr || undefined}
            runtime={runtime}
            director={extras?.director}
            overview={overview}
            cast={extras?.cast}
            isExtrasLoading={isExtrasLoading}
            providersData={providersData}
            onPlatformClick={onPlatformClick}
          />
        )}

        {activeTab === 'showtimes' && (
          <MobileCinemaShowtimesView
            provinceSlug={selectedProvinceSlug}
            provinceName={selectedProvinceName}
            idf={cinemaSummary?.idf}
            tmdbId={tmdbId}
            movieTitle={title}
            onChangeProvinceClick={() => setIsProvinceModalOpen(true)}
          />
        )}

        {activeTab === 'saga' && hasCollection && (
          <MobileMovieSagaTab
            collection={extras?.collection}
            currentMovieId={tmdbId}
            isLoading={isExtrasLoading}
            onSelectMovie={handleSelectSagaMovie}
            onQuickAdd={(sagaTmdbId) => {
              if (onToggleTrack) onToggleTrack(sagaTmdbId, false);
            }}
          />
        )}

        {activeTab === 'review' && (
          <MobileMovieReviewTab
            movieTmdbId={tmdbId || 0}
            movie={movie}
            userMovie={userMovie}
            onAddTracking={handleToggleLibrary}
          />
        )}
      </div>

      <MobileTrackerDetailBottomBar
        activeTab={activeTab}
        tabs={tabs}
        onTabChange={(tab) => setActiveTab(tab)}
      />

      {isProvinceModalOpen && (
        <MobileCinemaProvinceModal
          isOpen={isProvinceModalOpen}
          onClose={() => setIsProvinceModalOpen(false)}
          provinces={provinces}
          selectedSlug={selectedProvinceSlug}
          onSelectProvince={(newSlug) => {
            onChangeProvince?.(newSlug);
            setIsProvinceModalOpen(false);
          }}
        />
      )}
    </div>
  );

  return createPortal(content, document.body);
};

export default MobileMovieCinemaDetailModal;
