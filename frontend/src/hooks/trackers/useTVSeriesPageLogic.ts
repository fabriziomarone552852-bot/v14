// src/hooks/trackers/useTVSeriesPageLogic.ts
import React, { useState, useMemo } from 'react';
import { useQueryClient, useQuery, useMutation } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { userGoalsApi } from '@/api/userGoalsApi';
import { useConfirm } from '@/context/ConfirmContext';
import { useAuth } from '@/context/AuthContext';
import { useTrackersMutations } from '@/hooks/mutations/useTrackersMutations';
import { logger } from '@/utils/logger';
import {
  useSeriesSummary,
  useSeriesStats,
  useMyQuotes,
  useMediaLists,
} from '@/hooks/queries/useTrackersQueries';
import { seriesKeys } from '@/hooks/queries/seriesKeys';
import { type SeriesSummary, type TVSeries, extractSeriesTmdbId } from '@/types/trackers';
import {
  DEFAULT_SERIES_FILTERS,
  hasActiveSeriesFilters,
  type MediaFilterState as SeriesFilterState,
} from './useMediaFilterOptions';
import { useFilteredTVSeries } from './useFilteredTVSeries';
import { useAutoSyncSeriesProviders } from './useAutoSyncSeriesProviders';
import { useAutoSyncTrackerCredits } from './useAutoSyncTrackerCredits';
import { useSeriesDetailNavigationState } from './useSeriesDetailNavigationState';
import { useSeriesTMDBSearchAndDiscover } from './useSeriesTMDBSearchAndDiscover';
import type { UserStreamingProvider } from '@/types/auth';

const EMPTY_PROVIDERS: readonly UserStreamingProvider[] = [];
const SERIES_SUMMARY_KEY = seriesKeys.summary();

export interface UseTVSeriesPageLogicOptions {
  /** Se false (es. viste mobile dove il catalogo ha il proprio filtro), salta il calcolo di `displaySeries`. */
  computeFilteredList?: boolean;
}

