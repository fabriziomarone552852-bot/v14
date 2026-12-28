// frontend/src/utils/externalCacheUtils.ts

/**
 * Formatta un timestamp ISO UTC (`cached_at` / `last_synced_at`) in formato italiano
 * leggibile nel fuso orario locale / `Europe/Rome` (es. "28/12 10:15" o "28/12/2026 10:15").
 */
export function formatItalianCacheTimestamp(
  isoUtc?: string | null,
  includeYear: boolean = false
): string {
  if (!isoUtc) return '';
  const parsed = new Date(isoUtc);
  if (Number.isNaN(parsed.getTime())) return '';

  try {
    const formatter = new Intl.DateTimeFormat('it-IT', {
      timeZone: 'Europe/Rome',
      day: '2-digit',
      month: '2-digit',
      ...(includeYear ? { year: 'numeric' } : {}),
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    });
    return formatter.format(parsed).replace(',', '');
  } catch {
    return parsed.toLocaleString('it-IT', {
      day: '2-digit',
      month: '2-digit',
      ...(includeYear ? { year: 'numeric' } : {}),
      hour: '2-digit',
      minute: '2-digit',
    });
  }
}

/**
 * Formatta una data YYYY-MM-DD in DD/MM/YYYY senza shift di fuso orario.
 */
export function formatItalianIsoDate(isoDate?: string | null): string {
  if (!isoDate) return '';
  const parts = isoDate.slice(0, 10).split('-');
  if (parts.length !== 3) return isoDate;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}
