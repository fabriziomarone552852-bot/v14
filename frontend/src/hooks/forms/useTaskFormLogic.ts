// src/hooks/forms/useTaskFormLogic.ts
import { useState, useEffect, useMemo, useRef } from 'react';
import type { Category, DbTask, InitialEventTaskContext, ReminderRule, TaskSummary } from '@/types';
import { normalizeReminderList } from '@/utils/reminderUtils';
import { getLocalTodayStr } from '@/utils/dateUtils';
import { useCategories } from '@/hooks/useCategories';
import { useTaskMutations } from '@/hooks/mutations/useTaskMutations';
import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { useConfirm } from '@/context/ConfirmContext';
import { useAuth } from '@/context/AuthContext';
import {
  type SubtaskTemplateNode,
  countSubtreeNodes,
  getSubtreeMaxDepth,
} from '@/utils/taskDuplicateUtils';

const EMPTY_CATEGORIES: Category[] = [];
const EMPTY_TASKS: DbTask[] = [];

export interface TaskFormState {
  titolo: string;
  descrizione: string;
  data_start: string;
  data_scadenza: string;
  priorita: 'Alta' | 'Media' | 'Bassa';
  category: string;
  luogo: string;
  parent_id: string;
  reminders: ReminderRule[];
}

export interface UseTaskFormLogicProps {
  isOpen: boolean;
  onClose: () => void;
  taskToEdit?: TaskSummary | null;
  taskToDuplicate?: TaskSummary | null;
  subtasksToClone?: SubtaskTemplateNode[];
  initialParentId?: number | null;
  initialDate?: string | null;
  initialEventContext?: InitialEventTaskContext | null;
  onTaskSaved?: (savedTask?: DbTask) => void;
}

