// src/components/dashboard/EventDetailModal.tsx
import React, { useState, useEffect, useRef } from 'react';
import type { CalendarEvent } from '@/types';
import { translateRRule } from '@/utils/rruleUtils';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { Badge } from '@/components/shared/utils/Badges';
import { CopyIcon, EditIcon, TrashIcon, ArrowRightLongIcon, TaskListIcon } from '@/components/shared/utils/Icons';
import { LocationPreview } from '@/components/shared/form';
import { ReminderSummaryBadges } from '@/components/shared/reminders/ReminderSummaryBadges';
import { EventTasksPanelContent } from '@/components/shared/events/EventTasksPanelContent';
import { useEventDetailLogic } from '@/hooks/forms/useEventDetailLogic';
import { useEventTasksLogic } from '@/hooks/forms/useEventTasksLogic';

export interface EventDeletePayload {
  id: number;
  mode: 'single' | 'future' | 'all';
  dateStr: string;
  currentRrule?: string;
  currentEsclusioni?: string;
}

interface EventDetailModalProps {
  isOpen: boolean;
  onClose: () => void;
  selectedEvent: CalendarEvent | null; 
  onEditClick: () => void;
  onDuplicateClick?: () => void;
  onDeleteClick: (payload: EventDeletePayload) => void; 
}

