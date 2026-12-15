import { useMemo } from 'react';
import type { SeriesSummary, TVSeries } from '@/types/trackers';
import { useTMDBGenres, useTMDBProviders } from '@/hooks/queries/useTrackersQueries';
import { deduplicatePlatformOptions } from '@/utils/platformFilterUtils';
import { useAuth } from '@/context/AuthContext';
import {
  EMPTY_GENRE_FILTER,
  isGenreFilterActive,
  type GenreFilterRule,
} from '@/utils/trackerFilterUtils';
import { TRACKER_STAR_FILTER_OPTIONS } from '@/utils/ratingUtils';
import type { PeopleFilterMode } from '@/types/people';
import { extractUsedMediaTagOptions } from './useMediaTagGroupedReviews';

export interface MediaFilterState {
  keyword: string;
  people?: string;
  peopleMode?: PeopleFilterMode;
  genres: GenreFilterRule;
  tags?: GenreFilterRule;
  networks: string[];
  ratings: string[];
  tmdbStatuses: string[];
  years: string[];
  sortBy: string;
  listIds: number[];
  globalSearch?: boolean;
}

export const DEFAULT_SERIES_FILTERS: MediaFilterState = {
  keyword: '',
  people: '',
  peopleMode: 'OR',
  genres: EMPTY_GENRE_FILTER,
  tags: EMPTY_GENRE_FILTER,
  networks: [],
  ratings: [],
  tmdbStatuses: [],
  years: [],
  sortBy: 'last_review_desc',
  listIds: [],
  globalSearch: false,
};

export const hasActiveSeriesFilters = (
  filters: MediaFilterState,
  options?: { ignoreGlobalSearch?: boolean }
): boolean => {
  return (
    Boolean(filters.keyword?.trim()) ||
    Boolean(filters.people?.trim()) ||
    isGenreFilterActive(filters.genres) ||
    isGenreFilterActive(filters.tags) ||
    (filters.networks?.length ?? 0) > 0 ||
    (filters.ratings?.length ?? 0) > 0 ||
    (filters.tmdbStatuses?.length ?? 0) > 0 ||
    (filters.years?.length ?? 0) > 0 ||
    (filters.listIds?.length ?? 0) > 0 ||
    (Boolean(filters.sortBy) && filters.sortBy !== 'last_review_desc') ||
    (!options?.ignoreGlobalSearch && Boolean(filters.globalSearch))
  );
};

export const hasSeriesTMDBFilterCriteria = (filters: MediaFilterState): boolean => {
  return (
    Boolean(filters.people?.trim()) ||
    isGenreFilterActive(filters.genres) ||
    (filters.networks?.length ?? 0) > 0 ||
    (filters.tmdbStatuses?.length ?? 0) > 0 ||
    (filters.years?.length ?? 0) > 0
  );
};

export const RATING_OPTIONS = TRACKER_STAR_FILTER_OPTIONS;

export const TMDB_STATUS_OPTIONS = [
  { value: 'Ended', label: 'Conclusa' },
  { value: 'Returning Series', label: 'In produzione' },
  { value: 'Canceled', label: 'Cancellata' },
  { value: 'Miniseries', label: 'Miniserie' },
];

export const SORT_OPTIONS = [
  { value: 'last_review_desc', label: 'Data ultima recensione' },
  { value: 'date_added_desc', label: 'Aggiunte di recente' },
  { value: 'rating_desc', label: 'Voto migliore' },
  { value: 'name_asc', label: 'Nome (A-Z)' },
  { value: 'name_desc', label: 'Nome (Z-A)' },
  { value: 'release_date_desc', label: 'Anno (Più recenti)' },
  { value: 'release_date_asc', label: 'Anno (Più vecchie)' },
];

interface UseMediaFilterOptionsProps {
  series: ReadonlyArray<SeriesSummary | TVSeries>;
  filters: MediaFilterState;
  onFilterChange: (newFilters: MediaFilterState) => void;
}

export const useMediaFilterOptions = ({
  series,
  filters,
  onFilterChange,
}: UseMediaFilterOptionsProps) => {
  const { user } = useAuth();

  const { data: tmdbGenres = [] } = useTMDBGenres();
  const { data: tmdbProviders = [] } = useTMDBProviders();
  const userProviders = user?.streaming_providers ?? [];

  const availableGenres = useMemo(() => {
    const genresSet = new Set<string>();

    if (filters.globalSearch) {
      tmdbGenres.forEach((g) => {
        if (g.name?.trim()) genresSet.add(g.name.trim());
      });
    } else {
      series.forEach((s) => {
        if (s.genres) {
          s.genres.split(',').forEach((g) => {
            if (g.trim()) genresSet.add(g.trim());
          });
        }
      });
    }

    filters.genres?.include?.forEach((g) => genresSet.add(g));
    filters.genres?.exclude?.forEach((g) => genresSet.add(g));

    return Array.from(genresSet)
      .filter(Boolean)
      .sort((a, b) => a.localeCompare(b, 'it'))
      .map((name) => ({ value: name, label: name }));
  }, [series, filters.globalSearch, filters.genres, tmdbGenres]);

  const availableNetworks = useMemo(() => {
    const userProviderNames = userProviders.map((p) => p.provider_name);

    if (filters.globalSearch) {
      return deduplicatePlatformOptions(
        tmdbProviders.map((p) => p.provider_name),
        [...userProviderNames, ...(filters.networks || [])]
      );
    }

    const watchProviderNames: string[] = [];
    const fallbackNames: string[] = [...userProviderNames, ...(filters.networks || [])];

    series.forEach((s) => {
      s.watch_providers?.forEach((wp) => {
        if (wp.provider_name) {
          watchProviderNames.push(wp.provider_name);
        }
      });
      if ('episode_platforms' in s && Array.isArray(s.episode_platforms)) {
        s.episode_platforms.forEach((plat) => {
          if (plat) fallbackNames.push(plat);
        });
      } else if ('episodes' in s && Array.isArray(s.episodes)) {
        s.episodes.forEach((ep) => {
          ep.logs?.forEach((log) => {
            if (log.viewing_platform_name) {
              fallbackNames.push(log.viewing_platform_name);
            }
          });
        });
      }
      if (s.networks) {
        s.networks.split(',').forEach((n) => fallbackNames.push(n));
      }
    });

    return deduplicatePlatformOptions(watchProviderNames, fallbackNames);
  }, [series, filters.globalSearch, filters.networks, tmdbProviders, userProviders]);

  const availableTags = useMemo(
    () => extractUsedMediaTagOptions(series.map((s) => s.logs)),
    [series]
  );

  const handleFieldChange = <K extends keyof MediaFilterState>(
    field: K,
    value: MediaFilterState[K]
  ) => {
    onFilterChange({
      ...filters,
      [field]: value,
    });
  };

  const toggleRating = (val: string) => {
    const current = filters.ratings || [];
    const nextRatings = current.includes(val)
      ? current.filter((r) => r !== val)
      : [...current, val];
    handleFieldChange('ratings', nextRatings);
  };

  const handleToggleGlobalSearch = () => {
    onFilterChange({
      ...filters,
      globalSearch: !filters.globalSearch,
    });
  };

  return {
    availableGenres,
    availableNetworks,
    availableTags,
    ratingOptions: RATING_OPTIONS,
    tmdbStatusOptions: TMDB_STATUS_OPTIONS,
    sortOptions: SORT_OPTIONS,
    handleFieldChange,
    toggleRating,
    handleToggleGlobalSearch,
  };
};
