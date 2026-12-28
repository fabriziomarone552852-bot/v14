// src/components/admin/events/useAdminEventsDataGridLogic.ts
import { useState, useEffect, useMemo, useCallback } from 'react';
import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  fetchAdminEventsPage,
  updateAdminEvent,
  deleteAdminEvent,
  bulkDeleteAdminEvents,
  fetchAdminCategories,
  type AdminEventItem,
  type AdminCategoryOption,
  type AdminEventSortField,
  type AdminGridDatePreset,
  type AdminEventTimeFilter,
} from '@/api/adminEventsApi';
import { fetchSystemUsers, type SystemUserItem } from '@/api/adminApi';
import { useConfirm } from '@/context/ConfirmContext';
import { useQueryLoadGuard } from '@/hooks/ui/useQueryLoadGuard';
import { extractErrorMessage } from '@/utils/errorUtils';
import {
  formatAdminBulkDeleteMessage,
  formatAdminLinkedTasksWarning,
  formatAdminSingleDeleteLabel,
  sanitizeAdminEventUpdatePayload,
  summarizeSelectedOtherUsers,
} from '../common/adminGridUtils';
import { useAdminGridDrafts } from '../common/useAdminGridDrafts';
import { useAdminGridSelection } from '../common/useAdminGridSelection';

export type EventsDatePreset = AdminGridDatePreset;
export type EventsSortField = AdminEventSortField;

const PAGE_LIMIT = 50;