const EventDetailModal: React.FC<EventDetailModalProps> = ({ 
  isOpen, onClose, selectedEvent, onEditClick, onDuplicateClick, onDeleteClick 
}) => {
  const [isTasksPanelOpen, setIsTasksPanelOpen] = useState(false);
  const autoOpenedKeyRef = useRef<string | null>(null);

  const {
    quickTitle,
    setQuickTitle,
    isAdding,
    rootUITask,
    stats,
    maxSubtaskDepth,
    canAddTasks,
    handleQuickAdd,
    handleToggleTask,
    handleSelectTask,
    handleAddNestedSubtask,
  } = useEventTasksLogic({
    isOpen,
    selectedEvent,
  });

  const linkedTasksCount = (rootUITask ? 1 : 0) + stats.total;

  const {
    dataInizio,
    dataFine,
    haFine,
    showRecurringDeleteOptions,
    setShowRecurringDeleteOptions,
    handleDeleteClick,
    confirmRecurringDelete,
  } = useEventDetailLogic({
    isOpen,
    selectedEvent,
    onDeleteClick,
    linkedTasksCount,
  });

  useEffect(() => {
    setIsTasksPanelOpen(false);
    autoOpenedKeyRef.current = null;
  }, [isOpen, selectedEvent?.id]);

  useEffect(() => {
    if (!isOpen || !selectedEvent || !rootUITask) return;
    const eventKey = String(selectedEvent.id);
    if (autoOpenedKeyRef.current !== eventKey) {
      setIsTasksPanelOpen(true);
      autoOpenedKeyRef.current = eventKey;
    }
  }, [isOpen, selectedEvent, rootUITask]);

  if (!isOpen || !selectedEvent) return null;

  const hasEventId = selectedEvent.originalId !== undefined;

  const HeaderActions = showRecurringDeleteOptions ? null : (
    <>
      {hasEventId && (
        <button
          type="button"
          title="Task collegate"
          aria-label="Apri task collegate all'evento"
          onClick={() => setIsTasksPanelOpen((prev) => !prev)}
          className={`relative p-1.5 rounded-lg transition-colors cursor-pointer ${
            isTasksPanelOpen
              ? 'text-emerald-600 bg-emerald-50'
              : 'text-gray-400 hover:text-emerald-600 hover:bg-emerald-50'
          }`}
        >
          <TaskListIcon className="h-5 w-5" />
          {stats.total > 0 && (
            <span className="absolute -top-1 -right-1 min-w-[16px] h-4 px-1 flex items-center justify-center rounded-full bg-emerald-500 text-[10px] font-bold text-white leading-none shadow-xs border border-white">
              {stats.total}
            </span>
          )}
        </button>
      )}
      {onDuplicateClick && (
        <button
          type="button"
          title="Copia"
          aria-label="Copia evento"
          onClick={onDuplicateClick}
          className="p-1.5 text-gray-400 hover:text-indigo-500 hover:bg-indigo-50 rounded-lg transition-colors cursor-pointer"
        >
          <CopyIcon className="h-5 w-5" />
        </button>
      )}
      <button title="Modifica" onClick={onEditClick} className="p-1.5 text-gray-400 hover:text-blue-500 hover:bg-blue-50 rounded-lg transition-colors cursor-pointer">
        <EditIcon className="h-5 w-5" />
      </button>
      <button title="Elimina" onClick={handleDeleteClick} className="p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-lg transition-colors cursor-pointer">
        <TrashIcon className="h-5 w-5" />
      </button>
    </>
  );

  const HeaderTags = !showRecurringDeleteOptions && (
    <Badge variant="category" colorHex={selectedEvent.categoryColor}>
      {selectedEvent.category}
    </Badge>
  );

  const TasksSidePanel =
    isTasksPanelOpen && !showRecurringDeleteOptions && hasEventId ? (
      <div className="bg-white rounded-2xl shadow-2xl border border-gray-100 overflow-hidden flex flex-col h-full">
        <div className="px-4 py-3 border-b border-gray-100 flex justify-between items-center bg-gray-50 shrink-0">
          <h4 className="text-sm font-extrabold text-gray-800 uppercase tracking-wider">
            Albero Task
          </h4>
        </div>
        <div className="max-h-[60vh] overflow-y-auto overflow-x-hidden py-2 custom-scrollbar">
          <EventTasksPanelContent
            quickTitle={quickTitle}
            onQuickTitleChange={setQuickTitle}
            onQuickAdd={handleQuickAdd}
            isAdding={isAdding}
            canAddTasks={canAddTasks}
            rootUITask={rootUITask}
            maxSubtaskDepth={maxSubtaskDepth}
            onToggleTask={handleToggleTask}
            onSelectTask={handleSelectTask}
            onAddNestedSubtask={handleAddNestedSubtask}
          />
        </div>
      </div>
    ) : undefined;

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title={HeaderTags || <span />} 
      headerActions={HeaderActions}
      sidePanel={TasksSidePanel}
      maxWidthClass="max-w-md"
      zIndexClass="z-[9998]"
    >
      {showRecurringDeleteOptions ? (
        <div className="flex flex-col items-center justify-center py-2 text-center animate-in fade-in zoom-in-95 duration-200">
          <div className="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center mb-5">
            <TrashIcon className="w-8 h-8 text-red-600" />
          </div>
          <h3 className="text-xl font-extrabold text-gray-900 mb-2">Elimina Evento Ricorrente</h3>
          <p className="text-sm text-gray-500 mb-8 px-2">
            Questo evento si ripete nel tempo. Quali occorrenze desideri rimuovere dal calendario?
          </p>
          
          <div className="flex flex-col gap-3 w-full">
            <button 
              onClick={() => confirmRecurringDelete('single')} 
              className="w-full py-3 px-4 bg-gray-50 hover:bg-gray-100 border border-gray-200 text-gray-700 font-bold rounded-xl transition-all shadow-sm hover:shadow cursor-pointer"
            >
              Elimina solo questo evento
            </button>
            <button 
              onClick={() => confirmRecurringDelete('future')} 
              className="w-full py-3 px-4 bg-gray-50 hover:bg-gray-100 border border-gray-200 text-gray-700 font-bold rounded-xl transition-all shadow-sm hover:shadow cursor-pointer"
            >
              Elimina questo e i successivi
            </button>
            <button 
              onClick={() => confirmRecurringDelete('all')} 
              className="w-full py-3 px-4 bg-red-50 hover:bg-red-100 border border-red-200 text-red-700 font-bold rounded-xl transition-all shadow-sm hover:shadow cursor-pointer"
            >
              Elimina tutte le ripetizioni
            </button>
            <button 
              onClick={() => setShowRecurringDeleteOptions(false)} 
              className="w-full py-3 px-4 mt-2 text-gray-500 hover:text-gray-800 hover:bg-gray-50 font-bold rounded-xl transition-all cursor-pointer"
            >
              Annulla operazione
            </button>
          </div>
        </div>
      ) : (
        <div className="space-y-4 animate-in fade-in duration-200">
          <div>
            <h2 className="text-2xl font-extrabold text-gray-800">{selectedEvent.title}</h2>
            <div className="flex flex-wrap items-center gap-2 mt-2 text-sm font-bold text-red-500">
              <span>Data: {dataInizio} {selectedEvent.time && ` ${selectedEvent.time}`}</span>
              {haFine && (
                <>
                  <ArrowRightLongIcon className="w-4 h-4" />
                  <span>
                    {dataFine && dataFine !== dataInizio ? `${dataFine} ` : ''}
                    {selectedEvent.endTime && ` ${selectedEvent.endTime}`}
                  </span>
                </>
              )}
            </div>
            
            {selectedEvent.rrule && (
              <div className="mt-2 inline-block px-2.5 py-1 text-xs font-bold rounded-md bg-blue-100 text-blue-700">
                🔄 {translateRRule(selectedEvent.rrule, selectedEvent.dateStr)}
              </div>
            )}
            <ReminderSummaryBadges
              reminders={selectedEvent.reminders}
              mode={selectedEvent.tutto_il_giorno || !selectedEvent.time ? 'event-allday' : 'event-timed'}
            />
          </div>

          {selectedEvent.location && (
            <LocationPreview location={selectedEvent.location} />
          )}
          
          {selectedEvent.description && (
            <div className="bg-gray-50 p-4 rounded-xl border border-gray-100">
              <h4 className="text-xs font-bold text-gray-500 uppercase mb-2 tracking-wider">Note aggiuntive</h4>
              <p className="text-sm text-gray-700 leading-relaxed whitespace-pre-wrap">{selectedEvent.description}</p>
            </div>
          )}
        </div>
      )}
    </BaseModal>
  );
};

export default EventDetailModal;