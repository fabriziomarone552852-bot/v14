// src/mobile/components/trackers/series/MobileTVSeriesDiarySlide.tsx
import React, { useCallback, useMemo } from 'react';
import type { SeriesDetailTarget, SeriesSummary, TMDBEpisode } from '@/types/trackers';
import { useMobileTVDiaryLogic } from './diary/hooks/useMobileTVDiaryLogic';
import { useDiaryHistoryScroll } from './diary/hooks/useDiaryHistoryScroll';
import type { DiaryEpisodeItemRef, DiarySeriesItemRef } from './diary/diarySortUtils';
import MobileTVEpisodeDiaryCard from './diary/MobileTVEpisodeDiaryCard';
import MobileTVDiarySectionPill from './diary/MobileTVDiarySectionPill';
import MobileRewatchConfirmModal from './diary/MobileRewatchConfirmModal';
import MobileQuickWatchEpisodeModal from './MobileQuickWatchEpisodeModal';
import TimelineBackToTodayButton from './TimelineBackToTodayButton';
import TimelineLoadingCard from './TimelineLoadingCard';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { TvIcon } from '@/components/shared/utils/Icons';

export type DiaryDetailOrigin = 'history' | 'diary';

export interface MobileTVSeriesDiarySlideProps {
  series: SeriesSummary[] | undefined;
  activePageIndex: number;
  reenterTrigger?: number;
  onOpenEpisode: (
    series: SeriesDetailTarget,
    episode: TMDBEpisode,
    origin?: DiaryDetailOrigin
  ) => void;
  onOpenSeriesDetail: (series: SeriesDetailTarget, origin?: DiaryDetailOrigin) => void;
}

