// src/tests/perf007AdminPrivacy4b.test.tsx
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import {
  formatAdminBulkDeleteMessage,
  isAdminLockedMaskedField,
  summarizeSelectedOtherUsers,
} from '@/components/admin/common/adminGridUtils';
import { AdminEventsDataGridRow } from '@/components/admin/events/AdminEventsDataGridRow';
import { AdminHabitsRoutinesTable } from '@/components/admin/habits_goals/AdminHabitsRoutinesTable';
import { AdminCountdownsTable } from '@/components/admin/habits_goals/AdminCountdownsTable';
import {
  buildAdminCountdownUpdatePayload,
  buildAdminHabitUpdatePayload,
  matchesAdminCountdownSearch,
  matchesAdminHabitSearch,
} from '@/components/admin/habits_goals/adminHabitsGoalsUtils';
import { AdminMediaListsTable } from '@/components/admin/media/AdminMediaListsTable';
import { AdminMediaQuotesTable } from '@/components/admin/media/AdminMediaQuotesTable';
import {
  buildAdminMediaListUpdatePayload,
  buildAdminMediaQuoteUpdatePayload,
  matchesAdminMediaListSearch,
  matchesAdminMediaQuoteSearch,
} from '@/components/admin/media/adminMediaUtils';
import { AdminShoppingDataGridRow } from '@/components/admin/shopping/AdminShoppingDataGridRow';
import { buildAdminShoppingBatchUpdatePayload } from '@/components/admin/shopping/useAdminShoppingDataGridMutations';
import type { AdminEventItem, AdminCategoryOption } from '@/api/adminEventsApi';
import type { SystemUserItem } from '@/api/adminApi';
import type { ItemBatchRecord } from '@/types/shopping';

const users: SystemUserItem[] = [
  { id: 2, username: 'fap_distro', email: 'f@x.it', is_superuser: true, must_change_password: false, tasks_count: 1, events_count: 1, shopping_groups_count: 1 },
  { id: 4, username: 'dana.darc', email: 'd@x.it', is_superuser: false, must_change_password: false, tasks_count: 2, events_count: 2, shopping_groups_count: 1 },
];

const categories: AdminCategoryOption[] = [
  { id: 10, user_id: 2, username: 'fap_distro', category_name: 'admin_cat', genre: 3 },
  { id: 20, user_id: 4, username: 'dana.darc', category_name: 'dana_cat', genre: 3 },
];

