// src/mobile/components/trackers/detail/hooks/useMobileSeriesSeasonsLogic.ts
import React, { useState, useEffect, useMemo, useCallback } from 'react';
import type { TMDBSeries, UserSeriesTracking, TMDBEpisode } from '@/types/trackers';
import { useTrackersMutations } from '@/hooks/mutations/useTrackersMutations';
import type { EpisodeLogMutationPayload } from '@/hooks/mutations/useEpisodeLogMutations';
import { useSeriesExtras } from '@/hooks/queries/useTrackersQueries';
import type { MobileWatchActionTarget } from '../MobileWatchActionDrawer';
import {
  buildSeriesQuickWatchTarget,
  type SeriesQuickWatchTarget,
} from '../../MobileQuickWatchEpisodeModal';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';

import {
  roundRatingToHalfStar,
  getEpisodeAverageRating,
} from '@/utils/ratingUtils';

export interface UseMobileSeriesSeasonsLogicProps {
  tmdbSeries: TMDBSeries;
  userTracking: UserSeriesTracking | null;
  initialEpisode?: TMDBEpisode | null;
  isHistoricMode?: boolean;
}

export const roundToHalfStar = roundRatingToHalfStar;
export { getEpisodeAverageRating };

export const useMobileSeriesSeasonsLogic = ({
  tmdbSeries,
  userTracking,
  initialEpisode,
  isHistoricMode = false,
}: UseMobileSeriesSeasonsLogicProps) => {
  const [selectedEpisode, setSelectedEpisode] = useState<TMDBEpisode | null>(initialEpisode || null);
  const [expandedSeason, setExpandedSeason] = useState<number | null>(
    initialEpisode ? initialEpisode.season_number : null
  );
  const [drawerTarget, setDrawerTarget] = useState<MobileWatchActionTarget | null>(null);
  const [rewatchTarget, setRewatchTarget] = useState<{ episode: TMDBEpisode } | null>(null);
  const [quickWatchTarget, setQuickWatchTarget] = useState<SeriesQuickWatchTarget | null>(null);

  const { toggleEpisodeWatched, batchToggleEpisodesWatched, addEpisodeLog, updateSeries } =
    useTrackersMutations();
  const { data: extras } = useSeriesExtras(tmdbSeries.tmdb_id);

  useEffect(() => {
    if (initialEpisode) {
      setSelectedEpisode(initialEpisode);
      setExpandedSeason(initialEpisode.season_number);
    }
  }, [initialEpisode]);

  const episodes = tmdbSeries.episodes || [];

  // Mappa dei nomi propri delle stagioni (es. AHS: "Murder House", "Asylum", ecc.)
  const seasonNamesMap = useMemo(() => {
    const map: Record<number, string> = {};
    if (extras?.seasons) {
      extras.seasons.forEach((s) => {
        if (s.season_number === 0) {
          map[0] = 'Episodi Speciali';
        } else if (s.name) {
          map[s.season_number] = s.name;
        }
      });
    }
    return map;
  }, [extras?.seasons]);

  const getSeasonTitle = useCallback(
    (sn: number) => {
      if (sn === 0) return 'Episodi Speciali';
      return seasonNamesMap[sn] || `Stagione ${sn}`;
    },
    [seasonNamesMap]
  );

  // Raggruppa episodi per stagione
  const seasonsMap = useMemo(() => {
    const map: Record<number, TMDBEpisode[]> = {};
    episodes.forEach((ep) => {
      if (!map[ep.season_number]) map[ep.season_number] = [];
      map[ep.season_number].push(ep);
    });
    return map;
  }, [episodes]);

  const seasonsList = useMemo(() => {
    return Object.keys(seasonsMap)
      .map(Number)
      .sort((a, b) => a - b);
  }, [seasonsMap]);

  // Se l'utente non ha la serie a catalogo, avviso non bloccante
  const requireTracking = useCallback(() => {
    if (!userTracking) {
      showTrackerToast('Aggiungi prima la serie alla tua libreria', 'warning');
      return false;
    }
    return true;
  }, [userTracking]);

  // Calcolo media delle medie per l'intera stagione
  const getSeasonAverageRating = useCallback((seasonEpisodes: TMDBEpisode[]): number | null => {
    let sumEpAverages = 0;
    let ratedEpisodesCount = 0;
    seasonEpisodes.forEach((ep) => {
      const epAvg = getEpisodeAverageRating(ep);
      if (epAvg !== null) {
        sumEpAverages += epAvg;
        ratedEpisodesCount++;
      }
    });
    return ratedEpisodesCount > 0 ? roundToHalfStar(sumEpAverages / ratedEpisodesCount) : null;
  }, []);

  const openEpisodeQuickWatch = useCallback(
    (ep: TMDBEpisode, enableRewatchSeriesOnSave = false) => {
      const seriesTmdbId = userTracking?.series_tmdb_id || tmdbSeries.tmdb_id;
      setQuickWatchTarget(
        buildSeriesQuickWatchTarget(
          tmdbSeries.title,
          seriesTmdbId,
          tmdbSeries.backdrop_path,
          ep,
          enableRewatchSeriesOnSave
        )
      );
    },
    [tmdbSeries.title, tmdbSeries.tmdb_id, tmdbSeries.backdrop_path, userTracking?.series_tmdb_id]
  );

  // Gestione tocco pallino episodio
  const handleEpisodeCircleClick = useCallback(
    (e: React.MouseEvent, ep: TMDBEpisode) => {
      e.stopPropagation();
      if (!requireTracking()) return;

      const count = ep.watch_count || 0;
      if (count === 0) {
        if (isHistoricMode) {
          toggleEpisodeWatched({ episode_id: ep.id, watched: true, is_historic: true });
        } else {
          openEpisodeQuickWatch(ep, false);
        }
      } else {
        setDrawerTarget({
          type: 'episode',
          id: ep.id,
          title: ep.title || `Episodio ${ep.episode_number}`,
          seasonNumber: ep.season_number,
          episodeNumber: ep.episode_number,
          watchCount: count,
        });
      }
    },
    [requireTracking, toggleEpisodeWatched, isHistoricMode, openEpisodeQuickWatch]
  );

  // Gestione tocco pallino intera stagione
  const handleSeasonCircleClick = useCallback(
    (
      e: React.MouseEvent,
      seasonNumber: number,
      seasonEpisodes: TMDBEpisode[],
      seasonMinWatchCount: number
    ) => {
      e.stopPropagation();
      if (!requireTracking()) return;

      if (seasonMinWatchCount === 0) {
        const items = seasonEpisodes
          .filter((ep) => (ep.watch_count || 0) === 0)
          .map((ep) => ({ episode_id: ep.id, watched: true, is_historic: isHistoricMode }));
        if (items.length > 0) {
          batchToggleEpisodesWatched({ items });
        }
      } else {
        setDrawerTarget({
          type: 'season',
          id: seasonNumber,
          title: getSeasonTitle(seasonNumber),
          seasonNumber,
          watchCount: seasonMinWatchCount,
        });
      }
    },
    [requireTracking, batchToggleEpisodesWatched, getSeasonTitle, isHistoricMode]
  );

  // Esecuzione azioni dal Drawer
  const handleDrawerAddWatch = useCallback(() => {
    if (!drawerTarget) return;
    if (drawerTarget.type === 'episode') {
      const ep = episodes.find((e) => e.id === drawerTarget.id);
      if (ep && userTracking && !userTracking.is_rewatching) {
        setRewatchTarget({ episode: ep });
        return;
      }
      if (isHistoricMode) {
        toggleEpisodeWatched({ episode_id: drawerTarget.id, watched: true, is_historic: true });
      } else if (ep) {
        openEpisodeQuickWatch(ep, false);
      }
    } else {
      const seasonEpisodes = seasonsMap[drawerTarget.id] || [];
      if (seasonEpisodes.length > 0) {
        batchToggleEpisodesWatched({
          items: seasonEpisodes.map((ep) => ({
            episode_id: ep.id,
            watched: true,
            is_historic: isHistoricMode,
          })),
        });
      }
    }
  }, [
    drawerTarget,
    episodes,
    userTracking,
    seasonsMap,
    toggleEpisodeWatched,
    batchToggleEpisodesWatched,
    isHistoricMode,
    openEpisodeQuickWatch,
  ]);

  const handleConfirmSingleWatch = useCallback(() => {
    if (!rewatchTarget) return;
    if (isHistoricMode) {
      toggleEpisodeWatched({
        episode_id: rewatchTarget.episode.id,
        watched: true,
        is_historic: true,
      });
    } else {
      openEpisodeQuickWatch(rewatchTarget.episode, false);
    }
    setRewatchTarget(null);
  }, [rewatchTarget, toggleEpisodeWatched, isHistoricMode, openEpisodeQuickWatch]);

  const handleConfirmRewatchSeries = useCallback(() => {
    if (!rewatchTarget || !userTracking) return;
    if (isHistoricMode) {
      toggleEpisodeWatched({
        episode_id: rewatchTarget.episode.id,
        watched: true,
        is_historic: true,
      });
      updateSeries({
        id: userTracking.series_tmdb_id || tmdbSeries.tmdb_id,
        updates: { is_rewatching: true },
      });
    } else {
      openEpisodeQuickWatch(rewatchTarget.episode, true);
    }
    setRewatchTarget(null);
  }, [
    rewatchTarget,
    userTracking,
    tmdbSeries.tmdb_id,
    toggleEpisodeWatched,
    updateSeries,
    isHistoricMode,
    openEpisodeQuickWatch,
  ]);

  const handleCloseQuickWatch = useCallback(() => {
    setQuickWatchTarget(null);
  }, []);

  const handleConfirmQuickWatch = useCallback(
    (payload: EpisodeLogMutationPayload) => {
      if (!quickWatchTarget) return;
      addEpisodeLog({ episode_id: quickWatchTarget.episodeId, payload });
      if (quickWatchTarget.enableRewatchSeriesOnSave) {
        updateSeries({
          id: quickWatchTarget.seriesTmdbId,
          updates: { is_rewatching: true },
        });
      }
      setQuickWatchTarget(null);
    },
    [quickWatchTarget, addEpisodeLog, updateSeries]
  );

  const handleDrawerResetWatch = useCallback(() => {
    if (!drawerTarget) return;
    const items: Array<{ episode_id: number; watched: boolean }> = [];
    if (drawerTarget.type === 'episode') {
      for (let i = 0; i < drawerTarget.watchCount; i++) {
        items.push({ episode_id: drawerTarget.id, watched: false });
      }
    } else {
      const seasonEpisodes = seasonsMap[drawerTarget.id] || [];
      seasonEpisodes.forEach((ep) => {
        const count = ep.watch_count || 0;
        for (let i = 0; i < count; i++) {
          items.push({ episode_id: ep.id, watched: false });
        }
      });
    }
    if (items.length > 0) {
      batchToggleEpisodesWatched({ items });
    }
  }, [drawerTarget, seasonsMap, batchToggleEpisodesWatched]);

  const handleDrawerSubWatch = useCallback(() => {
    if (!drawerTarget) return;
    if (drawerTarget.type === 'episode') {
      toggleEpisodeWatched({ episode_id: drawerTarget.id, watched: false });
    } else {
      const seasonEpisodes = seasonsMap[drawerTarget.id] || [];
      if (seasonEpisodes.length > 0) {
        batchToggleEpisodesWatched({
          items: seasonEpisodes.map((ep) => ({ episode_id: ep.id, watched: false })),
        });
      }
    }
  }, [drawerTarget, seasonsMap, toggleEpisodeWatched, batchToggleEpisodesWatched]);

  return {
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
  };
};
