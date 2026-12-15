import { useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import type { SeriesDetailTarget, SeriesSummary, TMDBEpisode } from '@/types/trackers';
import type { TabType } from '@/components/trackers/series/detail';

export const useSeriesUrlParams = (
  series: SeriesSummary[] | undefined,
  detailModalOpen: boolean,
  openSeriesDetail: (
    series: SeriesDetailTarget,
    tab?: TabType,
    episode?: TMDBEpisode,
    reviewLogId?: number,
    seasonNumber?: number,
    options?: { isStandaloneEpisode?: boolean }
  ) => void
) => {
  const [searchParams, setSearchParams] = useSearchParams();

  useEffect(() => {
    const tmdbIdParam = searchParams.get('tmdb_id');
    if (!tmdbIdParam) return;

    if (series === undefined) return;

    const openReview = searchParams.get('open_review') === 'true';
    const openEpisode = searchParams.get('open_episode');
    const openSeason = searchParams.get('open_season');
    const openReviewLogId = searchParams.get('open_review_log_id');
    const matchedSeries = series.find((s) => String(s.tmdb_id) === tmdbIdParam);
    const targetSeries: SeriesDetailTarget =
      matchedSeries || { tmdb_id: Number(tmdbIdParam) };

    if (!detailModalOpen) {
      if (openEpisode) {
        const epId = Number(openEpisode);
        const placeholderEp: TMDBEpisode = {
          id: epId,
          series_tmdb_id: Number(tmdbIdParam),
          season_number: 0,
          episode_number: 0,
        };
        openSeriesDetail(
          targetSeries,
          'seasons',
          placeholderEp,
          openReviewLogId ? Number(openReviewLogId) : undefined,
          undefined,
          { isStandaloneEpisode: true }
        );
      } else if (openSeason !== null) {
        openSeriesDetail(
          targetSeries,
          'seasons',
          undefined,
          openReviewLogId ? Number(openReviewLogId) : undefined,
          Number(openSeason)
        );
      } else if (openReview) {
        openSeriesDetail(
          targetSeries,
          'review',
          undefined,
          openReviewLogId ? Number(openReviewLogId) : undefined
        );
      } else {
        openSeriesDetail(targetSeries);
      }
    }
    setSearchParams({}, { replace: true });
  }, [series, searchParams, detailModalOpen, openSeriesDetail, setSearchParams]);
};
