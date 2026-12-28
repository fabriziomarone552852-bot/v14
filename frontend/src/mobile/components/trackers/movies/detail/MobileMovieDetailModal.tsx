// src/mobile/components/trackers/movies/detail/MobileMovieDetailModal.tsx
import React, { useState, useMemo } from 'react';
import type { MovieDetailTarget } from '@/types/movies';
import type { MovieModalUiSnapshot } from '@/context/TrackerModalStackContext';
import { useMovieDetailModalLogic } from '@/components/trackers/movies/detail/useMovieDetailModalLogic';
import { useMovieDetailStackSync } from '@/components/trackers/movies/detail/useMovieDetailStackSync';
import { useBackHandler } from '@/utils/backButtonManager';
import { MobileTrackerDetailBanner } from '../../shared/detail/MobileTrackerDetailBanner';
import { MobileTrackerDetailBottomBar } from '../../shared/detail/MobileTrackerDetailBottomBar';
import { MobileMovieOverviewTab } from './MobileMovieOverviewTab';
import { MobileMovieSagaTab } from './MobileMovieSagaTab';
import { MobileMovieReviewTab } from './MobileMovieReviewTab';
import { MobileCinemaShowtimesView } from '../cinema/MobileCinemaShowtimesView';
import { MobileMovieDetailDrawers } from './MobileMovieDetailDrawers';
import { buildMobileMovieDetailTabs } from './buildMobileMovieDetailTabs';
import type { MovieDetailTabType } from '@/hooks/trackers/useMovieUrlParams';
import type { MobileWatchActionTarget } from '../../series/detail/MobileWatchActionDrawer';
import { MobileFullscreenModalShell } from '@/mobile/components/common/MobileFullscreenModalShell';

export interface MobileMovieDetailModalProps {
  isOpen: boolean;
  onClose: () => void;
  movie: MovieDetailTarget;
  initialTab?: MovieDetailTabType;
  initialReviewLogId?: number;
  initialUiState?: Partial<MovieModalUiSnapshot>;
  onUiStateChange?: (patch: Partial<MovieModalUiSnapshot>) => void;
  onToggleTrack?: (tmdbId: number, isTracked: boolean) => void;
  onSelectRecommendation?: (movie: MovieDetailTarget) => void;
  onGenreClick?: (genre: string) => void;
  onPlatformClick?: (platform: string) => void;
  zIndexClass?: string;
  backHandlerPriority?: number;
}

