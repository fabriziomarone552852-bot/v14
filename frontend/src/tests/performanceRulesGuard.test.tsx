// src/tests/performanceRulesGuard.test.tsx
import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import {
  formatAdminBulkDeleteMessage,
  formatAdminLinkedTasksWarning,
} from '@/components/admin/common/adminGridUtils';
import { AdminMaintenanceSection } from '@/components/admin/AdminMaintenanceSection';
import { AdminUsersTable } from '@/components/admin/users/AdminUsersTable';
import type { SystemUserItem } from '@/api/adminApi';
import type { UserResponse } from '@/types/auth';

const mockAuthState: { user: UserResponse | null } = {
  user: {
    id: 99,
    username: 'other_super',
    email: 'other@ex.it',
    is_superuser: true,
    can_manage_backups: false,
  },
};

vi.mock('@/context/AuthContext', () => ({
  useAuth: () => ({
    user: mockAuthState.user,
    token: 'test-token',
    isAuthenticated: true,
  }),
}));

vi.mock('@/context/ConfirmContext', () => ({
  useConfirm: () => ({
    confirm: vi.fn(),
  }),
}));

const SRC_ROOT = path.resolve(__dirname, '..');

function walkFiles(dir: string, exts: Set<string>, out: string[] = []): string[] {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      walkFiles(full, exts, out);
    } else if (exts.has(path.extname(entry.name))) {
      out.push(full);
    }
  }
  return out;
}

function toRelPosix(fullPath: string): string {
  return path.relative(SRC_ROOT, fullPath).split(path.sep).join('/');
}

/**
 * ALLOWLIST ESPLICITE E MOTIVATE (v15.9.19 Blocco 5)
 * Qualsiasi nuovo file fuori da queste liste fa fallire immediatamente i test.
 */
const ALLOWED_LEGACY_INTEGER_NUMBER_INPUTS = new Set<string>([
  'components/admin/codes/AdminCodeCreateModal.tsx', // sort_order intero legacy
  'components/admin/users/AdminUserEditModal.tsx', // max_subtask_depth intero legacy
  'components/archive/shopping/ShoppingPriceFilterModal.tsx', // filtro legacy desktop
  'components/settings/TaskHierarchySection.tsx', // profondità intera 1..10 legacy
  'components/shared/utils/RecurrenceEditor.tsx', // intervallo/conteggio intero RRULE legacy
  'mobile/components/modals/event/MobileEventRecurrenceFrequencyRow.tsx', // intervallo intero RRULE legacy
  'mobile/components/trackers/shared/stats/MobileStatsMonthlyTrendCard.tsx', // selettore anno intero legacy
]);

const ALLOWED_LEGACY_WINDOW_DIALOGS = new Set<string>([
  'components/admin/categories/useAdminCategoriesLogic.ts',
  'components/admin/shopping/useAdminShoppingMergeLogic.ts',
  'components/archive/shopping/price/ShoppingEditBatchModal.tsx',
  'components/shared/shopping/group/useShoppingGroupDetailLogic.ts',
  'components/shared/shopping/ShoppingGroupMembersModal.tsx',
  'hooks/shopping/useShoppingGroupActions.ts',
  'mobile/components/modals/shopping/group/useMobileShoppingGroupDetailLogic.ts',
  'mobile/components/modals/MobileCountdownHubModal.tsx',
  'mobile/components/shopping/picker/useMobileShoppingListPickerLogic.ts',
  'mobile/hooks/useMobileDaySelection.ts',
  'mobile/hooks/useMobileHomeLogic.ts',
]);

