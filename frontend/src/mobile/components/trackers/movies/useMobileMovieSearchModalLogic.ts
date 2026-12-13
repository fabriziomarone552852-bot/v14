// src/mobile/components/trackers/movies/useMobileMovieSearchModalLogic.ts
import { useState, useRef, useEffect, useMemo } from 'react';
import type {
  Movie,
  MovieFilters,
  TMDBPaginatedMovieSearch,
  TMDBMovieSearchResult,
} from '@/types/movies';
import type { MediaList } from '@/types/trackers';
import {
  DEFAULT_MOVIE_FILTERS,
  hasActiveMovieFilters,
  useMovieFilterOptions,
} from '@/hooks/trackers/useMovieFilterOptions';
import { useFilteredMovies } from '@/hooks/trackers/useFilteredMovies';
import { useAuth } from '@/context/AuthContext';
import { getPlatformMultiDisplayLabel } from '@/utils/platformFilterUtils';
import {
  formatGenreFilterSummary,
  formatMultiSelectSummary,
  isGenreFilterActive,
} from '@/utils/trackerFilterUtils';
import { useBackHandler } from '@/utils/backButtonManager';
import { formatPeopleFilterSummary } from '@/utils/trackerPeopleUtils';
import { filterMoviesListForSearchModal } from '../shared/mobileSearchListUtils';

interface UseMobileMovieSearchModalLogicProps {
  isOpen: boolean;
  onClose: () => void;
  filters: MovieFilters;
  onFilterChange: (newFilters: MovieFilters) => void;
  onReset: () => void;
  movies: Movie[];
  myLists?: MediaList[];
  debouncedQuery: string;
  setDebouncedQuery: (q: string) => void;
  searchResults?: TMDBPaginatedMovieSearch | null;
  discoverData?: TMDBPaginatedMovieSearch | null;
  isSearchLoading: boolean;
  isDiscoverLoading: boolean;
}