export const MobileMovieDetailModal: React.FC<MobileMovieDetailModalProps> = ({
  isOpen,
  onClose,
  movie,
  initialTab = 'overview',
  initialReviewLogId,
  initialUiState,
  onUiStateChange,
  onToggleTrack,
  onSelectRecommendation,
  onGenreClick,
  onPlatformClick,
  zIndexClass = 'z-[10030]',
  backHandlerPriority = 10,
}) => {
  const [showOptionsModal, setShowOptionsModal] = useState(false);
  const [isProvinceModalOpen, setIsProvinceModalOpen] = useState(false);
  const [watchDrawerTarget, setWatchDrawerTarget] = useState<MobileWatchActionTarget | null>(null);
  const [isWritingReview, setIsWritingReview] = useState(false);
  const resolvedInitialTab: MovieDetailTabType = initialUiState?.activeTab ?? initialTab;

  const {
    tmdbId,
    userMovie,
    resolvedMovie,
    isMovieDetailLoading,
    isMovieDetailOfflineUnavailable,
    reviewsCount,
    extras,
    isExtrasLoading,
    providersData,
    listsWithMovie,
    MOVIE_FRIENDS,
    getStatusBorderColor,
    title,
    originalTitle,
    overview,
    runtime,
    releaseDate,
    backdropUrl,
    genres,
    isTracked,
    isWatched,
    isObtained,
    obtainedAt,
    watchCount,
    activeTab,
    setActiveTab,
    showFriendsPanel,
    setShowFriendsPanel,
    showListsPanel,
    setShowListsPanel,
    isListManagerOpen,
    setIsListManagerOpen,
    listDetailId,
    setListDetailId,
    handleClickTrack,
    handleToggleLibrary,
    handleToggleWatched,
    handleToggleObtained,
    handleRewatch,
    handleMarkHistoric,
    handleSubWatch,
    handleResetWatched,
    handleSaveCustomPoster,
    StatusIcon,
    statusColor,
    hasCinemaShowtimes,
    cinemaProvinces,
    selectedProvinceSlug,
    currentProvinceName,
    matchedCinemaIdf,
    handleSelectCinemaProvince,
  } = useMovieDetailModalLogic({
    isOpen,
    movie,
    initialTab: resolvedInitialTab,
    initialReviewLogId,
    onToggleTrack,
  });

  const {
    scrollContainerRef,
    handleTabChange,
    handlePersonClick,
    handleSelectRelatedMovie,
  } = useMovieDetailStackSync({
    surface: 'mobile',
    tmdbId,
    activeTab,
    setActiveTab,
    isContentLoading: isExtrasLoading || isMovieDetailLoading,
    initialUiState,
    onUiStateChange,
    onSelectRecommendation,
  });

  const hasCollection = Boolean(
    extras?.collection?.parts && extras.collection.parts.length > 0
  );
  const showCinemaTab = Boolean(hasCinemaShowtimes || activeTab === 'cinema');
  const showSagaTab = Boolean(hasCollection || activeTab === 'saga');

  const tabs = useMemo(
    () =>
      buildMobileMovieDetailTabs({
        activeTab,
        showCinemaTab,
        showSagaTab,
        reviewsCount,
      }),
    [activeTab, showCinemaTab, showSagaTab, reviewsCount]
  );

  // Gestione Tasto Indietro Hardware Android (i drawer/modali figli registrano il proprio handler LIFO)
  useBackHandler(
    isOpen,
    () => {
      onClose();
      return true;
    },
    backHandlerPriority
  );

  const handleStatusButtonClick = () => {
    if (!isWatched) {
      handleToggleWatched();
      return;
    }
    if (!tmdbId) return;
    setWatchDrawerTarget({
      type: 'movie',
      id: tmdbId,
      title,
      releaseYear: releaseDate ? releaseDate.substring(0, 4) : undefined,
      watchCount: watchCount || 1,
    });
  };

  if (!isOpen) return null;

  return (
    <MobileFullscreenModalShell
      zIndexClass={zIndexClass || 'z-[10030]'}
      backgroundClassName="bg-gray-50"
      topSafeArea="child"
      bottomSafeArea="child"
      horizontalSafeArea="child"
      statusBarIcons={backdropUrl ? 'light' : 'dark'}
      className="select-none"
    >
      {/* 1. BANNER FOTOGRAFICO SUPERIORE */}
      <MobileTrackerDetailBanner
        backdropUrl={backdropUrl}
        title={title}
        genres={genres}
        onGenreClick={onGenreClick}
        friends={MOVIE_FRIENDS}
        lists={listsWithMovie}
        StatusIcon={StatusIcon}
        statusColor={statusColor}
        onStatusClick={handleStatusButtonClick}
        onClose={onClose}
        onOpenOptions={() => setShowOptionsModal(true)}
        onOpenFriendsDrawer={() => setShowFriendsPanel(true)}
        onOpenListsDrawer={() => setShowListsPanel(true)}
        optionsTitle="Opzioni film"
        closeAriaLabel="Chiudi dettaglio film"
      />

      {/* 2. CONTENUTO SCROLLABILE (Schede Film) */}
      <div
        ref={scrollContainerRef}
        className={`flex-1 min-h-0 flex flex-col relative ${
          isWritingReview
            ? 'overflow-visible z-40 px-safe-x'
            : 'overflow-y-auto py-4 pl-[calc(var(--vita-safe-left)+16px)] pr-[calc(var(--vita-safe-right)+16px)] scrollbar-none [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]'
        }`}
      >
        {activeTab === 'overview' && (
          <MobileMovieOverviewTab
            title={title}
            originalTitle={originalTitle}
            releaseYear={releaseDate ? releaseDate.substring(0, 4) : undefined}
            runtime={runtime}
            director={extras?.director}
            directors={extras?.directors}
            overview={overview}
            cast={extras?.cast}
            recommendations={extras?.recommendations}
            isLoadingExtras={isExtrasLoading || (isMovieDetailLoading && !overview)}
            isOfflineUnavailable={isMovieDetailOfflineUnavailable}
            isUserTracked={isTracked}
            handleClickTrack={handleClickTrack}
            providersData={providersData}
            onPlatformClick={onPlatformClick}
            onSelectRecommendation={handleSelectRelatedMovie}
            onPersonClick={handlePersonClick}
          />
        )}

        {activeTab === 'cinema' && (
          <MobileCinemaShowtimesView
            provinceSlug={selectedProvinceSlug}
            provinceName={currentProvinceName}
            idf={matchedCinemaIdf}
            tmdbId={tmdbId}
            movieTitle={title}
            onChangeProvinceClick={() => setIsProvinceModalOpen(true)}
          />
        )}

        {activeTab === 'saga' && (
          <MobileMovieSagaTab
            collection={extras?.collection}
            currentMovieId={tmdbId}
            isLoading={isExtrasLoading}
            onSelectMovie={handleSelectRelatedMovie}
            onQuickAdd={(sagaTmdbId) => {
              if (onToggleTrack) onToggleTrack(sagaTmdbId, false);
            }}
          />
        )}

        {activeTab === 'review' &&
          (isMovieDetailOfflineUnavailable ? (
            <div className="flex flex-col items-center justify-center py-16 px-5 text-center rounded-2xl bg-white border border-gray-200/80">
              <p className="text-sm font-semibold text-gray-800">
                Recensioni e diario disponibili quando torni online
              </p>
              <p className="mt-1 text-xs text-gray-500 max-w-xs">
                Questo film non è ancora salvato nella memoria offline recente del dispositivo.
              </p>
            </div>
          ) : (
            <MobileMovieReviewTab
              movieTmdbId={tmdbId || 0}
              movie={resolvedMovie}
              userMovie={userMovie}
              initialReviewLogId={initialReviewLogId}
              onAddTracking={handleToggleLibrary}
              onWritingReviewChange={setIsWritingReview}
            />
          ))}
      </div>

      {/* 3. BARRA DI NAVIGAZIONE INFERIORE */}
      <MobileTrackerDetailBottomBar
        activeTab={activeTab}
        tabs={tabs}
        onTabChange={handleTabChange}
      />

      {/* 4. DRAWERS DAL BASSO E MODALI SECONDARI */}
      <MobileMovieDetailDrawers
        tmdbId={tmdbId}
        hasCustomPoster={Boolean(userMovie?.custom_poster_path)}
        onSaveCustomPoster={handleSaveCustomPoster}
        isTracked={isTracked}
        onRewatch={handleRewatch}
        onSubWatch={handleSubWatch}
        onResetWatched={handleResetWatched}
        watchDrawerTarget={watchDrawerTarget}
        onCloseWatchDrawer={() => setWatchDrawerTarget(null)}
        isObtained={isObtained}
        obtainedAt={obtainedAt}
        onToggleObtained={handleToggleObtained}
        onMarkHistoric={handleMarkHistoric}
        showFriendsPanel={showFriendsPanel}
        onCloseFriendsPanel={() => setShowFriendsPanel(false)}
        friends={MOVIE_FRIENDS}
        getStatusBorderColor={getStatusBorderColor}
        showListsPanel={showListsPanel}
        onCloseListsPanel={() => setShowListsPanel(false)}
        listsWithMovie={listsWithMovie}
        onSelectList={(id) => setListDetailId(id)}
        showOptionsModal={showOptionsModal}
        onCloseOptionsModal={() => setShowOptionsModal(false)}
        isListManagerOpen={isListManagerOpen}
        onOpenListManager={() => setIsListManagerOpen(true)}
        onCloseListManager={() => setIsListManagerOpen(false)}
        listDetailId={listDetailId}
        onCloseListDetail={() => setListDetailId(null)}
        isProvinceModalOpen={isProvinceModalOpen}
        onCloseProvinceModal={() => setIsProvinceModalOpen(false)}
        cinemaProvinces={cinemaProvinces}
        selectedProvinceSlug={selectedProvinceSlug}
        onSelectProvince={handleSelectCinemaProvince}
      />
    </MobileFullscreenModalShell>
  );
};

export default MobileMovieDetailModal;
