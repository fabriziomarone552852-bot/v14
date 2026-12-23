// src/mobile/components/trackers/series/MobileTVSeriesDiarySlide.tsx
import React, { useRef, useLayoutEffect, useState, useCallback, useMemo } from 'react';
import type { SeriesDetailTarget, SeriesSummary, TMDBEpisode } from '@/types/trackers';
import { useMobileTVDiaryLogic } from './diary/hooks/useMobileTVDiaryLogic';
import type { DiaryEpisodeItemRef, DiarySeriesItemRef } from './diary/diarySortUtils';
import MobileTVEpisodeDiaryCard from './diary/MobileTVEpisodeDiaryCard';
import MobileTVDiarySectionPill from './diary/MobileTVDiarySectionPill';
import MobileRewatchConfirmModal from './diary/MobileRewatchConfirmModal';
import MobileQuickWatchEpisodeModal from './MobileQuickWatchEpisodeModal';
import TimelineBackToTodayButton from './TimelineBackToTodayButton';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { LoadingIcon, TvIcon } from '@/components/shared/utils/Icons';

export interface MobileTVSeriesDiarySlideProps {
  series: SeriesSummary[] | undefined;
  activePageIndex: number;
  onOpenEpisode: (series: SeriesDetailTarget, episode: TMDBEpisode) => void;
  onOpenSeriesDetail: (series: SeriesDetailTarget) => void;
}

const MobileTVSeriesDiarySlideComponent: React.FC<MobileTVSeriesDiarySlideProps> = ({
  series,
  activePageIndex,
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

  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const anchorRef = useRef<HTMLDivElement>(null);

  const [showBackToAnchor, setShowBackToAnchor] = useState<boolean>(false);
  const [isAnchorBelow, setIsAnchorBelow] = useState<boolean>(true);

  const hasAnyToWatch = nextToWatch.length > 0 || onHold.length > 0 || unstarted.length > 0;

  const prevAnchorTopRef = useRef<number | null>(null);
  const isInitialAlignDone = useRef<boolean>(false);

  const alignToAnchor = useCallback(() => {
    if (anchorRef.current && scrollContainerRef.current) {
      scrollContainerRef.current.scrollTop = anchorRef.current.offsetTop;
      prevAnchorTopRef.current = anchorRef.current.offsetTop;
    }
  }, []);

  useLayoutEffect(() => {
    if (activePageIndex !== 1) return;
    if (isInitialAlignDone.current) return;
    if (!isDataReady) return;

    alignToAnchor();

    const frameId = requestAnimationFrame(alignToAnchor);
    const t = setTimeout(() => {
      alignToAnchor();
      isInitialAlignDone.current = true;
    }, 150);

    return () => {
      cancelAnimationFrame(frameId);
      clearTimeout(t);
    };
  }, [activePageIndex, isDataReady, alignToAnchor]);

  useLayoutEffect(() => {
    if (!anchorRef.current || !scrollContainerRef.current) return;
    const currentAnchorTop = anchorRef.current.offsetTop;

    if (prevAnchorTopRef.current !== null && isInitialAlignDone.current) {
      const diff = currentAnchorTop - prevAnchorTopRef.current;
      if (diff !== 0) {
        scrollContainerRef.current.scrollTop += diff;
      }
    }

    prevAnchorTopRef.current = currentAnchorTop;
  }, [watchedHistory.length, nextToWatch.length, onHold.length, unstarted.length]);

  const handleScroll = useCallback(() => {
    if (!anchorRef.current || !scrollContainerRef.current) return;
    const anchorTop = anchorRef.current.offsetTop;
    const currentScroll = scrollContainerRef.current.scrollTop;

    if (currentScroll < anchorTop - 120) {
      setShowBackToAnchor(true);
      setIsAnchorBelow(true);
    } else if (currentScroll > anchorTop + 450) {
      setShowBackToAnchor(true);
      setIsAnchorBelow(false);
    } else {
      setShowBackToAnchor(false);
    }
  }, []);

  const scrollToAnchor = useCallback(() => {
    if (anchorRef.current && scrollContainerRef.current) {
      scrollContainerRef.current.scrollTo({
        top: anchorRef.current.offsetTop,
        behavior: 'smooth',
      });
    }
  }, []);

  const handleEpisodeCardClick = useCallback(
    (targetSeries: DiarySeriesItemRef, targetEpisode: DiaryEpisodeItemRef) => {
      const fullSummary = summaryByTmdbId.get(targetSeries.tmdb_id) ?? targetSeries;
      onOpenEpisode(fullSummary, targetEpisode as TMDBEpisode);
    },
    [onOpenEpisode, summaryByTmdbId]
  );

  const handleSeriesPosterClick = useCallback(
    (targetSeries: DiarySeriesItemRef) => {
      const fullSummary = summaryByTmdbId.get(targetSeries.tmdb_id) ?? targetSeries;
      onOpenSeriesDetail(fullSummary);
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

  return (
    <div className="relative h-full w-full flex flex-col min-h-0">
      <div
        ref={scrollContainerRef}
        onScroll={handleScroll}
        style={{ overflowAnchor: 'none' }}
        className={`flex-1 min-h-0 overflow-y-auto px-3.5 flex flex-col scrollbar-none [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none] select-none ${
          hasAnyToWatch ? 'pt-2 pb-24' : ''
        }`}
      >
        {/* 1. SEZIONE STORICO: EPISODI GUARDATI (Sopra l'ancora, paginato dal server) */}
        {watchedHistory.length > 0 && (
          <div className={`flex flex-col gap-2.5 pb-4 shrink-0 ${!hasAnyToWatch ? 'pt-2' : ''}`}>
            <MobileTVDiarySectionPill title="Storico puntate viste" />
            {(hasOlderHistory || isFetchOlderHistoryError) && (
              <div className="flex justify-center pt-0.5 pb-1">
                <button
                  type="button"
                  onClick={handleLoadOlderHistory}
                  disabled={isFetchingOlderHistory}
                  className={`px-4 py-2 rounded-full text-xs font-bold border transition-all shadow-2xs flex items-center gap-2 cursor-pointer disabled:opacity-70 ${
                    isFetchOlderHistoryError
                      ? 'text-amber-800 bg-amber-50 border-amber-300 hover:bg-amber-100'
                      : 'text-blue-700 bg-blue-50 border-blue-200/80 hover:bg-blue-100 active:scale-95'
                  }`}
                >
                  {isFetchingOlderHistory && (
                    <LoadingIcon className="w-3.5 h-3.5 text-blue-600 animate-spin -ml-0 mr-0" />
                  )}
                  {isFetchOlderHistoryError
                    ? 'Errore di rete — Riprova a caricare i precedenti'
                    : isFetchingOlderHistory
                    ? 'Caricamento episodi precedenti...'
                    : 'Mostra altri 50 episodi precedenti'}
                </button>
              </div>
            )}
            <div className="flex flex-col gap-2">
              {watchedHistory.map((item) => (
                <MobileTVEpisodeDiaryCard
                  key={`history-${item.logId}-${item.episode.id}`}
                  series={item.series}
                  episode={item.episode}
                  isWatched={true}
                  watchedDateStr={item.watchedDateStr}
                  onClick={handleEpisodeCardClick}
                  onOpenSeriesDetail={handleSeriesPosterClick}
                  onToggleWatch={handleToggleWatch}
                />
              ))}
            </div>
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
