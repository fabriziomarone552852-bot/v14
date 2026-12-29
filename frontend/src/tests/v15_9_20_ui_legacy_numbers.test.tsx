// src/tests/v15_9_20_ui_legacy_numbers.test.tsx
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { sanitizeIntegerString } from '@/utils/decimalUtils';

vi.mock('react-dom', async () => {
  const actual = await vi.importActual<typeof import('react-dom')>('react-dom');
  return {
    ...actual,
    createPortal: (node: React.ReactNode) => node,
  };
});
import { AdminCodeCreateModal } from '@/components/admin/codes/AdminCodeCreateModal';
import { AdminUserEditModal } from '@/components/admin/users/AdminUserEditModal';
import { ShoppingPriceFilterModal, type ShoppingPriceFilterState } from '@/components/archive/shopping/ShoppingPriceFilterModal';
import { TaskHierarchySection } from '@/components/settings/TaskHierarchySection';
import { RecurrenceEditor } from '@/components/shared/utils/RecurrenceEditor';
import { MobileEventRecurrenceFrequencyRow } from '@/mobile/components/modals/event/MobileEventRecurrenceFrequencyRow';
import { MobileStatsMonthlyTrendCard } from '@/mobile/components/trackers/shared/stats/MobileStatsMonthlyTrendCard';
import type { SystemUserItem } from '@/api/adminApi';

interface InputElementLike {
  type?: unknown;
  props?: {
    type?: string;
    inputMode?: string;
    id?: string;
    value?: string | number;
    onChange?: (e: { target: { value: string } }) => void;
    onBlur?: () => void;
    children?: unknown;
  };
}

function collectInputs(node: unknown, out: InputElementLike[] = []): InputElementLike[] {
  if (!node || typeof node !== 'object') return out;
  if (Array.isArray(node)) {
    for (const item of node) collectInputs(item, out);
    return out;
  }
  const el = node as InputElementLike;
  if (el.type === 'input') {
    out.push(el);
  }
  if (el.props && 'children' in el.props) {
    collectInputs(el.props.children, out);
  }
  return out;
}

