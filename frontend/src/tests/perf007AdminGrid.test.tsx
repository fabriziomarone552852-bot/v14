// src/tests/perf007AdminGrid.test.tsx
import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import axios from 'axios';

vi.mock('idb-keyval', () => {
  const mem = new Map<string, unknown>();
  return {
    get: vi.fn(async (k: string) => mem.get(k)),
    set: vi.fn(async (k: string, v: unknown) => {
      mem.set(k, v);
    }),
    del: vi.fn(async (k: string) => {
      mem.delete(k);
    }),
    entries: vi.fn(async () => Array.from(mem.entries())),
  };
});
import { AdminEventsDataGridRow } from '@/components/admin/events/AdminEventsDataGridRow';
import { AdminTasksDataGridRow } from '@/components/admin/tasks/AdminTasksDataGridRow';
import { AdminGridPaginationFooter } from '@/components/admin/common/AdminGridPaginationFooter';
import { AdminSelectionBar } from '@/components/admin/common/AdminSelectionBar';
import { AdminFeedbackStats } from '@/components/admin/feedback/AdminFeedbackStats';
import {
  formatAdminBulkDeleteMessage,
  formatAdminSingleDeleteLabel,
  sanitizeAdminEventUpdatePayload,
  sanitizeAdminTaskUpdatePayload,
} from '@/components/admin/common/adminGridUtils';
import type { AdminEventItem } from '@/api/adminEventsApi';
import type { AdminTaskItem } from '@/api/adminTasksApi';
import type { SystemUserItem } from '@/api/adminApi';
import { useOutboxStore } from '@/offline/outboxStore';
import { useNetworkStore } from '@/offline/networkManager';
import { processOutboxQueue, type OfflineSyncRejectionDetail } from '@/offline/syncEngine';

const sampleUsers: SystemUserItem[] = [
  {
    id: 2,
    username: 'fap_distro',
    email: 'fap@example.com',
    is_superuser: true,
    must_change_password: false,
    tasks_count: 14,
    events_count: 84,
    shopping_groups_count: 1,
  },
  {
    id: 4,
    username: 'dana.darc',
    email: 'dana@example.com',
    is_superuser: false,
    must_change_password: false,
    tasks_count: 18,
    events_count: 254,
    shopping_groups_count: 1,
  },
];

