// src/mobile/components/trackers/detail/MobileSeriesSeasonsTab.tsx
import React from 'react';
import { Check, ChevronDown, Film, Info, Star, History } from 'lucide-react';
import type { TMDBSeries, UserSeriesTracking, TMDBEpisode } from '@/types/trackers';
import { EpisodeDetailView } from '@/components/trackers/series/detail/EpisodeDetailView';
import { MobileWatchActionDrawer } from './MobileWatchActionDrawer';
import MobileRewatchConfirmModal from '../diary/MobileRewatchConfirmModal';
import MobileQuickWatchEpisodeModal from '../MobileQuickWatchEpisodeModal';
import {
  useMobileSeriesSeasonsLogic,
  getEpisodeAverageRating,
} from './hooks/useMobileSeriesSeasonsLogic';
import { getSeasonPersonalRating } from '@/utils/ratingUtils';
import { MobileEpisodeItem } from './components/MobileEpisodeItem';

export interface MobileSeriesSeasonsTabProps {
  tmdbSeries: TMDBSeries;
  userTracking: UserSeriesTracking | null;
  initialEpisode?: TMDBEpisode | null;
  initialReviewLogId?: number;
  isLoading?: boolean;
  onSelectEpisode?: (ep: TMDBEpisode) => void;
  onSelectSeason?: (seasonNumber: number) => void;
  isHistoricMode?: boolean;
  onDisableHistoricMode?: () => void;
}

