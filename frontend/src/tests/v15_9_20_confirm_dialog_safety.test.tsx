// src/tests/v15_9_20_confirm_dialog_safety.test.tsx
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  executeBackHandler,
  registerBackHandler,
  resetBackButtonManagerForTests,
} from '@/utils/backButtonManager';

type StateSetter<T> = T | ((prev: T) => T);
interface EffectRecord {
  deps: ReadonlyArray<unknown> | undefined;
  callback: () => void | (() => void);
  cleanup: (() => void) | void;
  pending: boolean;
}

const hookRuntime = {
  states: [] as unknown[],
  refs: [] as Array<{ current: unknown }>,
  effects: [] as Array<EffectRecord | undefined>,
  cursor: 0,
  dirty: false,
};

function resetHooks(): void {
  for (const eff of hookRuntime.effects) {
    if (eff && typeof eff.cleanup === 'function') {
      eff.cleanup();
    }
  }
  hookRuntime.states = [];
  hookRuntime.refs = [];
  hookRuntime.effects = [];
  hookRuntime.cursor = 0;
  hookRuntime.dirty = false;
}

function depsEqual(
  prev: ReadonlyArray<unknown> | undefined,
  next: ReadonlyArray<unknown> | undefined
): boolean {
  if (!prev || !next || prev.length !== next.length) return false;
  for (let i = 0; i < prev.length; i += 1) {
    if (!Object.is(prev[i], next[i])) return false;
  }
  return true;
}

vi.mock('react', async () => {
  const actual = await vi.importActual<typeof import('react')>('react');
  return {
    ...actual,
    default: actual,
    useState: <T,>(initial: T | (() => T)): [T, (next: StateSetter<T>) => void] => {
      const idx = hookRuntime.cursor++;
      if (!(idx in hookRuntime.states)) {
        hookRuntime.states[idx] =
          typeof initial === 'function' ? (initial as () => T)() : initial;
      }
      const setState = (next: StateSetter<T>) => {
        const prev = hookRuntime.states[idx] as T;
        const resolved =
          typeof next === 'function' ? (next as (p: T) => T)(prev) : next;
        if (!Object.is(prev, resolved)) {
          hookRuntime.states[idx] = resolved;
          hookRuntime.dirty = true;
        }
      };
      return [hookRuntime.states[idx] as T, setState];
    },
    useRef: <T,>(initial: T): { current: T } => {
      const idx = hookRuntime.cursor++;
      if (!hookRuntime.refs[idx]) {
        hookRuntime.refs[idx] = { current: initial };
      }
      return hookRuntime.refs[idx] as { current: T };
    },
    useEffect: (callback: () => void | (() => void), deps?: ReadonlyArray<unknown>): void => {
      const idx = hookRuntime.cursor++;
      const existing = hookRuntime.effects[idx];
      if (!existing || !depsEqual(existing.deps, deps)) {
        hookRuntime.effects[idx] = {
          deps,
          callback,
          cleanup: existing?.cleanup,
          pending: true,
        };
      }
    },
  };
});

vi.mock('react-dom', () => ({
  createPortal: (node: unknown) => node,
}));

interface ReactNodeLike {
  type?: unknown;
  props?: {
    role?: string;
    onClick?: (e: { stopPropagation: () => void }) => void;
    children?: unknown;
  };
}

function findElements(node: unknown, predicate: (el: ReactNodeLike) => boolean): ReactNodeLike[] {
  const results: ReactNodeLike[] = [];
  if (!node || typeof node !== 'object') return results;
  if (Array.isArray(node)) {
    for (const item of node) {
      results.push(...findElements(item, predicate));
    }
    return results;
  }
  const el = node as ReactNodeLike;
  if (predicate(el)) {
    results.push(el);
  }
  if (el.props && 'children' in el.props) {
    results.push(...findElements(el.props.children, predicate));
  }
  return results;
}

import ConfirmDialog from '@/components/shared/dialog/ConfirmDialog';