describe('PERF-007 Admin Grids — Privacy, Payload Sanitization & Transparency', () => {
  it('renders masked event row as read-only *** with anomaly badge and no editable text input', () => {
    const maskedEvent: AdminEventItem = {
      id: 42,
      user_id: 4,
      username: 'dana.darc',
      titolo: '***',
      descrizione: '***',
      luogo: '***',
      data_inizio: '2026-12-20T10:00:00Z',
      data_fine: '2026-12-20T09:00:00Z',
      tutto_il_giorno: false,
      user_category_id: null,
      category_name: null,
      rrule: null,
      is_text_masked: true,
      has_anomaly: true,
      anomaly_types: ['invalid_dates'],
    };

    const html = renderToStaticMarkup(
      <table>
        <tbody>
          <AdminEventsDataGridRow
            event={maskedEvent}
            isDirty={false}
            isSelected={false}
            disabled={false}
            users={sampleUsers}
            categories={[]}
            onToggleSelect={() => {}}
            onCellChange={() => {}}
            onSaveRow={() => {}}
            onRevertRow={() => {}}
            onDeleteEvent={() => {}}
          />
        </tbody>
      </table>
    );

    expect(html).toContain('***');
    expect(html).toContain('Date incoerenti');
    expect(html).toContain('dana.darc');
    expect(html).not.toContain('placeholder="Titolo impegno..."');
    expect(html).not.toContain('placeholder="Luogo..."');
    expect(html).not.toContain('<option value="2">fap_distro</option>');
  });

  it('renders own unmasked event and task rows with editable title and location inputs', () => {
    const ownEvent: AdminEventItem = {
      id: 7,
      user_id: 2,
      username: 'fap_distro',
      titolo: 'Dentista Mio',
      luogo: 'Studio Rossi',
      data_inizio: '2026-12-28T10:00:00Z',
      data_fine: '2026-12-28T11:00:00Z',
      tutto_il_giorno: false,
      is_text_masked: false,
      has_anomaly: false,
      anomaly_types: [],
    };
    const evHtml = renderToStaticMarkup(
      <table>
        <tbody>
          <AdminEventsDataGridRow
            event={ownEvent}
            isDirty={false}
            isSelected={false}
            disabled={false}
            users={sampleUsers}
            categories={[]}
            onToggleSelect={() => {}}
            onCellChange={() => {}}
            onSaveRow={() => {}}
            onRevertRow={() => {}}
            onDeleteEvent={() => {}}
          />
        </tbody>
      </table>
    );
    expect(evHtml).toContain('Dentista Mio');
    expect(evHtml).toContain('placeholder="Titolo impegno..."');
    expect(evHtml).toContain('placeholder="Luogo..."');

    const maskedTask: AdminTaskItem = {
      id: 99,
      user_id: 4,
      username: 'dana.darc',
      titolo: '***',
      luogo: '***',
      data_start: '2026-08-01T08:00:00Z',
      data_scadenza: '2026-08-10T08:00:00Z',
      priorita: 'Alta',
      fatto: false,
      is_text_masked: true,
      has_anomaly: true,
      anomaly_types: ['overdue_60d'],
    };
    const tkHtml = renderToStaticMarkup(
      <table>
        <tbody>
          <AdminTasksDataGridRow
            task={maskedTask}
            isDirty={false}
            isSelected={false}
            disabled={false}
            users={sampleUsers}
            categories={[]}
            onToggleSelect={() => {}}
            onCellChange={() => {}}
            onSaveRow={() => {}}
            onRevertRow={() => {}}
            onDeleteTask={() => {}}
          />
        </tbody>
      </table>
    );
    expect(tkHtml).toContain('***');
    expect(tkHtml).toContain('Scaduto &gt;60gg');
    expect(tkHtml).toContain('dana.darc');
    expect(tkHtml).not.toContain('placeholder="Titolo attività..."');
    expect(tkHtml).not.toContain('placeholder="Luogo..."');
    expect(tkHtml).not.toContain('<option value="2">fap_distro</option>');
  });

  it('strips titolo/descrizione/luogo AND user_id when sanitizing masked rows so *** or hijack can never be sent', () => {
    const evPayload = sanitizeAdminEventUpdatePayload(
      {
        titolo: '***',
        descrizione: '***',
        luogo: '***',
        data_inizio: '2026-12-29T09:00:00Z',
        user_id: 2,
        username: 'fap_distro',
      },
      true
    );
    expect(evPayload).toEqual({
      data_inizio: '2026-12-29T09:00:00Z',
    });

    const tkPayload = sanitizeAdminTaskUpdatePayload(
      {
        titolo: '***',
        descrizione: '***',
        luogo: '***',
        user_id: 2,
        priorita: 'Bassa',
        fatto: true,
      },
      true
    );
    expect(tkPayload).toEqual({
      priorita: 'Bassa',
      fatto: true,
    });

    // Unmasked own row keeps private text fields and user_id
    const ownPayload = sanitizeAdminEventUpdatePayload(
      { titolo: 'Titolo Reale', luogo: 'Casa', user_id: 4 },
      false
    );
    expect(ownPayload).toEqual({ titolo: 'Titolo Reale', luogo: 'Casa', user_id: 4 });
  });

  it('formats explicit selection, pagination and no-false-zero feedback stats', () => {
    const msg = formatAdminBulkDeleteMessage({
      entityPlural: 'impegni',
      selectedCount: 12,
      loadedCount: 50,
      filteredCount: 458,
    });
    expect(msg).toContain('12 impegni');
    expect(msg).toContain('50 caricati');
    expect(msg).toContain('458 totali filtrati');
    expect(msg).toContain('Le righe non caricate non verranno toccate');

    expect(
      formatAdminSingleDeleteLabel({
        entitySingular: "l'impegno",
        id: 42,
        title: '***',
        username: 'dana.darc',
        isTextMasked: true,
      })
    ).toBe("l'impegno #42 (di dana.darc)");

    const selHtml = renderToStaticMarkup(
      <AdminSelectionBar
        selectedCount={5}
        loadedCount={50}
        filteredCount={458}
        entityPlural="impegni"
        onClearSelection={() => {}}
        onBulkDelete={() => {}}
      />
    );
    expect(selHtml).toContain('Le righe non caricate non sono incluse');

    const footerHtml = renderToStaticMarkup(
      <AdminGridPaginationFooter
        loadedCount={50}
        filteredCount={458}
        totalCount={458}
        hasMore={true}
        isFetchingNextPage={false}
        onLoadMore={() => {}}
        itemLabel="impegni"
      />
    );
    expect(footerHtml).toContain('Carica altri');
    expect(footerHtml).toContain('50');
    expect(footerHtml).toContain('458');

    const loadingStatsHtml = renderToStaticMarkup(
      <AdminFeedbackStats
        total={0}
        newCount={0}
        inProgressCount={0}
        resolvedCount={0}
        hasLoaded={false}
      />
    );
    expect(loadingStatsHtml).toContain('—');
    expect(loadingStatsHtml).not.toContain('>0<');
  });
});

