// src/components/shared/reminders/ReminderSummaryBadges.tsx
import React from 'react';
import { AlarmClock } from 'lucide-react';
import type { ReminderContextMode, ReminderRule } from '@/types/reminders';
import { formatReminderLabel, getReminderKey } from '@/utils/reminderUtils';

interface ReminderSummaryBadgesProps {
  reminders?: ReminderRule[] | null;
  mode: ReminderContextMode;
}

/**
 * Mostra l'elenco compatto dei promemoria attivi nei modali di dettaglio Task/Evento.
 */
export const ReminderSummaryBadges: React.FC<ReminderSummaryBadgesProps> = ({
  reminders,
  mode,
}) => {
  if (!reminders || reminders.length === 0) return null;

  return (
    <div className="flex flex-wrap items-center gap-1.5 mt-2">
      {reminders.map((rule) => (
        <span
          key={getReminderKey(rule)}
          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-bold bg-amber-50 text-amber-800 border border-amber-200"
        >
          <AlarmClock className="w-3 h-3 text-amber-600 shrink-0" />
          <span>{formatReminderLabel(rule, mode)}</span>
        </span>
      ))}
    </div>
  );
};

export default ReminderSummaryBadges;
