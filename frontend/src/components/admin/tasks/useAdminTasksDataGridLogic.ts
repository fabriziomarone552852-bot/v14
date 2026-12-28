// src/components/admin/tasks/useAdminTasksDataGridLogic.ts
import { useState, useEffect, useMemo, useCallback } from 'react';
import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  fetchAdminTasksPage,
  updateAdminTask,
  deleteAdminTask,
  bulkDeleteAdminTasks,
  type AdminTaskItem,
  type TaskPriority,
  type AdminTaskSortField,
  type AdminTaskStatusFilter,
} from '@/api/adminTasksApi';
import {
  fetchAdminCategories,
  type AdminCategoryOption,
  type AdminGridDatePreset,
} from '@/api/adminEventsApi';
import { fetchSystemUsers, type SystemUserItem } from '@/api/adminApi';
import { useConfirm } from '@/context/ConfirmContext';
import { useQueryLoadGuard } from '@/hooks/ui/useQueryLoadGuard';
import { extractErrorMessage } from '@/utils/errorUtils';
import {
  formatAdminBulkDeleteMessage,
  formatAdminSingleDeleteLabel,
  sanitizeAdminTaskUpdatePayload,
  summarizeSelectedOtherUsers,
} from '../common/adminGridUtils';
import { useAdminGridDrafts } from '../common/useAdminGridDrafts';
import { useAdminGridSelection } from '../common/useAdminGridSelection';

export type TasksDatePreset = AdminGridDatePreset;
export type TasksSortField = AdminTaskSortField;

const PAGE_LIMIT = 50;