export function useAdminEventsDataGridLogic() {
  const queryClient = useQueryClient();
  const { confirm } = useConfirm();

  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ text: string; type: 'success' | 'error' } | null>(null);

  const [datePreset, setDatePreset] = useState<EventsDatePreset>('all');
  const [startDate, setStartDate] = useState<string>('');
  const [endDate, setEndDate] = useState<string>('');
  const [selectedUserId, setSelectedUserId] = useState<number | 'all'>('all');
  const [selectedCategoryId, setSelectedCategoryId] = useState<number | 'all'>('all');
  const [timeFilter, setTimeFilter] = useState<AdminEventTimeFilter>('all');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [debouncedSearch, setDebouncedSearch] = useState<string>('');
  const [onlyAnomalies, setOnlyAnomalies] = useState<boolean>(false);

  const [sortField, setSortField] = useState<EventsSortField>('data_inizio');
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
      time_filter: timeFilter,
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
      timeFilter,
      onlyAnomalies,
      debouncedSearch,
    ]
  );

  const queryKey = useMemo(() => ['admin', 'events', 'page', filterKey] as const, [filterKey]);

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

  const eventsQuery = useInfiniteQuery({
    queryKey,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      fetchAdminEventsPage(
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
          time_filter: filterKey.time_filter,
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
    isPending: eventsQuery.isPending,
    isFetching: eventsQuery.isFetching,
    isError: eventsQuery.isError && !eventsQuery.data,
    isPaused: eventsQuery.fetchStatus === 'paused',
    refetch: eventsQuery.refetch,
    messages: {
      error: 'Impossibile caricare gli impegni dal server.',
      paused: 'Connessione in attesa. Premi Riprova per caricare gli impegni.',
      timeout: 'Il caricamento degli impegni sta impiegando più del previsto.',
    },
  });

  const events = useMemo(() => {
    const pages = eventsQuery.data?.pages ?? [];
    const seen = new Set<number>();
    const flat: AdminEventItem[] = [];
    for (const page of pages) {
      for (const item of page.items) {
        if (!seen.has(item.id)) {
          seen.add(item.id);
          flat.push(item);
        }
      }
    }
    return flat;
  }, [eventsQuery.data]);

  const firstPage = eventsQuery.data?.pages[0];
  const hasLoadedStats = Boolean(firstPage);
  const totalEventsCount = firstPage?.total_count ?? 0;
  const filteredSummary = useMemo(
    () => ({
      count: firstPage?.filtered_count ?? 0,
      anomaliesCount: firstPage?.anomalies_count ?? 0,
    }),
    [firstPage]
  );

  const loadedIds = useMemo(() => events.map((ev) => ev.id), [events]);
  const selection = useAdminGridSelection(loadedIds, JSON.stringify(filterKey));

  const invalidateEventsGrid = useCallback(async () => {
    await queryClient.invalidateQueries({ queryKey: ['admin', 'events', 'page'] });
  }, [queryClient]);

  const draftOps = useAdminGridDrafts({
    items: events,
    entityLabel: 'Impegno',
    entityPlural: 'impegni',
    sanitizePayload: sanitizeAdminEventUpdatePayload,
    saveItem: updateAdminEvent,
    onSaved: invalidateEventsGrid,
    setSaving,
    setMessage,
  });

  const handleSort = useCallback(
    (field: EventsSortField) => {
      if (sortField === field) {
        setSortDirection((prev) => (prev === 'asc' ? 'desc' : 'asc'));
      } else {
        setSortField(field);
        setSortDirection('desc');
      }
    },
    [sortField]
  );

  const handleDeleteEvent = useCallback(
    (event: AdminEventItem) => {
      const label = formatAdminSingleDeleteLabel({
        entitySingular: "l'impegno",
        id: event.id,
        title: event.titolo,
        username: event.username,
        isTextMasked: event.is_text_masked,
      });
      const linkedWarning = formatAdminLinkedTasksWarning(event.linked_tasks_count);
      const confirmMsg = linkedWarning
        ? `Sei sicuro di voler eliminare definitivamente ${label}? ${linkedWarning}`
        : `Sei sicuro di voler eliminare definitivamente ${label}?`;
      confirm({
        title: 'Elimina impegno',
        message: confirmMsg,
        confirmText: 'Elimina',
        isDestructive: true,
        onConfirm: async () => {
          setSaving(true);
          try {
            await deleteAdminEvent(event.id);
            draftOps.handleRevertRow(event.id);
            selection.removeFromSelection([event.id]);
            await invalidateEventsGrid();
            setMessage({ type: 'success', text: `Impegno #${event.id} eliminato con successo.` });
          } catch (err: unknown) {
            setMessage({
              type: 'error',
              text: extractErrorMessage(err, "Errore durante l'eliminazione dell'impegno."),
            });
          } finally {
            setSaving(false);
          }
        },
      });
    },
    [confirm, draftOps, invalidateEventsGrid, selection]
  );

  const handleBulkDeleteSelected = useCallback(() => {
    if (selection.selectedCount === 0) return;
    const idsToDelete = [...selection.selectedIds];
    const selectedSet = new Set(idsToDelete);
    const linkedTasksCount = events.reduce(
      (sum, ev) => (selectedSet.has(ev.id) ? sum + (ev.linked_tasks_count ?? 0) : sum),
      0
    );
    const { otherUsersCount, otherUsersBreakdown } = summarizeSelectedOtherUsers(events, idsToDelete);
    confirm({
      title: `Elimina ${idsToDelete.length} impegni selezionati`,
      message: formatAdminBulkDeleteMessage({
        entityPlural: 'impegni',
        selectedCount: idsToDelete.length,
        loadedCount: events.length,
        filteredCount: filteredSummary.count,
        otherUsersCount,
        otherUsersBreakdown,
        linkedTasksCount,
      }),
      confirmText: `Elimina (${idsToDelete.length})`,
      isDestructive: true,
      onConfirm: async () => {
        setSaving(true);
        setMessage(null);
        try {
          const res = await bulkDeleteAdminEvents(idsToDelete);
          selection.clearSelection();
          draftOps.clearDraftIds(idsToDelete);
          await invalidateEventsGrid();
          setMessage({ type: 'success', text: `Eliminati ${res.deleted_count} impegni selezionati.` });
        } catch (err: unknown) {
          setMessage({
            type: 'error',
            text: extractErrorMessage(err, "Errore durante l'eliminazione multipla degli impegni."),
          });
        } finally {
          setSaving(false);
        }
      },
    });
  }, [confirm, draftOps, events, filteredSummary.count, invalidateEventsGrid, selection]);

  const loadAllData = useCallback(async () => {
    setMessage(null);
    draftOps.handleRevertAllPending();
    selection.clearSelection();
    await Promise.all([usersQuery.refetch(), categoriesQuery.refetch(), loadGuard.retry()]);
  }, [categoriesQuery, draftOps, loadGuard, selection, usersQuery]);

  return {
    loading: loadGuard.isLoading,
    isRefetching: eventsQuery.isFetching && !eventsQuery.isPending && !eventsQuery.isFetchingNextPage,
    isFetchingNextPage: eventsQuery.isFetchingNextPage,
    hasMore: Boolean(eventsQuery.hasNextPage),
    nextPageError: eventsQuery.isFetchNextPageError
      ? extractErrorMessage(eventsQuery.error, 'Errore caricamento pagina successiva.')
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
    timeFilter,
    setTimeFilter,
    searchQuery,
    setSearchQuery,
    onlyAnomalies,
    setOnlyAnomalies,
    sortField,
    sortDirection,
    handleSort,
    filteredEvents: events,
    hasLoadedStats,
    totalEventsCount,
    filteredSummary,
    pendingCount: draftOps.pendingCount,
    hasRowChanges: draftOps.hasRowChanges,
    getEffectiveEvent: draftOps.getEffectiveItem,
    handleCellChange: draftOps.handleCellChange,
    handleRevertRow: draftOps.handleRevertRow,
    handleSaveRow: draftOps.handleSaveRow,
    handleSaveAllPending: draftOps.handleSaveAllPending,
    handleRevertAllPending: draftOps.handleRevertAllPending,
    handleDeleteEvent,
    handleBulkDeleteSelected,
    loadMoreEvents: () => void eventsQuery.fetchNextPage(),
    loadAllData,
    selection,
  };
}