const ALLOWED_LOADING_SUBCOMPONENTS_PARENT_HANDLES_RETRY = new Set<string>([
  'components/admin/AdminReceiptQuickEntrySection.tsx',
  'components/admin/broadcast/AdminBroadcastSection.tsx',
  'components/admin/categories/AdminCategoriesSection.tsx',
  'components/admin/events/AdminEventsDataGridFilters.tsx',
  'components/admin/habits_goals/AdminHabitsGoalsSection.tsx',
  'components/admin/maintenance/AdminDatabaseBackupsCard.tsx',
  'components/admin/media/AdminMediaSection.tsx',
  'components/admin/shopping/AdminShoppingDataGridSection.tsx',
  'components/admin/tasks/AdminTasksDataGridFilters.tsx',
  'components/archive/shopping/ShoppingArchiveGroupsTab.tsx',
  'components/archive/shopping/ShoppingArchiveListsTab.tsx',
  'components/archive/shopping/ShoppingArchiveProductsTab.tsx',
  'components/archive/shopping/price/ProductPriceSidePanel.tsx',
  'components/archive/tasks/TaskFamilyPanel.tsx',
  'components/settings/WeatherSettingsCard.tsx',
  'components/shared/feedback/FeedbackScreenshotField.tsx',
  'components/shared/feedback/PageLoadingState.tsx',
  'components/shared/shopping/ShoppingGroupsAndListsColumn.tsx',
  'components/shared/shopping/ShoppingItemPriceHistoryPanel.tsx',
  'components/shared/shopping/ShoppingItemsList.tsx',
  'components/shared/shopping/group/ShoppingGroupMembersSection.tsx',
  'components/shared/shopping/purchased/ShoppingPurchasedItemInfoSection.tsx',
  'components/trackers/movies/UpcomingMovieCalendarWidget.tsx',
  'components/trackers/movies/UpcomingMoviesWidget.tsx',
  'components/trackers/movies/detail/MovieDetailHeader.tsx',
  'components/trackers/movies/detail/MovieOverviewTab.tsx',
  'components/trackers/movies/detail/MovieSagaTab.tsx',
  'components/trackers/series/detail/SeasonsTab.tsx',
  'components/trackers/series/detail/SeriesDetailHeader.tsx',
  'components/trackers/series/detail/SeriesOverviewTab.tsx',
  'components/trackers/shared/LoadMoreButton.tsx',
  'components/trackers/shared/UserStreamingProvidersModal.tsx',
  'mobile/components/modals/MobileBaseModal.tsx',
  'mobile/components/modals/shopping/group/MobileShoppingGroupMembersSection.tsx',
  'mobile/components/modals/shopping/price/MobileProductPriceBatchesList.tsx',
  'mobile/components/modals/shopping/purchased/MobilePurchasedItemPurchaseInfoCard.tsx',
  'mobile/components/trackers/movies/MobileMovieSearchResults.tsx',
  'mobile/components/trackers/movies/cinema/MobileCinemaOverviewView.tsx',
  'mobile/components/trackers/movies/detail/MobileMovieOverviewTab.tsx',
  'mobile/components/trackers/movies/detail/MobileMovieSagaTab.tsx',
  'mobile/components/trackers/series/MobileTVSeriesSearchResults.tsx',
  'mobile/components/trackers/series/TimelineLoadingCard.tsx',
  'mobile/components/trackers/series/detail/MobileSeriesOverviewTab.tsx',
  'mobile/components/trackers/series/detail/MobileSeriesSeasonsTab.tsx',
  'mobile/components/trackers/series/detail/MobileTVSeriesDetailModal.tsx',
  'mobile/components/trackers/shared/MobileUserStreamingProvidersModal.tsx',
]);