export function useAdminTasksDataGridLogic() {
  const queryClient = useQueryClient();
  const { confirm } = useConfirm();

  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ text: string; type: 'success' | 'error' } | null>(null);

  const [datePreset, setDatePreset] = useState<TasksDatePreset>('all');
  const [startDate, setStartDate] = useState<string>('');
  const [endDate, setEndDate] = useState<string>('');
  const [selectedUserId, setSelectedUserId] = useState<number | 'all'>('all');
  const [selectedCategoryId, setSelectedCategoryId] = useState<number | 'all'>('all');
  const [selectedPriority, setSelectedPriority] = useState<TaskPriority | 'all'>('all');
  const [selectedStatus, setSelectedStatus] = useState<AdminTaskStatusFilter>('all');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [debouncedSearch, setDebouncedSearch] = useState<string>('');
  const [onlyAnomalies, setOnlyAnomalies] = useState<boolean>(false);

  const [sortField, setSortField] = useState<TasksSortField>('data_scadenza');
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('desc');

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedSearch(searchQuery.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [searchQuery]);

  const filterKey = useMemo(
    () => ({
      sort_by: sortField,
      sort_dir: sortDirection,
      date_preset: datePreset,
      start_date: datePreset === 'custom' ? startDate : '',
      end_date: datePreset === 'custom' ? endDate : '',
      user_id: selectedUserId === 'all' ? undefined : selectedUserId,
      category_id: selectedCategoryId === 'all' ? undefined : selectedCategoryId,
      priority: selectedPriority,
      status: selectedStatus,
      only_anomalies: onlyAnomalies,
      q: debouncedSearch,
    }),
    [
      sortField,
      sortDirection,
      datePreset,
      startDate,
      endDate,
      selectedUserId,
      selectedCategoryId,
      selectedPriority,
      selectedStatus,
      onlyAnomalies,
      debouncedSearch,
    ]
  );

  const queryKey = useMemo(() => ['admin', 'tasks', 'page', filterKey] as const, [filterKey]);

  const usersQuery = useQuery<SystemUserItem[]>({
    queryKey: ['admin', 'users'],
    queryFn: ({ signal }) => fetchSystemUsers({ signal }),
    staleTime: 5 * 60 * 1000,
    refetchOnWindowFocus: false,
  });

  const categoriesQuery = useQuery<AdminCategoryOption[]>({
    queryKey: ['admin', 'categories'],
    queryFn: ({ signal }) => fetchAdminCategories({ signal }),
    staleTime: 5 * 60 * 1000,
    refetchOnWindowFocus: false,
  });

  const tasksQuery = useInfiniteQuery({
    queryKey,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      fetchAdminTasksPage(
        {
          limit: PAGE_LIMIT,
          cursor: pageParam,
          sort_by: filterKey.sort_by,
          sort_dir: filterKey.sort_dir,
          date_preset: filterKey.date_preset,
          start_date: filterKey.start_date || undefined,
          end_date: filterKey.end_date || undefined,
          user_id: filterKey.user_id,
          category_id: filterKey.category_id,
          priority: filterKey.priority,
          status: filterKey.status,
          only_anomalies: filterKey.only_anomalies,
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
    isPending: tasksQuery.isPending,
    isFetching: tasksQuery.isFetching,
    isError: tasksQuery.isError && !tasksQuery.data,
    isPaused: tasksQuery.fetchStatus === 'paused',
    refetch: tasksQuery.refetch,
    messages: {
      error: 'Impossibile caricare le attività dal server.',
      paused: 'Connessione in attesa. Premi Riprova per caricare le attività.',
      timeout: 'Il caricamento delle attività sta impiegando più del previsto.',
    },
  });

  const tasks = useMemo(() => {
    const pages = tasksQuery.data?.pages ?? [];
    const seen = new Set<number>();
    const flat: AdminTaskItem[] = [];
    for (const page of pages) {
      for (const item of page.items) {
        if (!seen.has(item.id)) {
          seen.add(item.id);
          flat.push(item);
        }
      }
    }
    return flat;
  }, [tasksQuery.data]);

  const firstPage = tasksQuery.data?.pages[0];
  const hasLoadedStats = Boolean(firstPage);
  const totalTasksCount = firstPage?.total_count ?? 0;
  const filteredSummary = useMemo(
    () => ({
      count: firstPage?.filtered_count ?? 0,
      completedCount: firstPage?.completed_count ?? 0,
      anomaliesCount: firstPage?.anomalies_count ?? 0,
    }),
    [firstPage]
  );

  const loadedIds = useMemo(() => tasks.map((t) => t.id), [tasks]);
  const selection = useAdminGridSelection(loadedIds, JSON.stringify(filterKey));

  const invalidateTasksGrid = useCallback(async () => {
    await queryClient.invalidateQueries({ queryKey: ['admin', 'tasks', 'page'] });
  }, [queryClient]);

  const draftOps = useAdminGridDrafts({
    items: tasks,
    entityLabel: 'Attività',
    entityPlural: 'attività',
    sanitizePayload: sanitizeAdminTaskUpdatePayload,
    saveItem: updateAdminTask,
    onSaved: invalidateTasksGrid,
    setSaving,
    setMessage,
  });

  const handleSort = useCallback(
    (field: TasksSortField) => {
      if (sortField === field) {
        setSortDirection((prev) => (prev === 'asc' ? 'desc' : 'asc'));
      } else {
        setSortField(field);
        setSortDirection('desc');
      }
    },
    [sortField]
  );

  const handleDeleteTask = useCallback(
    (task: AdminTaskItem) => {
      const label = formatAdminSingleDeleteLabel({
        entitySingular: "l'attività",
        id: task.id,
        title: task.titolo,
        username: task.username,
        isTextMasked: task.is_text_masked,
      });
      confirm({
        title: 'Elimina attività',
        message: `Sei sicuro di voler eliminare definitivamente ${label}?`,
        confirmText: 'Elimina',
        isDestructive: true,
        onConfirm: async () => {
          setSaving(true);
          try {
            await deleteAdminTask(task.id);
            draftOps.handleRevertRow(task.id);
            selection.removeFromSelection([task.id]);
            await invalidateTasksGrid();
            setMessage({ type: 'success', text: `Attività #${task.id} eliminata con successo.` });
          } catch (err: unknown) {
            setMessage({
              type: 'error',
              text: extractErrorMessage(err, "Errore durante l'eliminazione dell'attività."),
            });
          } finally {
            setSaving(false);
          }
        },
      });
    },
    [confirm, draftOps, invalidateTasksGrid, selection]
  );

  const handleBulkDeleteSelected = useCallback(() => {
    if (selection.selectedCount === 0) return;
    const idsToDelete = [...selection.selectedIds];
    const { otherUsersCount, otherUsersBreakdown } = summarizeSelectedOtherUsers(tasks, idsToDelete);
    confirm({
      title: `Elimina ${idsToDelete.length} attività selezionate`,
      message: formatAdminBulkDeleteMessage({
        entityPlural: 'attività',
        selectedCount: idsToDelete.length,
        loadedCount: tasks.length,
        filteredCount: filteredSummary.count,
        otherUsersCount,
        otherUsersBreakdown,
      }),
      confirmText: `Elimina (${idsToDelete.length})`,
      isDestructive: true,
      onConfirm: async () => {
        setSaving(true);
        setMessage(null);
        try {
          const res = await bulkDeleteAdminTasks(idsToDelete);
          selection.clearSelection();
          draftOps.clearDraftIds(idsToDelete);
          await invalidateTasksGrid();
          setMessage({ type: 'success', text: `Eliminate ${res.deleted_count} attività selezionate.` });
        } catch (err: unknown) {
          setMessage({
            type: 'error',
            text: extractErrorMessage(err, "Errore durante l'eliminazione multipla delle attività."),
          });
        } finally {
          setSaving(false);
        }
      },
    });
  }, [confirm, draftOps, filteredSummary.count, invalidateTasksGrid, selection, tasks]);

  const loadAllData = useCallback(async () => {
    setMessage(null);
    draftOps.handleRevertAllPending();
    selection.clearSelection();
    await Promise.all([usersQuery.refetch(), categoriesQuery.refetch(), loadGuard.retry()]);
  }, [categoriesQuery, draftOps, loadGuard, selection, usersQuery]);

  return {
    loading: loadGuard.isLoading,
    isRefetching: tasksQuery.isFetching && !tasksQuery.isPending && !tasksQuery.isFetchingNextPage,
    isFetchingNextPage: tasksQuery.isFetchingNextPage,
    hasMore: Boolean(tasksQuery.hasNextPage),
    nextPageError: tasksQuery.isFetchNextPageError
      ? extractErrorMessage(tasksQuery.error, 'Errore caricamento pagina successiva.')
      : null,
    loadGuard,
    saving,
    message,
    users: usersQuery.data ?? [],
    categories: categoriesQuery.data ?? [],
    datePreset,
    setDatePreset,
    startDate,
    setStartDate,
    endDate,
    setEndDate,
    selectedUserId,
    setSelectedUserId,
    selectedCategoryId,
    setSelectedCategoryId,
    selectedPriority,
    setSelectedPriority,
    selectedStatus,
    setSelectedStatus,
    searchQuery,
    setSearchQuery,
    onlyAnomalies,
    setOnlyAnomalies,
    sortField,
    sortDirection,
    handleSort,
    filteredTasks: tasks,
    hasLoadedStats,
    totalTasksCount,
    filteredSummary,
    pendingCount: draftOps.pendingCount,
    hasRowChanges: draftOps.hasRowChanges,
    getEffectiveTask: draftOps.getEffectiveItem,
    handleCellChange: draftOps.handleCellChange,
    handleRevertRow: draftOps.handleRevertRow,
    handleSaveRow: draftOps.handleSaveRow,
    handleSaveAllPending: draftOps.handleSaveAllPending,
    handleRevertAllPending: draftOps.handleRevertAllPending,
    handleDeleteTask,
    handleBulkDeleteSelected,
    loadMoreTasks: () => void tasksQuery.fetchNextPage(),
    loadAllData,
    selection,
  };
}
