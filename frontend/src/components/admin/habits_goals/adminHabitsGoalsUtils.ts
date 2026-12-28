// src/components/admin/habits_goals/adminHabitsGoalsUtils.ts
import type {
  AdminCountdownUpdatePayload,
  AdminHabitUpdatePayload,
} from '@/api/adminHabitsGoalsApi';
import type { EnrichedAdminCountdownItem, EnrichedAdminHabitItem } from './types';

export function buildAdminHabitUpdatePayload(
  item: EnrichedAdminHabitItem
): AdminHabitUpdatePayload {
  const payload: AdminHabitUpdatePayload = {
    tipo: item.draftTipo || item.tipo,
    target: item.draftTarget !== undefined ? item.draftTarget : item.target,
    rrule: item.draftRrule !== undefined ? item.draftRrule : item.rrule,
  };
  if (!item.is_text_masked) {
    payload.titolo = item.draftTitle?.trim() || item.titolo;
  }
  return payload;
}

export function buildAdminCountdownUpdatePayload(
  item: EnrichedAdminCountdownItem
): AdminCountdownUpdatePayload {
  const payload: AdminCountdownUpdatePayload = {
    target_date: item.draftTargetDate || item.target_date,
    status: item.draftStatus || item.status,
  };
  if (!item.is_text_masked) {
    payload.title = item.draftTitle?.trim() || item.title;
  }
  return payload;
}

export function matchesAdminHabitSearch(item: EnrichedAdminHabitItem, rawQuery: string): boolean {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return true;
  const matchesTitle =
    !item.is_text_masked && (item.draftTitle || item.titolo).toLowerCase().includes(q);
  const matchesUser = (item.username || '').toLowerCase().includes(q);
  const matchesId = String(item.id) === q;
  return matchesTitle || matchesUser || matchesId;
}

export function matchesAdminCountdownSearch(
  item: EnrichedAdminCountdownItem,
  rawQuery: string
): boolean {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return true;
  const matchesTitle =
    !item.is_text_masked && (item.draftTitle || item.title).toLowerCase().includes(q);
  const matchesUser = (item.username || '').toLowerCase().includes(q);
  const matchesId = String(item.id) === q;
  return matchesTitle || matchesUser || matchesId;
}
