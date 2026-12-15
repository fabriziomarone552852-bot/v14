// src/mobile/components/trackers/series/MobileTVSeriesDiarySlide.tsx
import React, { useRef, useLayoutEffect, useState, useMemo, useCallback } from 'react';
import type { TVSeries, TMDBEpisode } from '@/types/trackers';
import {
  useMobileTVDiaryLogic,
  formatDiaryWatchedDate,
} from './diary/hooks/useMobileTVDiaryLogic';
import MobileTVEpisodeDiaryCard from './diary/MobileTVEpisodeDiaryCard';
import MobileTVDiarySectionPill from './diary/MobileTVDiarySectionPill';
import MobileRewatchConfirmModal from './diary/MobileRewatchConfirmModal';
import MobileQuickWatchEpisodeModal from './MobileQuickWatchEpisodeModal';
import TimelineBackToTodayButton from './TimelineBackToTodayButton';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { TvIcon } from '@/components/shared/utils/Icons';

const INITIAL_VISIBLE_HISTORY = 30;
const HISTORY_LOAD_STEP = 50;

export interface MobileTVSeriesDiarySlideProps {
  series: TVSeries[] | undefined;
  activePageIndex: number;
  onOpenEpisode: (series: TVSeries, episode: TMDBEpisode) => void;
  onOpenSeriesDetail: (series: TVSeries) => void;
}

