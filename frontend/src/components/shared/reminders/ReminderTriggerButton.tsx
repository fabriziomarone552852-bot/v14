// src/components/shared/reminders/ReminderTriggerButton.tsx
import React from 'react';
import { AlarmClock } from 'lucide-react';
import type { ReminderRule } from '@/types/reminders';

interface ReminderTriggerButtonProps {
  hasTargetDate: boolean;
  reminders: ReminderRule[];
  onClick: () => void;
  titleWhenDisabled?: string;
}

/**
 * Pulsante compatto con icona sveglia per l'intestazione Scadenza / Data.
 * Grigio e non cliccabile senza data impostata; attivo/scuro quando presente una data.
 */
export const ReminderTriggerButton: React.FC<ReminderTriggerButtonProps> = ({
  hasTargetDate,
  reminders,
  onClick,
  titleWhenDisabled = 'Imposta prima una data per attivare i promemoria',
}) => {
  const count = reminders.length;

  if (!hasTargetDate) {
    return (
      <button
        type="button"
        disabled
        title={titleWhenDisabled}
        aria-label="Promemoria disabilitati: imposta prima una data"
        className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-lg text-gray-300 cursor-not-allowed select-none"
      >
        <AlarmClock className="w-4 h-4" />
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={onClick}
      title={count > 0 ? `${count} promemoria attivi` : 'Imposta promemoria'}
      aria-label={count > 0 ? `Gestisci promemoria (${count} attivi)` : 'Imposta promemoria'}
      className={`inline-flex items-center justify-center px-1.5 py-0.5 rounded-lg transition-colors cursor-pointer select-none ${
        count > 0
          ? 'text-blue-700 bg-blue-50 border border-blue-200 hover:bg-blue-100'
          : 'text-gray-700 hover:text-gray-900 hover:bg-gray-100'
      }`}
    >
      <AlarmClock className="w-4 h-4" />
    </button>
  );
};

export default ReminderTriggerButton;
