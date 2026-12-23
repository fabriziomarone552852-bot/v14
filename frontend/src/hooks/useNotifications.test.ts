import { describe, expect, it } from 'vitest';
import {
  ARCHIVE_NOTIFICATIONS_PAGE_SIZE,
  BELL_NOTIFICATIONS_LIMIT,
  NOTIFICATIONS_STALE_TIME_MS,
  flattenUniqueNotifications,
} from './useNotifications';
import type { NotificationResponse } from '@/types/notifications';

function makeNotification(id: number): NotificationResponse {
  return {
    id,
    interaction_type: 'SYSTEM_ALERT',
    author_id: null,
    recipient_id: 1,
    reference_id: null,
    content: `Notifica ${id}`,
    created_at: '2026-12-23T10:00:00Z',
    read_at: null,
  };
}

describe('useNotifications v15.9.13 helpers & constants', () => {
  it('configures 3-minute staleTime and limit=50 for bell and archive pages', () => {
    expect(NOTIFICATIONS_STALE_TIME_MS).toBe(180_000);
    expect(BELL_NOTIFICATIONS_LIMIT).toBe(50);
    expect(ARCHIVE_NOTIFICATIONS_PAGE_SIZE).toBe(50);
  });

  it('deduplicates notifications across cursor pages while preserving descending order', () => {
    const pages = [
      [makeNotification(105), makeNotification(104), makeNotification(103)],
      [makeNotification(103), makeNotification(102), makeNotification(101)],
    ];
    const flat = flattenUniqueNotifications(pages);
    expect(flat.map((n) => n.id)).toEqual([105, 104, 103, 102, 101]);
  });
});
