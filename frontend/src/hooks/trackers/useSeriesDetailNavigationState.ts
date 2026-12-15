// src/hooks/trackers/useSeriesDetailNavigationState.ts
import { useState, useEffect, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  type SeriesSummary,
  type TMDBEpisode,
  type SeriesDetailTarget,
  extractSeriesTmdbId,
} from '@/types/trackers';
import type { TabType } from '@/components/trackers/series/detail';
import { useSeriesUrlParams } from './useSeriesUrlParams';

/**
 * Gestisce lo stato di apertura/navigazione della modale dettaglio Serie TV,
 * i parametri URL deep-link (notifiche/condivisioni) e l'allineamento live con la cache `series`.
 */
export const useSeriesDetailNavigationState = (series: SeriesSummary[] | undefined) => {
  const [searchParams] = useSearchParams();

  const tmdbIdParam = searchParams.get('tmdb_id');
  const openReviewParam = searchParams.get('open_review') === 'true';
  const openEpisodeParam = searchParams.get('open_episode');
  const openSeasonParam = searchParams.get('open_season');
  const openReviewLogIdParam = searchParams.get('open_review_log_id');

  const [detailModalOpen, setDetailModalOpen] = useState(() => Boolean(tmdbIdParam));
  const [detailModalSeries, setDetailModalSeries] = useState<SeriesDetailTarget | null>(() => {
    return tmdbIdParam ? { tmdb_id: Number(tmdbIdParam) } : null;
  });
  const [detailModalTab, setDetailModalTab] = useState<TabType>(() => {
    if (openReviewParam) return 'review';
    if (openEpisodeParam || openSeasonParam !== null) return 'seasons';
    return 'overview';
  });
  const [detailModalEpisode, setDetailModalEpisode] = useState<TMDBEpisode | undefined>(() => {
    if (!openEpisodeParam) return undefined;
    return {
      id: Number(openEpisodeParam),
      series_tmdb_id: Number(tmdbIdParam || 0),
      season_number: 0,
      episode_number: 0,
    } as TMDBEpisode;
  });
  const [detailModalSeasonNumber, setDetailModalSeasonNumber] = useState<number | undefined>(() => {
    return openSeasonParam !== null ? Number(openSeasonParam) : undefined;
  });
  const [detailModalReviewLogId, setDetailModalReviewLogId] = useState<number | undefined>(() => {
    return openReviewLogIdParam ? Number(openReviewLogIdParam) : undefined;
  });
  const [isStandaloneEpisode, setIsStandaloneEpisode] = useState<boolean>(() => {
    return Boolean(openEpisodeParam);
  });

  const openSeriesDetail = useCallback(
    (
      seriesItem: SeriesDetailTarget,
      tab: TabType = 'overview',
      episode?: TMDBEpisode,
      reviewLogId?: number,
      seasonNumber?: number,
      options?: { isStandaloneEpisode?: boolean }
    ) => {
      setDetailModalSeries(seriesItem);
      setDetailModalTab(tab);
      setDetailModalEpisode(episode);
      setDetailModalSeasonNumber(seasonNumber);
      setDetailModalReviewLogId(reviewLogId);
      setIsStandaloneEpisode(
        options?.isStandaloneEpisode !== undefined
          ? options.isStandaloneEpisode
          : Boolean(episode && reviewLogId)
      );
      setDetailModalOpen(true);
    },
    []
  );

  const closeSeriesDetail = useCallback(() => {
    setDetailModalOpen(false);
    setDetailModalEpisode(undefined);
    setDetailModalSeasonNumber(undefined);
    setDetailModalReviewLogId(undefined);
    setIsStandaloneEpisode(false);
  }, []);

  useSeriesUrlParams(series, detailModalOpen, openSeriesDetail);

  useEffect(() => {
    if (detailModalOpen && detailModalSeries && series) {
      const currentTmdbId = extractSeriesTmdbId(detailModalSeries);
      const updatedSeries = series.find((s) => s.tmdb_id === currentTmdbId);
      if (updatedSeries && updatedSeries !== detailModalSeries) {
        setDetailModalSeries(updatedSeries);
      }
    }
  }, [series, detailModalOpen, detailModalSeries]);

  return {
    openSeriesDetail,
    closeSeriesDetail,
    detailModalOpen,
    setDetailModalOpen,
    detailModalSeries,
    setDetailModalSeries,
    detailModalTab,
    setDetailModalTab,
    detailModalEpisode,
    detailModalSeasonNumber,
    detailModalReviewLogId,
    isStandaloneEpisode,
  };
};
