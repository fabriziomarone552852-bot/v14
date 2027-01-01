// src/components/trackers/shared/detail/friendSectionAdapter.ts
// Adattatori puri e condivisi per la Sezione Amici unificata (Blocco 4D / 7B-3)
// su Film, Serie TV, Puntate e Libri — zero duplicazione, zero `any`.
import type {
  FriendMediaDetailPageResponse,
  FriendMediaLogEntry,
  FriendsMediaType,
} from '@/types/friendsSection';
import type { ReviewComment, UnifiedReviewData } from '@/types/trackers';
import { getBookFormatLabel } from '@/types/books';
import type { FriendReviewCardItem } from './FriendDetailReviewsView';
import type { ReviewVisibilityType } from './ReviewVisibilityBadge';

const MONTHS_SHORT_IT = [
  'gen', 'feb', 'mar', 'apr', 'mag', 'giu',
  'lug', 'ago', 'set', 'ott', 'nov', 'dic',
];

/** Formatta una data ISO `YYYY-MM-DD` (già in Europe/Rome dal server) in stile italiano compatto. */
export function formatFriendActivityDate(
  entry: Pick<FriendMediaLogEntry, 'is_private' | 'activity_date' | 'activity_year' | 'activity_date_precision'>,
  mediaType: FriendsMediaType
): string | null {
  if (entry.is_private) return null;
  if (entry.activity_date) {
    const parts = entry.activity_date.split('-');
    if (parts.length === 3) {
      const y = Number(parts[0]);
      const m = Number(parts[1]);
      const d = Number(parts[2]);
      if (Number.isFinite(y) && m >= 1 && m <= 12 && d >= 1 && d <= 31) {
        return `${d} ${MONTHS_SHORT_IT[m - 1]} ${y}`;
      }
    }
  }
  if (entry.activity_date_precision === 'year' && entry.activity_year) {
    return String(entry.activity_year);
  }
  if (mediaType === 'book') return 'Letto nel passato';
  if (mediaType === 'series' || mediaType === 'episode') return 'Vista nel passato';
  return 'Visto nel passato';
}

export function mapFriendLogEntryToCardItem(
  entry: FriendMediaLogEntry,
  mediaType: FriendsMediaType
): FriendReviewCardItem {
  const vis = (entry.review_visibility || 'friends_only') as ReviewVisibilityType;
  return {
    id: entry.log_id,
    rating: entry.rating,
    displayStars: entry.display_stars,
    roundedHalfStars: entry.rounded_half_stars,
    isPrivate: entry.is_private,
    dateStr: entry.is_private ? null : entry.activity_date,
    dateLabel: formatFriendActivityDate(entry, mediaType),
    notes: entry.is_private ? null : entry.notes,
    review_visibility: vis,
    commentsCount: entry.is_private ? 0 : entry.comments_count,
    platformName: entry.is_private ? null : entry.platform_name,
    formatLabel:
      !entry.is_private && mediaType === 'book' && entry.format
        ? getBookFormatLabel(entry.format)
        : null,
    tags: entry.is_private ? [] : entry.tags,
  };
}

export function mapFriendLogEntryToUnifiedReview(params: {
  entry: FriendMediaLogEntry;
  friendName: string;
  friendAvatar?: string | null;
  mediaType: FriendsMediaType;
}): UnifiedReviewData {
  const { entry, friendName, friendAvatar, mediaType } = params;
  const comments: ReviewComment[] = entry.is_private
    ? []
    : (entry.comments || []).map((c) => ({
        id: c.id,
        author_id: c.author_id,
        author_name: c.author_name,
        author_avatar: c.author_avatar ?? undefined,
        text: c.text,
        created_at: c.created_at,
      }));

  const formatOrPlatform =
    !entry.is_private && mediaType === 'book' && entry.format
      ? getBookFormatLabel(entry.format)
      : !entry.is_private
      ? entry.platform_name
      : null;

  return {
    id: entry.log_id,
    author_id: String(entry.friend_id),
    author_name: friendName,
    author_avatar: friendAvatar || '',
    rating: entry.rounded_half_stars ?? (entry.rating != null ? entry.rating / 2 : 0),
    notes: entry.is_private ? '' : entry.notes || '',
    updated_at: entry.is_private ? '' : entry.activity_date || '',
    comments,
    tags: entry.is_private ? [] : entry.tags,
    is_mine: false,
    review_visibility: (entry.review_visibility || 'friends_only') as ReviewVisibilityType,
    viewing_platform_name: formatOrPlatform,
    original_log: undefined,
  };
}

export function buildFriendDetailSubtitle(
  detail: Pick<
    FriendMediaDetailPageResponse,
    'media_type' | 'activity_label' | 'reviews_label' | 'display_stars' | 'ratings_count'
  > | null | undefined
): string | null {
  if (!detail) return null;
  const parts: string[] = [];
  if (detail.activity_label) parts.push(detail.activity_label);
  if (
    detail.media_type === 'series' &&
    detail.reviews_label &&
    detail.reviews_label !== detail.activity_label
  ) {
    parts.push(detail.reviews_label);
  }
  if (detail.display_stars) {
    parts.push(`Media ${detail.display_stars}`);
  } else {
    parts.push('Nessun voto');
  }
  return parts.join(' · ');
}

/**
 * Regola condivisa Blocco 7B-3 per il badge accanto a "Recensioni & Citazioni"
 * su Film, Serie TV e Libri:
 * conta SOLO le proprie voci con voto (`rating > 0`) o testo (`notes`), più le citazioni.
 * A zero il badge non viene mostrato.
 */
export function countOwnReviewsAndQuotes(
  logs: ReadonlyArray<{ rating?: number | null; notes?: string | null }>,
  quotesCount: number
): number {
  const meaningfulLogs = logs.filter(
    (l) =>
      (typeof l.rating === 'number' && Number.isFinite(l.rating) && l.rating > 0) ||
      Boolean(l.notes && l.notes.trim().length > 0)
  ).length;
  return meaningfulLogs + Math.max(0, quotesCount);
}
