import { useMemo } from 'react';
import type { SeriesSummary, MediaList } from '@/types/trackers';
import type { MediaFilterState } from '@/hooks/trackers/useMediaFilterOptions';
import {
  calculateSeriesRating,
  matchesStarRatingBuckets,
} from '@/utils/ratingUtils';
import { getSeriesAddedTimestamp } from '@/utils/seriesStatusUtils';
import { compareSeriesByLastReviewDesc } from '@/utils/trackerReviewSortUtils';
import { normalizeMediaStatus } from '@/utils/mediaStatusTheme';
import { matchesSeriesPlatformFilter } from '@/utils/platformFilterUtils';
import {
  matchesGenreFilterRule,
  matchesTagFilterRule,
  matchesYearMultiFilter,
} from '@/utils/trackerFilterUtils';
import { matchesPeopleCreditsFilter } from '@/utils/trackerPeopleUtils';
import { collectLogTagIds } from './useMediaTagGroupedReviews';

export type FilteredTVSeriesTab =
  | 'all'
  | 'watching'
  | 'watched'
  | 'to_watch'
  | 'waiting'
  | 'completed';

const EMPTY_SERIES: SeriesSummary[] = [];

export const useFilteredTVSeries = (
  series: SeriesSummary[] | undefined,
  filters: MediaFilterState,
  activeTab: FilteredTVSeriesTab,
  myLists: MediaList[] | undefined,
  enabled: boolean = true
): SeriesSummary[] => {
  return useMemo(() => {
    if (!enabled) return EMPTY_SERIES;
    const displaySeries = (series || []).filter((s) => {
      // 1. Tab Attiva (Stato Personale Normalizzato)
      if (activeTab !== 'all') {
        const norm = normalizeMediaStatus(s.status, s.tmdb_status);
        if (activeTab === 'watching' && norm !== 'watching') return false;
        if (activeTab === 'waiting' && norm !== 'waiting') return false;
        if (
          activeTab === 'to_watch' &&
          !['to_watch', 'dropped', 'on_hold', 'untracked'].includes(norm)
        ) {
          return false;
        }
        if (
          (activeTab === 'watched' || activeTab === 'completed') &&
          norm !== 'completed' &&
          norm !== 'waiting'
        ) {
          return false;
        }
      }

      // 2. Keyword (Titolo italiano o originale)
      if (filters.keyword?.trim()) {
        const kw = filters.keyword.trim().toLowerCase();
        const matchesTitle = s.title.toLowerCase().includes(kw);
        const matchesOriginal = Boolean(s.original_title?.toLowerCase().includes(kw));
        if (!matchesTitle && !matchesOriginal) return false;
      }

      // 2b. Attori / Registi / Creatori (AND / OR su credits_summary + creators)
      if (!matchesPeopleCreditsFilter(s.credits_summary, s.creators, filters.people, filters.peopleMode)) {
        return false;
      }

      // 3. Generi (Includi con E / O + Escludi NO)
      if (!matchesGenreFilterRule(s.genres, filters.genres)) {
        return false;
      }

      // 3b. Tag Recensioni (Includi con E / O + Escludi NO)
      if (!matchesTagFilterRule(collectLogTagIds(s.logs), filters.tags)) {
        return false;
      }

      // 4. Piattaforme / Network (Multi-selezione O)
      if (!matchesSeriesPlatformFilter(s, filters.networks)) {
        return false;
      }

      // 5. Stato Produzione TMDB (Multi-selezione O)
      if (filters.tmdbStatuses && filters.tmdbStatuses.length > 0) {
        if (!s.tmdb_status || !filters.tmdbStatuses.includes(s.tmdb_status)) {
          return false;
        }
      }

      // 6. Anno di uscita (Multi-selezione O)
      if (!matchesYearMultiFilter(s.first_air_date, filters.years)) {
        return false;
      }

      // 7. Voto Personale (Multi-selezione O su scala 0.5..5.0 stelle)
      const activeRatings = filters.ratings || [];
      if (activeRatings.length > 0) {
        if (!matchesStarRatingBuckets(calculateSeriesRating(s), activeRatings)) {
          return false;
        }
      }

      // 8. Liste Personali (Multi-selezione O)
      if (filters.listIds && filters.listIds.length > 0) {
        if (!myLists) return false;
        const selectedLists = myLists.filter((l) => filters.listIds.includes(l.id));
        const isInAnySelectedList = selectedLists.some((l) =>
          l.items?.some((item) => item.series_tmdb_id === s.tmdb_id)
        );
        if (!isInAnySelectedList) return false;
      }

      return true;
    });

    displaySeries.sort((a, b) => {
      if (!filters.sortBy || filters.sortBy === 'last_review_desc') {
        return compareSeriesByLastReviewDesc(a, b);
      }
      if (filters.sortBy === 'date_added_desc') {
        return getSeriesAddedTimestamp(b) - getSeriesAddedTimestamp(a);
      }
      if (filters.sortBy === 'name_asc') {
        return a.title.localeCompare(b.title);
      }
      if (filters.sortBy === 'name_desc') {
        return b.title.localeCompare(a.title);
      }
      if (filters.sortBy === 'rating_desc') {
        return calculateSeriesRating(b) - calculateSeriesRating(a);
      }
      if (filters.sortBy === 'release_date_desc') {
        return (
          new Date(b.first_air_date || 0).getTime() -
          new Date(a.first_air_date || 0).getTime()
        );
      }
      if (filters.sortBy === 'release_date_asc') {
        return (
          new Date(a.first_air_date || 0).getTime() -
          new Date(b.first_air_date || 0).getTime()
        );
      }
      return 0;
    });

    return displaySeries;
  }, [series, filters, activeTab, myLists, enabled]);
};
