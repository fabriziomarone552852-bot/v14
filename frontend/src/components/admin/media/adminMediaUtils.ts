// src/components/admin/media/adminMediaUtils.ts
import type {
  AdminMediaListUpdatePayload,
  AdminMediaQuoteUpdatePayload,
} from '@/api/adminMediaApi';
import type {
  EnrichedAdminMediaListItem,
  EnrichedAdminMediaQuoteItem,
  EnrichedAdminViewingPlatformItem,
} from './types';

export function buildAdminMediaListUpdatePayload(
  item: EnrichedAdminMediaListItem
): AdminMediaListUpdatePayload | null {
  if (item.is_text_masked) {
    return null;
  }
  return {
    name: (item.draftName || item.name).trim(),
    description:
      item.draftDescription !== undefined
        ? item.draftDescription
          ? item.draftDescription.trim() || null
          : null
        : item.description,
    visibility: item.draftVisibility || item.visibility,
  };
}

export function buildAdminMediaQuoteUpdatePayload(
  item: EnrichedAdminMediaQuoteItem
): AdminMediaQuoteUpdatePayload | null {
  if (item.is_text_masked) {
    return null;
  }
  return {
    quote_text: (item.draftQuoteText || item.quote_text).trim(),
  };
}

export function matchesAdminPlatformSearch(
  item: EnrichedAdminViewingPlatformItem,
  rawQuery: string
): boolean {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return true;
  const matchesName = (item.draftName || item.name).toLowerCase().includes(q);
  const matchesUser = (item.username || '').toLowerCase().includes(q);
  const matchesId = String(item.id) === q;
  return matchesName || matchesUser || matchesId;
}

export function matchesAdminMediaListSearch(
  item: EnrichedAdminMediaListItem,
  rawQuery: string
): boolean {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return true;
  const matchesText =
    !item.is_text_masked &&
    ((item.draftName || item.name).toLowerCase().includes(q) ||
      (item.draftDescription || item.description || '').toLowerCase().includes(q));
  const matchesUser = (item.username || '').toLowerCase().includes(q);
  const matchesId = String(item.id) === q;
  return matchesText || matchesUser || matchesId;
}

export function matchesAdminMediaQuoteSearch(
  item: EnrichedAdminMediaQuoteItem,
  rawQuery: string
): boolean {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return true;
  const matchesText =
    !item.is_text_masked && (item.draftQuoteText || item.quote_text).toLowerCase().includes(q);
  const matchesTitle = item.media_title.toLowerCase().includes(q);
  const matchesUser = (item.username || '').toLowerCase().includes(q);
  const matchesId = String(item.id) === q;
  return matchesText || matchesTitle || matchesUser || matchesId;
}
