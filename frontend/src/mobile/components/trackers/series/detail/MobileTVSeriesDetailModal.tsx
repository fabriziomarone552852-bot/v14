// src/mobile/components/trackers/series/detail/MobileTVSeriesDetailModal.tsx
import React, { useState } from 'react';
import type {
  TMDBEpisode,
  SeriesDetailTarget,
  SeriesRecommendation,
  UserSeriesTracking,
} from '@/types/trackers';
import {
  useSeriesDetailModalLogic,
  type TabType,
} from '@/components/trackers/series/detail/useSeriesDetailModalLogic';
import { useTrackersMutations } from '@/hooks/mutations/useTrackersMutations';
import { Info, Layers, Star } from 'lucide-react';
import { LoadingIcon } from '@/components/shared/utils/Icons';
import { MobileSeriesReviewTab } from './MobileSeriesReviewTab';
import { MobileTrackerDetailBanner } from '../../shared/detail/MobileTrackerDetailBanner';
import { MobileEpisodeDetailBanner } from './MobileEpisodeDetailBanner';
import { MobileSeriesOverviewTab } from './MobileSeriesOverviewTab';
import { MobileSeriesSeasonsTab } from './MobileSeriesSeasonsTab';
import { MobileEpisodeDetailView } from './MobileEpisodeDetailView';
import { MobileSeasonDetailView } from './MobileSeasonDetailView';
import { useSeriesExtras } from '@/hooks/queries/useTrackersQueries';
import { MobileTrackerDetailBottomBar } from '../../shared/detail/MobileTrackerDetailBottomBar';
import { MobileSeriesDetailDrawers } from './MobileSeriesDetailDrawers';
import { useTrackerPersonNavigation } from '@/hooks/trackers/useTrackerPersonNavigation';
import { useMobileTVSeriesDetailViewState } from './hooks/useMobileTVSeriesDetailViewState';
import { MobileFullscreenModalShell } from '@/mobile/components/common/MobileFullscreenModalShell';

export interface MobileTVSeriesDetailModalProps {
  isOpen: boolean;
  onClose: () => void;
  series: SeriesDetailTarget | UserSeriesTracking;
  initialTab?: TabType;
  initialEpisode?: TMDBEpisode | null;
  initialSeasonNumber?: number | null;
  initialReviewLogId?: number;
  isStandaloneEpisode?: boolean;
  onToggleTrack?: (tmdbId: number, isTracked: boolean) => void;
  onSelectRecommendation?: (series: SeriesRecommendation) => void;
  onGenreClick?: (genre: string) => void;
  onPlatformClick?: (platform: string, providerId?: number) => void;
  zIndexClass?: string;
  backHandlerPriority?: number;
}

