// src/mobile/components/modals/MobileTaskNewModal.tsx
import React, { useState } from 'react';
import { type DbTask, type InitialEventTaskContext, type TaskSummary, CategoryGenre } from '@/types';
import type { SubtaskTemplateNode } from '@/utils/taskDuplicateUtils';
import DatePicker from '@/components/shared/utils/DatePicker/DatePicker';
import CategorySelect from '@/components/shared/utils/CategorySelect';
import MobileBaseModal from './MobileBaseModal';
import PrioritySelect from '@/components/shared/utils/PrioritySelect';
import { TaskPendingSubtasksBanner } from '@/components/shared/tasks/TaskPendingSubtasksBanner';
import { FormInput, FormTextarea, LocationAutocompleteInput } from '@/components/shared/form';
import { ReminderTriggerButton } from '@/components/shared/reminders/ReminderTriggerButton';
import { ReminderPickerModal } from '@/components/shared/reminders/ReminderPickerModal';
import { useTaskFormLogic } from '@/hooks/forms/useTaskFormLogic';
import { MobileTaskSubtaskSection } from './task/MobileTaskSubtaskSection';
import { MobileTaskParentSelectorOverlay } from './task/MobileTaskParentSelectorOverlay';

interface MobileTaskNewModalProps {
  isOpen: boolean;
  onClose: () => void;
  taskToEdit?: TaskSummary | null;
  taskToDuplicate?: TaskSummary | null;
  subtasksToClone?: SubtaskTemplateNode[];
  onTaskSaved?: (savedTask?: DbTask) => void;
  initialParentId?: number | null;
  initialDate?: string | null;
  initialEventContext?: InitialEventTaskContext | null;
}