describe('Blocco 4B — Ownership Lock, Bulk Delete Ownership Warning & Other Admin Sections Privacy', () => {
  it('locks user_id/username on masked rows and filters categories strictly to row owner', () => {
    expect(isAdminLockedMaskedField('user_id')).toBe(true);
    expect(isAdminLockedMaskedField('username')).toBe(true);
    expect(isAdminLockedMaskedField('data_inizio')).toBe(false);

    const ev: AdminEventItem = {
      id: 42,
      user_id: 4,
      username: 'dana.darc',
      titolo: '***',
      data_inizio: '2026-12-28T10:00:00Z',
      tutto_il_giorno: false,
      is_text_masked: true,
    };
    const html = renderToStaticMarkup(
      <table>
        <tbody>
          <AdminEventsDataGridRow
            event={ev}
            isDirty={false}
            isSelected={false}
            disabled={false}
            users={users}
            categories={categories}
            onToggleSelect={() => {}}
            onCellChange={() => {}}
            onSaveRow={() => {}}
            onRevertRow={() => {}}
            onDeleteEvent={() => {}}
          />
        </tbody>
      </table>
    );
    expect(html).toContain('dana.darc');
    expect(html).toContain('dana_cat');
    expect(html).not.toContain('admin_cat');
    expect(html).not.toContain('<option value="2">fap_distro</option>');
  });

  it('builds bulk-delete confirmation listing other users breakdown without any titles', () => {
    const rows = [
      { id: 1, user_id: 2, username: 'fap_distro', titolo: 'Mio Segreto', is_text_masked: false },
      { id: 2, user_id: 4, username: 'dana.darc', titolo: '***', is_text_masked: true },
      { id: 3, user_id: 4, username: 'dana.darc', titolo: '***', is_text_masked: true },
      { id: 4, user_id: 5, username: 'gaia', titolo: '***', is_text_masked: true },
    ];
    const summary = summarizeSelectedOtherUsers(rows, [1, 2, 3, 4]);
    expect(summary).toEqual({
      otherUsersCount: 3,
      otherUsersBreakdown: [
        { username: 'dana.darc', count: 2 },
        { username: 'gaia', count: 1 },
      ],
    });
    const msg = formatAdminBulkDeleteMessage({
      entityPlural: 'impegni',
      selectedCount: 4,
      loadedCount: 50,
      filteredCount: 120,
      ...summary,
    });
    expect(msg).toContain('3 elementi appartengono ad altri utenti (dana.darc: 2, gaia: 1)');
    expect(msg).not.toContain('Mio Segreto');
    expect(msg).not.toContain('***');

    const ownOnly = summarizeSelectedOtherUsers(rows, [1]);
    const ownMsg = formatAdminBulkDeleteMessage({
      entityPlural: 'attività',
      selectedCount: 1,
      loadedCount: 50,
      filteredCount: 120,
      ...ownOnly,
    });
    expect(ownMsg).toContain('Tutti gli elementi selezionati appartengono al tuo account');
  });

  it('masks other users habits and countdowns in UI and omits titles from update payloads', () => {
    const maskedHabit = {
      id: 11,
      user_id: 4,
      username: 'dana.darc',
      titolo: '***',
      tipo: 'A' as const,
      target: 2,
      logs_count: 5,
      is_text_masked: true,
      draftTitle: '***',
      draftTipo: 'R' as const,
      draftTarget: 3,
    };
    const habHtml = renderToStaticMarkup(
      <AdminHabitsRoutinesTable
        items={[maskedHabit]}
        isDraftDirty={() => false}
        onDraftChange={() => {}}
        onCancelDraft={() => {}}
        onSave={() => {}}
        onDelete={() => {}}
      />
    );
    expect(habHtml).toContain('***');
    expect(habHtml).not.toContain('placeholder="Titolo abitudine o routine..."');
    expect(habHtml).not.toContain('type="number"');

    expect(buildAdminHabitUpdatePayload(maskedHabit)).toEqual({
      tipo: 'R',
      target: 3,
      rrule: undefined,
    });
    expect(matchesAdminHabitSearch(maskedHabit, '***')).toBe(false);
    expect(matchesAdminHabitSearch(maskedHabit, 'dana')).toBe(true);

    const maskedCd = {
      id: 22,
      user_id: 4,
      username: 'dana.darc',
      title: '***',
      target_date: '2027-01-01T00:00:00Z',
      status: 'active' as const,
      created_at: '2026-01-01T00:00:00Z',
      is_text_masked: true,
      draftTitle: '***',
      draftStatus: 'closed' as const,
    };
    const cdHtml = renderToStaticMarkup(
      <AdminCountdownsTable
        items={[maskedCd]}
        isDraftDirty={() => false}
        onDraftChange={() => {}}
        onCancelDraft={() => {}}
        onSave={() => {}}
        onDelete={() => {}}
      />
    );
    expect(cdHtml).toContain('***');
    expect(cdHtml).not.toContain('placeholder="Titolo evento o traguardo..."');
    expect(buildAdminCountdownUpdatePayload(maskedCd)).toEqual({
      target_date: '2027-01-01T00:00:00Z',
      status: 'closed',
    });
    expect(matchesAdminCountdownSearch(maskedCd, '***')).toBe(false);
  });

  it('locks other users private media lists (including visibility) and quotes, and masks shopping admin notes', () => {
    const privList = {
      id: 31,
      user_id: 4,
      username: 'dana.darc',
      name: '***',
      description: '***',
      visibility: 'private',
      items_count: 7,
      created_at: '2026-01-01T00:00:00Z',
      is_text_masked: true,
    };
    const listHtml = renderToStaticMarkup(
      <AdminMediaListsTable
        items={[privList]}
        isDraftDirty={() => false}
        onDraftChange={() => {}}
        onCancelDraft={() => {}}
        onSave={() => {}}
        onDelete={() => {}}
      />
    );
    expect(listHtml).toContain('***');
    expect(listHtml).toContain('Privata');
    expect(listHtml).not.toContain('placeholder="Nome lista..."');
    expect(listHtml).not.toContain('<select');
    expect(buildAdminMediaListUpdatePayload(privList)).toBeNull();
    expect(matchesAdminMediaListSearch(privList, '***')).toBe(false);

    const otherQuote = {
      id: 41,
      user_id: 4,
      username: 'dana.darc',
      media_type: 'tv' as const,
      media_title: 'Severance (S01E01)',
      quote_text: '***',
      created_at: '2026-01-01T00:00:00Z',
      is_text_masked: true,
    };
    const quoteHtml = renderToStaticMarkup(
      <AdminMediaQuotesTable
        items={[otherQuote]}
        isDraftDirty={() => false}
        onDraftChange={() => {}}
        onCancelDraft={() => {}}
        onSave={() => {}}
        onDelete={() => {}}
      />
    );
    expect(quoteHtml).toContain('***');
    expect(quoteHtml).not.toContain('<textarea');
    expect(buildAdminMediaQuoteUpdatePayload(otherQuote)).toBeNull();
    expect(matchesAdminMediaQuoteSearch(otherQuote, '***')).toBe(false);
    expect(matchesAdminMediaQuoteSearch(otherQuote, 'Severance')).toBe(true);

    const maskedBatch: ItemBatchRecord = {
      id: 51,
      productId: 10,
      productName: 'pasta',
      brandId: 2,
      brandName: 'barilla',
      purchaseDate: '2026-12-20',
      quantityPurchased: 1,
      purchasePrice: 1.5,
      unitPrice: 1.5,
      supplierId: 3,
      supplierName: 'esselunga',
      unitName: 'pz',
      listName: 'Lista Altrui',
      notes: '***',
      isNotesMasked: true,
      isAccessible: false,
      isOnSale: false,
    };
    const batchHtml = renderToStaticMarkup(
      <table>
        <tbody>
          <AdminShoppingDataGridRow
            batch={maskedBatch}
            isDirty={false}
            products={[]}
            suppliers={[]}
            brands={[]}
            onCellChange={() => {}}
            onSaveRow={() => {}}
            onRevertRow={() => {}}
            onDeleteBatch={() => {}}
          />
        </tbody>
      </table>
    );
    expect(batchHtml).toContain('***');
    expect(batchHtml).toContain('Note personali di acquisti altrui protette');
    const batchPayload = buildAdminShoppingBatchUpdatePayload(maskedBatch);
    expect('notes' in batchPayload).toBe(false);
    expect(batchPayload.purchasePrice).toBe(1.5);
  });
});
