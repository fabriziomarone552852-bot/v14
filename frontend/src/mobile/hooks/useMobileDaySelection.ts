// src/mobile/hooks/useMobileDaySelection.ts
import { useEffect, useCallback, useMemo } from 'react';
import { useConfirm } from '@/context/ConfirmContext';
import { useMobileSelection } from '../context/MobileSelectionContext';
import type { CalendarEvent, UITask } from '@/types';
import type { RoutineItem } from '@/components/day/RoutineColumn';

export interface UseMobileDaySelectionProps {
  mappedEvents: CalendarEvent[];
  sortedTasks: UITask[];
  mappedRoutines: RoutineItem[];
  deleteEvent: (id: string | number) => void | Promise<void>;
  deleteTask: (id: number) => void;
  deleteHabit: (id: number) => void | Promise<unknown>;
}

export function useMobileDaySelection({
  mappedEvents,
  sortedTasks,
  mappedRoutines,
  deleteEvent,
  deleteTask,
  deleteHabit,
}: UseMobileDaySelectionProps) {
  const { confirm } = useConfirm();
  const {
    state: selectionState,
    isSelectionActive,
    startSelection,
    toggleItem,
    clearSelection,
    updateAllIds,
  } = useMobileSelection();

  const isEventsSelection = isSelectionActive && selectionState.activeSection === 'day-events';
  const isTasksSelection = isSelectionActive && selectionState.activeSection === 'day-tasks';
  const isRoutinesSelection = isSelectionActive && selectionState.activeSection === 'day-routines';

  const allEventIds = useMemo(() => mappedEvents.map((ev) => Number(ev.id)), [mappedEvents]);
  const allTaskIds = useMemo(() => sortedTasks.map((t) => t.id), [sortedTasks]);
  const allRoutineIds = useMemo(() => mappedRoutines.map((r) => r.id), [mappedRoutines]);

  useEffect(() => {
    if (isEventsSelection) updateAllIds(allEventIds);
    else if (isTasksSelection) updateAllIds(allTaskIds);
    else if (isRoutinesSelection) updateAllIds(allRoutineIds);
  }, [allEventIds, allTaskIds, allRoutineIds, isEventsSelection, isTasksSelection, isRoutinesSelection, updateAllIds]);

  // Utility batch delete: confirm → loop → clearSelection
  const executeBatchDelete = useCallback(
    (
      title: string,
      label: string,
      deleteFn: (id: number) => void | Promise<unknown>,
      ids?: (number | string)[]
    ) => {
      const targetIds = ids && ids.length > 0 ? ids.map(Number) : (selectionState.selectedIds as number[]);
      if (targetIds.length === 0) return;
      confirm({
        title,
        message: `Vuoi eliminare ${targetIds.length} ${label}?`,
        confirmText: 'Elimina',
        isDestructive: true,
        onConfirm: async () => {
          for (const id of targetIds) {
            await deleteFn(id);
          }
          clearSelection();
        },
      });
    },
    [confirm, selectionState.selectedIds, clearSelection]
  );

  const handleDeleteSelectedEvents = useCallback(
    (ids?: (number | string)[]) => executeBatchDelete('Elimina Eventi', 'eventi selezionati', deleteEvent, ids),
    [executeBatchDelete, deleteEvent]
  );
  const handleDeleteSelectedTasks = useCallback(
    (ids?: (number | string)[]) => executeBatchDelete('Elimina Task', 'task selezionate', deleteTask, ids),
    [executeBatchDelete, deleteTask]
  );
  const handleDeleteSelectedRoutines = useCallback(
    (ids?: (number | string)[]) => executeBatchDelete('Elimina Routine', 'routine selezionate', deleteHabit, ids),
    [executeBatchDelete, deleteHabit]
  );


  const handleToggleSelectEvent = useCallback(
    (id: number) => {
      if (isEventsSelection) toggleItem(id);
      else startSelection('day-events', id, allEventIds, handleDeleteSelectedEvents);
    },
    [isEventsSelection, toggleItem, startSelection, allEventIds, handleDeleteSelectedEvents]
  );

  const handleToggleSelectTask = useCallback(
    (id: number) => {
      if (isTasksSelection) toggleItem(id);
      else startSelection('day-tasks', id, allTaskIds, handleDeleteSelectedTasks);
    },
    [isTasksSelection, toggleItem, startSelection, allTaskIds, handleDeleteSelectedTasks]
  );

  const handleToggleSelectRoutine = useCallback(
    (id: number) => {
      if (isRoutinesSelection) toggleItem(id);
      else startSelection('day-routines', id, allRoutineIds, handleDeleteSelectedRoutines);
    },
    [isRoutinesSelection, toggleItem, startSelection, allRoutineIds, handleDeleteSelectedRoutines]
  );


  return {
    selectionState,
    isEventsSelection,
    isTasksSelection,
    isRoutinesSelection,
    handleToggleSelectEvent,
    handleToggleSelectTask,
    handleToggleSelectRoutine,
    clearSelection,
  };
}