export const useTaskFormLogic = ({
  isOpen,
  onClose,
  taskToEdit,
  taskToDuplicate,
  subtasksToClone,
  initialParentId,
  initialDate,
  initialEventContext,
  onTaskSaved,
}: UseTaskFormLogicProps) => {
  const { data: dbCategories = EMPTY_CATEGORIES } = useCategories(isOpen);
  const { saveTask, cloneSubtasksTree, createEventTask } = useTaskMutations(['tasks']);
  const { confirm } = useConfirm();
  const { user, isAuthenticated } = useAuth();
  const maxDepth = user?.max_subtask_depth_user ?? 3;
  const dbCategoriesRef = useRef<Category[]>(dbCategories);
  dbCategoriesRef.current = dbCategories;

  const [newTaskForm, setNewTaskForm] = useState<TaskFormState>({
    titolo: '',
    descrizione: '',
    data_start: getLocalTodayStr(),
    data_scadenza: '',
    priorita: 'Bassa',
    category: '',
    luogo: '',
    parent_id: '',
    reminders: [],
  });

  const [pendingSubtasksToClone, setPendingSubtasksToClone] = useState<SubtaskTemplateNode[]>([]);
  const [isDatePickerOpen, setIsDatePickerOpen] = useState(false);
  const [isStartDatePickerOpen, setIsStartDatePickerOpen] = useState(false);
  const [isSubtaskPanelOpen, setIsSubtaskPanelOpen] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const initializedCreateRef = useRef(false);

  const { data: tasks = EMPTY_TASKS } = useQuery<DbTask[]>({
    queryKey: ['tasks'],
    queryFn: async () => {
      const data = await api.get<DbTask[] | { items: DbTask[] }>('/tasks');
      return Array.isArray(data) ? data : (data?.items || []);
    },
    enabled: isAuthenticated && isOpen,
  });

  const pendingSubtaskCount = useMemo(
    () => countSubtreeNodes(pendingSubtasksToClone),
    [pendingSubtasksToClone]
  );

  const subtreeExtraDepth = useMemo(
    () => getSubtreeMaxDepth(pendingSubtasksToClone),
    [pendingSubtasksToClone]
  );

  const effectiveMaxDepth = Math.max(1, maxDepth - subtreeExtraDepth);

  useEffect(() => {
    if (!isOpen) {
      initializedCreateRef.current = false;
      setPendingSubtasksToClone((prev) => (prev.length === 0 ? prev : []));
      setIsDatePickerOpen(false);
      setIsStartDatePickerOpen(false);
      return;
    }

    if (taskToEdit) {
      const rawTask = tasks.find((t) => t.id === taskToEdit.id);
      const extractDateOnly = (d?: string | null): string =>
        d && /^\d{4}-\d{2}-\d{2}/.test(d) ? d.split('T')[0].split(' ')[0] : '';

      setNewTaskForm({
        titolo: taskToEdit.title || '',
        descrizione: taskToEdit.description || '',
        data_start:
          extractDateOnly(rawTask?.data_start) ||
          extractDateOnly(taskToEdit.dateStr) ||
          getLocalTodayStr(),
        data_scadenza:
          extractDateOnly(rawTask?.data_scadenza) ||
          extractDateOnly(taskToEdit.deadline) ||
          '',
        priorita: taskToEdit.priority || 'Bassa',
        category: taskToEdit.category || '',
        luogo: taskToEdit.location || '',
        parent_id: taskToEdit.parent_id ? String(taskToEdit.parent_id) : '',
        reminders: normalizeReminderList(rawTask?.reminders ?? taskToEdit.reminders, 'task'),
      });
      setIsSubtaskPanelOpen(!!taskToEdit.parent_id);
      setPendingSubtasksToClone((prev) => (prev.length === 0 ? prev : []));
    } else if (!initializedCreateRef.current) {
      initializedCreateRef.current = true;
      if (taskToDuplicate) {
        const hasGenericoCategory = dbCategoriesRef.current.some(
          (c) => c.category_name === 'Generico'
        );
        const resolvedCategory =
          taskToDuplicate.category === 'Generico' && !hasGenericoCategory
            ? ''
            : taskToDuplicate.category || '';

        setNewTaskForm({
          titolo: taskToDuplicate.title || '',
          descrizione: taskToDuplicate.description || '',
          data_start: getLocalTodayStr(),
          data_scadenza: '',
          priorita: taskToDuplicate.priority || 'Bassa',
          category: resolvedCategory,
          luogo: taskToDuplicate.location || '',
          parent_id: '',
          reminders: [],
        });
        setIsSubtaskPanelOpen(false);
        setPendingSubtasksToClone(subtasksToClone ?? []);
      } else {
        const defaultDate = initialDate || getLocalTodayStr();
        setNewTaskForm({
          titolo: '',
          descrizione: '',
          data_start: defaultDate,
          data_scadenza: initialDate || '',
          priorita: 'Bassa',
          category: '',
          luogo: '',
          parent_id: initialParentId ? String(initialParentId) : '',
          reminders: [],
        });
        setIsSubtaskPanelOpen(!!initialParentId);
        setPendingSubtasksToClone((prev) => (prev.length === 0 ? prev : []));
      }
    }
  }, [
    isOpen,
    taskToEdit,
    taskToDuplicate,
    subtasksToClone,
    initialParentId,
    initialDate,
    tasks,
  ]);

  const clearPendingSubtasks = () => {
    setPendingSubtasksToClone([]);
  };

  const handleSalvaNuovaTask = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);

    if (newTaskForm.data_scadenza && newTaskForm.data_start) {
      const startDate = new Date(newTaskForm.data_start);
      const endDate = new Date(newTaskForm.data_scadenza);

      if (endDate < startDate) {
        setIsSaving(false);
        confirm({
          title: 'Data non valida',
          message:
            'La data di scadenza non può essere precedente alla data di inizio del task.',
          confirmText: 'Ho capito',
          isDestructive: false,
          onConfirm: () => {},
        });
        return;
      }
    }

    try {
      const categoriaScelta = dbCategories.find(
        (c) => c.category_name === newTaskForm.category
      );
      const categoryId = categoriaScelta ? Number(categoriaScelta.id) : undefined;

      const normalizedReminders = newTaskForm.data_scadenza
        ? normalizeReminderList(newTaskForm.reminders, 'task')
        : [];

      const pacchettoPerIlServer: Partial<DbTask> = {
        titolo: newTaskForm.titolo,
        descrizione: newTaskForm.descrizione || null,
        data_start: newTaskForm.data_start,
        data_scadenza: newTaskForm.data_scadenza || null,
        priorita: newTaskForm.priorita,
        user_category_id: categoryId,
        luogo: newTaskForm.luogo || null,
        parent_id: newTaskForm.parent_id ? Number(newTaskForm.parent_id) : null,
        reminders: normalizedReminders.length > 0 ? normalizedReminders : null,
      };

      let savedTask: DbTask | undefined;

      if (taskToEdit) {
        savedTask = await saveTask({
          ...pacchettoPerIlServer,
          id: taskToEdit?.id,
        });
      } else if (initialEventContext) {
        const res = await createEventTask({
          eventId: initialEventContext.eventId,
          eventTitle: initialEventContext.eventTitle,
          eventDate: initialEventContext.eventDate,
          task: {
            titolo: newTaskForm.titolo,
            descrizione: newTaskForm.descrizione || null,
            data_start: newTaskForm.data_start,
            data_scadenza: newTaskForm.data_scadenza || null,
            priorita: newTaskForm.priorita,
            user_category_id: categoryId,
            luogo: newTaskForm.luogo || null,
            reminders: normalizedReminders.length > 0 ? normalizedReminders : null,
          },
        });
        savedTask = res?.created_task;
      } else {
        savedTask = await saveTask(pacchettoPerIlServer);

        if (savedTask && pendingSubtasksToClone.length > 0) {
          await cloneSubtasksTree(
            savedTask.id,
            pendingSubtasksToClone,
            newTaskForm.data_start || getLocalTodayStr()
          );
        }
      }

      if (onTaskSaved && savedTask) {
        onTaskSaved(savedTask);
      }

      onClose();
    } catch {
      confirm({
        title: 'Attenzione',
        message: 'Si è verificato un errore durante il salvataggio.',
        confirmText: 'Ho capito',
        isDestructive: false,
        onConfirm: () => {},
      });
    } finally {
      setIsSaving(false);
    }
  };

  return {
    newTaskForm,
    setNewTaskForm,
    dbCategories,
    tasks,
    maxDepth,
    effectiveMaxDepth,
    subtreeExtraDepth,
    pendingSubtasksToClone,
    pendingSubtaskCount,
    clearPendingSubtasks,
    isDatePickerOpen,
    setIsDatePickerOpen,
    isStartDatePickerOpen,
    setIsStartDatePickerOpen,
    isSubtaskPanelOpen,
    setIsSubtaskPanelOpen,
    isEventLinkedCreation: Boolean(initialEventContext && !taskToEdit),
    isSaving,
    handleSalvaNuovaTask,
    isConfirmDisabled: !newTaskForm.titolo.trim(),
    confirm,
  };
};

export default useTaskFormLogic;
