// src/mobile/components/trackers/series/useMobileTVSeriesSearchModalLogic.ts
import { useState, useRef, useEffect, useMemo } from 'react';
import type {
  TVSeries,
  MediaList,
  TMDBPaginatedSearch,
  TMDBSeriesSearchResult,
} from '@/types/trackers';
import {
  DEFAULT_SERIES_FILTERS,
  hasActiveSeriesFilters,
  useMediaFilterOptions,
  type MediaFilterState,
} from '@/hooks/trackers/useMediaFilterOptions';
import { useFilteredTVSeries } from '@/hooks/trackers/useFilteredTVSeries';
import { useAuth } from '@/context/AuthContext';
import { getPlatformMultiDisplayLabel } from '@/utils/platformFilterUtils';
import {
  formatGenreFilterSummary,
  formatMultiSelectSummary,
  isGenreFilterActive,
} from '@/utils/trackerFilterUtils';
import { useBackHandler } from '@/utils/backButtonManager';
import { formatPeopleFilterSummary } from '@/utils/trackerPeopleUtils';
import { filterSeriesListForSearchModal } from '../shared/mobileSearchListUtils';

interface UseMobileTVSeriesSearchModalLogicProps {
  isOpen: boolean;
  onClose: () => void;
  filters: MediaFilterState;
  onFilterChange: (newFilters: MediaFilterState) => void;
  onReset: () => void;
  series: TVSeries[];
  myLists?: MediaList[];
  debouncedQuery: string;
  setDebouncedQuery: (q: string) => void;
  searchResults?: TMDBPaginatedSearch | null;
  discoverData?: TMDBPaginatedSearch | null;
  isSearchLoading: boolean;
  isDiscoverLoading: boolean;
}

export function useMobileTVSeriesSearchModalLogic({
  isOpen,
  onClose,
  filters,
  onFilterChange,
  onReset,
  series,
  myLists,
  debouncedQuery,
  setDebouncedQuery,
  searchResults,
  discoverData,
  isSearchLoading,
  isDiscoverLoading,
}: UseMobileTVSeriesSearchModalLogicProps) {
  const { user } = useAuth();
  const inputRef = useRef<HTMLInputElement>(null);
  const prevIsOpenRef = useRef(false);
  const [viewMode, setViewMode] = useState<'filters' | 'results'>(
    debouncedQuery ? 'results' : 'filters'
  );
  const [draftFilters, setDraftFilters] = useState<MediaFilterState>(filters);
  const shouldAutoFocusRef = useRef(false);

  const prevFiltersRef = useRef<MediaFilterState>(filters);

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
        (filters.networks?.length ?? 0) > 0 ||
        (filters.tmdbStatuses?.length ?? 0) > 0 ||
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

  const filterOptions = useMediaFilterOptions({
    series,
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
      ...DEFAULT_SERIES_FILTERS,
      globalSearch: true,
    });
    setViewMode('filters');
    inputRef.current?.focus();
  };

  const hasListFilter = (filters.listIds?.length ?? 0) > 0;
  const hasRatingFilter = (filters.ratings?.length ?? 0) > 0;
  const hasTagFilter = isGenreFilterActive(filters.tags);
  const hasPersonalLibraryFilter = hasRatingFilter || hasTagFilter;
  const isLocalResultsMode = hasListFilter || hasPersonalLibraryFilter;

  const listSeriesResults = useMemo(
    () =>
      filterSeriesListForSearchModal({
        isOpen,
        filters,
        myLists,
        series,
        debouncedQuery,
      }),
    [filters, myLists, series, debouncedQuery, isOpen]
  );

  const effectiveLocalFilters = useMemo<MediaFilterState>(
    () => ({
      ...filters,
      keyword: filters.keyword || debouncedQuery,
    }),
    [filters, debouncedQuery]
  );

  const localFilteredSeries = useFilteredTVSeries(
    series,
    effectiveLocalFilters,
    'all',
    myLists
  );

  const localSeriesAsSearchResults = useMemo<TMDBSeriesSearchResult[]>(
    () =>
      localFilteredSeries.map((s) => ({
        id: s.tmdb_id,
        name: s.title,
        original_name: s.original_title || null,
        overview: s.overview || null,
        poster_path: s.poster_path || null,
        backdrop_path: s.backdrop_path || null,
        first_air_date: s.first_air_date || null,
      })),
    [localFilteredSeries]
  );

  const isSearching = isLocalResultsMode
    ? false
    : debouncedQuery.trim()
    ? isSearchLoading
    : isDiscoverLoading;

  const results = hasListFilter
    ? listSeriesResults ?? []
    : hasPersonalLibraryFilter
    ? localSeriesAsSearchResults
    : debouncedQuery.trim()
    ? searchResults?.results
    : discoverData?.results;

  const hasActiveDraftFilters = useMemo(
    () => hasActiveSeriesFilters(draftFilters, { ignoreGlobalSearch: true }),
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
    if (currentFilterSource.networks && currentFilterSource.networks.length > 0) {
      const myLabel = getPlatformMultiDisplayLabel(
        currentFilterSource.networks,
        userProviders
      );
      if (myLabel) return `Piattaforme: ${myLabel}`;
      const label = formatMultiSelectSummary(
        currentFilterSource.networks,
        filterOptions.availableNetworks,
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
    currentFilterSource.networks,
    filterOptions.availableGenres,
    filterOptions.availableTags,
    filterOptions.availableNetworks,
    userProviders,
  ]);

  const emptyMessage = hasListFilter
    ? 'Nessuna serie trovata nelle liste selezionate con questi criteri.'
    : hasPersonalLibraryFilter
    ? 'Nessuna serie trovata nella libreria con questi criteri.'
    : 'Nessuna serie trovata su TMDB con questi criteri.';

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
