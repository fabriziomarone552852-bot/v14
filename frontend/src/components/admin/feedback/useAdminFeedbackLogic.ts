// src/components/admin/feedback/useAdminFeedbackLogic.ts
import { useState, useEffect, useCallback, useMemo } from 'react';
import { useInfiniteQuery, useQueryClient } from '@tanstack/react-query';
import {
  fetchFeedbackReportsPage,
  updateFeedbackReport,
  deleteFeedbackReport,
} from '@/api/feedbackApi';
import type { FeedbackReport, FeedbackStatus } from '@/types/feedback';
import { useConfirm } from '@/context/ConfirmContext';
import { useQueryLoadGuard } from '@/hooks/ui/useQueryLoadGuard';
import { extractErrorMessage } from '@/utils/errorUtils';

const PAGE_LIMIT = 30;

export function useAdminFeedbackLogic() {
  const queryClient = useQueryClient();
  const { confirm } = useConfirm();

  const [actionError, setActionError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [severityFilter, setSeverityFilter] = useState<string>('all');
  const [typeFilter, setTypeFilter] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');

  const [selectedReport, setSelectedReport] = useState<FeedbackReport | null>(null);
  const [isUpdating, setIsUpdating] = useState(false);
  const [updateSuccessMsg, setUpdateSuccessMsg] = useState<string | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedSearch(searchQuery.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [searchQuery]);

  const filterKey = useMemo(
    () => ({
      status: statusFilter,
      severity: severityFilter,
      type: typeFilter,
      q: debouncedSearch,
    }),
    [statusFilter, severityFilter, typeFilter, debouncedSearch]
  );

  const queryKey = useMemo(() => ['admin', 'feedback', 'page', filterKey] as const, [filterKey]);

  const feedbackQuery = useInfiniteQuery({
    queryKey,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      fetchFeedbackReportsPage(
        {
          limit: PAGE_LIMIT,
          cursor: pageParam,
          status: filterKey.status,
          severity: filterKey.severity,
          type: filterKey.type,
          q: filterKey.q || undefined,
        },
        signal
      ),
    getNextPageParam: (lastPage) => (lastPage.has_more ? lastPage.next_cursor : undefined),
    staleTime: 2 * 60 * 1000,
    refetchOnWindowFocus: false,
  });

  const loadGuard = useQueryLoadGuard({
    enabled: true,
    queryKey,
    isPending: feedbackQuery.isPending,
    isFetching: feedbackQuery.isFetching,
    isError: feedbackQuery.isError && !feedbackQuery.data,
    isPaused: feedbackQuery.fetchStatus === 'paused',
    refetch: feedbackQuery.refetch,
    messages: {
      error: 'Impossibile caricare le segnalazioni dal server.',
      paused: 'Connessione in attesa. Premi Riprova per ricaricare le segnalazioni.',
      timeout: 'Il caricamento delle segnalazioni sta impiegando più del previsto.',
    },
  });

  const reports = useMemo(() => {
    const pages = feedbackQuery.data?.pages ?? [];
    const seen = new Set<number>();
    const flat: FeedbackReport[] = [];
    for (const page of pages) {
      for (const item of page.items) {
        if (!seen.has(item.id)) {
          seen.add(item.id);
          flat.push(item);
        }
      }
    }
    return flat;
  }, [feedbackQuery.data]);

  const firstPage = feedbackQuery.data?.pages[0];
  const hasLoadedStats = Boolean(firstPage);
  const stats = useMemo(
    () => ({
      total: firstPage?.stats.total ?? 0,
      newCount: firstPage?.stats.new_count ?? 0,
      inProgressCount: firstPage?.stats.in_progress_count ?? 0,
      resolvedCount: firstPage?.stats.resolved_count ?? 0,
      criticalCount: firstPage?.stats.critical_count ?? 0,
    }),
    [firstPage]
  );

  const filteredCount = firstPage?.filtered_count ?? 0;
  const totalCount = firstPage?.total_count ?? 0;

  const invalidateFeedback = useCallback(async () => {
    await queryClient.invalidateQueries({ queryKey: ['admin', 'feedback', 'page'] });
  }, [queryClient]);

  const loadReports = useCallback(async () => {
    setActionError(null);
    await loadGuard.retry();
  }, [loadGuard]);

  const handleOpenDetail = useCallback((report: FeedbackReport) => {
    setSelectedReport(report);
    setUpdateSuccessMsg(null);
  }, []);

  const handleCloseDetail = useCallback(() => {
    setSelectedReport(null);
    setUpdateSuccessMsg(null);
  }, []);

  const handleSaveReportChanges = useCallback(
    async (newStatus: FeedbackStatus, newAdminNotes: string) => {
      if (!selectedReport) return;
      setIsUpdating(true);
      setUpdateSuccessMsg(null);
      setActionError(null);
      try {
        const updated = await updateFeedbackReport(selectedReport.id, {
          status: newStatus,
          admin_notes: newAdminNotes.trim() || null,
        });
        setSelectedReport(updated);
        await invalidateFeedback();
        setUpdateSuccessMsg('Modifiche salvate con successo.');
      } catch (err: unknown) {
        setActionError(extractErrorMessage(err, 'Errore durante il salvataggio.'));
      } finally {
        setIsUpdating(false);
      }
    },
    [invalidateFeedback, selectedReport]
  );

  const handleDeleteReport = useCallback(() => {
    if (!selectedReport) return;
    const targetId = selectedReport.id;
    confirm({
      title: 'Elimina segnalazione',
      message: `Sei sicuro di voler eliminare definitivamente la segnalazione #${targetId}?`,
      confirmText: 'Elimina',
      isDestructive: true,
      onConfirm: async () => {
        setIsDeleting(true);
        setActionError(null);
        try {
          await deleteFeedbackReport(targetId);
          setSelectedReport(null);
          await invalidateFeedback();
        } catch (err: unknown) {
          setActionError(extractErrorMessage(err, "Errore durante l'eliminazione."));
        } finally {
          setIsDeleting(false);
        }
      },
    });
  }, [confirm, invalidateFeedback, selectedReport]);

  return {
    reports,
    filteredReports: reports,
    loading: loadGuard.isLoading,
    isRefetching:
      feedbackQuery.isFetching && !feedbackQuery.isPending && !feedbackQuery.isFetchingNextPage,
    isFetchingNextPage: feedbackQuery.isFetchingNextPage,
    hasMore: Boolean(feedbackQuery.hasNextPage),
    nextPageError: feedbackQuery.isFetchNextPageError
      ? extractErrorMessage(feedbackQuery.error, 'Errore nel caricamento delle segnalazioni successive.')
      : null,
    loadGuard,
    error: actionError,
    hasLoadedStats,
    stats,
    filteredCount,
    totalCount,
    statusFilter,
    setStatusFilter,
    severityFilter,
    setSeverityFilter,
    typeFilter,
    setTypeFilter,
    searchQuery,
    setSearchQuery,
    selectedReport,
    isUpdating,
    isDeleting,
    updateSuccessMsg,
    loadReports,
    loadMoreReports: () => void feedbackQuery.fetchNextPage(),
    handleOpenDetail,
    handleCloseDetail,
    handleSaveReportChanges,
    handleDeleteReport,
  };
}