describe('PERF-007 Offline Outbox Replay — 403 rejection on masked admin PATCH', () => {
  beforeEach(async () => {
    await useOutboxStore.getState().clear();
    useOutboxStore.setState({ isInitialized: true, items: [] });
    useNetworkStore.setState({
      isOnline: true,
      isServerReachable: true,
      syncState: 'idle',
      pendingCount: 0,
      checkReachability: vi.fn().mockResolvedValue(true),
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('dequeues rejected 403 admin PATCH containing *** without loop and notifies UI', async () => {
    const rejections: OfflineSyncRejectionDetail[] = [];
    const fakeWindow = new EventTarget();
    const listener = (ev: Event) => {
      rejections.push((ev as CustomEvent<OfflineSyncRejectionDetail>).detail);
    };
    fakeWindow.addEventListener('offline-sync-rejected', listener);
    vi.stubGlobal('window', fakeWindow);

    await useOutboxStore.getState().enqueue({
      url: '/admin/events/42',
      method: 'PATCH',
      data: { titolo: '***' },
    });
    await useOutboxStore.getState().enqueue({
      url: '/admin/tasks/99',
      method: 'PATCH',
      data: { titolo: '***', luogo: '***' },
    });
    await useOutboxStore.getState().enqueue({
      url: '/admin/events/42',
      method: 'PATCH',
      data: { user_id: 2 },
    });

    const forbiddenErr = Object.assign(new Error('Forbidden'), {
      isAxiosError: true,
      response: {
        status: 403,
        data: {
          detail:
            'Non puoi modificare titolo, descrizione o luogo di elementi appartenenti ad altri utenti.',
        },
      },
    });
    vi.spyOn(axios, 'isAxiosError').mockReturnValue(true);
    axios.defaults.adapter = async () => {
      throw forbiddenErr;
    };

    try {
      const result = await processOutboxQueue();
      expect(result.processed).toBe(3);
      expect(result.succeeded).toBe(0);
      expect(result.failed).toBe(3);
      expect(useOutboxStore.getState().items).toHaveLength(0);
      expect(rejections).toHaveLength(3);
      expect(rejections[0].status).toBe(403);
      expect(rejections[2].status).toBe(403);
      expect(rejections[0].message).toContain('altri utenti');
    } finally {
      fakeWindow.removeEventListener('offline-sync-rejected', listener);
      vi.unstubAllGlobals();
      delete axios.defaults.adapter;
    }
  });
});