function mountConfirmDialog(props: Parameters<typeof ConfirmDialog>[0]): unknown {
  let tree: unknown = null;
  for (let pass = 0; pass < 5; pass += 1) {
    hookRuntime.cursor = 0;
    hookRuntime.dirty = false;
    tree = ConfirmDialog(props);
    for (const eff of hookRuntime.effects) {
      if (eff?.pending) {
        if (typeof eff.cleanup === 'function') {
          eff.cleanup();
        }
        eff.pending = false;
        eff.cleanup = eff.callback();
      }
    }
    if (!hookRuntime.dirty) break;
  }
  return tree;
}

describe('v15.9.20 UI-LEGACY-001 — Sicurezza ConfirmDialog (Annulla, Back, Escape, Tocco Fuori)', () => {
  const keydownListeners = new Set<(e: KeyboardEvent) => void>();

  beforeEach(() => {
    resetHooks();
    resetBackButtonManagerForTests();
    keydownListeners.clear();

    vi.stubGlobal('document', { body: {} });
    vi.stubGlobal('window', {
      addEventListener: (event: string, listener: (e: KeyboardEvent) => void) => {
        if (event === 'keydown') keydownListeners.add(listener);
      },
      removeEventListener: (event: string, listener: (e: KeyboardEvent) => void) => {
        if (event === 'keydown') keydownListeners.delete(listener);
      },
    });
  });

  afterEach(() => {
    resetHooks();
    resetBackButtonManagerForTests();
    vi.unstubAllGlobals();
  });

  it('Annulla, tocco fuori, Escape e tasto Indietro Android non eseguono mai onConfirm', () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();

    const tree = mountConfirmDialog({
      isOpen: true,
      title: 'Elimina elemento',
      message: 'Confermi eliminazione?',
      confirmText: 'Elimina',
      cancelText: 'Annulla',
      onConfirm,
      onCancel,
    });

    // 1. Tocco fuori (backdrop) -> chiama onCancel, mai onConfirm
    const backdrops = findElements(tree, (el) => el.props?.role === 'dialog');
    expect(backdrops.length).toBe(1);
    const stopPropagation = vi.fn();
    backdrops[0].props?.onClick?.({ stopPropagation });
    expect(stopPropagation).toHaveBeenCalledTimes(1);
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onConfirm).not.toHaveBeenCalled();

    // 2. Pulsante Annulla -> chiama onCancel, mai onConfirm
    const buttons = findElements(tree, (el) => el.type === 'button');
    const cancelBtn = buttons.find((b) => b.props?.children === 'Annulla');
    const confirmBtn = buttons.find((b) => b.props?.children === 'Elimina');
    expect(cancelBtn).toBeDefined();
    expect(confirmBtn).toBeDefined();

    cancelBtn?.props?.onClick?.({ stopPropagation: vi.fn() });
    expect(onCancel).toHaveBeenCalledTimes(2);
    expect(onConfirm).not.toHaveBeenCalled();

    // 3. Tasto Escape su PC -> chiama onCancel, mai onConfirm
    const escEvent = {
      key: 'Escape',
      preventDefault: vi.fn(),
      stopPropagation: vi.fn(),
    } as unknown as KeyboardEvent;
    keydownListeners.forEach((fn) => fn(escEvent));
    expect(escEvent.preventDefault).toHaveBeenCalledTimes(1);
    expect(onCancel).toHaveBeenCalledTimes(3);
    expect(onConfirm).not.toHaveBeenCalled();

    // 4. Tasto Indietro Android: priorità 100 vince anche su modali sottostanti registrati a priorità 10
    const underlyingModalBack = vi.fn();
    registerBackHandler(underlyingModalBack, 10);
    const handled = executeBackHandler();
    expect(handled).toBe(true);
    expect(onCancel).toHaveBeenCalledTimes(4);
    expect(underlyingModalBack).not.toHaveBeenCalled();
    expect(onConfirm).not.toHaveBeenCalled();

    // 5. Solo il clic esplicito su Conferma / Elimina esegue l'azione
    confirmBtn?.props?.onClick?.({ stopPropagation: vi.fn() });
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });
});
