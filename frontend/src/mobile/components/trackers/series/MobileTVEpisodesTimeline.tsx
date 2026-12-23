// src/mobile/components/trackers/series/MobileTVEpisodesTimeline.tsx
import React from 'react';
import type { UpcomingEpisode, SeriesSummary, TVSeries } from '@/types/trackers';
import { useMobileTVEpisodesTimeline } from '@/mobile/hooks/useMobileTVEpisodesTimeline';
import MobileTVEpisodeHorizontalCard from './MobileTVEpisodeHorizontalCard';
import MobileQuickWatchEpisodeModal from './MobileQuickWatchEpisodeModal';
import TimelineLoadingCard from './TimelineLoadingCard';
import TimelineBackToTodayButton from './TimelineBackToTodayButton';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { TvIcon } from '@/components/shared/utils/Icons';

export interface MobileTVEpisodesTimelineProps {
  series?: ReadonlyArray<SeriesSummary | TVSeries>;
  activePageIndex?: number;
  onEpisodeClick: (episode: UpcomingEpisode) => void;
  onOpenSeriesDetail?: (episode: UpcomingEpisode) => void;
}

const MobileTVEpisodesTimelineComponent: React.FC<MobileTVEpisodesTimelineProps> = ({
  series,
  activePageIndex,
  onEpisodeClick,
  onOpenSeriesDetail,
}) => {
  const {
    scrollContainerRef,
    todayAnchorRef,
    emptyStateAnchorRef,
    todayAnchorId,
    episodes,
    hasFutureEpisodes,
    hasReachedStartOfHistory,
    hasReachedEndOfFuture,
    isFetchingEarlier,
    isFetchingLater,
    isLoading,
    isError,
    todayStr,
    bottomPadding,
    isScrolling,
    showBackToToday,
    isTodayAnchorBelow,
    customPosterMap,
    getCleanDate,
    handleScroll,
    handleScrollToToday,
    handleToggleWatch,
    quickWatchTarget,
    handleCloseQuickWatch,
    handleConfirmQuickWatch,
    handleResetTimeline,
  } = useMobileTVEpisodesTimeline({ series, activePageIndex });

  if (isError && episodes.length === 0) {
    return (
      <div className="h-full flex flex-col items-center justify-center p-4">
        <EmptyState
          icon={<TvIcon className="w-10 h-10 opacity-30 text-gray-500" />}
          message="Impossibile caricare le uscite degli episodi."
        />
        <button
          type="button"
          onClick={handleResetTimeline}
          className="mt-3 px-4 py-2 bg-blue-600 text-white rounded-xl text-xs font-bold shadow-xs active:scale-95 transition-all cursor-pointer"
        >
          Riprova
        </button>
      </div>
    );
  }

  if (!isLoading && episodes.length === 0) {
    return (
      <div className="h-full flex flex-col items-center justify-center p-4">
        <EmptyState
          icon={<TvIcon className="w-12 h-12 opacity-30 text-gray-500" />}
          message="Nessun episodio in uscita o recente per le serie che stai seguendo."
        />
      </div>
    );
  }

  return (
    <div className="relative h-full w-full flex flex-col min-h-0">
      {/* SCROLL CONTAINER VERTICALE CON LISTONE CONTINUO */}
      <div
        ref={scrollContainerRef}
        onScroll={handleScroll}
        style={{
          overflowAnchor: 'none',
          paddingBottom: hasFutureEpisodes ? `${bottomPadding}px` : undefined,
        }}
        className={`relative flex-1 min-h-0 overflow-y-auto px-1 flex flex-col fade-scrollbar ${
          isScrolling ? 'is-scrolling' : ''
        }`}
      >
        {/* SEZIONE EPISODI (Passato sopra, presente/futuro sotto; con ordine sempre crescente) */}
        <div className="flex flex-col gap-2 pt-1 pb-2 shrink-0">
          {/* AVVISO INIZIO STORICO IN CIMA */}
          {hasReachedStartOfHistory && episodes.length > 0 && (
            <div className="py-2.5 px-3 text-center text-[10px] text-gray-400 font-medium italic border-b border-gray-100 bg-gray-50/50">
              Hai raggiunto l'inizio delle uscite delle tue serie
            </div>
          )}

          {/* CARICAMENTO IN CIMA (PASSATO O CARICAMENTO INIZIALE) */}
          {(isFetchingEarlier || (isLoading && episodes.length === 0)) && <TimelineLoadingCard />}

          {/* LISTONE CARD EPISODI */}
          {episodes.map((ep) => {
            const isAnchor = hasFutureEpisodes && ep.episode_id === todayAnchorId;
            const isToday = getCleanDate(ep.air_date) === todayStr;

            return (
              <div
                key={ep.episode_id}
                id={`ep-${ep.episode_id}`}
                data-episode-card="true"
                ref={isAnchor ? todayAnchorRef : undefined}
              >
                <MobileTVEpisodeHorizontalCard
                  episode={ep}
                  customPosterUrl={customPosterMap.get(ep.series_tmdb_id)}
                  onClick={onEpisodeClick}
                  onOpenSeriesDetail={onOpenSeriesDetail}
                  onToggleWatch={handleToggleWatch}
                  isToday={isToday}
                />
              </div>
            );
          })}

          {/* CARICAMENTO IN FONDO (SOLO PER MODALITÀ CON USCITE FUTURE) */}
          {hasFutureEpisodes && isFetchingLater && <TimelineLoadingCard />}

          {/* AVVISO FINE USCITE FUTURE IN FONDO */}
          {hasFutureEpisodes && hasReachedEndOfFuture && episodes.length > 0 && (
            <div className="py-2.5 px-3 text-center text-[10px] text-gray-400 font-medium italic border-t border-gray-100 bg-gray-50/50">
              Nessun'altra uscita futura annunciata
            </div>
          )}
        </div>

        {/* MODALITÀ SENZA USCITE FUTURE (OPZIONE 1B): EMPTYSTATE CENTRATO A SCHERMO INTERO IN FONDO (ANCORA INIZIALE) */}
        {!hasFutureEpisodes && episodes.length > 0 && (
          <div
            ref={emptyStateAnchorRef}
            className="min-h-full shrink-0 flex flex-col items-center justify-center px-4 py-6 animate-fadeIn"
          >
            <EmptyState
              icon={<TvIcon className="w-12 h-12 opacity-30 text-gray-500" />}
              message="Nessun'altra uscita futura annunciata per ora. Scorri verso il basso per vedere le ultime uscite in ordine cronologico"
              className="h-auto"
            />
          </div>
        )}
      </div>

      {/* TASTO TONDO "TORNA AD OGGI / TORNA GIÙ" */}
      <TimelineBackToTodayButton
        visible={showBackToToday}
        isAnchorBelow={isTodayAnchorBelow}
        onClick={handleScrollToToday}
      />

      {/* FINESTRA CENTRALE RAPIDA PER SEGNARE VISTO + VOTO/COMMENTO/DATA/PIATTAFORMA/PRIVACY */}
      <MobileQuickWatchEpisodeModal
        target={quickWatchTarget}
        onClose={handleCloseQuickWatch}
        onSave={handleConfirmQuickWatch}
      />
    </div>
  );
};

export const MobileTVEpisodesTimeline = React.memo(MobileTVEpisodesTimelineComponent);
export default MobileTVEpisodesTimeline;
