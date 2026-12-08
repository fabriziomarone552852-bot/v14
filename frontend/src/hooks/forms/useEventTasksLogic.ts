import { useState, useMemo, useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { useAuth } from '@/context/AuthContext';
import { useTaskMutations } from '@/hooks/mutations/useTaskMutations';
import { useTaskModals } from '@/context/TaskModalContext';
import { buildTaskTree } from '@/utils/taskUtils';
import { getLocalTodayStr } from '@/utils/dateUtils';
import type { CalendarEvent, DbTask, UITask } from '@/types';

const EMPTY_TASKS: DbTask[] = [];

const countSubtasksStats = (nodes: UITask[]): { completed: number; total: number } => {
  return nodes.reduce(
    (acc, node) => {
      const childStats = countSubtasksStats(node.subtasks);
      return {
        completed: acc.completed + (node.done ? 1 : 0) + childStats.completed,
        total: acc.total + 1 + childStats.total,
      };
    },
    { completed: 0, total: 0 }
  );
};

export interface UseEventTasksLogicProps {
  isOpen: boolean;
  selectedEvent: CalendarEvent | null;
}

export const useEventTasksLogic = ({
  isOpen,
  selectedEvent,
}: UseEventTasksLogicProps) => {
  const { user, isAuthenticated } = useAuth();
  const { saveTask, toggleTask, createEventTask } = useTaskMutations(['tasks']);
  const { openTaskDetail, openTaskForm, openEventTaskForm } = useTaskModals();

  const [quickTitle, setQuickTitle] = useState('');
  const [isAdding, setIsAdding] = useState(false);

  useEffect(() => {
    setQuickTitle('');
  }, [isOpen, selectedEvent?.id]);

  const eventId = selectedEvent?.originalId;
  const eventTitle = selectedEvent?.title || 'Evento';
  const eventDate = selectedEvent?.dateStr || getLocalTodayStr();
  const maxSubtaskDepth = user?.max_subtask_depth_user ?? 3;

  const { data: tasks = EMPTY_TASKS } = useQuery<DbTask[]>({
    queryKey: ['tasks'],
    queryFn: async () => {
      const data = await api.get<DbTask[] | { items: DbTask[] }>('/tasks');
      return Array.isArray(data) ? data : (data?.items || []);
    },
    enabled: isAuthenticated && isOpen && eventId !== undefined,
  });

  const rootDbTask = useMemo(
    () => (eventId !== undefined ? tasks.find((t) => t.event_id === eventId) : undefined),
    [tasks, eventId]
  );

  const taskTree = useMemo(() => buildTaskTree(tasks), [tasks]);

  const rootUITask = useMemo(
    () => (rootDbTask ? taskTree.find((t) => t.id === rootDbTask.id) : undefined),
    [taskTree, rootDbTask]
  );

  const subtasks = rootUITask?.subtasks ?? [];

  const stats = useMemo(() => countSubtasksStats(subtasks), [subtasks]);

  const handleQuickAdd = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const trimmed = quickTitle.trim();
    if (!trimmed || eventId === undefined || isAdding) return;

    setQuickTitle('');
    setIsAdding(true);
    try {
      if (rootDbTask) {
        await saveTask({
          titolo: trimmed,
          data_start: getLocalTodayStr(),
          data_scadenza: null,
          priorita: 'Media',
          parent_id: rootDbTask.id,
        });
      } else {
        await createEventTask({
          eventId,
          eventTitle,
          eventDate,
          task: {
            titolo: trimmed,
            priorita: 'Media',
          },
        });
      }
    } finally {
      setIsAdding(false);
    }
  };

  const handleToggleTask = (taskId: number, isCurrentlyDone: boolean) => {
    toggleTask({ id: taskId, isDone: !isCurrentlyDone });
  };

  const handleSelectTask = (task: UITask) => {
    openTaskDetail(task);
  };

  const handleOpenRootTaskDetail = () => {
    if (!rootUITask) return;
    openTaskDetail(rootUITask);
  };

  const handleOpenDetailedForm = () => {
    if (eventId === undefined) return;
    if (rootDbTask) {
      openTaskForm(null, rootDbTask.id);
    } else {
      openEventTaskForm({ eventId, eventTitle, eventDate });
    }
  };

  const handleAddNestedSubtask = (parentId: number) => {
    openTaskForm(null, parentId);
  };

  return {
    quickTitle,
    setQuickTitle,
    isAdding,
    rootUITask,
    subtasks,
    stats,
    maxSubtaskDepth,
    childMaxDepth: Math.max(1, maxSubtaskDepth - 1),
    canAddTasks: maxSubtaskDepth >= 2 && eventId !== undefined,
    handleQuickAdd,
    handleToggleTask,
    handleSelectTask,
    handleOpenRootTaskDetail,
    handleOpenDetailedForm,
    handleAddNestedSubtask,
  };
};

export default useEventTasksLogic;