const MobileTVSeriesDiarySlideComponent: React.FC<MobileTVSeriesDiarySlideProps> = ({
  series,
  activePageIndex,
  reenterTrigger = 0,
  onOpenEpisode,
  onOpenSeriesDetail,
}) => {
  const {
    nextToWatch,
    onHold,
    unstarted,
    watchedHistory,
    isInitialLoading,
    isDataReady,
    hasOlderHistory,
    isFetchingOlderHistory,
    isFetchOlderHistoryError,
    handleLoadOlderHistory,
    handleToggleWatch,
    rewatchConfirmTarget,
    setRewatchConfirmTarget,
    handleConfirmSingleWatch,
    handleConfirmRewatchSeries,
    quickWatchTarget,
    handleCloseQuickWatch,
    handleConfirmQuickWatch,
  } = useMobileTVDiaryLogic();

  const summaryByTmdbId = useMemo(() => {
    const map = new Map<number, SeriesSummary>();
    for (const s of series || []) {
      map.set(s.tmdb_id, s);
    }
    return map;
  }, [series]);

  const hasAnyToWatch = nextToWatch.length > 0 || onHold.length > 0 || unstarted.length > 0;

  const {
    scrollContainerRef,
    historySectionRef,
    anchorRef,
    scrollbarClass,
    showBackToAnchor,
    isAnchorBelow,
    handleScroll,
    scrollToAnchor,
    handleRetryOlderHistory,
  } = useDiaryHistoryScroll({
    activePageIndex,
    isDataReady,
    watchedCount: watchedHistory.length,
    nextCount: nextToWatch.length,
    onHoldCount: onHold.length,
    unstartedCount: unstarted.length,
    hasOlderHistory,
    isFetchingOlderHistory,
    isFetchOlderHistoryError,
    onLoadOlderHistory: handleLoadOlderHistory,
    reenterTrigger,
  });

  const handleHistoryEpisodeClick = useCallback(
    (targetSeries: DiarySeriesItemRef, targetEpisode: DiaryEpisodeItemRef) => {
      const fullSummary = summaryByTmdbId.get(targetSeries.tmdb_id) ?? targetSeries;
      onOpenEpisode(fullSummary, targetEpisode as TMDBEpisode, 'history');
    },
    [onOpenEpisode, summaryByTmdbId]
  );

  const handleHistoryPosterClick = useCallback(
    (targetSeries: DiarySeriesItemRef) => {
      const fullSummary = summaryByTmdbId.get(targetSeries.tmdb_id) ?? targetSeries;
      onOpenSeriesDetail(fullSummary, 'history');
    },
    [onOpenSeriesDetail, summaryByTmdbId]
  );

  const handleEpisodeCardClick = useCallback(
    (targetSeries: DiarySeriesItemRef, targetEpisode: DiaryEpisodeItemRef) => {
      const fullSummary = summaryByTmdbId.get(targetSeries.tmdb_id) ?? targetSeries;
      onOpenEpisode(fullSummary, targetEpisode as TMDBEpisode, 'diary');
    },
    [onOpenEpisode, summaryByTmdbId]
  );

  const handleSeriesPosterClick = useCallback(
    (targetSeries: DiarySeriesItemRef) => {
      const fullSummary = summaryByTmdbId.get(targetSeries.tmdb_id) ?? targetSeries;
      onOpenSeriesDetail(fullSummary, 'diary');
    },
    [onOpenSeriesDetail, summaryByTmdbId]
  );

  if (isInitialLoading) {
    return (
      <div className="h-full w-full flex flex-col gap-3 px-3.5 pt-3 overflow-hidden select-none">
        {[1, 2, 3, 4].map((idx) => (
          <div
            key={idx}
            className="min-h-[102px] rounded-2xl bg-white/90 border border-gray-200/80 p-3 flex items-center gap-3 animate-pulse"
          >
            <div className="w-14 h-[84px] rounded-xl bg-gray-200 shrink-0" />
            <div className="flex-1 flex flex-col gap-2">
              <div className="h-3.5 w-2/3 bg-gray-200 rounded" />
              <div className="h-3 w-1/2 bg-gray-100 rounded" />
              <div className="h-2.5 w-1/3 bg-gray-100 rounded" />
            </div>
          </div>
        ))}
      </div>
    );
  }

  const showHistorySection =
    watchedHistory.length > 0 || isFetchingOlderHistory || isFetchOlderHistoryError;

  return (
    <div className="relative h-full w-full flex flex-col min-h-0">
      <div
        ref={scrollContainerRef}
        onScroll={handleScroll}
        style={{ overflowAnchor: 'none' }}
        className={`relative flex-1 min-h-0 overflow-y-auto px-3.5 flex flex-col select-none ${scrollbarClass} ${
          hasAnyToWatch ? 'pt-2 pb-24' : ''
        }`}
      >
        {/* 1. SEZIONE STORICO: EPISODI GUARDATI (Sopra l'ancora, caricamento automatico scorrendo verso l'alto) */}
        {showHistorySection && (
          <div
            ref={historySectionRef}
            className={`flex flex-col gap-2.5 pb-4 shrink-0 ${!hasAnyToWatch ? 'pt-2' : ''}`}
          >
            {/* Fascia inizio storico raggiunto (stesso stile di MobileTVEpisodesTimeline) */}
            {!hasOlderHistory &&
              !isFetchingOlderHistory &&
              !isFetchOlderHistoryError &&
              watchedHistory.length > 0 && (
                <div
                  data-testid="diary-history-start-reached"
                  className="py-2.5 px-3 text-center text-[10px] text-gray-400 font-medium italic border-b border-gray-100 bg-gray-50/50 rounded-xl"
                >
                  Hai raggiunto l&apos;inizio delle puntate viste
                </div>
              )}

            {/* Caricamento in cima riutilizzando TimelineLoadingCard di "Prossime uscite" */}
            {isFetchingOlderHistory && <TimelineLoadingCard />}

            {/* Errore con pulsante "Riprova" (ferma lo scroll automatico finche' non si riprova) */}
            {isFetchOlderHistoryError && !isFetchingOlderHistory && (
              <div
                data-testid="diary-history-load-error"
                className="flex items-center justify-between gap-2.5 py-2.5 px-3.5 mx-0.5 rounded-2xl bg-amber-50 border border-amber-200/90 shadow-2xs text-xs animate-fadeIn shrink-0"
              >
                <span className="font-bold text-amber-900 leading-snug">
                  Impossibile caricare gli episodi precedenti.
                </span>
                <button
                  type="button"
                  data-testid="diary-history-retry-btn"
                  onClick={handleRetryOlderHistory}
                  className="px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-extrabold shrink-0 shadow-xs active:scale-95 transition-transform cursor-pointer"
                >
                  Riprova
                </button>
              </div>
            )}

            {watchedHistory.length > 0 && (
              <>
                <MobileTVDiarySectionPill title="Storico puntate viste" />
                <div className="flex flex-col gap-2">
                  {watchedHistory.map((item) => (
                    <MobileTVEpisodeDiaryCard
                      key={`history-${item.logId}-${item.episode.id}`}
                      series={item.series}
                      episode={item.episode}
                      isWatched={true}
                      watchedDateStr={item.watchedDateStr}
                      onClick={handleHistoryEpisodeClick}
                      onOpenSeriesDetail={handleHistoryPosterClick}
                      onToggleWatch={handleToggleWatch}
                    />
                  ))}
                </div>
              </>
            )}
          </div>
        )}

        {/* 2. AREA PRINCIPALE: ANCORA E SEZIONI DA GUARDARE */}
        {!hasAnyToWatch ? (
          <div
            ref={anchorRef}
            className="min-h-full shrink-0 flex flex-col items-center justify-center px-4 py-6 animate-fadeIn"
          >
            <EmptyState
              icon={<TvIcon className="w-12 h-12 opacity-30 text-gray-500" />}
              message="Al momento non hai serie da guardare."
              className="h-auto"
            />
          </div>
        ) : (
          <div ref={anchorRef} className="min-h-full shrink-0 flex flex-col pt-1">
            {nextToWatch.length > 0 && (
              <div>
                <MobileTVDiarySectionPill title="I prossimi da guardare" />
                <div className="flex flex-col gap-2">
                  {nextToWatch.map((item) => (
                    <MobileTVEpisodeDiaryCard
                      key={`next-${item.series.tmdb_id}-${item.episode.id}`}
                      series={item.series}
                      episode={item.episode}
                      remainingCount={item.remainingAfter}
                      onClick={handleEpisodeCardClick}
                      onOpenSeriesDetail={handleSeriesPosterClick}
                      onToggleWatch={handleToggleWatch}
                    />
                  ))}
                </div>
              </div>
            )}

            {onHold.length > 0 && (
              <div className={nextToWatch.length > 0 ? 'pt-4' : ''}>
                <MobileTVDiarySectionPill title="Da riprendere" />
                <div className="flex flex-col gap-2">
                  {onHold.map((item) => (
                    <MobileTVEpisodeDiaryCard
                      key={`onhold-${item.series.tmdb_id}-${item.episode.id}`}
                      series={item.series}
                      episode={item.episode}
                      remainingCount={item.remainingAfter}
                      onClick={handleEpisodeCardClick}
                      onOpenSeriesDetail={handleSeriesPosterClick}
                      onToggleWatch={handleToggleWatch}
                    />
                  ))}
                </div>
              </div>
            )}

            {unstarted.length > 0 && (
              <div className={nextToWatch.length > 0 || onHold.length > 0 ? 'pt-4' : ''}>
                <MobileTVDiarySectionPill title="Nuove serie" />
                <div className="flex flex-col gap-2">
                  {unstarted.map((item) => (
                    <MobileTVEpisodeDiaryCard
                      key={`unstarted-${item.series.tmdb_id}-${item.episode.id}`}
                      series={item.series}
                      episode={item.episode}
                      remainingCount={item.remainingAfter}
                      onClick={handleEpisodeCardClick}
                      onOpenSeriesDetail={handleSeriesPosterClick}
                      onToggleWatch={handleToggleWatch}
                    />
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      <TimelineBackToTodayButton
        visible={showBackToAnchor}
        isAnchorBelow={isAnchorBelow}
        onClick={scrollToAnchor}
      />

      {rewatchConfirmTarget && (
        <MobileRewatchConfirmModal
          isOpen={true}
          onClose={() => setRewatchConfirmTarget(null)}
          seriesTitle={rewatchConfirmTarget.series.title}
          seasonNumber={rewatchConfirmTarget.episode.season_number}
          episodeNumber={rewatchConfirmTarget.episode.episode_number}
          episodeTitle={rewatchConfirmTarget.episode.title}
          currentWatchCount={rewatchConfirmTarget.episode.watch_count || 1}
          onConfirmSingle={handleConfirmSingleWatch}
          onConfirmRewatchSeries={handleConfirmRewatchSeries}
        />
      )}

      <MobileQuickWatchEpisodeModal
        target={quickWatchTarget}
        onClose={handleCloseQuickWatch}
        onSave={handleConfirmQuickWatch}
      />
    </div>
  );
};

export const MobileTVSeriesDiarySlide = React.memo(MobileTVSeriesDiarySlideComponent);
export default MobileTVSeriesDiarySlide;
