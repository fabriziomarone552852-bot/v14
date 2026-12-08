// src/context/EventModalContext.tsx
import React, { createContext, useContext, type ReactNode } from 'react';
import type { CalendarEvent } from '@/types';
import EventDetailModal, { type EventDeletePayload } from '@/components/shared/events/EventDetailModal';
import NewEventModal from '@/components/shared/events/EventNewModal';
import MobileEventDetailModal from '@/mobile/components/modals/MobileEventDetailModal';
import MobileEventNewModal from '@/mobile/components/modals/MobileEventNewModal';
import { useEventMutations } from '@/hooks/mutations/useEventMutations';
import { useModal } from '@/hooks/useModals';
import { useIsMobile } from '@/mobile/hooks/useIsMobile';
import { useAuth } from '@/context/AuthContext';

// 1. Definiamo l'interfaccia del Context con tipi stringenti (Zero any!)
interface EventModalContextType {
  isDetailOpen: boolean;
  selectedEvent: CalendarEvent | null;
  isFormOpen: boolean;
  eventToEdit: CalendarEvent | null;
  initialDate: string | null;
  openEventDetail: (event: CalendarEvent) => void;
  closeEventDetail: () => void;
  openEventForm: (eventToEdit?: CalendarEvent | null, initialDate?: string | null) => void;
  closeEventForm: () => void;
}

// Creiamo il context impostando il valore iniziale come undefined per sicurezza
const EventModalContext = createContext<EventModalContextType | undefined>(undefined);

interface EventFormModalState {
  eventToEdit?: CalendarEvent | null;
  eventToDuplicate?: CalendarEvent | null;
  initialDate?: string | null;
}

interface EventModalHostContextType {
  isDetailOpen: boolean;
  detailData: CalendarEvent | null | undefined;
  closeDetail: () => void;
  isFormOpen: boolean;
  formData: EventFormModalState | null | undefined;
  closeForm: () => void;
  handleEditEvent: () => void;
  handleDuplicateEvent: () => void;
  handleDeleteEvent: (payload: EventDeletePayload) => void;
}

const EventModalHostContext = createContext<EventModalHostContextType | undefined>(undefined);

export const EventModalProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const detailModal = useModal<CalendarEvent>();
  const formModal = useModal<EventFormModalState>();

  const { deleteRecurringEvent } = useEventMutations(['events']);

  const handleEditEvent = () => {
    if (detailModal.data) {
      formModal.open({ eventToEdit: detailModal.data, eventToDuplicate: null, initialDate: null });
      detailModal.close();
    }
  };

  const handleDuplicateEvent = () => {
    if (detailModal.data) {
      formModal.open({ eventToEdit: null, eventToDuplicate: detailModal.data, initialDate: null });
      detailModal.close();
    }
  };

  const handleDeleteEvent = (payload: EventDeletePayload) => {
    deleteRecurringEvent(payload);
    detailModal.close();
  };

  return (
    <EventModalContext.Provider
      value={{
        isDetailOpen: detailModal.isOpen,
        selectedEvent: detailModal.data || null,
        isFormOpen: formModal.isOpen,
        eventToEdit: formModal.data?.eventToEdit || null,
        initialDate: formModal.data?.initialDate || null,
        openEventDetail: (event) => detailModal.open(event),
        closeEventDetail: detailModal.close,
        openEventForm: (eventToEdit = null, initialDate = null) => {
          formModal.open({ eventToEdit, initialDate });
        },
        closeEventForm: formModal.close,
      }}
    >
      <EventModalHostContext.Provider
        value={{
          isDetailOpen: detailModal.isOpen,
          detailData: detailModal.data,
          closeDetail: detailModal.close,
          isFormOpen: formModal.isOpen,
          formData: formModal.data,
          closeForm: formModal.close,
          handleEditEvent,
          handleDuplicateEvent,
          handleDeleteEvent,
        }}
      >
        {children}
      </EventModalHostContext.Provider>
    </EventModalContext.Provider>
  );
};

export const EventModalsHost: React.FC = () => {
  const host = useContext(EventModalHostContext);
  const isMobile = useIsMobile();
  const { isAuthenticated } = useAuth();

  if (!host || !isAuthenticated) return null;

  return isMobile ? (
    <>
      <MobileEventDetailModal
        isOpen={host.isDetailOpen}
        onClose={host.closeDetail}
        selectedEvent={host.detailData ?? null}
        onDeleteClick={host.handleDeleteEvent}
        onEditClick={host.handleEditEvent}
        onDuplicateClick={host.handleDuplicateEvent}
      />

      <MobileEventNewModal
        isOpen={host.isFormOpen}
        onClose={host.closeForm}
        eventToEdit={host.formData?.eventToEdit || null}
        eventToDuplicate={host.formData?.eventToDuplicate || null}
        initialDate={host.formData?.initialDate || null}
        onEventSaved={() => {}}
      />
    </>
  ) : (
    <>
      <EventDetailModal
        isOpen={host.isDetailOpen}
        onClose={host.closeDetail}
        selectedEvent={host.detailData ?? null}
        onDeleteClick={host.handleDeleteEvent}
        onEditClick={host.handleEditEvent}
        onDuplicateClick={host.handleDuplicateEvent}
      />

      <NewEventModal
        isOpen={host.isFormOpen}
        onClose={host.closeForm}
        eventToEdit={host.formData?.eventToEdit || null}
        eventToDuplicate={host.formData?.eventToDuplicate || null}
        initialDate={host.formData?.initialDate || null}
        onEventSaved={() => {}}
      />
    </>
  );
};

// 3. Custom Hook per consumare comodamente il context in giro per l'app
export const useEventModals = (): EventModalContextType => {
  const context = useContext(EventModalContext);
  if (!context) {
    throw new Error('useEventModals deve essere utilizzato all\'interno di un EventModalProvider');
  }
  return context;
};