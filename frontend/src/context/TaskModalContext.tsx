// src/context/TaskModalContext.tsx
import React, { createContext, useContext, useState, useCallback, type ReactNode } from 'react';
import { useModal } from '@/hooks/useModals';
import TaskDetailModal from '@/components/shared/tasks/TaskDetailModal';
import TaskNewModal from '@/components/shared/tasks/TaskNewModal';
import MobileTaskDetailModal from '@/mobile/components/modals/MobileTaskDetailModal';
import MobileTaskNewModal from '@/mobile/components/modals/MobileTaskNewModal';
import type { InitialEventTaskContext, TaskSummary } from '@/types';
import type { SubtaskTemplateNode } from '@/utils/taskDuplicateUtils';
import { useTaskMutations } from '@/hooks/mutations/useTaskMutations';
import { useIsMobile } from '@/mobile/hooks/useIsMobile';
import { useAuth } from '@/context/AuthContext';
import { useBackHandler } from '@/utils/backButtonManager';

interface TaskFormModalState {
  taskToEdit?: TaskSummary | null;
  taskToDuplicate?: TaskSummary | null;
  subtasksToClone?: SubtaskTemplateNode[];
  initialParentId?: number | null;
  initialDate?: string | null;
  initialEventContext?: InitialEventTaskContext | null;
}

interface TaskModalContextProps {
  openTaskDetail: (task: TaskSummary) => void;
  closeTaskDetail: () => void;
  openTaskForm: (
    taskToEdit?: TaskSummary | null, 
    initialParentIdOrDate?: number | string | null, 
    initialDate?: string | null
  ) => void;
  openEventTaskForm: (eventContext: InitialEventTaskContext) => void;
  closeTaskForm: () => void;
}

const TaskModalContext = createContext<TaskModalContextProps | undefined>(undefined);

interface TaskModalHostContextType {
  isDetailOpen: boolean;
  detailData: TaskSummary | null | undefined;
  closeDetailAll: () => void;
  toggleTaskFromDetail: (id: number) => void;
  navigateSubtask: (nextTask: TaskSummary) => void;
  openEditFromDetail: () => void;
  duplicateFromDetail: (task: TaskSummary, subtasks: SubtaskTemplateNode[]) => void;
  addSubtaskFromDetail: (parentId: number) => void;
  isFormOpen: boolean;
  formData: TaskFormModalState | null | undefined;
  closeForm: () => void;
}

const TaskModalHostContext = createContext<TaskModalHostContextType | undefined>(undefined);

