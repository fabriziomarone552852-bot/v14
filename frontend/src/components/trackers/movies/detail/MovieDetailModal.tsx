import React, { useRef, useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import type { MovieDetailTarget } from '@/types/movies';
import type { MovieModalUiSnapshot } from '@/context/TrackerModalStackContext';
import { useMovieDetailModalLogic } from './useMovieDetailModalLogic';
import { useMovieDetailStackSync } from './useMovieDetailStackSync';
import { MovieDetailHeader } from './MovieDetailHeader';
import { MovieDetailSidebar } from './MovieDetailSidebar';
import { MovieOverviewTab } from './MovieOverviewTab';
import { MovieSagaTab } from './MovieSagaTab';
import { MovieReviewTab } from './MovieReviewTab';
import { MovieCinemaShowtimesTab } from './MovieCinemaShowtimesTab';
import { TrackerDetailListsDrawer } from '@/components/trackers/shared/detail/TrackerDetailListsDrawer';
import { TrackerDetailFriendsDrawer } from '@/components/trackers/shared/detail/TrackerDetailFriendsDrawer';
import { TrackerListManagerModal } from '@/components/trackers/shared/detail/TrackerListManagerModal';
import { TrackerImageModal } from '@/components/trackers/shared/detail/TrackerImageModal';
import { TrackerListDetailModal } from '@/components/trackers/shared/detail/TrackerListDetailModal';
import type { MovieDetailTabType } from '@/hooks/trackers/useMovieUrlParams';

export interface MovieDetailModalProps {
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
}

export const MovieDetailModal: React.FC<MovieDetailModalProps> = ({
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
  zIndexClass = 'z-[10020]',
}) => {
  const posterRef = useRef<HTMLDivElement>(null);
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
    posterUrl,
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
    isImageModalOpen,
    setIsImageModalOpen,
    listDetailId,
    setListDetailId,
    isPressing,
    handleMouseDown,
    handleMouseUp,
    handleTouchStart,
    handleTouchEnd,
    handleClickTrack,
    handleToggleLibrary,
    handleToggleObtained,
    handleRewatch,
    handleMarkHistoric,
    handleSaveCustomPoster,
    isFriendsLoading,
    hasCinemaShowtimes,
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
    surface: 'desktop',
    tmdbId,
    activeTab,
    setActiveTab,
    isContentLoading: isExtrasLoading || isMovieDetailLoading,
    initialUiState,
    onUiStateChange,
    onSelectRecommendation,
  });

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title=""
      maxWidthClass="max-w-5xl"
      hideHeader={true}
      zIndexClass={zIndexClass}
    >
      <div
        className={`-m-6 relative flex flex-col ${
          activeTab === 'review' && isWritingReview
            ? 'h-[88vh] max-h-[88vh]'
            : 'min-h-[70vh] max-h-[85vh]'
        } rounded-2xl overflow-hidden bg-gray-50 transition-[height,min-height] duration-200`}
      >
        {/* TESTATA CON BACKDROP, BADGE E AMICI */}
        <MovieDetailHeader
          backdropUrl={backdropUrl}
          onClose={onClose}
          isUserTracked={isTracked}
          isWatched={isWatched}
          watchCount={watchCount}
          onRewatch={handleRewatch}
          isObtained={isObtained}
          obtainedAt={obtainedAt}
          onToggleObtained={handleToggleObtained}
          onMarkHistoric={handleMarkHistoric}
          genres={genres}
          onGenreClick={onGenreClick}
          providersData={providersData}
          onPlatformClick={onPlatformClick}
          isFriendsLoading={isFriendsLoading}
          friends={MOVIE_FRIENDS}
          onOpenFriendsPanel={() => {
            setShowListsPanel(false);
            setShowFriendsPanel(true);
          }}
          getStatusBorderColor={getStatusBorderColor}
          listsWithMovie={listsWithMovie}
          onOpenListManager={() => setIsListManagerOpen(true)}
          onOpenListDrawer={(id) => {
            if (id) {
              setListDetailId(id);
            } else {
              setShowFriendsPanel(false);
              setShowListsPanel(true);
            }
          }}
          posterRef={posterRef}
        />

        {/* CONTENUTO PRINCIPALE */}
        <div className="flex-1 flex min-h-0 relative z-20">
          {/* COLONNA SINISTRA (Locandina sovrapposta, menu schede) */}
          <MovieDetailSidebar
            posterUrl={posterUrl}
            title={title}
            isTracked={isTracked}
            isWatched={isWatched}
            activeTab={activeTab}
            onTabChange={handleTabChange}
            onToggleLibrary={handleToggleLibrary}
            onOpenImageModal={() => setIsImageModalOpen(true)}
            isPressing={isPressing}
            handleMouseDown={handleMouseDown}
            handleMouseUp={handleMouseUp}
            handleTouchStart={handleTouchStart}
            handleTouchEnd={handleTouchEnd}
            handleClickTrack={handleClickTrack}
            hasCinemaShowtimes={hasCinemaShowtimes}
            hasCollection={Boolean(
              (extras?.collection?.parts && extras.collection.parts.length > 0) ||
                activeTab === 'saga'
            )}
            reviewsCount={reviewsCount}
            posterRef={posterRef}
          />

          {/* COLONNA DESTRA (Schede dinamiche con scrollbar personalizzata) */}
          <div
            ref={scrollContainerRef}
            className="flex-1 min-w-0 overflow-y-auto overflow-x-hidden bg-transparent modal-scrollbar p-6 relative z-10"
          >
            {activeTab === 'overview' && (
              <MovieOverviewTab
                title={title}
                originalTitle={originalTitle}
                releaseYear={releaseDate ? releaseDate.substring(0, 4) : undefined}
                runtime={runtime}
                director={extras?.director}
                directors={extras?.directors}
                overview={overview}
                cast={extras?.cast}
                recommendations={extras?.recommendations}
                isLoadingExtras={isExtrasLoading}
                isLoadingDetails={isMovieDetailLoading}
                isOfflineUnavailable={isMovieDetailOfflineUnavailable}
                onSelectRecommendation={handleSelectRelatedMovie}
                onPersonClick={handlePersonClick}
              />
            )}

            {activeTab === 'saga' && (
              <MovieSagaTab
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
                <div className="flex flex-col items-center justify-center py-16 px-6 text-center rounded-2xl bg-white/80 border border-gray-200/80">
                  <p className="text-sm font-semibold text-gray-800">
                    Recensioni e diario disponibili quando torni online
                  </p>
                  <p className="mt-1 text-xs text-gray-500 max-w-sm">
                    Questo film non è ancora salvato nella memoria offline recente del dispositivo.
                  </p>
                </div>
              ) : (
                <MovieReviewTab
                  movieTmdbId={tmdbId || 0}
                  movie={resolvedMovie}
                  userMovie={userMovie}
                  initialReviewLogId={initialReviewLogId}
                  onAddTracking={handleToggleLibrary}
                  onWritingReviewChange={setIsWritingReview}
                />
              ))}

            {activeTab === 'cinema' && (
              <MovieCinemaShowtimesTab
                tmdbId={tmdbId}
                movieTitle={title}
              />
            )}
          </div>
        </div>

        {/* SIDEBAR LISTE */}
        <TrackerDetailListsDrawer
          isOpen={showListsPanel}
          onClose={() => setShowListsPanel(false)}
          lists={listsWithMovie}
          onSelectList={(id) => setListDetailId(id)}
          onOpenManager={() => setIsListManagerOpen(true)}
        />

        {/* SIDEBAR AMICI */}
        <TrackerDetailFriendsDrawer
          isOpen={showFriendsPanel}
          onClose={() => setShowFriendsPanel(false)}
          friends={MOVIE_FRIENDS}
          getStatusBorderColor={getStatusBorderColor}
          mediaType="movies"
        />
      </div>

      {/* MODALE GESTIONE LISTE */}
      {isListManagerOpen && (
        <TrackerListManagerModal
          isOpen={isListManagerOpen}
          onClose={() => setIsListManagerOpen(false)}
          movieId={tmdbId}
          zIndexClass="z-[10050]"
        />
      )}

      {/* MODALE CAMBIA IMMAGINE / LOCANDINA */}
      {isImageModalOpen && (
        <TrackerImageModal
          isOpen={isImageModalOpen}
          onClose={() => setIsImageModalOpen(false)}
          currentUrl={posterUrl}
          zIndexClass="z-[10050]"
          onSave={handleSaveCustomPoster}
        />
      )}

      {/* MODALE DETTAGLIO LISTA */}
      {listDetailId !== null && (
        <TrackerListDetailModal
          isOpen={listDetailId !== null}
          onClose={() => setListDetailId(null)}
          listId={listDetailId}
          zIndexClass="z-[10050]"
        />
      )}
    </BaseModal>
  );
};
