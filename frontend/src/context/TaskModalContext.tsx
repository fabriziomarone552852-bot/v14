// src/context/TaskModalContext.tsx
import React, { createContext, useContext, useState, useCallback, type ReactNode } from 'react';
import { useModal } from '@/hooks/useModals';
import TaskDetailModal from '@/components/shared/tasks/TaskDetailModal';
import TaskNewModal from '@/components/shared/tasks/TaskNewModal';
import MobileTaskDetailModal from '@/mobile/components/modals/MobileTaskDetailModal';
import MobileTaskNewModal from '@/mobile/components/modals/MobileTaskNewModal';
import type { TaskSummary } from '@/types';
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
}

interface TaskModalContextProps {
  openTaskDetail: (task: TaskSummary) => void;
  closeTaskDetail: () => void;
  openTaskForm: (
    taskToEdit?: TaskSummary | null, 
    initialParentIdOrDate?: number | string | null, 
    initialDate?: string | null
  ) => void;
  closeTaskForm: () => void;
}

const TaskModalContext = createContext<TaskModalContextProps | undefined>(undefined);

export const TaskModalProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const detailModal = useModal<TaskSummary>();
  const formModal = useModal<TaskFormModalState>();
  const [taskHistory, setTaskHistory] = useState<TaskSummary[]>([]);
  const isMobile = useIsMobile();
  const { isAuthenticated } = useAuth();
  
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

        formModal.open({ taskToEdit, initialParentId: parentId, initialDate: dateVal });
      },
      closeTaskForm: formModal.close,
    }}>
      {children}

      {isAuthenticated && (
        isMobile ? (
          <>
            <MobileTaskDetailModal
              isOpen={detailModal.isOpen}
              onClose={handleCloseDetailAll}
              selectedTask={detailModal.data}
              onToggleTask={handleToggleTask}
              onSelectTask={handleNavigateSubtask}
              tasks={[]}
              onEditClick={() => {
                formModal.open({ taskToEdit: detailModal.data, taskToDuplicate: null, subtasksToClone: [], initialParentId: null });
                handleCloseDetailAll();
              }}
              onDuplicateClick={handleDuplicateTask}
              onAddSubtask={handleAddSubtaskTransition}
            />

            <MobileTaskNewModal
              isOpen={formModal.isOpen}
              onClose={formModal.close}
              taskToEdit={formModal.data?.taskToEdit}
              taskToDuplicate={formModal.data?.taskToDuplicate}
              subtasksToClone={formModal.data?.subtasksToClone}
              initialParentId={formModal.data?.initialParentId}
              initialDate={formModal.data?.initialDate}
            />
          </>
        ) : (
          <>
            <TaskDetailModal
              isOpen={detailModal.isOpen}
              onClose={detailModal.close}
              selectedTask={detailModal.data}
              onToggleTask={handleToggleTask}
              onSelectTask={(task) => detailModal.open(task)}
              tasks={[]}
              onEditClick={() => {
                formModal.open({ taskToEdit: detailModal.data, taskToDuplicate: null, subtasksToClone: [], initialParentId: null });
                detailModal.close();
              }}
              onDuplicateClick={handleDuplicateTask}
              onAddSubtask={handleAddSubtaskTransition}
            />

            <TaskNewModal
              isOpen={formModal.isOpen}
              onClose={formModal.close}
              taskToEdit={formModal.data?.taskToEdit}
              taskToDuplicate={formModal.data?.taskToDuplicate}
              subtasksToClone={formModal.data?.subtasksToClone}
              initialParentId={formModal.data?.initialParentId}
              initialDate={formModal.data?.initialDate}
            />
          </>
        )
      )}
    </TaskModalContext.Provider>
  );
};

export const useTaskModals = () => {
  const context = useContext(TaskModalContext);
  if (!context) throw new Error('useTaskModals deve essere usato dentro TaskModalProvider');
  return context;
};