export const MobileTaskNewModal: React.FC<MobileTaskNewModalProps> = ({
  isOpen,
  onClose,
  taskToEdit,
  taskToDuplicate,
  subtasksToClone,
  onTaskSaved,
  initialParentId,
  initialDate,
  initialEventContext,
}) => {
  const {
    newTaskForm,
    setNewTaskForm,
    tasks,
    maxDepth,
    effectiveMaxDepth,
    subtreeExtraDepth,
    pendingSubtaskCount,
    clearPendingSubtasks,
    isDatePickerOpen,
    setIsDatePickerOpen,
    isSubtaskPanelOpen,
    setIsSubtaskPanelOpen,
    isEventLinkedCreation,
    isSaving,
    handleSalvaNuovaTask,
    isConfirmDisabled,
    confirm,
  } = useTaskFormLogic({
    isOpen,
    onClose,
    taskToEdit,
    taskToDuplicate,
    subtasksToClone,
    initialParentId,
    initialDate,
    initialEventContext,
    onTaskSaved,
  });

  const [isSubtaskOverlayOpen, setIsSubtaskOverlayOpen] = useState(false);
  const [isReminderModalOpen, setIsReminderModalOpen] = useState(false);

  if (!isOpen) return null;

  const parentTaskTitle = newTaskForm.parent_id
    ? tasks.find((t: DbTask) => t.id.toString() === newTaskForm.parent_id)?.titolo
    : undefined;

  const handleToggleSubtaskCheckbox = (checked: boolean) => {
    setIsSubtaskPanelOpen(checked);
    if (checked) {
      setIsSubtaskOverlayOpen(true);
    } else {
      setNewTaskForm((prev) => ({ ...prev, parent_id: '' }));
    }
  };

  return (
    <>
      <MobileBaseModal
        isOpen={isOpen}
        onClose={onClose}
        title={taskToEdit ? 'Modifica Task' : 'Nuova Task'}
        formId="mobile-task-form"
        confirmText={taskToEdit ? 'Aggiorna Task' : 'Salva Task'}
        isLoading={isSaving}
        isConfirmDisabled={isConfirmDisabled}
      >
        <form id="mobile-task-form" onSubmit={handleSalvaNuovaTask} className="space-y-4">
          {/* Rigo 1: Titolo Task */}
          <div className="w-full">
            <FormInput
              label="Titolo Task"
              type="text"
              required
              placeholder="Es. Comprare il pane, Revisionare appunti..."
              value={newTaskForm.titolo}
              onChange={(e) => setNewTaskForm({ ...newTaskForm, titolo: e.target.value })}
            />
          </div>

          {/* Rigo 2: Descrizione */}
          <div className="w-full">
            <FormTextarea
              label="Descrizione"
              placeholder="Aggiungi dettagli o note..."
              value={newTaskForm.descrizione}
              onChange={(e) => setNewTaskForm({ ...newTaskForm, descrizione: e.target.value })}
              className="h-20"
            />
          </div>

          {/* Avviso Sottotask da clonare al salvataggio */}
          <TaskPendingSubtasksBanner
            subtaskCount={pendingSubtaskCount}
            onClear={clearPendingSubtasks}
          />

          {/* Rigo 3: Sottotask con selezione in Overlay oppure collegamento evento */}
          {isEventLinkedCreation && initialEventContext ? (
            <div className="bg-blue-50 p-3 rounded-xl border border-blue-100 text-xs font-bold text-blue-700 flex items-center gap-2">
              <span>📅</span>
              <span className="truncate">Collegata all&apos;evento: {initialEventContext.eventTitle}</span>
            </div>
          ) : (
            <MobileTaskSubtaskSection
              isSubtaskPanelOpen={isSubtaskPanelOpen}
              onToggleSubtask={handleToggleSubtaskCheckbox}
              parentTaskTitle={parentTaskTitle}
              onOpenParentOverlay={() => setIsSubtaskOverlayOpen(true)}
            />
          )}

          {/* Rigo 4: Scadenza con DatePicker in Overlay */}
          <div className="w-full">
            <div className="flex items-center justify-between mb-1">
              <label className="block text-xs font-bold text-gray-500 uppercase">Scadenza</label>
              <ReminderTriggerButton
                hasTargetDate={Boolean(newTaskForm.data_scadenza)}
                reminders={newTaskForm.reminders}
                onClick={() => setIsReminderModalOpen(true)}
                titleWhenDisabled="Imposta prima una scadenza per attivare i promemoria"
              />
            </div>
            <DatePicker
              value={newTaskForm.data_scadenza}
              onChange={(date) =>
                setNewTaskForm((prev) => ({
                  ...prev,
                  data_scadenza: date,
                  reminders: date ? prev.reminders : [],
                }))
              }
              isOpen={isDatePickerOpen}
              onToggle={() => setIsDatePickerOpen(!isDatePickerOpen)}
              onClose={() => setIsDatePickerOpen(false)}
              placeholder="Nessuna scadenza"
              overlay={true}
            />
          </div>

          {/* Rigo 5: Priorità */}
          <div className="w-full">
            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">Priorità</label>
            <PrioritySelect
              value={newTaskForm.priorita}
              onChange={(val) => setNewTaskForm({ ...newTaskForm, priorita: val })}
              overlay={true}
            />
          </div>

          {/* Rigo 6: Categoria */}
          <div className="w-full">
            <CategorySelect
              value={newTaskForm.category}
              onChange={(catName) => setNewTaskForm({ ...newTaskForm, category: catName })}
              genreType={CategoryGenre.TASKS}
              overlay={true}
            />
          </div>

          {/* Rigo 7: Luogo */}
          <div className="w-full">
            <LocationAutocompleteInput
              label="Luogo"
              placeholder="Es. Via Roma 10, Milano o Scrivania..."
              value={newTaskForm.luogo}
              onChange={(val) => setNewTaskForm({ ...newTaskForm, luogo: val })}
            />
          </div>
        </form>
      </MobileBaseModal>

      {/* OVERLAY MODALE PER SCELTA TASK PADRE */}
      <MobileTaskParentSelectorOverlay
        isOpen={isSubtaskOverlayOpen}
        onClose={() => setIsSubtaskOverlayOpen(false)}
        tasks={tasks}
        selectedParentId={newTaskForm.parent_id}
        maxDepth={effectiveMaxDepth}
        onSelectParent={(id) => setNewTaskForm((prev) => ({ ...prev, parent_id: String(id) }))}
        onMaxDepthReached={() =>
          confirm({
            title: 'Attenzione',
            message:
              subtreeExtraDepth > 0
                ? `Limite di ${maxDepth} livelli raggiunto (questa copia include già ${subtreeExtraDepth} ${
                    subtreeExtraDepth === 1 ? 'livello' : 'livelli'
                  } di sottotask).`
                : `Limite di ${maxDepth} livelli raggiunto.`,
            isDestructive: false,
            onConfirm: () => {},
          })
        }
      />

      <ReminderPickerModal
        isOpen={isReminderModalOpen}
        onClose={() => setIsReminderModalOpen(false)}
        value={newTaskForm.reminders}
        onChange={(reminders) => setNewTaskForm((prev) => ({ ...prev, reminders }))}
        mode="task"
      />
    </>
  );
};

export default MobileTaskNewModal;