describe('v15.9.20 UI-LEGACY-001 — Campi numerici senza <input type="number">', () => {
  beforeEach(() => {
    vi.stubGlobal('window', {
      innerWidth: 1280,
      innerHeight: 800,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    });
    vi.stubGlobal('document', { body: {} });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('sanitizeIntegerString gestisce cifre, campo vuoto, caratteri non validi e segno negativo opzionale', () => {
    expect(sanitizeIntegerString('')).toBe('');
    expect(sanitizeIntegerString('12abc3')).toBe('123');
    expect(sanitizeIntegerString('-42')).toBe('42');
    expect(sanitizeIntegerString('-42', { allowNegative: true })).toBe('-42');
    expect(sanitizeIntegerString('--12a-3', { allowNegative: true })).toBe('-123');
    expect(sanitizeIntegerString('-', { allowNegative: true })).toBe('-');
  });

  it('AdminCodeCreateModal usa inputMode="numeric", accetta vuoto e negativi per sort_order', () => {
    let formState = {
      code_type: 'shopping_unit',
      code_value: 'pz',
      code_name: 'Pezzi',
      display_name: '',
      sort_order: '0',
      notes: '',
    };
    const setForm: React.Dispatch<React.SetStateAction<typeof formState>> = (updater) => {
      formState = typeof updater === 'function' ? updater(formState) : updater;
    };

    const html = renderToStaticMarkup(
      <AdminCodeCreateModal
        isOpen={true}
        onClose={() => {}}
        form={formState}
        setForm={setForm}
        submitting={false}
        onSubmit={async () => {}}
      />
    );
    expect(html).not.toContain('type="number"');
    expect(html).toContain('inputMode="numeric"');

    const tree = AdminCodeCreateModal({
      isOpen: true,
      onClose: () => {},
      form: formState,
      setForm,
      submitting: false,
      onSubmit: async () => {},
    });
    const numericInput = collectInputs(tree).find((i) => i.props?.inputMode === 'numeric');
    expect(numericInput?.props?.type).toBe('text');

    numericInput?.props?.onChange?.({ target: { value: '' } });
    expect(formState.sort_order).toBe('');
    expect(Number(formState.sort_order) || 0).toBe(0);

    numericInput?.props?.onChange?.({ target: { value: '-15x' } });
    expect(formState.sort_order).toBe('-15');
    expect(Number(formState.sort_order) || 0).toBe(-15);
  });

  it('AdminUserEditModal rispetta range 1..10 e campo vuoto per max_subtask_depth_user', () => {
    const editingUser: SystemUserItem = {
      id: 20,
      username: 'alice',
      email: 'alice@ex.it',
      is_superuser: false,
      is_protected_admin: false,
      must_change_password: false,
      tasks_count: 0,
      events_count: 0,
      shopping_groups_count: 0,
    };
    let editForm: {
      username: string;
      email: string;
      is_superuser: boolean;
      max_subtask_depth_user: number | '';
      must_change_password: boolean;
    } = {
      username: 'alice',
      email: 'alice@ex.it',
      is_superuser: false,
      max_subtask_depth_user: 3,
      must_change_password: false,
    };
    const setEditForm: React.Dispatch<React.SetStateAction<typeof editForm>> = (updater) => {
      editForm = typeof updater === 'function' ? updater(editForm) : updater;
    };

    const html = renderToStaticMarkup(
      <AdminUserEditModal
        editingUser={editingUser}
        editForm={editForm}
        setEditForm={setEditForm}
        saving={false}
        onClose={() => {}}
        onSubmit={async () => {}}
      />
    );
    expect(html).not.toContain('type="number"');
    expect(html).toContain('inputMode="numeric"');

    const tree = AdminUserEditModal({
      editingUser,
      editForm,
      setEditForm,
      saving: false,
      onClose: () => {},
      onSubmit: async () => {},
    });
    const numericInput = collectInputs(tree).find((i) => i.props?.inputMode === 'numeric');

    numericInput?.props?.onChange?.({ target: { value: '' } });
    expect(editForm.max_subtask_depth_user).toBe('');

    numericInput?.props?.onChange?.({ target: { value: '99' } });
    expect(editForm.max_subtask_depth_user).toBe(10);

    numericInput?.props?.onChange?.({ target: { value: '0' } });
    expect(editForm.max_subtask_depth_user).toBe(1);

    numericInput?.props?.onChange?.({ target: { value: '6abc' } });
    expect(editForm.max_subtask_depth_user).toBe(6);
  });

  it('TaskHierarchySection rispetta i limiti 1..systemMaxDepth e il campo vuoto', () => {
    const onChange = vi.fn();
    const html = renderToStaticMarkup(
      <TaskHierarchySection maxDepth={3} onMaxDepthChange={onChange} systemMaxDepth={7} />
    );
    expect(html).not.toContain('type="number"');
    expect(html).toContain('inputMode="numeric"');

    const tree = TaskHierarchySection({
      maxDepth: 3,
      onMaxDepthChange: onChange,
      systemMaxDepth: 7,
    });
    const depthInput = collectInputs(tree).find((i) => i.props?.id === 'settings-max-depth');
    expect(depthInput?.props?.type).toBe('text');
    expect(depthInput?.props?.inputMode).toBe('numeric');

    depthInput?.props?.onChange?.({ target: { value: '' } });
    expect(onChange).toHaveBeenLastCalledWith('');

    depthInput?.props?.onChange?.({ target: { value: '5' } });
    expect(onChange).toHaveBeenLastCalledWith(5);

    onChange.mockClear();
    depthInput?.props?.onChange?.({ target: { value: '9' } });
    expect(onChange).not.toHaveBeenCalled();

    depthInput?.props?.onChange?.({ target: { value: '0' } });
    expect(onChange).not.toHaveBeenCalled();
  });

  it('RecurrenceEditor e MobileEventRecurrenceFrequencyRow usano inputMode="numeric" con min=1 e ripristino "1" su blur', () => {
    const htmlDesktop = renderToStaticMarkup(
      <RecurrenceEditor
        interval="2"
        onIntervalChange={() => {}}
        freq="WEEKLY"
        onFreqChange={() => {}}
        untilDate=""
        onUntilDateChange={() => {}}
      />
    );
    expect(htmlDesktop).not.toContain('type="number"');
    expect(htmlDesktop).toContain('inputMode="numeric"');

    const htmlMobile = renderToStaticMarkup(
      <MobileEventRecurrenceFrequencyRow
        rruleInterval="2"
        setRruleInterval={() => {}}
        rruleFreq="WEEKLY"
        rruleUntil=""
        setRruleUntil={() => {}}
        activeDatePicker={null}
        setActiveDatePicker={() => {}}
        onOpenFreqModal={() => {}}
      />
    );
    expect(htmlMobile).not.toContain('type="number"');
    expect(htmlMobile).toContain('inputMode="numeric"');

    const setInterval = vi.fn();
    const mobileTree = MobileEventRecurrenceFrequencyRow({
      rruleInterval: '',
      setRruleInterval: setInterval,
      rruleFreq: 'DAILY',
      rruleUntil: '',
      setRruleUntil: () => {},
      activeDatePicker: null,
      setActiveDatePicker: () => {},
      onOpenFreqModal: () => {},
    });
    const mobileInput = collectInputs(mobileTree).find((i) => i.props?.inputMode === 'numeric');
    mobileInput?.props?.onChange?.({ target: { value: '0' } });
    expect(setInterval).toHaveBeenLastCalledWith('');
    mobileInput?.props?.onChange?.({ target: { value: '3abc' } });
    expect(setInterval).toHaveBeenLastCalledWith('3');
    mobileInput?.props?.onBlur?.();
    expect(setInterval).toHaveBeenLastCalledWith('1');
  });

  it('ShoppingPriceFilterModal e MobileStatsMonthlyTrendCard non renderizzano <input type="number">', () => {
    const filters: ShoppingPriceFilterState = {
      keyword: '',
      lookbackValue: 1,
      lookbackUnit: 'years',
    };
    const filterHtml = renderToStaticMarkup(
      <ShoppingPriceFilterModal
        isOpen={true}
        onClose={() => {}}
        filters={filters}
        onFilterChange={() => {}}
        onReset={() => {}}
        hasActiveFilters={false}
      />
    );
    expect(filterHtml).not.toContain('type="number"');
    expect(filterHtml).toContain('inputMode="numeric"');

    const trendHtml = renderToStaticMarkup(
      <MobileStatsMonthlyTrendCard
        selectedYear="2026"
        onYearChange={() => {}}
        goalCurrent={10}
        goalTarget={50}
        onSaveGoal={() => {}}
        entries={[{ period: 'Gennaio', value: 5, unitLabel: ' film' }]}
      />
    );
    expect(trendHtml).not.toContain('type="number"');
  });
});