describe('v15.9.19 Blocco 5 — Guardie Automatiche Regole Frontend (Prestazioni, UI & Sicurezza)', () => {
  const appTsxFiles = walkFiles(SRC_ROOT, new Set(['.tsx'])).filter(
    (f) => !f.includes('.test.')
  );
  const appAllFiles = walkFiles(SRC_ROOT, new Set(['.ts', '.tsx'])).filter(
    (f) => !f.includes('.test.')
  );

  it('vieta nuovi <input type="number"> in tutto frontend/src/', () => {
    const violations: string[] = [];
    for (const file of appTsxFiles) {
      const rel = toRelPosix(file);
      const src = fs.readFileSync(file, 'utf-8');
      if (/type=["']number["']/.test(src) && !ALLOWED_LEGACY_INTEGER_NUMBER_INPUTS.has(rel)) {
        violations.push(rel);
      }
    }
    expect(violations).toEqual([]);
  });

  it('garantisce refetchOnWindowFocus: false in main.tsx e zero loop .map() con chiamate GET', () => {
    const mainSrc = fs.readFileSync(path.join(SRC_ROOT, 'main.tsx'), 'utf-8');
    expect(mainSrc).toMatch(/refetchOnWindowFocus\s*:\s*false/);

    const burstViolations: string[] = [];
    for (const file of appTsxFiles) {
      const src = fs.readFileSync(file, 'utf-8');
      if (/\.map\([\s\S]{0,400}\b(api\.get|apiClient\.get|fetch)\(/.test(src)) {
        burstViolations.push(toRelPosix(file));
      }
    }
    expect(burstViolations).toEqual([]);
  });

  it('verifica onTouchCancel su tutte le viste che usano useMobileHorizontalSlidePages', () => {
    const missingCancel: string[] = [];
    for (const file of appTsxFiles) {
      const src = fs.readFileSync(file, 'utf-8');
      if (src.includes('useMobileHorizontalSlidePages') && !src.includes('onTouchCancel')) {
        missingCancel.push(toRelPosix(file));
      }
    }
    expect(missingCancel).toEqual([]);
  });

  it('vieta nuovi window.alert() / window.confirm() nativi', () => {
    const violations: string[] = [];
    for (const file of appAllFiles) {
      const rel = toRelPosix(file);
      const src = fs.readFileSync(file, 'utf-8');
      const withoutLineComments = src
        .split('\n')
        .filter((line) => !line.trim().startsWith('*') && !line.trim().startsWith('//'))
        .join('\n');
      if (
        /\bwindow\.(alert|confirm)\s*\(/.test(withoutLineComments) &&
        !ALLOWED_LEGACY_WINDOW_DIALOGS.has(rel)
      ) {
        violations.push(rel);
      }
    }
    expect(violations).toEqual([]);
  });

  it('vieta nuovi componenti con "Caricamento" privi di "Riprova" o gestione errore/guardia', () => {
    const violations: string[] = [];
    for (const file of appTsxFiles) {
      const rel = toRelPosix(file);
      const src = fs.readFileSync(file, 'utf-8');
      if (
        src.includes('Caricamento') &&
        !/(Riprova|useQueryLoadGuard|QueryLoadIssueBanner|PageErrorState|useWatchCalendarLoadGuard|onRetry|retry|isError|error)/.test(
          src
        ) &&
        !ALLOWED_LOADING_SUBCOMPONENTS_PARENT_HANDLES_RETRY.has(rel)
      ) {
        violations.push(rel);
      }
    }
    expect(violations).toEqual([]);
  });

  it('nasconde card Backup/Seeds e azioni su account protetti (1,2) agli altri SuperUser', () => {
    const users: SystemUserItem[] = [
      {
        id: 1,
        username: 'admin',
        email: 'a@ex.it',
        is_superuser: true,
        is_protected_admin: true,
        must_change_password: false,
        tasks_count: 1,
        events_count: 1,
        shopping_groups_count: 1,
      },
      {
        id: 20,
        username: 'alice',
        email: 'al@ex.it',
        is_superuser: false,
        is_protected_admin: false,
        must_change_password: false,
        tasks_count: 2,
        events_count: 2,
        shopping_groups_count: 0,
      },
    ];

    // SuperUser non autorizzato ai backup (can_manage_backups=false)
    mockAuthState.user = {
      id: 99,
      username: 'other_super',
      email: 'other@ex.it',
      is_superuser: true,
      can_manage_backups: false,
    };
    const maintHiddenHtml = renderToStaticMarkup(
      <AdminMaintenanceSection users={users} onRefresh={async () => {}} />
    );
    expect(maintHiddenHtml).not.toContain('Backup &amp; Restore Generale Database');
    expect(maintHiddenHtml).not.toContain('Scarica ZIP Seeds');
    expect(maintHiddenHtml).toContain('Riallineamento Sequenze Database');

    const usersLockedHtml = renderToStaticMarkup(
      <AdminUsersTable
        users={users}
        onStartEdit={() => {}}
        onStartResetPassword={() => {}}
        onToggleActive={() => {}}
        onPurgeUser={() => {}}
      />
    );
    expect(usersLockedHtml).toContain('Account protetto');

    // Admin autorizzato ai backup (can_manage_backups=true)
    mockAuthState.user = {
      id: 2,
      username: 'fap_distro',
      email: 'fap@ex.it',
      is_superuser: true,
      can_manage_backups: true,
    };
    const maintVisibleHtml = renderToStaticMarkup(
      <AdminMaintenanceSection users={users} onRefresh={async () => {}} />
    );
    expect(maintVisibleHtml).toContain('Backup &amp; Restore Generale Database');
    expect(maintVisibleHtml).toContain('Scarica ZIP Seeds');
  });

  it('mostra il numero di attività collegate nella conferma eliminazione eventi senza titoli', () => {
    expect(formatAdminLinkedTasksWarning(0)).toBe('');
    expect(formatAdminLinkedTasksWarning(1)).toBe('Verrà eliminata anche 1 attività collegata.');
    expect(formatAdminLinkedTasksWarning(4)).toBe('Verranno eliminate anche 4 attività collegate.');

    const bulkMsg = formatAdminBulkDeleteMessage({
      entityPlural: 'impegni',
      selectedCount: 2,
      loadedCount: 20,
      filteredCount: 40,
      otherUsersCount: 1,
      otherUsersBreakdown: [{ username: 'dana.darc', count: 1 }],
      linkedTasksCount: 3,
    });
    expect(bulkMsg).toContain('Verranno eliminate anche 3 attività collegate.');
    expect(bulkMsg).toContain('dana.darc: 1');
    expect(bulkMsg).not.toContain('***');
  });
});
