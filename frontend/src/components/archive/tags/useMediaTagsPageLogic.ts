// src/components/archive/tags/useMediaTagsPageLogic.ts
import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useCategories, useUpdateCategory } from '@/hooks/useCategories';
import { useMyMovies } from '@/hooks/queries/useMovieQueries';
import { useSeriesSummary } from '@/hooks/queries/useTrackersQueries';
import { useDynamicPageSize } from '@/hooks/useDynamicPageSize';
import { useArchiveHeader } from '@/context/ArchiveHeaderContext';
import { useTrackerModalStack } from '@/context/TrackerModalStackContext';
import { useIsMobile } from '@/mobile/hooks/useIsMobile';
import { useMediaTagArchiveData } from '@/hooks/useMediaTagArchiveData';
import type { EnrichedTagItem, TagSortDirection, TagSortField } from '@/hooks/useTagArchiveData';
import type { TagViewTab } from './TagActionBar';
import { logger } from '@/utils/logger';

export const useMediaTagsPageLogic = () => {
  const queryClient = useQueryClient();
  const updateCategoryMutation = useUpdateCategory();
  const { pushMediaTag } = useTrackerModalStack();
  const isMobile = useIsMobile();

  const {
    data: rawCategories = [],
    isLoading: loadingCategories,
    isError: catError,
  } = useCategories();
  const {
    data: movies = [],
    isLoading: loadingMovies,
    isError: moviesError,
  } = useMyMovies();
  const {
    data: series = [],
    isLoading: loadingSeries,
    isError: seriesError,
  } = useSeriesSummary();

  const isLoading = loadingCategories || loadingMovies || loadingSeries;
  const isError = catError || moviesError || seriesError;

  const [activeTab, setActiveTab] = useState<TagViewTab>('cloud');
  const [searchQuery, setSearchQuery] = useState('');
  const [sortField, setSortField] = useState<TagSortField>('name');
  const [sortDirection, setSortDirection] = useState<TagSortDirection>('asc');
  const [currentPage, setCurrentPage] = useState<number>(1);

  const { containerRef, pageSize } = useDynamicPageSize({
    rowHeight: 46,
    defaultPageSize: 8,
    minItems: 3,
    maxItems: 25,
  });

  const { allTags, filteredTags, paginatedTags, totalPages } = useMediaTagArchiveData({
    categories: rawCategories,
    movies,
    series,
    searchQuery,
    currentPage,
    pageSize,
    sortField,
    sortDirection,
  });

  const handleSaveTagName = async (tagId: number, newName: string) => {
    const existingReal = rawCategories.find((c) => c.id === tagId);
    if (!existingReal) return;
    try {
      await updateCategoryMutation.mutateAsync({
        id: tagId,
        data: { category_name: newName },
      });
    } catch (err: unknown) {
      logger.error("Errore durante l'aggiornamento del tag media:", err);
    }
  };

  const handleOpenTagReviews = (tag: EnrichedTagItem) => {
    pushMediaTag(
      {
        id: tag.id,
        category_name: tag.name,
        colore: tag.color || null,
      },
      isMobile ? 'mobile' : 'desktop'
    );
  };

  const handleSearchChange = (query: string) => {
    setSearchQuery(query);
    setCurrentPage(1);
    if (query.trim()) {
      setActiveTab('table');
    }
  };

  const handleResetSearch = () => {
    setSearchQuery('');
    setCurrentPage(1);
  };

  const handleSort = (field: TagSortField) => {
    if (sortField === field) {
      setSortDirection((prev) => (prev === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortField(field);
      setSortDirection('asc');
    }
    setCurrentPage(1);
  };

  useArchiveHeader({
    title: 'Tag Film & Serie',
  });

  return {
    queryClient,
    activeTab,
    setActiveTab,
    searchQuery,
    sortField,
    sortDirection,
    currentPage,
    setCurrentPage,
    isLoading,
    isError,
    allTags,
    filteredTags,
    paginatedTags,
    totalPages,
    containerRef,
    handleSaveTagName,
    handleOpenTagReviews,
    handleSearchChange,
    handleResetSearch,
    handleSort,
  };
};