export const MobileTVSeriesDiarySlide: React.FC<MobileTVSeriesDiarySlideProps> = ({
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
    handleToggleWatch,
    rewatchConfirmTarget,
    setRewatchConfirmTarget,
    handleConfirmSingleWatch,
    handleConfirmRewatchSeries,
    quickWatchTarget,
    handleCloseQuickWatch,
    handleConfirmQuickWatch,
  } = useMobileTVDiaryLogic(series);

  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const anchorRef = useRef<HTMLDivElement>(null);

  const [showBackToAnchor, setShowBackToAnchor] = useState<boolean>(false);
  const [isAnchorBelow, setIsAnchorBelow] = useState<boolean>(true);
  const [visibleHistoryCount, setVisibleHistoryCount] = useState<number>(INITIAL_VISIBLE_HISTORY);

  // Renderizza solo gli ultimi N episodi visti (es. 30 iniziali) evitando di montare 10.000+ card DOM
  const visibleWatchedHistory = useMemo(() => {
    if (watchedHistory.length === 0) return [];
    const slice =
      watchedHistory.length > visibleHistoryCount
        ? watchedHistory.slice(-visibleHistoryCount)
        : watchedHistory;
    return slice.map((item) => ({
      ...item,
      watchedDateStr: item.watchedDateStr || formatDiaryWatchedDate(item.watchedAt),
    }));
  }, [watchedHistory, visibleHistoryCount]);

  const hiddenHistoryCount = Math.max(0, watchedHistory.length - visibleWatchedHistory.length);
  const nextLoadBatchSize = Math.min(HISTORY_LOAD_STEP, hiddenHistoryCount);

  const handleLoadMoreHistory = useCallback(() => {
    setVisibleHistoryCount((prev) => prev + HISTORY_LOAD_STEP);
  }, []);

  const hasAnyToWatch = nextToWatch.length > 0 || onHold.length > 0 || unstarted.length > 0;

  // Riferimenti per preservare la posizione esatta al pixel quando l'altezza dello storico sopra cambia
  const prevAnchorTopRef = useRef<number | null>(null);
  const isInitialAlignDone = useRef<boolean>(false);

  // Allineamento dell'ancora a filo dell'header
  const alignToAnchor = useCallback(() => {
    if (anchorRef.current && scrollContainerRef.current) {
      scrollContainerRef.current.scrollTop = anchorRef.current.offsetTop;
      prevAnchorTopRef.current = anchorRef.current.offsetTop;
    }
  }, []);

  // Ancoraggio iniziale all'area principale da guardare all'apertura della slide
  useLayoutEffect(() => {
    if (activePageIndex !== 1) return;
    if (isInitialAlignDone.current) return;
    if (!series) return;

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
  }, [activePageIndex, series, alignToAnchor]);

  // Compensazione matematica immediata (0ms, pre-paint) solo quando cambia il numero di card:
  // preserva la posizione di scroll sia quando si segna visto un episodio sia quando si caricano precedenti.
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
  }, [visibleWatchedHistory.length, nextToWatch.length, onHold.length, unstarted.length]);

  // Monitoraggio dello scroll per mostrare il pulsante "Torna ai prossimi" se si è saliti nello storico o troppo in basso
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

  // Apertura modale solo episodio a tutto schermo (callback stabile per React.memo)
  const handleEpisodeCardClick = useCallback(
    (targetSeries: TVSeries, targetEpisode: TMDBEpisode) => {
      onOpenEpisode(targetSeries, targetEpisode);
    },
    [onOpenEpisode]
  );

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
        {/* ================================================================= */}
        {/* 1. SEZIONE STORICO: EPISODI GUARDATI (Sopra, scorrendo in alto)   */}
        {/* ================================================================= */}
        {visibleWatchedHistory.length > 0 && (
          <div className={`flex flex-col gap-2.5 pb-4 shrink-0 ${!hasAnyToWatch ? 'pt-2' : ''}`}>
            <MobileTVDiarySectionPill title="Storico puntate viste" />
            {hiddenHistoryCount > 0 && (
              <div className="flex justify-center pt-0.5 pb-1">
                <button
                  type="button"
                  onClick={handleLoadMoreHistory}
                  className="px-4 py-2 rounded-full text-xs font-bold text-blue-700 bg-blue-50 border border-blue-200/80 hover:bg-blue-100 active:scale-95 transition-all shadow-2xs cursor-pointer"
                >
                  Mostra altri {nextLoadBatchSize} episodi precedenti ({hiddenHistoryCount} rimanenti)
                </button>
              </div>
            )}
            <div className="flex flex-col gap-2">
              {visibleWatchedHistory.map((item) => (
                <MobileTVEpisodeDiaryCard
                  key={`history-${item.logId}-${item.episode.id}`}
                  series={item.series}
                  episode={item.episode}
                  isWatched={true}
                  watchedDateStr={item.watchedDateStr}
                  onClick={handleEpisodeCardClick}
                  onOpenSeriesDetail={onOpenSeriesDetail}
                  onToggleWatch={handleToggleWatch}
                />
              ))}
            </div>
          </div>
        )}

        {/* ================================================================= */}
        {/* 2. AREA PRINCIPALE: ANCORA E SEZIONI DA GUARDARE                  */}
        {/* ================================================================= */}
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
            {/* I PROSSIMI DA GUARDARE (visibile solo se ha elementi) */}
            {nextToWatch.length > 0 && (
              <div>
                <MobileTVDiarySectionPill title="I prossimi da guardare" />
                <div className="flex flex-col gap-2">
                  {nextToWatch.map((item) => (
                    <MobileTVEpisodeDiaryCard
                      key={`next-${item.series.id}-${item.episode.id}`}
                      series={item.series}
                      episode={item.episode}
                      remainingCount={item.remainingAfter}
                      onClick={handleEpisodeCardClick}
                      onOpenSeriesDetail={onOpenSeriesDetail}
                      onToggleWatch={handleToggleWatch}
                    />
                  ))}
                </div>
              </div>
            )}

            {/* DA RIPRENDERE (Ferme da oltre 30 giorni; visibile solo se ha elementi) */}
            {onHold.length > 0 && (
              <div className={nextToWatch.length > 0 ? 'pt-4' : ''}>
                <MobileTVDiarySectionPill title="Da riprendere" />
                <div className="flex flex-col gap-2">
                  {onHold.map((item) => (
                    <MobileTVEpisodeDiaryCard
                      key={`onhold-${item.series.id}-${item.episode.id}`}
                      series={item.series}
                      episode={item.episode}
                      remainingCount={item.remainingAfter}
                      onClick={handleEpisodeCardClick}
                      onOpenSeriesDetail={onOpenSeriesDetail}
                      onToggleWatch={handleToggleWatch}
                    />
                  ))}
                </div>
              </div>
            )}

            {/* NUOVE SERIE (Non ancora iniziate; visibile solo se ha elementi) */}
            {unstarted.length > 0 && (
              <div className={nextToWatch.length > 0 || onHold.length > 0 ? 'pt-4' : ''}>
                <MobileTVDiarySectionPill title="Nuove serie" />
                <div className="flex flex-col gap-2">
                  {unstarted.map((item) => (
                    <MobileTVEpisodeDiaryCard
                      key={`unstarted-${item.series.id}-${item.episode.id}`}
                      series={item.series}
                      episode={item.episode}
                      remainingCount={item.remainingAfter}
                      onClick={handleEpisodeCardClick}
                      onOpenSeriesDetail={onOpenSeriesDetail}
                      onToggleWatch={handleToggleWatch}
                    />
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Tasto tondo blu con freccia "Torna ai prossimi" */}
      <TimelineBackToTodayButton
        visible={showBackToAnchor}
        isAnchorBelow={isAnchorBelow}
        onClick={scrollToAnchor}
      />

      {/* Modale Dialog di conferma Rewatch */}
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

      {/* Finestra centrale rapida per segnare visto + voto/commento/data/piattaforma/privacy */}
      <MobileQuickWatchEpisodeModal
        target={quickWatchTarget}
        onClose={handleCloseQuickWatch}
        onSave={handleConfirmQuickWatch}
      />
    </div>
  );
};

export default MobileTVSeriesDiarySlide;