export function useMobileMovieSearchModalLogic({
  isOpen,
  onClose,
  filters,
  onFilterChange,
  onReset,
  movies,
  myLists,
  debouncedQuery,
  setDebouncedQuery,
  searchResults,
  discoverData,
  isSearchLoading,
  isDiscoverLoading,
}: UseMobileMovieSearchModalLogicProps) {
  const { user } = useAuth();
  const inputRef = useRef<HTMLInputElement>(null);
  const prevIsOpenRef = useRef(false);
  const [viewMode, setViewMode] = useState<'filters' | 'results'>(
    debouncedQuery ? 'results' : 'filters'
  );
  const [draftFilters, setDraftFilters] = useState<MovieFilters>(filters);
  const shouldAutoFocusRef = useRef(false);

  const prevFiltersRef = useRef<MovieFilters>(filters);

  useEffect(() => {
    const justOpened = isOpen && !prevIsOpenRef.current;
    const filtersChangedWhileOpen = isOpen && prevIsOpenRef.current && prevFiltersRef.current !== filters;

    if (justOpened || filtersChangedWhileOpen) {
      setDraftFilters(filters);
      if (justOpened && !filters.globalSearch) {
        onFilterChange({ ...filters, globalSearch: true });
      }

      const hasInitialCategory =
        Boolean(debouncedQuery) ||
        Boolean(filters.people?.trim()) ||
        isGenreFilterActive(filters.genres) ||
        isGenreFilterActive(filters.tags) ||
        (filters.platforms?.length ?? 0) > 0 ||
        (filters.sagas?.length ?? 0) > 0 ||
        (filters.years?.length ?? 0) > 0 ||
        (filters.listIds?.length ?? 0) > 0 ||
        (filters.ratings?.length ?? 0) > 0;

      if (hasInitialCategory) {
        shouldAutoFocusRef.current = false;
        setViewMode('results');
      } else if (justOpened) {
        shouldAutoFocusRef.current = true;
        setViewMode('filters');
      }
    }
    if (!isOpen) {
      shouldAutoFocusRef.current = false;
    }
    prevIsOpenRef.current = isOpen;
    prevFiltersRef.current = filters;
  }, [isOpen, debouncedQuery, filters, onFilterChange]);

  useEffect(() => {
    if (!isOpen || !shouldAutoFocusRef.current) return undefined;
    const rafId = requestAnimationFrame(() => {
      inputRef.current?.focus();
    });
    const timer = setTimeout(() => {
      inputRef.current?.focus();
    }, 60);
    return () => {
      cancelAnimationFrame(rafId);
      clearTimeout(timer);
    };
  }, [isOpen]);

  const handleBack = () => {
    if (viewMode === 'results') {
      setViewMode('filters');
      return;
    }
    onReset();
    setDebouncedQuery('');
    onClose();
  };

  useBackHandler(
    isOpen,
    () => {
      handleBack();
      return true;
    },
    10
  );

  const filterOptions = useMovieFilterOptions({
    movies,
    filters: { ...draftFilters, globalSearch: true },
    onFilterChange: (newFilters) => {
      setDraftFilters({ ...newFilters, globalSearch: true });
    },
  });

  const handleExecuteSearch = (queryOverride?: string) => {
    const clean = (
      queryOverride !== undefined ? queryOverride : draftFilters.keyword || ''
    ).trim();
    inputRef.current?.blur();
    setDebouncedQuery(clean);
    onFilterChange({
      ...draftFilters,
      keyword: clean,
      globalSearch: true,
    });
    setViewMode('results');
  };

  const handleKeywordChange = (val: string) => {
    filterOptions.handleFieldChange('keyword', val);
  };

  const handleClearAll = () => {
    onReset();
    setDebouncedQuery('');
    setDraftFilters({
      ...DEFAULT_MOVIE_FILTERS,
      globalSearch: true,
    });
    setViewMode('filters');
    inputRef.current?.focus();
  };

  const hasListFilter = (filters.listIds?.length ?? 0) > 0;
  const hasPersonalLibraryFilter =
    (filters.ratings?.length ?? 0) > 0 ||
    (filters.sagas?.length ?? 0) > 0 ||
    isGenreFilterActive(filters.tags) ||
    filters.obtainedFilter === 'obtained';
  const isLocalResultsMode = hasListFilter || hasPersonalLibraryFilter;

  const listMovieResults = useMemo(
    () =>
      filterMoviesListForSearchModal({
        isOpen,
        filters,
        myLists,
        movies,
        debouncedQuery,
      }),
    [filters, myLists, movies, debouncedQuery, isOpen]
  );

  const effectiveLocalFilters = useMemo<MovieFilters>(
    () => ({
      ...filters,
      keyword: filters.keyword || debouncedQuery,
    }),
    [filters, debouncedQuery]
  );

  const localFilteredMovies = useFilteredMovies(
    movies,
    effectiveLocalFilters,
    'all',
    myLists
  );

  const localMoviesAsSearchResults = useMemo<TMDBMovieSearchResult[]>(
    () =>
      localFilteredMovies.map((m) => ({
        id: m.tmdb_id,
        title: m.title,
        original_title: m.original_title || null,
        overview: m.overview || null,
        poster_path: m.custom_poster_path || m.poster_path || null,
        backdrop_path: m.backdrop_path || null,
        release_date: m.release_date || m.italy_release_date || null,
        italy_release_date: m.italy_release_date || null,
        vote_average: m.vote_average,
      })),
    [localFilteredMovies]
  );

  const isSearching = isLocalResultsMode
    ? false
    : debouncedQuery.trim()
    ? isSearchLoading
    : isDiscoverLoading;

  const rawTmdbResults = debouncedQuery.trim()
    ? searchResults?.results
    : discoverData?.results;

  const filteredTmdbResults = useMemo(() => {
    if (!rawTmdbResults) return undefined;
    if (filters.obtainedFilter === 'not_obtained') {
      return rawTmdbResults.filter(
        (r) => !movies.some((m) => m.tmdb_id === r.id && Boolean(m.obtained_at))
      );
    }
    return rawTmdbResults;
  }, [rawTmdbResults, filters.obtainedFilter, movies]);

  const results = hasListFilter
    ? listMovieResults ?? []
    : hasPersonalLibraryFilter
    ? localMoviesAsSearchResults
    : filteredTmdbResults;

  const hasActiveDraftFilters = useMemo(
    () => hasActiveMovieFilters(draftFilters, { ignoreGlobalSearch: true }),
    [draftFilters]
  );

  const currentFilterSource = viewMode === 'filters' ? draftFilters : filters;
  const userProviders = user?.streaming_providers ?? [];
  const activeFilterLabel = useMemo(() => {
    if (currentFilterSource.people?.trim()) {
      const ppl = formatPeopleFilterSummary(
        currentFilterSource.people,
        currentFilterSource.peopleMode
      );
      if (ppl) return `Persone: ${ppl}`;
    }
    if (isGenreFilterActive(currentFilterSource.genres)) {
      const label = formatGenreFilterSummary(
        currentFilterSource.genres,
        filterOptions.availableGenres,
        'Tutti i generi'
      );
      return `Genere: ${label}`;
    }
    if (currentFilterSource.platforms && currentFilterSource.platforms.length > 0) {
      const myLabel = getPlatformMultiDisplayLabel(
        currentFilterSource.platforms,
        userProviders
      );
      if (myLabel) return `Piattaforme: ${myLabel}`;
      const label = formatMultiSelectSummary(
        currentFilterSource.platforms,
        filterOptions.availablePlatforms,
        'Tutte le piattaforme'
      );
      return `Piattaforme: ${label}`;
    }
    if (isGenreFilterActive(currentFilterSource.tags)) {
      const label = formatGenreFilterSummary(
        currentFilterSource.tags,
        filterOptions.availableTags,
        'Tutti i tag'
      );
      return `Tag: ${label}`;
    }
    return null;
  }, [
    currentFilterSource.people,
    currentFilterSource.peopleMode,
    currentFilterSource.genres,
    currentFilterSource.tags,
    currentFilterSource.platforms,
    filterOptions.availableGenres,
    filterOptions.availableTags,
    filterOptions.availablePlatforms,
    userProviders,
  ]);

  const emptyMessage = hasListFilter
    ? 'Nessun film trovato nelle liste selezionate con questi criteri.'
    : hasPersonalLibraryFilter
    ? 'Nessun film trovato nella libreria con questi criteri.'
    : 'Nessun film trovato su TMDB con questi criteri.';

  return {
    inputRef,
    viewMode,
    setViewMode,
    draftFilters,
    isSearching,
    results,
    isLocalResultsMode,
    hasActiveDraftFilters,
    activeFilterLabel,
    emptyMessage,
    handleBack,
    handleExecuteSearch,
    handleKeywordChange,
    handleClearAll,
    ...filterOptions,
  };
}
