// src/types/reminders.ts
export type ReminderUnit = 'minutes' | 'hours' | 'days' | 'weeks' | 'months';

export interface ReminderRule {
  value: number;
  unit: ReminderUnit;
}

export type ReminderContextMode = 'task' | 'event-timed' | 'event-allday';
