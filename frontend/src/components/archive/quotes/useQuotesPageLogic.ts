// frontend/src/components/archive/quotes/useQuotesPageLogic.ts
import { useMemo, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import {
  usePersonalQuotes,
  useCreatePersonalQuote,
  useUpdatePersonalQuote,
  useDeletePersonalQuote,
} from '@/hooks/usePersonalQuotes';
import { useDynamicPageSize } from '@/hooks/useDynamicPageSize';
import { useModal } from '@/hooks/useModals';
import { useArchiveHeader } from '@/context/ArchiveHeaderContext';
import { useConfirm } from '@/context/ConfirmContext';
import type {
  ArchiveQuoteItem,
  AuthorSortDirection,
  AuthorSortField,
  AuthorSummaryItem,
  PersonalQuote,
  QuoteSourceFilter,
  QuotesArchiveTab,
} from '@/types/quotes';

const getGridColumns = (width: number): number =>
  width >= 1024 ? 3 : width >= 768 ? 2 : 1;

const getTableColumns = (): number => 1;

export const useQuotesPageLogic = () => {
  const { confirm } = useConfirm();
  const queryClient = useQueryClient();
  const [errorToast, setErrorToast] = useState<string | null>(null);

  const { data, isLoading: loading, isError } = usePersonalQuotes();
  const createMutation = useCreatePersonalQuote(setErrorToast);
  const updateMutation = useUpdatePersonalQuote(setErrorToast);
  const deleteMutation = useDeletePersonalQuote(setErrorToast);

  const [activeTab, setActiveTab] = useState<QuotesArchiveTab>('quotes');
  const [keyword, setKeyword] = useState<string>('');
  const [sourceFilter, setSourceFilter] = useState<QuoteSourceFilter>('all');
  const [selectedAuthor, setSelectedAuthor] = useState<string | null>(null);
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [authorSortField, setAuthorSortField] = useState<AuthorSortField>('count');
  const [authorSortDirection, setAuthorSortDirection] = useState<AuthorSortDirection>('desc');

  const filterModal = useModal();
  const formModal = useModal<PersonalQuote>();

  const { containerRef: gridContainerRef, pageSize: gridPageSize } = useDynamicPageSize({
    rowHeight: 185,
    columns: getGridColumns,
    defaultPageSize: 9,
    minItems: 3,
    maxItems: 18,
    measureFirstChild: false,
  });

  const { containerRef: tableContainerRef, pageSize: tablePageSize } = useDynamicPageSize({
    rowHeight: 58,
    columns: getTableColumns,
    defaultPageSize: 10,
    minItems: 5,
    maxItems: 25,
  });

  const baseCount = data?.base_count ?? 0;
  const personalCount = data?.personal_count ?? (data?.items.length ?? 0);

  const allQuoteItems = useMemo<ArchiveQuoteItem[]>(() => {
    const personalItems: ArchiveQuoteItem[] = (data?.items ?? []).map((pq) => ({
      key: `personal-${pq.id}`,
      source: 'personal',
      text: pq.text,
      author: pq.display_author,
      createdAt: pq.created_at,
      personalQuote: pq,
    }));

    const baseItems: ArchiveQuoteItem[] = (data?.base_items ?? []).map((bq) => ({
      key: `base-${bq.ref_id}`,
      source: 'base',
      refId: bq.ref_id,
      text: bq.text,
      author: bq.author,
    }));

    return [...personalItems, ...baseItems];
  }, [data?.items, data?.base_items]);

  const filteredQuotes = useMemo(() => {
    const q = keyword.trim().toLowerCase();
    const authorTarget = selectedAuthor?.trim().toLowerCase() ?? null;

    return allQuoteItems.filter((item) => {
      if (sourceFilter !== 'all' && item.source !== sourceFilter) {
        return false;
      }
      if (authorTarget && item.author.trim().toLowerCase() !== authorTarget) {
        return false;
      }
      if (q) {
        return (
          item.text.toLowerCase().includes(q) ||
          item.author.toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [allQuoteItems, keyword, sourceFilter, selectedAuthor]);

  const authorsList = useMemo<AuthorSummaryItem[]>(() => {
    const q = keyword.trim().toLowerCase();
    const grouped = new Map<string, AuthorSummaryItem>();

    for (const item of allQuoteItems) {
      if (sourceFilter !== 'all' && item.source !== sourceFilter) {
        continue;
      }

      const displayAuthor = item.author.trim() || 'Anonimo';
      const normalizedKey = displayAuthor.toLowerCase();

      let entry = grouped.get(normalizedKey);
      if (!entry) {
        entry = {
          author: displayAuthor,
          totalCount: 0,
          personalCount: 0,
          baseCount: 0,
        };
        grouped.set(normalizedKey, entry);
      }

      entry.totalCount += 1;
      if (item.source === 'personal') {
        entry.personalCount += 1;
      } else {
        entry.baseCount += 1;
      }
    }

    const list = Array.from(grouped.values()).filter((entry) =>
      q ? entry.author.toLowerCase().includes(q) : true
    );

    list.sort((a, b) => {
      const dir = authorSortDirection === 'asc' ? 1 : -1;
      if (authorSortField === 'count') {
        if (a.totalCount !== b.totalCount) {
          return (a.totalCount - b.totalCount) * dir;
        }
        return a.author.localeCompare(b.author, 'it', { sensitivity: 'base' });
      }
      return a.author.localeCompare(b.author, 'it', { sensitivity: 'base' }) * dir;
    });

    return list;
  }, [allQuoteItems, keyword, sourceFilter, authorSortField, authorSortDirection]);

  const quotesTotalCount = filteredQuotes.length;
  const quotesTotalPages = Math.max(1, Math.ceil(quotesTotalCount / gridPageSize));
  const safeQuotesPage = Math.min(currentPage, quotesTotalPages);
  const paginatedQuotes = useMemo(() => {
    const startIdx = (safeQuotesPage - 1) * gridPageSize;
    return filteredQuotes.slice(startIdx, startIdx + gridPageSize);
  }, [filteredQuotes, safeQuotesPage, gridPageSize]);

  const authorsTotalCount = authorsList.length;
  const authorsTotalPages = Math.max(1, Math.ceil(authorsTotalCount / tablePageSize));
  const safeAuthorsPage = Math.min(currentPage, authorsTotalPages);
  const paginatedAuthors = useMemo(() => {
    const startIdx = (safeAuthorsPage - 1) * tablePageSize;
    return authorsList.slice(startIdx, startIdx + tablePageSize);
  }, [authorsList, safeAuthorsPage, tablePageSize]);

  const activeFiltersCount = useMemo(() => {
    let count = 0;
    if (keyword.trim()) count++;
    if (sourceFilter !== 'all') count++;
    if (selectedAuthor) count++;
    return count;
  }, [keyword, sourceFilter, selectedAuthor]);

  const hasActiveFilters = activeFiltersCount > 0;

  const handleResetFilters = () => {
    setKeyword('');
    setSourceFilter('all');
    setSelectedAuthor(null);
    setCurrentPage(1);
  };

  const handleTabChange = (tab: QuotesArchiveTab) => {
    setActiveTab(tab);
    setCurrentPage(1);
  };

  const handleSelectAuthor = (authorName: string) => {
    setSelectedAuthor(authorName);
    setActiveTab('quotes');
    setCurrentPage(1);
  };

  const handleSortAuthors = (field: AuthorSortField) => {
    if (authorSortField === field) {
      setAuthorSortDirection((prev) => (prev === 'asc' ? 'desc' : 'asc'));
    } else {
      setAuthorSortField(field);
      setAuthorSortDirection(field === 'count' ? 'desc' : 'asc');
    }
    setCurrentPage(1);
  };

  const handleOpenNew = () => formModal.open(null);
  const handleOpenEdit = (quote: PersonalQuote) => formModal.open(quote);

  const handleDeleteQuote = (quote: PersonalQuote) => {
    confirm({
      title: 'Elimina Citazione',
      message:
        'Sei sicuro di voler eliminare questa citazione personale? Non apparirà più nel tuo mazzo giornaliero.',
      confirmText: 'Elimina',
      isDestructive: true,
      onConfirm: async () => {
        await deleteMutation.mutateAsync(quote.id);
      },
    });
  };

  const handleSaveQuote = async (payload: {
    id?: number;
    text: string;
    author: string | null;
  }) => {
    setErrorToast(null);
    if (payload.id) {
      await updateMutation.mutateAsync({
        id: payload.id,
        payload: {
          text: payload.text,
          author: payload.author,
        },
      });
    } else {
      await createMutation.mutateAsync({
        text: payload.text,
        author: payload.author,
      });
    }
    formModal.close();
  };

  useArchiveHeader({
    title: 'Citazioni & Autori',
    onOpenSearch: filterModal.open,
    onOpenNew: handleOpenNew,
    activeFiltersCount,
  });

  return {
    loading,
    isError,
    queryClient,
    errorToast,
    clearErrorToast: () => setErrorToast(null),
    activeTab,
    handleTabChange,
    keyword,
    setKeyword: (val: string) => {
      setKeyword(val);
      setCurrentPage(1);
    },
    sourceFilter,
    setSourceFilter: (val: QuoteSourceFilter) => {
      setSourceFilter(val);
      setCurrentPage(1);
    },
    selectedAuthor,
    clearSelectedAuthor: () => {
      setSelectedAuthor(null);
      setCurrentPage(1);
    },
    handleSelectAuthor,
    currentPage: activeTab === 'quotes' ? safeQuotesPage : safeAuthorsPage,
    setCurrentPage,
    filterModal,
    formModal,
    gridContainerRef,
    tableContainerRef,
    paginatedQuotes,
    quotesTotalPages,
    quotesTotalCount,
    paginatedAuthors,
    authorsTotalPages,
    authorsTotalCount,
    authorSortField,
    authorSortDirection,
    handleSortAuthors,
    baseCount,
    personalCount,
    activeFiltersCount,
    hasActiveFilters,
    handleResetFilters,
    handleOpenNew,
    handleOpenEdit,
    handleDeleteQuote,
    handleSaveQuote,
  };
};