export const MobileSeriesSeasonsTab: React.FC<MobileSeriesSeasonsTabProps> = ({
  tmdbSeries,
  userTracking,
  initialEpisode,
  initialReviewLogId,
  isLoading = false,
  onSelectEpisode,
  onSelectSeason,
  isHistoricMode = false,
  onDisableHistoricMode,
}) => {
  const {
    selectedEpisode,
    setSelectedEpisode,
    expandedSeason,
    setExpandedSeason,
    drawerTarget,
    setDrawerTarget,
    rewatchTarget,
    setRewatchTarget,
    handleConfirmSingleWatch,
    handleConfirmRewatchSeries,
    episodes,
    seasonsMap,
    seasonsList,
    getSeasonTitle,
    getSeasonAverageRating,
    handleEpisodeCircleClick,
    handleSeasonCircleClick,
    handleDrawerAddWatch,
    handleDrawerResetWatch,
    handleDrawerSubWatch,
    quickWatchTarget,
    handleCloseQuickWatch,
    handleConfirmQuickWatch,
  } = useMobileSeriesSeasonsLogic({
    tmdbSeries,
    userTracking,
    initialEpisode,
    isHistoricMode,
  });

  // Se un episodio è selezionato e non c'è gestore esterno (es. parent modal), mostriamo la vista interna
  if (!onSelectEpisode && selectedEpisode) {
    const latestEpisodeData =
      episodes.find((ep) => ep.id === selectedEpisode.id) || selectedEpisode;
    const logs = latestEpisodeData.logs || [];

    return (
      <div className="flex-1 min-h-0 overflow-y-auto scrollbar-none [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]">
        <EpisodeDetailView
          episode={latestEpisodeData}
          tmdbSeries={tmdbSeries}
          logs={logs}
          onBack={() => setSelectedEpisode(null)}
          initialView={initialEpisode && initialEpisode.id === selectedEpisode.id ? 'reviews' : 'main'}
          initialReviewLogId={initialReviewLogId}
        />
      </div>
    );
  }

  // Schermata di caricamento o vuota
  if (episodes.length === 0) {
    if (isLoading) {
      return (
        <div className="flex flex-col items-center justify-center py-12 text-center select-none">
          <div className="w-10 h-10 border-3 border-blue-200 border-t-blue-600 rounded-full animate-spin mb-3"></div>
          <h3 className="text-sm font-bold text-gray-800 mb-1">Caricamento stagioni ed episodi...</h3>
          <p className="text-gray-400 text-xs">Sincronizzazione catalogo in corso</p>
        </div>
      );
    }
    return (
      <div className="flex flex-col items-center justify-center py-12 text-center select-none">
        <div className="w-12 h-12 bg-gray-100 rounded-full flex items-center justify-center mb-3 text-gray-400">
          <Film className="w-6 h-6 text-gray-400" />
        </div>
        <h3 className="text-sm font-bold text-gray-800 mb-1">Nessun episodio disponibile</h3>
        <p className="text-gray-400 text-xs max-w-xs">
          Gli episodi di questa serie non sono ancora stati registrati nel database.
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3 pb-8 select-none animate-fadeIn scrollbar-none [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]">
      {/* Banner Modalità Inserimento Storico */}
      {isHistoricMode && (
        <div className="bg-amber-500/10 border border-amber-500/30 rounded-2xl p-3.5 flex items-center justify-between gap-3 shadow-2xs animate-fadeIn">
          <div className="flex items-start gap-2.5 min-w-0">
            <History className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
            <p className="text-xs font-bold text-amber-900 leading-snug">
              Modalità Storico attiva: i tocchi registrano gli episodi come già visti in passato senza alterare le statistiche recenti.
            </p>
          </div>
          {onDisableHistoricMode && (
            <button
              type="button"
              onClick={onDisableHistoricMode}
              className="px-3 py-1.5 bg-amber-600 hover:bg-amber-700 active:scale-95 text-white rounded-xl text-xs font-bold shrink-0 transition-all cursor-pointer shadow-xs"
            >
              Fine
            </button>
          )}
        </div>
      )}

      {seasonsList.map((seasonNumber) => {
        const seasonEpisodes = seasonsMap[seasonNumber];
        const isExpanded = expandedSeason === seasonNumber;

        const total = seasonEpisodes.length;
        const watched = seasonEpisodes.filter((ep) => (ep.watch_count || 0) > 0).length;

        // Visione minima per la stagione
        let seasonMinWatchCount = Infinity;
        if (total > 0) {
          seasonEpisodes.forEach((ep) => {
            const count = ep.watch_count || 0;
            if (count < seasonMinWatchCount) seasonMinWatchCount = count;
          });
        } else {
          seasonMinWatchCount = 0;
        }

        const episodesAvgRating = getSeasonAverageRating(seasonEpisodes);
        const seasonPersonal = getSeasonPersonalRating(
          tmdbSeries.season_logs || userTracking?.season_logs,
          seasonNumber
        );
        const hasSeasonVote = seasonPersonal !== null;
        const displaySeasonRating = hasSeasonVote ? seasonPersonal.rating : episodesAvgRating;
        const seasonTitle = getSeasonTitle(seasonNumber);

        return (
          <div
            key={seasonNumber}
            className="bg-white rounded-2xl border border-gray-200/90 shadow-2xs overflow-hidden transition-all"
          >
            {/* INTESTAZIONE STAGIONE */}
            <div
              className="flex items-center justify-between px-3.5 py-3 cursor-pointer hover:bg-gray-50 active:bg-gray-100/70 transition-colors"
              onClick={() => setExpandedSeason(isExpanded ? null : seasonNumber)}
            >
              {/* Sinistra: Titolo stagione + progresso visti */}
              <div className="flex items-center gap-2 min-w-0">
                <ChevronDown
                  className={`w-4 h-4 text-gray-400 transition-transform duration-200 shrink-0 ${
                    isExpanded ? 'rotate-180' : ''
                  }`}
                />
                <h3 className="font-bold text-gray-900 text-sm truncate">
                  {seasonTitle}
                </h3>
                <span className="text-[10px] font-bold text-gray-500 bg-gray-100 px-2 py-0.5 rounded-full shrink-0">
                  {watched}/{total}
                </span>
              </div>

              {/* Destra: Media voti stagione/episodi + pulsante Info + pallino/spunta */}
              <div className="flex items-center gap-2 shrink-0" onClick={(e) => e.stopPropagation()}>
                {displaySeasonRating !== null && (
                  <button
                    type="button"
                    onClick={() => onSelectSeason?.(seasonNumber)}
                    className={`flex items-center gap-1 text-[11px] font-bold px-1.5 py-0.5 rounded-md border cursor-pointer active:scale-95 transition-all ${
                      hasSeasonVote
                        ? 'text-amber-700 bg-amber-100/80 border-amber-300/80'
                        : 'text-yellow-700 bg-yellow-50 border-yellow-200/80'
                    }`}
                    title={
                      hasSeasonVote
                        ? `Voto stagione: ${displaySeasonRating.toFixed(1)}`
                        : `Media voti episodi: ${displaySeasonRating.toFixed(1)}`
                    }
                  >
                    <Star
                      className={`w-3 h-3 shrink-0 ${
                        hasSeasonVote
                          ? 'fill-amber-600 text-amber-600'
                          : 'fill-yellow-400 text-yellow-400'
                      }`}
                    />
                    <span>
                      {displaySeasonRating % 1 === 0
                        ? displaySeasonRating.toFixed(0)
                        : displaySeasonRating.toFixed(1)}
                    </span>
                  </button>
                )}

                {/* Pulsante Info & Voti Stagione */}
                <button
                  type="button"
                  onClick={() => onSelectSeason?.(seasonNumber)}
                  className="w-7 h-7 rounded-full bg-gray-100 hover:bg-blue-50 text-gray-500 hover:text-blue-600 flex items-center justify-center transition-all cursor-pointer active:scale-90"
                  title="Informazioni e voti stagione"
                  aria-label={`Informazioni ${seasonTitle}`}
                >
                  <Info className="w-3.5 h-3.5" />
                </button>

                {/* Pallino / Spunta Stagione */}
                <button
                  type="button"
                  onClick={(e) =>
                    handleSeasonCircleClick(e, seasonNumber, seasonEpisodes, seasonMinWatchCount)
                  }
                  className={`w-7 h-7 rounded-full flex items-center justify-center transition-all cursor-pointer shadow-2xs active:scale-90 ${
                    seasonMinWatchCount > 0
                      ? 'bg-blue-600 border border-blue-600 text-white'
                      : 'border-2 border-gray-300 hover:border-blue-400 bg-white text-transparent'
                  }`}
                  title={
                    seasonMinWatchCount > 0
                      ? `Tutta la stagione vista (${seasonMinWatchCount}x)`
                      : 'Segna tutta la stagione come vista'
                  }
                  aria-label="Segna stagione vista"
                >
                  {seasonMinWatchCount > 1 ? (
                    <span className="text-[10px] font-black leading-none">
                      X{seasonMinWatchCount}
                    </span>
                  ) : (
                    <Check className="w-4 h-4 stroke-[3]" />
                  )}
                </button>
              </div>
            </div>

            {/* LISTA EPISODI DELLA STAGIONE */}
            {isExpanded && (
              <div className="border-t border-gray-100 bg-gray-50/40 divide-y divide-gray-100">
                {seasonEpisodes.map((ep) => (
                  <MobileEpisodeItem
                    key={ep.id}
                    episode={ep}
                    rating={getEpisodeAverageRating(ep)}
                    onSelect={() => (onSelectEpisode ? onSelectEpisode(ep) : setSelectedEpisode(ep))}
                    onCircleClick={(e) => handleEpisodeCircleClick(e, ep)}
                  />
                ))}
              </div>
            )}
          </div>
        );
      })}

      {/* Drawer azioni visione per episodio o stagione */}
      <MobileWatchActionDrawer
        isOpen={drawerTarget !== null}
        onClose={() => setDrawerTarget(null)}
        target={drawerTarget}
        onAddWatch={handleDrawerAddWatch}
        onResetWatch={handleDrawerResetWatch}
        onSubWatch={handleDrawerSubWatch}
      />

      {/* Modale conferma rewatch per episodio */}
      {rewatchTarget && (
        <MobileRewatchConfirmModal
          isOpen={true}
          onClose={() => setRewatchTarget(null)}
          seriesTitle={tmdbSeries.title}
          seasonNumber={rewatchTarget.episode.season_number}
          episodeNumber={rewatchTarget.episode.episode_number}
          episodeTitle={rewatchTarget.episode.title}
          currentWatchCount={rewatchTarget.episode.watch_count || 1}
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

export default MobileSeriesSeasonsTab;
