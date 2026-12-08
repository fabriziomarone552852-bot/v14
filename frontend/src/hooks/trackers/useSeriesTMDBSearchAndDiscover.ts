// src/hooks/trackers/useSeriesTMDBSearchAndDiscover.ts
import { useState, useEffect, useMemo, useCallback } from 'react';
import {
  useTMDBGenres,
  useTMDBProviders,
  useInfiniteSearchTMDBSeries,
  useInfiniteDiscoverTMDBSeries,
  type TMDBSeriesQueryFilterParams,
} from '@/hooks/queries/useTrackersQueries';
import type { TMDBPaginatedSearch } from '@/types/trackers';
import type { UserStreamingProvider } from '@/types/auth';
import type { MediaFilterState as SeriesFilterState } from './useMediaFilterOptions';
import { buildTMDBGenreParams, isGenreFilterActive, mapSortByToTMDB } from '@/utils/trackerFilterUtils';
import { buildTMDBWatchProvidersParam } from '@/utils/platformFilterUtils';
import { useDebounce } from '@/hooks/useDebounce';
import { parsePeopleTokens } from '@/utils/trackerPeopleUtils';

const flattenInfinitePages = (
  pages: TMDBPaginatedSearch[] | undefined
): TMDBPaginatedSearch | null => {
  if (!pages?.length) return null;
  const allResults = pages.flatMap((p) => p.results || []);
  const lastPage = pages[pages.length - 1];
  return {
    page: lastPage?.page || 1,
    total_pages: lastPage?.total_pages || 1,
    total_results: lastPage?.total_results || allResults.length,
    results: allResults,
  };
};

/**
 * Gestisce la ricerca globale e l'esplorazione (Discover) paginata su TMDB per le Serie TV.
 */
export const useSeriesTMDBSearchAndDiscover = (
  filters: SeriesFilterState,
  userStreamingProviders: readonly UserStreamingProvider[]
) => {
  const [debouncedQuery, setDebouncedQuery] = useState('');
  const { data: tmdbGenres = [] } = useTMDBGenres();
  const { data: tmdbProviders = [] } = useTMDBProviders();

  const searchQuery = filters.keyword;

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQuery(searchQuery);
    }, 500);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const debouncedPeopleRaw = useDebounce(filters.people || '', 400);
  const normalizedPeopleLive = useMemo(
    () => parsePeopleTokens(filters.people).join(', '),
    [filters.people]
  );
  const normalizedPeopleDebounced = useMemo(
    () => parsePeopleTokens(debouncedPeopleRaw).join(', '),
    [debouncedPeopleRaw]
  );
  const isPeoplePending = normalizedPeopleLive !== normalizedPeopleDebounced;

  const tmdbFilterParams = useMemo<TMDBSeriesQueryFilterParams>(() => {
    const genreParams = buildTMDBGenreParams(filters.genres, tmdbGenres, 'tv');
    const providersParam = buildTMDBWatchProvidersParam(
      filters.networks,
      tmdbProviders,
      userStreamingProviders
    );
    const statusParam =
      filters.tmdbStatuses && filters.tmdbStatuses.length > 0
        ? filters.tmdbStatuses.join('|')
        : undefined;
    const yearParam =
      filters.years && filters.years.length > 0 ? filters.years.join('|') : undefined;

    return {
      with_genres: genreParams.with_genres,
      without_genres: genreParams.without_genres,
      with_watch_providers: providersParam,
      with_status: statusParam,
      first_air_date_year: yearParam,
      with_people: normalizedPeopleDebounced || undefined,
      people_mode: normalizedPeopleDebounced ? filters.peopleMode || 'OR' : undefined,
      sort_by: mapSortByToTMDB(filters.sortBy, 'tv'),
    };
  }, [
    filters.genres,
    filters.networks,
    filters.tmdbStatuses,
    filters.years,
    filters.peopleMode,
    filters.sortBy,
    normalizedPeopleDebounced,
    tmdbGenres,
    tmdbProviders,
    userStreamingProviders,
  ]);

  const hasListFilter = (filters.listIds?.length ?? 0) > 0;
  const hasPersonalOnlyFilter =
    hasListFilter ||
    isGenreFilterActive(filters.tags) ||
    (!filters.globalSearch && (filters.ratings?.length ?? 0) > 0);

  const shouldSearchTMDB =
    Boolean(debouncedQuery.trim()) && !hasPersonalOnlyFilter && !isPeoplePending;
  const shouldDiscoverTMDB =
    !shouldSearchTMDB && Boolean(filters.globalSearch) && !hasListFilter && !isPeoplePending;

  const searchInfinite = useInfiniteSearchTMDBSeries(
    debouncedQuery,
    shouldSearchTMDB,
    tmdbFilterParams
  );
  const discoverInfinite = useInfiniteDiscoverTMDBSeries(tmdbFilterParams, shouldDiscoverTMDB);

  const isSearchLoading =
    searchInfinite.isLoading ||
    (Boolean(debouncedQuery.trim()) && !hasPersonalOnlyFilter && isPeoplePending);
  const isDiscoverLoading =
    discoverInfinite.isLoading ||
    (!Boolean(debouncedQuery.trim()) &&
      Boolean(filters.globalSearch) &&
      !hasListFilter &&
      isPeoplePending);

  const searchResults = useMemo(
    () => flattenInfinitePages(searchInfinite.data?.pages),
    [searchInfinite.data]
  );
  const discoverData = useMemo(
    () => flattenInfinitePages(discoverInfinite.data?.pages),
    [discoverInfinite.data]
  );

  const hasMoreResults = shouldSearchTMDB
    ? Boolean(searchInfinite.hasNextPage)
    : Boolean(discoverInfinite.hasNextPage);
  const isFetchingMore = shouldSearchTMDB
    ? searchInfinite.isFetchingNextPage
    : discoverInfinite.isFetchingNextPage;

  const fetchMoreResults = useCallback(() => {
    if (shouldSearchTMDB) {
      if (searchInfinite.hasNextPage && !searchInfinite.isFetchingNextPage) {
        searchInfinite.fetchNextPage();
      }
    } else if (shouldDiscoverTMDB) {
      if (discoverInfinite.hasNextPage && !discoverInfinite.isFetchingNextPage) {
        discoverInfinite.fetchNextPage();
      }
    }
  }, [shouldSearchTMDB, shouldDiscoverTMDB, searchInfinite, discoverInfinite]);

  return {
    searchQuery,
    debouncedQuery,
    setDebouncedQuery,
    isSearchLoading,
    isDiscoverLoading,
    searchResults,
    discoverData,
    hasMoreResults,
    isFetchingMore,
    fetchMoreResults,
  };
};
