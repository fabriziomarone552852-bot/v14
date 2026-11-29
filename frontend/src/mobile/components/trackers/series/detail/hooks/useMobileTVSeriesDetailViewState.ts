// src/mobile/components/trackers/series/detail/hooks/useMobileTVSeriesDetailViewState.ts
import type { TMDBEpisode, TMDBSeries, SeriesSeasonInfo } from '@/types/trackers';
import type { TabType } from '@/components/trackers/series/detail/useSeriesDetailModalLogic';
import { resolveImageUrl } from '@/utils/imageUtils';
import { useBackHandler } from '@/utils/backButtonManager';

interface UseMobileTVSeriesDetailViewStateProps {
  isOpen: boolean;
  onClose: () => void;
  activeTab: TabType;
  tmdbSeries: TMDBSeries;
  backdropUrl: string | null;
  internalEpisode: TMDBEpisode | null;
  setInternalEpisode: (ep: TMDBEpisode | null) => void;
  internalSeasonNumber: number | null;
  setInternalSeasonNumber: (sn: number | null) => void;
  seasons?: SeriesSeasonInfo[];
  isStandaloneEpisode: boolean;
  isHistoricMode: boolean;
  setIsHistoricMode: (val: boolean) => void;
  backHandlerPriority?: number;
}

export function useMobileTVSeriesDetailViewState({
  isOpen,
  onClose,
  activeTab,
  tmdbSeries,
  backdropUrl,
  internalEpisode,
  setInternalEpisode,
  internalSeasonNumber,
  setInternalSeasonNumber,
  seasons,
  isStandaloneEpisode,
  isHistoricMode,
  setIsHistoricMode,
  backHandlerPriority = 10,
}: UseMobileTVSeriesDetailViewStateProps) {
  const currentEpisode = internalEpisode
    ? tmdbSeries.episodes?.find((ep) => ep.id === internalEpisode.id) || internalEpisode
    : null;

  const rawEpisodeBackdrop = currentEpisode?.still_path || tmdbSeries.backdrop_path;
  const episodeBackdropUrl = rawEpisodeBackdrop
    ? rawEpisodeBackdrop.startsWith('http') || rawEpisodeBackdrop.startsWith('data:')
      ? rawEpisodeBackdrop
      : rawEpisodeBackdrop.startsWith('/uploads')
      ? resolveImageUrl(rawEpisodeBackdrop)
      : `https://image.tmdb.org/t/p/w780${rawEpisodeBackdrop}`
    : backdropUrl;

  const episodeTitle = currentEpisode
    ? currentEpisode.title || `Episodio ${currentEpisode.episode_number}`
    : '';

  const currentSeasonNumber = !currentEpisode ? internalSeasonNumber : null;
  const currentSeasonInfo =
    currentSeasonNumber !== null
      ? seasons?.find((s) => s.season_number === currentSeasonNumber)
      : undefined;
  const currentSeasonTitle =
    currentSeasonNumber === null
      ? ''
      : currentSeasonNumber === 0
      ? 'Episodi Speciali'
      : currentSeasonInfo?.name || `Stagione ${currentSeasonNumber}`;
  const hasSeasonPoster = Boolean(currentSeasonInfo?.poster_path);
  const seasonBannerUrl = currentSeasonInfo?.poster_path
    ? `https://image.tmdb.org/t/p/w780${currentSeasonInfo.poster_path}`
    : backdropUrl;

  // I drawer/modali figli (opzioni, liste, amici, list detail) hanno il proprio useBackHandler in pila LIFO
  useBackHandler(
    isOpen,
    () => {
      if (isHistoricMode) {
        setIsHistoricMode(false);
        return true;
      }
      if (currentEpisode) {
        if (isStandaloneEpisode) {
          onClose();
          return true;
        }
        setInternalEpisode(null);
        return true;
      }
      if (currentSeasonNumber !== null) {
        setInternalSeasonNumber(null);
        return true;
      }
      onClose();
      return true;
    },
    backHandlerPriority
  );

  const bottomBarTab: TabType =
    currentEpisode || currentSeasonNumber !== null ? 'seasons' : activeTab;

  return {
    currentEpisode,
    episodeBackdropUrl,
    episodeTitle,
    currentSeasonNumber,
    currentSeasonTitle,
    hasSeasonPoster,
    seasonBannerUrl,
    bottomBarTab,
  };
}
