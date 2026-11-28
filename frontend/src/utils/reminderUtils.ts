// src/utils/reminderUtils.ts
import type { ReminderContextMode, ReminderRule, ReminderUnit } from '@/types/reminders';

const UNIT_WEIGHT_MINUTES: Record<ReminderUnit, number> = {
  minutes: 1,
  hours: 60,
  days: 60 * 24,
  weeks: 60 * 24 * 7,
  months: 60 * 24 * 30,
};

const UNIT_SINGULAR: Record<ReminderUnit, string> = {
  minutes: 'minuto',
  hours: 'ora',
  days: 'giorno',
  weeks: 'settimana',
  months: 'mese',
};

const UNIT_PLURAL: Record<ReminderUnit, string> = {
  minutes: 'minuti',
  hours: 'ore',
  days: 'giorni',
  weeks: 'settimane',
  months: 'mesi',
};

export const MAX_REMINDERS_PER_ITEM = 10;

export const TASK_PRESET_REMINDERS: ReminderRule[] = [
  { value: 1, unit: 'days' },
  { value: 3, unit: 'days' },
  { value: 1, unit: 'weeks' },
  { value: 1, unit: 'months' },
];

export const EVENT_TIMED_PRESET_REMINDERS: ReminderRule[] = [
  { value: 0, unit: 'minutes' },
  { value: 30, unit: 'minutes' },
  { value: 1, unit: 'hours' },
  { value: 1, unit: 'days' },
  { value: 3, unit: 'days' },
  { value: 1, unit: 'weeks' },
  { value: 1, unit: 'months' },
];

export const EVENT_ALLDAY_PRESET_REMINDERS: ReminderRule[] = [
  { value: 0, unit: 'minutes' },
  { value: 1, unit: 'days' },
  { value: 3, unit: 'days' },
  { value: 1, unit: 'weeks' },
  { value: 1, unit: 'months' },
];

export const getPresetRemindersForMode = (mode: ReminderContextMode): ReminderRule[] => {
  if (mode === 'task') return TASK_PRESET_REMINDERS;
  if (mode === 'event-allday') return EVENT_ALLDAY_PRESET_REMINDERS;
  return EVENT_TIMED_PRESET_REMINDERS;
};

export const getAllowedCustomUnitsForMode = (mode: ReminderContextMode): ReminderUnit[] => {
  if (mode === 'event-timed') {
    return ['minutes', 'hours', 'days', 'weeks', 'months'];
  }
  return ['days', 'weeks', 'months'];
};

export const getReminderKey = (rule: ReminderRule): string => {
  const normalizedUnit: ReminderUnit = rule.value === 0 ? 'minutes' : rule.unit;
  return `${rule.value}:${normalizedUnit}`;
};

export const isSameReminderRule = (a: ReminderRule, b: ReminderRule): boolean =>
  getReminderKey(a) === getReminderKey(b);

export const normalizeReminderList = (
  list: ReminderRule[] | null | undefined,
  mode?: ReminderContextMode
): ReminderRule[] => {
  if (!list || !Array.isArray(list)) return [];

  const seen = new Set<string>();
  const valid: ReminderRule[] = [];

  for (const item of list) {
    if (!item || typeof item.value !== 'number' || item.value < 0) continue;
    const normalized: ReminderRule =
      item.value === 0
        ? { value: 0, unit: 'minutes' }
        : { value: Math.floor(item.value), unit: item.unit };

    if (mode === 'task' && (normalized.value === 0 || normalized.unit === 'minutes' || normalized.unit === 'hours')) {
      continue;
    }
    if (
      mode === 'event-allday' &&
      normalized.value > 0 &&
      (normalized.unit === 'minutes' || normalized.unit === 'hours')
    ) {
      continue;
    }

    const key = getReminderKey(normalized);
    if (seen.has(key)) continue;
    seen.add(key);
    valid.push(normalized);
    if (valid.length >= MAX_REMINDERS_PER_ITEM) break;
  }

  valid.sort((a, b) => {
    const wa = a.value * UNIT_WEIGHT_MINUTES[a.unit];
    const wb = b.value * UNIT_WEIGHT_MINUTES[b.unit];
    return wa - wb;
  });

  return valid;
};

export const formatReminderLabel = (
  rule: ReminderRule,
  mode: ReminderContextMode = 'event-timed'
): string => {
  if (rule.value === 0) {
    return mode === 'event-allday' ? 'Il giorno stesso (09:00)' : "All'inizio";
  }
  const unitText = rule.value === 1 ? UNIT_SINGULAR[rule.unit] : UNIT_PLURAL[rule.unit];
  return `${rule.value} ${unitText} prima`;
};

export const getUnitSelectorLabel = (unit: ReminderUnit, value: number): string => {
  return value === 1 ? UNIT_SINGULAR[unit] : UNIT_PLURAL[unit];
};
