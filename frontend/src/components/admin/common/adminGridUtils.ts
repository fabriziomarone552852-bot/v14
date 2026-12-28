// src/components/admin/common/adminGridUtils.ts
import type { AdminEventItem, AdminEventUpdatePayload } from '@/api/adminEventsApi';
import type { AdminTaskItem, AdminTaskUpdatePayload } from '@/api/adminTasksApi';

export const ADMIN_PRIVATE_TEXT_FIELDS = new Set<string>(['titolo', 'descrizione', 'luogo']);

export function isAdminPrivateTextField(field: string): boolean {
  return ADMIN_PRIVATE_TEXT_FIELDS.has(field);
}

export function toInputDateTime(isoStr?: string | null): string {
  if (!isoStr) return '';
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function sanitizeAdminEventUpdatePayload(
  draft: Partial<AdminEventItem>,
  isTextMasked: boolean
): AdminEventUpdatePayload {
  const payload: AdminEventUpdatePayload = {};
  if (!isTextMasked) {
    if ('titolo' in draft && draft.titolo !== undefined) payload.titolo = draft.titolo;
    if ('descrizione' in draft) payload.descrizione = draft.descrizione ?? null;
    if ('luogo' in draft) payload.luogo = draft.luogo ?? null;
  }
  if ('data_inizio' in draft && draft.data_inizio !== undefined) payload.data_inizio = draft.data_inizio;
  if ('data_fine' in draft) payload.data_fine = draft.data_fine ?? null;
  if ('tutto_il_giorno' in draft && draft.tutto_il_giorno !== undefined) {
    payload.tutto_il_giorno = draft.tutto_il_giorno;
  }
  if ('user_category_id' in draft) {
    payload.user_category_id = draft.user_category_id === null ? 0 : draft.user_category_id;
  }
  if ('user_id' in draft && draft.user_id !== undefined) payload.user_id = draft.user_id;
  if ('rrule' in draft) payload.rrule = draft.rrule ?? null;
  return payload;
}

export function sanitizeAdminTaskUpdatePayload(
  draft: Partial<AdminTaskItem>,
  isTextMasked: boolean
): AdminTaskUpdatePayload {
  const payload: AdminTaskUpdatePayload = {};
  if (!isTextMasked) {
    if ('titolo' in draft && draft.titolo !== undefined) payload.titolo = draft.titolo;
    if ('descrizione' in draft) payload.descrizione = draft.descrizione ?? null;
    if ('luogo' in draft) payload.luogo = draft.luogo ?? null;
  }
  if ('data_start' in draft && draft.data_start !== undefined) payload.data_start = draft.data_start;
  if ('data_scadenza' in draft) payload.data_scadenza = draft.data_scadenza ?? null;
  if ('priorita' in draft && draft.priorita !== undefined) payload.priorita = draft.priorita;
  if ('fatto' in draft && draft.fatto !== undefined) payload.fatto = draft.fatto;
  if ('user_category_id' in draft) {
    payload.user_category_id = draft.user_category_id === null ? 0 : draft.user_category_id;
  }
  if ('user_id' in draft && draft.user_id !== undefined) payload.user_id = draft.user_id;
  return payload;
}

export function formatAdminAnomalyLabel(code: string): string {
  switch (code) {
    case 'missing_title':
      return 'Titolo mancante';
    case 'invalid_dates':
      return 'Date incoerenti';
    case 'overdue_60d':
      return 'Scaduto >60gg';
    default:
      return code;
  }
}

export function formatAdminBulkDeleteMessage(params: {
  entityPlural: string;
  selectedCount: number;
  loadedCount: number;
  filteredCount: number;
}): string {
  const { entityPlural, selectedCount, loadedCount, filteredCount } = params;
  return (
    `Stai per eliminare definitivamente ${selectedCount} ${entityPlural} selezionati ` +
    `(tra i ${loadedCount} caricati nella pagina su ${filteredCount} totali filtrati). ` +
    `Le righe non caricate non verranno toccate.`
  );
}

export function formatAdminSingleDeleteLabel(params: {
  entitySingular: string;
  id: number;
  title: string;
  username: string;
  isTextMasked?: boolean;
}): string {
  if (params.isTextMasked) {
    return `${params.entitySingular} #${params.id} (di ${params.username})`;
  }
  return `${params.entitySingular} "${params.title}" (#${params.id})`;
}
