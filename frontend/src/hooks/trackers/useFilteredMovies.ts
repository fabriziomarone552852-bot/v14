import { useMemo } from 'react';
import type { Movie, MovieFilters } from '@/types/movies';
import type { MediaList } from '@/types/trackers';
import { matchesMoviePlatformFilter } from '@/utils/platformFilterUtils';
import {
  matchesGenreFilterRule,
  matchesTagFilterRule,
  matchesYearMultiFilter,
} from '@/utils/trackerFilterUtils';
import { matchesPeopleCreditsFilter } from '@/utils/trackerPeopleUtils';
import {
  calculateMovieRating,
  matchesStarRatingBuckets,
} from '@/utils/ratingUtils';
import {
  compareMoviesByLastReviewDesc,
  getMovieAddedTimestamp,
} from '@/utils/trackerReviewSortUtils';
import { collectLogTagIds } from './useMediaTagGroupedReviews';

const EMPTY_MOVIES: Movie[] = [];

export const useFilteredMovies = (
  movies: Movie[] | undefined,
  filters: MovieFilters,
  activeTab: 'all' | 'to_watch' | 'watched',
  myLists: MediaList[] | undefined,
  enabled: boolean = true
): Movie[] => {
  return useMemo(() => {
    if (!enabled || !movies) return EMPTY_MOVIES;

    const filtered = movies.filter((m) => {
      // 1. Tab attiva ('all' | 'to_watch' | 'watched')
      if (activeTab === 'to_watch' && m.status !== 'to_watch') return false;
      if (activeTab === 'watched' && m.status !== 'watched') return false;

      // 2. Keyword (Titolo italiano o originale)
      if (filters.keyword?.trim()) {
        const kw = filters.keyword.trim().toLowerCase();
        const matchesTitle = m.title.toLowerCase().includes(kw);
        const matchesOriginal = Boolean(m.original_title?.toLowerCase().includes(kw));
        if (!matchesTitle && !matchesOriginal) return false;
      }

      // 2b. Attori / Registi (AND / OR su credits_summary)
      if (!matchesPeopleCreditsFilter(m.credits_summary, null, filters.people, filters.peopleMode)) {
        return false;
      }

      // 3. Generi (Includi con E / O + Escludi NO)
      if (!matchesGenreFilterRule(m.genres, filters.genres)) {
        return false;
      }

      // 3b. Tag Recensioni (Includi con E / O + Escludi NO)
      if (!matchesTagFilterRule(collectLogTagIds(m.logs), filters.tags)) {
        return false;
      }

      // 4. Piattaforme (Multi-selezione O)
      if (!matchesMoviePlatformFilter(m, filters.platforms)) {
        return false;
      }

      // 5. Saga / Collezione (Multi-selezione O)
      if (filters.sagas && filters.sagas.length > 0) {
        const matchesSaga = filters.sagas.some((sagaToken) => {
          const sagaId = Number(sagaToken);
          if (!Number.isNaN(sagaId) && m.collection_id === sagaId) {
            return true;
          }
          return m.collection_name?.toLowerCase() === sagaToken.toLowerCase();
        });
        if (!matchesSaga) return false;
      }

      // 6. Anno di uscita (Multi-selezione O)
      if (filters.years && filters.years.length > 0) {
        const yearMatch =
          matchesYearMultiFilter(m.release_date, filters.years) ||
          matchesYearMultiFilter(m.italy_release_date, filters.years);
        if (!yearMatch) return false;
      }

      // 7. Voto Personale (Multi-selezione O su scala 0.5..5.0 stelle)
      const activeRatings = filters.ratings || [];
      if (activeRatings.length > 0) {
        if (!matchesStarRatingBuckets(calculateMovieRating(m), activeRatings)) {
          return false;
        }
      }

      // 8. Ottenuto / Disponibilità
      if (filters.obtainedFilter && filters.obtainedFilter !== 'all') {
        const isObtained = Boolean(m.obtained_at);
        if (filters.obtainedFilter === 'obtained' && !isObtained) return false;
        if (filters.obtainedFilter === 'not_obtained' && isObtained) return false;
      }

      // 9. Liste Personali (Multi-selezione O)
      if (filters.listIds && filters.listIds.length > 0) {
        if (!myLists) return false;
        const selectedLists = myLists.filter((l) => filters.listIds.includes(l.id));
        const isInAnySelectedList = selectedLists.some((l) =>
          l.items?.some((item) => item.movie_tmdb_id === m.tmdb_id)
        );
        if (!isInAnySelectedList) return false;
      }

      return true;
    });

    // Ordinamento
    filtered.sort((a, b) => {
      if (!filters.sortBy || filters.sortBy === 'last_review_desc') {
        return compareMoviesByLastReviewDesc(a, b);
      }
      if (filters.sortBy === 'date_added_desc') {
        return getMovieAddedTimestamp(b) - getMovieAddedTimestamp(a);
      }
      if (filters.sortBy === 'obtained_desc') {
        const dateA = new Date(a.obtained_at || 0).getTime();
        const dateB = new Date(b.obtained_at || 0).getTime();
        return dateB - dateA;
      }
      if (filters.sortBy === 'name_asc') {
        return a.title.localeCompare(b.title);
      }
      if (filters.sortBy === 'name_desc') {
        return b.title.localeCompare(a.title);
      }
      if (filters.sortBy === 'rating_desc') {
        return calculateMovieRating(b) - calculateMovieRating(a);
      }
      if (filters.sortBy === 'release_date_desc') {
        const dateA = new Date(a.release_date || a.italy_release_date || 0).getTime();
        const dateB = new Date(b.release_date || b.italy_release_date || 0).getTime();
        return dateB - dateA;
      }
      if (filters.sortBy === 'release_date_asc') {
        const dateA = new Date(a.release_date || a.italy_release_date || 0).getTime();
        const dateB = new Date(b.release_date || b.italy_release_date || 0).getTime();
        return dateA - dateB;
      }
      return 0;
    });

    return filtered;
  }, [movies, filters, activeTab, myLists, enabled]);
};