export const MobileTVSeriesDetailModal: React.FC<MobileTVSeriesDetailModalProps> = ({
  isOpen,
  onClose,
  series,
  initialTab = 'overview',
  initialEpisode = null,
  initialSeasonNumber = null,
  initialReviewLogId,
  isStandaloneEpisode = false,
  onToggleTrack,
  onSelectRecommendation,
  onGenreClick,
  onPlatformClick,
  zIndexClass,
  backHandlerPriority = 10,
}) => {
  const [showFriendsDrawer, setShowFriendsDrawer] = useState(false);
  const [showListsDrawer, setShowListsDrawer] = useState(false);
  const [showOptionsModal, setShowOptionsModal] = useState(false);
  const [isHistoricMode, setIsHistoricMode] = useState(false);
  const [isWritingReview, setIsWritingReview] = useState(false);

  const { updateSeries } = useTrackersMutations();

  const {
    activeTab,
    setActiveTab,
    internalEpisode,
    setInternalEpisode,
    internalSeasonNumber,
    setInternalSeasonNumber,
    internalReviewLogId,
    isListManagerOpen,
    setIsListManagerOpen,
    listDetailId,
    setListDetailId,
    handleClickTrack,
    tmdbSeries,
    userTracking,
    isUserTracked,
    title,
    backdropUrl,
    genres,
    providersData,
    listsWithSeries,
    StatusIcon,
    statusColor,
    SERIES_FRIENDS,
    getStatusBorderColor,
    isDetailInitialLoading,
    isEpisodesOfflineUnavailable,
  } = useSeriesDetailModalLogic({
    isOpen,
    series,
    initialTab,
    initialEpisode,
    initialSeasonNumber,
    initialReviewLogId,
    onToggleTrack,
  });

  const { data: extras } = useSeriesExtras(tmdbSeries.tmdb_id, isOpen);

  const { openPersonDetail, openSeriesInStack } = useTrackerPersonNavigation({
    surface: 'mobile',
  });

  const handleSelectRelatedSeries = (rec: SeriesRecommendation) => {
    const targetTmdbId = rec.tmdb_id ?? rec.id;
    if (targetTmdbId && targetTmdbId !== tmdbSeries.tmdb_id) {
      openSeriesInStack(targetTmdbId);
      return;
    }
    onSelectRecommendation?.(rec);
  };

  const {
    currentEpisode,
    episodeBackdropUrl,
    episodeTitle,
    currentSeasonNumber,
    currentSeasonTitle,
    hasSeasonPoster,
    seasonBannerUrl,
    bottomBarTab,
  } = useMobileTVSeriesDetailViewState({
    isOpen,
    onClose,
    activeTab,
    tmdbSeries,
    backdropUrl,
    internalEpisode,
    setInternalEpisode,
    internalSeasonNumber,
    setInternalSeasonNumber,
    seasons: extras?.seasons,
    isStandaloneEpisode,
    isHistoricMode,
    setIsHistoricMode,
    backHandlerPriority,
  });

  if (!isOpen) return null;

  if (initialReviewLogId && currentEpisode && !currentEpisode.title) {
    return (
      <MobileFullscreenModalShell
        zIndexClass={zIndexClass || 'z-[10020]'}
        backgroundClassName="bg-gray-50"
        topSafeArea="shell"
        bottomSafeArea="shell"
        horizontalSafeArea="shell"
        className="items-center justify-center gap-3.5 p-6 select-none"
      >
        <LoadingIcon className="w-10 h-10 text-blue-600 animate-spin -ml-0 mr-0" />
        <p className="text-sm font-bold text-gray-800 tracking-tight">Apertura recensione...</p>
        <p className="text-xs text-gray-500 font-medium">Caricamento commenti in corso...</p>
      </MobileFullscreenModalShell>
    );
  }

  const activeBannerUrl = currentEpisode
    ? episodeBackdropUrl
    : currentSeasonNumber !== null
    ? seasonBannerUrl
    : backdropUrl;

  return (
    <MobileFullscreenModalShell
      zIndexClass={zIndexClass || 'z-[10020]'}
      backgroundClassName="bg-gray-50"
      topSafeArea="child"
      bottomSafeArea={isStandaloneEpisode ? 'shell' : 'child'}
      horizontalSafeArea="child"
      statusBarIcons={activeBannerUrl ? 'light' : 'dark'}
      className="select-none"
    >
      {/* 1. BANNER FOTOGRAFICO SUPERIORE (Episodio, Stagione o Serie) */}
      {currentEpisode ? (
        <MobileEpisodeDetailBanner
          backdropUrl={episodeBackdropUrl}
          title={episodeTitle}
          onClose={() => {
            if (isStandaloneEpisode) {
              onClose();
            } else {
              setInternalEpisode(null);
            }
          }}
        />
      ) : currentSeasonNumber !== null ? (
        <MobileEpisodeDetailBanner
          backdropUrl={seasonBannerUrl}
          title={currentSeasonTitle}
          imageClassName={hasSeasonPoster ? 'object-cover object-[50%_30%]' : 'object-cover'}
          onClose={() => setInternalSeasonNumber(null)}
        />
      ) : (
        <MobileTrackerDetailBanner
          backdropUrl={backdropUrl}
          title={title}
          genres={genres}
          onGenreClick={onGenreClick}
          friends={SERIES_FRIENDS}
          lists={listsWithSeries}
          StatusIcon={StatusIcon}
          statusColor={statusColor}
          onClose={onClose}
          onOpenOptions={() => setShowOptionsModal(true)}
          onOpenFriendsDrawer={() => setShowFriendsDrawer(true)}
          onOpenListsDrawer={() => setShowListsDrawer(true)}
          optionsTitle="Opzioni serie"
          closeAriaLabel="Chiudi dettaglio serie"
        />
      )}

      {/* 2. CONTENUTO SCROLLABILE (Episodio, Stagione o Schede Serie) */}
      <div
        className={`flex-1 min-h-0 flex flex-col relative ${
          isWritingReview
            ? 'overflow-visible z-40 px-safe-x'
            : 'overflow-y-auto py-4 pl-[calc(var(--vita-safe-left)+16px)] pr-[calc(var(--vita-safe-right)+16px)] scrollbar-none [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]'
        }`}
      >
        {currentEpisode ? (
          <MobileEpisodeDetailView
            episode={currentEpisode}
            tmdbSeries={tmdbSeries}
            userTracking={userTracking}
            logs={currentEpisode.logs || []}
            isHistoricMode={isHistoricMode}
            initialView={internalReviewLogId ? 'review_detail' : 'main'}
            initialReviewLogId={internalReviewLogId}
          />
        ) : currentSeasonNumber !== null ? (
          <MobileSeasonDetailView
            seasonNumber={currentSeasonNumber}
            tmdbSeries={tmdbSeries}
            userTracking={userTracking}
            isHistoricMode={isHistoricMode}
            initialView={
              internalReviewLogId && initialSeasonNumber === currentSeasonNumber
                ? 'review_detail'
                : 'main'
            }
            initialReviewLogId={
              initialSeasonNumber === currentSeasonNumber ? internalReviewLogId : undefined
            }
            onWritingReviewChange={setIsWritingReview}
          />
        ) : (
          <>
            {activeTab === 'overview' && (
              <MobileSeriesOverviewTab
                tmdbSeries={tmdbSeries}
                isUserTracked={isUserTracked}
                handleClickTrack={handleClickTrack}
                providersData={providersData}
                onPlatformClick={onPlatformClick}
                onSelectRecommendation={handleSelectRelatedSeries}
                onPersonClick={openPersonDetail}
                isLoading={isDetailInitialLoading}
              />
            )}
            {activeTab === 'seasons' &&
              (isEpisodesOfflineUnavailable ? (
                <div className="flex flex-col items-center justify-center py-14 px-5 text-center rounded-2xl bg-white border border-gray-200/80 shadow-2xs my-2">
                  <p className="text-sm font-bold text-gray-800">
                    Episodi disponibili quando torni online
                  </p>
                  <p className="mt-1.5 text-xs text-gray-500">
                    Questa serie non è ancora presente nella memoria offline recente del telefono.
                  </p>
                </div>
              ) : (
                <MobileSeriesSeasonsTab
                  tmdbSeries={tmdbSeries}
                  userTracking={userTracking}
                  initialEpisode={null}
                  initialReviewLogId={internalReviewLogId}
                  onSelectEpisode={(ep) => setInternalEpisode(ep)}
                  onSelectSeason={(sn) => setInternalSeasonNumber(sn)}
                  isLoading={isDetailInitialLoading}
                  isHistoricMode={isHistoricMode}
                  onDisableHistoricMode={() => setIsHistoricMode(false)}
                />
              ))}
            {activeTab === 'review' && (
              <MobileSeriesReviewTab
                tmdbSeries={tmdbSeries}
                userTracking={userTracking}
                initialReviewLogId={internalReviewLogId}
                onWritingReviewChange={setIsWritingReview}
                onOpenEpisode={(ep) => {
                  setInternalSeasonNumber(null);
                  setInternalEpisode(ep);
                  setActiveTab('seasons');
                }}
              />
            )}
          </>
        )}
      </div>

      {/* 3. BARRA DI NAVIGAZIONE INFERIORE */}
      {!isStandaloneEpisode && (
        <MobileTrackerDetailBottomBar<TabType>
          activeTab={bottomBarTab}
          tabs={[
            {
              id: 'overview',
              label: 'Panoramica',
              icon: (
                <Info
                  className={`w-5 h-5 ${
                    bottomBarTab === 'overview' ? 'stroke-[2.5]' : 'stroke-2'
                  }`}
                />
              ),
            },
            {
              id: 'seasons',
              label: 'Stagioni ed Episodi',
              icon: (
                <Layers
                  className={`w-5 h-5 ${
                    bottomBarTab === 'seasons' ? 'stroke-[2.5]' : 'stroke-2'
                  }`}
                />
              ),
            },
            {
              id: 'review',
              label: 'Recensioni',
              icon: (
                <Star
                  className={`w-5 h-5 ${
                    bottomBarTab === 'review'
                      ? 'fill-blue-500 text-blue-600 stroke-[2.5]'
                      : 'stroke-2'
                  }`}
                />
              ),
            },
          ]}
          onTabChange={(tab) => {
            setInternalEpisode(null);
            setInternalSeasonNumber(null);
            setActiveTab(tab);
          }}
        />
      )}

      {/* 4. DRAWERS DAL BASSO E MODALI SECONDARI */}
      <MobileSeriesDetailDrawers
        tmdbSeries={tmdbSeries}
        series={series}
        userTracking={userTracking}
        isUserTracked={isUserTracked}
        showFriendsDrawer={showFriendsDrawer}
        onCloseFriendsDrawer={() => setShowFriendsDrawer(false)}
        friends={SERIES_FRIENDS}
        getStatusBorderColor={getStatusBorderColor}
        showListsDrawer={showListsDrawer}
        onCloseListsDrawer={() => setShowListsDrawer(false)}
        listsWithSeries={listsWithSeries}
        onSelectList={(id) => setListDetailId(id)}
        onOpenManager={() => setIsListManagerOpen(true)}
        showOptionsModal={showOptionsModal}
        onCloseOptionsModal={() => setShowOptionsModal(false)}
        isHistoricMode={isHistoricMode}
        onToggleHistoricMode={() => setIsHistoricMode((prev) => !prev)}
        isListManagerOpen={isListManagerOpen}
        onCloseListManager={() => setIsListManagerOpen(false)}
        listDetailId={listDetailId}
        onCloseListDetail={() => setListDetailId(null)}
        updateSeries={updateSeries}
        onTabChange={setActiveTab}
        onClearEpisode={() => setInternalEpisode(null)}
      />
    </MobileFullscreenModalShell>
  );
};

export default MobileTVSeriesDetailModal;