export const useTVSeriesPageLogic = (options?: UseTVSeriesPageLogicOptions) => {
  const computeFilteredList = options?.computeFilteredList ?? true;
  const { confirm } = useConfirm();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const { deleteSeries } = useTrackersMutations();

  const { data: series, isLoading, isError } = useSeriesSummary();
  useAutoSyncSeriesProviders(series);
  useAutoSyncTrackerCredits(
    series,
    '/trackers/series/sync-credits',
    SERIES_SUMMARY_KEY,
    Boolean(series && series.length > 0),
    { compactCredits: true }
  );
  const { data: statsData } = useSeriesStats();
  const { data: myQuotes } = useMyQuotes();
  const { data: myLists } = useMediaLists();

  const detailNav = useSeriesDetailNavigationState(series);

  const [activeTab, setActiveTab] = useState<'all' | 'watching' | 'watched' | 'to_watch'>('all');
  const [goalViewType, setGoalViewType] = useState<'percent' | 'fraction'>('fraction');
  const [isFilterModalOpen, setIsFilterModalOpen] = useState(false);
  const [filters, setFilters] = useState<SeriesFilterState>(DEFAULT_SERIES_FILTERS);
  const [isQuoteExpanded, setIsQuoteExpanded] = useState(false);
  const [isRandomModalOpen, setRandomModalOpen] = useState(false);
  const [statsModalOpen, setStatsModalOpen] = useState(false);

  const handleFilterChange = (newFilters: SeriesFilterState) => {
    setFilters(newFilters);
  };

  const handleResetFilters = () => {
    setFilters(DEFAULT_SERIES_FILTERS);
  };

  const hasActiveFilters = useMemo(() => hasActiveSeriesFilters(filters), [filters]);

  const tmdbSearch = useSeriesTMDBSearchAndDiscover(
    filters,
    user?.streaming_providers ?? EMPTY_PROVIDERS
  );

  const addSeriesMutation = useMutation({
    mutationFn: async (payload: { tmdb_id: number; status: string }) => {
      return await api.post<TVSeries, { tmdb_id: number; status: string }>(
        '/trackers/series',
        payload
      );
    },
    onMutate: async (payload: { tmdb_id: number; status: string }) => {
      await queryClient.cancelQueries({ queryKey: SERIES_SUMMARY_KEY });
      const previousSeries = queryClient.getQueryData<SeriesSummary[]>(SERIES_SUMMARY_KEY);

      const seriesDetails =
        tmdbSearch.searchResults?.results?.find((s) => s.id === payload.tmdb_id) ||
        tmdbSearch.discoverData?.results?.find((s) => s.id === payload.tmdb_id);

      if (seriesDetails) {
        queryClient.setQueryData<SeriesSummary[]>(SERIES_SUMMARY_KEY, (old) => {
          const newSeries: SeriesSummary = {
            id: -Math.floor(Math.random() * 100000),
            tmdb_id: seriesDetails.id,
            title: seriesDetails.name,
            original_title: seriesDetails.original_name || '',
            poster_path: seriesDetails.poster_path || '',
            backdrop_path: seriesDetails.backdrop_path || '',
            status: payload.status,
            added_at: new Date().toISOString(),
            episodes_total: 0,
            episodes_aired: 0,
            episodes_watched: 0,
            watched_minutes: 0,
          };
          return [newSeries, ...(old || [])];
        });
      }
      return { previousSeries };
    },
    onError: (
      err: unknown,
      _variables: { tmdb_id: number; status: string },
      context: { previousSeries: SeriesSummary[] | undefined } | undefined
    ) => {
      if (context?.previousSeries) {
        queryClient.setQueryData(SERIES_SUMMARY_KEY, context.previousSeries);
      }
      logger.error('Error adding series:', err);
    },
    onSuccess: (response: TVSeries | null) => {
      void queryClient.invalidateQueries({ queryKey: SERIES_SUMMARY_KEY });
      void queryClient.invalidateQueries({ queryKey: seriesKeys.diaryNext() });

      if (detailNav.detailModalSeries && response) {
        const currentTmdbId = extractSeriesTmdbId(detailNav.detailModalSeries);
        const respTmdbId = extractSeriesTmdbId(response);
        if (currentTmdbId !== undefined && respTmdbId !== undefined && currentTmdbId === respTmdbId) {
          detailNav.setDetailModalSeries(response);
        }
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: SERIES_SUMMARY_KEY });
    },
  });

  const handleAdd = (tmdbId: number, e: React.MouseEvent) => {
    e.stopPropagation();
    addSeriesMutation.mutate({ tmdb_id: tmdbId, status: 'to_watch' });
  };

  const currentYear = new Date().getFullYear();
  const { data: goalData } = useQuery({
    queryKey: ['yearlyGoal', 'series', currentYear],
    queryFn: () => userGoalsApi.getYearlyGoal('series', currentYear),
    staleTime: 1000 * 60 * 15,
    refetchOnWindowFocus: false,
  });

  const displaySeries = useFilteredTVSeries(
    series,
    filters,
    activeTab,
    myLists,
    computeFilteredList
  );

  const goal = goalData?.goal_value || 300;
  const currentEpisodes = statsData?.episodes_watched_this_year || 0;
  const goalPercent = Math.min(100, Math.round((currentEpisodes / goal) * 100));

  const handleToggleTrack = (tmdbId: number, isTracked: boolean) => {
    if (!isTracked) {
      addSeriesMutation.mutate({ tmdb_id: tmdbId, status: 'to_watch' });
    } else {
      confirm({
        title: 'Rimuovi serie',
        message: 'Sei sicuro di voler rimuovere questa serie dalla tua libreria?',
        confirmText: 'Rimuovi',
        cancelText: 'Annulla',
        isDestructive: true,
        onConfirm: () => {
          deleteSeries(tmdbId);
          detailNav.closeSeriesDetail();
        },
      });
    }
  };

  const handleGenreClick = (genre: string) => {
    setFilters((prev) => ({
      ...prev,
      genres: { include: [genre], exclude: [], mode: 'OR' },
    }));
    detailNav.closeSeriesDetail();
  };

  const handlePlatformClick = (platform: string) => {
    setFilters((prev) => ({
      ...prev,
      networks: [platform],
    }));
    detailNav.closeSeriesDetail();
  };

  const handleRetry = () => {
    void queryClient.invalidateQueries({ queryKey: SERIES_SUMMARY_KEY });
  };

  return {
    series,
    isLoading,
    isError,
    handleRetry,
    goalPercent,
    goalViewType,
    setGoalViewType,
    currentEpisodes,
    goal,
    setStatsModalOpen,
    statsModalOpen,
    setRandomModalOpen,
    isRandomModalOpen,
    ...detailNav,
    displaySeries,
    myQuotes,
    isQuoteExpanded,
    setIsQuoteExpanded,
    filters,
    hasActiveFilters,
    handleFilterChange,
    handleResetFilters,
    activeTab,
    setActiveTab,
    ...tmdbSearch,
    handleAdd,
    isFilterModalOpen,
    setIsFilterModalOpen,
    myLists,
    handleToggleTrack,
    handleGenreClick,
    handlePlatformClick,
  };
};
