// src/components/admin/common/adminGridUtils.ts
import type { AdminEventItem, AdminEventUpdatePayload } from '@/api/adminEventsApi';
import type { AdminTaskItem, AdminTaskUpdatePayload } from '@/api/adminTasksApi';

export const ADMIN_PRIVATE_TEXT_FIELDS = new Set<string>(['titolo', 'descrizione', 'luogo']);
export const ADMIN_MASKED_LOCKED_FIELDS = new Set<string>([
  'titolo',
  'descrizione',
  'luogo',
  'user_id',
  'username',
]);

export function isAdminPrivateTextField(field: string): boolean {
  return ADMIN_PRIVATE_TEXT_FIELDS.has(field);
}

export function isAdminLockedMaskedField(field: string): boolean {
  return ADMIN_MASKED_LOCKED_FIELDS.has(field);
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
    if ('user_id' in draft && draft.user_id !== undefined) payload.user_id = draft.user_id;
  }
  if ('data_inizio' in draft && draft.data_inizio !== undefined) payload.data_inizio = draft.data_inizio;
  if ('data_fine' in draft) payload.data_fine = draft.data_fine ?? null;
  if ('tutto_il_giorno' in draft && draft.tutto_il_giorno !== undefined) {
    payload.tutto_il_giorno = draft.tutto_il_giorno;
  }
  if ('user_category_id' in draft) {
    payload.user_category_id = draft.user_category_id === null ? 0 : draft.user_category_id;
  }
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
    if ('user_id' in draft && draft.user_id !== undefined) payload.user_id = draft.user_id;
  }
  if ('data_start' in draft && draft.data_start !== undefined) payload.data_start = draft.data_start;
  if ('data_scadenza' in draft) payload.data_scadenza = draft.data_scadenza ?? null;
  if ('priorita' in draft && draft.priorita !== undefined) payload.priorita = draft.priorita;
  if ('fatto' in draft && draft.fatto !== undefined) payload.fatto = draft.fatto;
  if ('user_category_id' in draft) {
    payload.user_category_id = draft.user_category_id === null ? 0 : draft.user_category_id;
  }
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

export interface AdminOwnerCountBreakdown {
  username: string;
  count: number;
}

export function summarizeSelectedOtherUsers<
  T extends { id: number; user_id: number; username: string; is_text_masked?: boolean },
>(
  items: T[],
  selectedIds: number[]
): { otherUsersCount: number; otherUsersBreakdown: AdminOwnerCountBreakdown[] } {
  const selectedSet = new Set(selectedIds);
  const byUser = new Map<string, number>();
  let otherUsersCount = 0;

  for (const item of items) {
    if (!selectedSet.has(item.id)) continue;
    if (!item.is_text_masked) continue;
    otherUsersCount += 1;
    const ownerLabel = item.username?.trim() || `User #${item.user_id}`;
    byUser.set(ownerLabel, (byUser.get(ownerLabel) ?? 0) + 1);
  }

  const otherUsersBreakdown = Array.from(byUser.entries())
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .map(([username, count]) => ({ username, count }));

  return { otherUsersCount, otherUsersBreakdown };
}

export function formatAdminLinkedTasksWarning(linkedTasksCount?: number): string {
  if (!linkedTasksCount || linkedTasksCount <= 0) return '';
  return linkedTasksCount === 1
    ? 'Verrà eliminata anche 1 attività collegata.'
    : `Verranno eliminate anche ${linkedTasksCount} attività collegate.`;
}

export function formatAdminBulkDeleteMessage(params: {
  entityPlural: string;
  selectedCount: number;
  loadedCount: number;
  filteredCount: number;
  otherUsersCount?: number;
  otherUsersBreakdown?: AdminOwnerCountBreakdown[];
  linkedTasksCount?: number;
}): string {
  const {
    entityPlural,
    selectedCount,
    loadedCount,
    filteredCount,
    otherUsersCount,
    otherUsersBreakdown,
    linkedTasksCount,
  } = params;

  const parts: string[] = [
    `Stai per eliminare definitivamente ${selectedCount} ${entityPlural} selezionati ` +
      `(tra i ${loadedCount} caricati nella pagina su ${filteredCount} totali filtrati). ` +
      `Le righe non caricate non verranno toccate.`,
  ];

  const linkedWarning = formatAdminLinkedTasksWarning(linkedTasksCount);
  if (linkedWarning) {
    parts.push(linkedWarning);
  }

  if (otherUsersCount && otherUsersCount > 0) {
    const details = (otherUsersBreakdown ?? [])
      .map((entry) => `${entry.username}: ${entry.count}`)
      .join(', ');
    parts.push(
      otherUsersCount === 1
        ? `Attenzione: 1 elemento appartiene a un altro utente (${details}).`
        : `Attenzione: ${otherUsersCount} elementi appartengono ad altri utenti (${details}).`
    );
  } else if (otherUsersCount === 0) {
    parts.push('Tutti gli elementi selezionati appartengono al tuo account.');
  }

  return parts.join(' ');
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
