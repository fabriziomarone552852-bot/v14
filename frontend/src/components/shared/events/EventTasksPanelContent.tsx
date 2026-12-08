import React from 'react';
import type { UITask } from '@/types';
import { TaskTreeNode } from '@/components/shared/utils/TaskTreeNode';

export interface EventTasksPanelContentProps {
  quickTitle: string;
  onQuickTitleChange: (val: string) => void;
  onQuickAdd: (e?: React.FormEvent) => void;
  isAdding: boolean;
  canAddTasks: boolean;
  rootUITask?: UITask;
  maxSubtaskDepth: number;
  onToggleTask: (taskId: number, isCurrentlyDone: boolean) => void;
  onSelectTask: (task: UITask) => void;
  onAddNestedSubtask: (parentId: number) => void;
}

export const EventTasksPanelContent: React.FC<EventTasksPanelContentProps> = ({
  quickTitle,
  onQuickTitleChange,
  onQuickAdd,
  isAdding,
  canAddTasks,
  rootUITask,
  maxSubtaskDepth,
  onToggleTask,
  onSelectTask,
  onAddNestedSubtask,
}) => {
  if (rootUITask) {
    return (
      <TaskTreeNode
        task={rootUITask}
        depth={0}
        maxSubtaskDepth={maxSubtaskDepth}
        onToggleTask={onToggleTask}
        onSelectTask={onSelectTask}
        onAddSubtask={onAddNestedSubtask}
      />
    );
  }

  if (!canAddTasks) {
    return (
      <p className="px-4 py-2 text-xs text-amber-600 font-medium">
        Livello massimo sottotask impostato a 1: aumenta la profondità per aggiungere task agli eventi.
      </p>
    );
  }

  return (
    <form
      onSubmit={onQuickAdd}
      className="py-2 pr-4 text-sm flex items-start border-t border-gray-50 hover:bg-gray-50 transition-colors"
      style={{ paddingLeft: '12px' }}
    >
      <input
        type="checkbox"
        disabled
        aria-label="Nuova task"
        className="w-4 h-4 mt-0.5 rounded border-gray-300 text-blue-600 opacity-50 shrink-0 mr-2 cursor-default"
      />
      <input
        type="text"
        value={quickTitle}
        onChange={(e) => onQuickTitleChange(e.target.value)}
        onBlur={() => {
          if (quickTitle.trim()) {
            void onQuickAdd();
          }
        }}
        disabled={isAdding}
        placeholder="Aggiungi task"
        className="flex-1 min-w-0 bg-transparent text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none"
      />
    </form>
  );
};

export default EventTasksPanelContent;