export const TaskModalProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const detailModal = useModal<TaskSummary>();
  const formModal = useModal<TaskFormModalState>();
  const [taskHistory, setTaskHistory] = useState<TaskSummary[]>([]);
  const isMobile = useIsMobile();

  const { toggleTask } = useTaskMutations(['tasks']);

  const handleCloseDetailAll = useCallback(() => {
    setTaskHistory([]);
    detailModal.close();
  }, [detailModal]);

  const handleNavigateSubtask = useCallback(
    (nextTask: TaskSummary) => {
      if (detailModal.data && detailModal.data.id !== nextTask.id) {
        setTaskHistory((prev) => [...prev, detailModal.data!]);
      }
      detailModal.open(nextTask);
    },
    [detailModal]
  );

  // Ritorna alla task precedente nell'albero sottotask quando si preme Back hardware su mobile
  useBackHandler(
    isMobile && detailModal.isOpen && taskHistory.length > 0,
    () => {
      const previous = taskHistory[taskHistory.length - 1];
      setTaskHistory((prev) => prev.slice(0, -1));
      if (previous) {
        detailModal.open(previous);
      }
      return true;
    },
    10
  );

  // Transizione per aggiungere sottotask
  const handleAddSubtaskTransition = (parentId: number) => {
    setTaskHistory([]);
    detailModal.close();
    formModal.open({ taskToEdit: null, taskToDuplicate: null, subtasksToClone: [], initialParentId: parentId });
  };

  // Transizione per duplicare task (con o senza albero sottotask figlie)
  const handleDuplicateTask = (task: TaskSummary, subtasksToClone: SubtaskTemplateNode[]) => {
    setTaskHistory([]);
    detailModal.close();
    formModal.open({
      taskToEdit: null,
      taskToDuplicate: task,
      subtasksToClone,
      initialParentId: null,
      initialDate: null,
    });
  };

  // Il toggle del dettaglio gestito centralmente
  const handleToggleTask = (id: number) => {
    const currentTask = detailModal.data;
    if (currentTask && currentTask.id === id) {
      const newDoneStatus = !currentTask.done;
      toggleTask({ id, isDone: newDoneStatus });
      detailModal.open({ ...currentTask, done: newDoneStatus });
    }
  };

  return (
    <TaskModalContext.Provider value={{
      openTaskDetail: (task) => {
        setTaskHistory([]);
        detailModal.open(task);
      },
      closeTaskDetail: handleCloseDetailAll,
      openTaskForm: (taskToEdit = null, initialParentIdOrDate = null, initialDate = null) => {
        let parentId: number | null = null;
        let dateVal: string | null = null;

        if (typeof initialParentIdOrDate === 'number') {
          parentId = initialParentIdOrDate;
        } else if (typeof initialParentIdOrDate === 'string' && initialParentIdOrDate.includes('-')) {
          dateVal = initialParentIdOrDate;
        } else if (typeof initialParentIdOrDate === 'string' && initialParentIdOrDate.trim() !== '' && !isNaN(Number(initialParentIdOrDate))) {
          parentId = Number(initialParentIdOrDate);
        }

        if (initialDate) {
          dateVal = initialDate;
        }

        formModal.open({ taskToEdit, initialParentId: parentId, initialDate: dateVal, initialEventContext: null });
      },
      openEventTaskForm: (eventContext) => {
        formModal.open({
          taskToEdit: null,
          taskToDuplicate: null,
          subtasksToClone: [],
          initialParentId: null,
          initialDate: null,
          initialEventContext: eventContext,
        });
      },
      closeTaskForm: formModal.close,
    }}>
      <TaskModalHostContext.Provider
        value={{
          isDetailOpen: detailModal.isOpen,
          detailData: detailModal.data,
          closeDetailAll: handleCloseDetailAll,
          toggleTaskFromDetail: handleToggleTask,
          navigateSubtask: handleNavigateSubtask,
          openEditFromDetail: () => {
            formModal.open({ taskToEdit: detailModal.data, taskToDuplicate: null, subtasksToClone: [], initialParentId: null });
            handleCloseDetailAll();
          },
          duplicateFromDetail: handleDuplicateTask,
          addSubtaskFromDetail: handleAddSubtaskTransition,
          isFormOpen: formModal.isOpen,
          formData: formModal.data,
          closeForm: formModal.close,
        }}
      >
        {children}
      </TaskModalHostContext.Provider>
    </TaskModalContext.Provider>
  );
};

export const TaskModalsHost: React.FC = () => {
  const host = useContext(TaskModalHostContext);
  const isMobile = useIsMobile();
  const { isAuthenticated } = useAuth();

  if (!host || !isAuthenticated) return null;

  return isMobile ? (
    <>
      <MobileTaskDetailModal
        isOpen={host.isDetailOpen}
        onClose={host.closeDetailAll}
        selectedTask={host.detailData ?? null}
        onToggleTask={host.toggleTaskFromDetail}
        onSelectTask={host.navigateSubtask}
        tasks={[]}
        onEditClick={host.openEditFromDetail}
        onDuplicateClick={host.duplicateFromDetail}
        onAddSubtask={host.addSubtaskFromDetail}
      />

      <MobileTaskNewModal
        isOpen={host.isFormOpen}
        onClose={host.closeForm}
        taskToEdit={host.formData?.taskToEdit}
        taskToDuplicate={host.formData?.taskToDuplicate}
        subtasksToClone={host.formData?.subtasksToClone}
        initialParentId={host.formData?.initialParentId}
        initialDate={host.formData?.initialDate}
        initialEventContext={host.formData?.initialEventContext}
      />
    </>
  ) : (
    <>
      <TaskDetailModal
        isOpen={host.isDetailOpen}
        onClose={host.closeDetailAll}
        selectedTask={host.detailData ?? null}
        onToggleTask={host.toggleTaskFromDetail}
        onSelectTask={host.navigateSubtask}
        tasks={[]}
        onEditClick={host.openEditFromDetail}
        onDuplicateClick={host.duplicateFromDetail}
        onAddSubtask={host.addSubtaskFromDetail}
      />

      <TaskNewModal
        isOpen={host.isFormOpen}
        onClose={host.closeForm}
        taskToEdit={host.formData?.taskToEdit}
        taskToDuplicate={host.formData?.taskToDuplicate}
        subtasksToClone={host.formData?.subtasksToClone}
        initialParentId={host.formData?.initialParentId}
        initialDate={host.formData?.initialDate}
        initialEventContext={host.formData?.initialEventContext}
      />
    </>
  );
};

export const useTaskModals = () => {
  const context = useContext(TaskModalContext);
  if (!context) throw new Error('useTaskModals deve essere usato dentro TaskModalProvider');
  return context;
};