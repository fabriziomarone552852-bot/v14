import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { paginate } from '@/utils/paginationUtils';

// --- Minimal typed React hook runner per testare l'hook reale senza jsdom ---
type StateSetter<T> = T | ((prev: T) => T);
type EffectEntry = {
  deps: ReadonlyArray<unknown> | undefined;
  cleanup: (() => void) | void;
  callback: () => void | (() => void);
  pending: boolean;
};

interface HookRuntime {
  states: unknown[];
  effects: Array<EffectEntry | undefined>;
  refs: Array<{ current: unknown }>;
  callbacks: Array<{ fn: unknown; deps: ReadonlyArray<unknown> }>;
  cursor: number;
  dirty: boolean;
}

const runtime: HookRuntime = {
  states: [],
  effects: [],
  refs: [],
  callbacks: [],
  cursor: 0,
  dirty: false,
};

function resetHookRuntime(): void {
  for (const eff of runtime.effects) {
    if (eff && typeof eff.cleanup === 'function') {
      eff.cleanup();
    }
  }
  runtime.states = [];
  runtime.effects = [];
  runtime.refs = [];
  runtime.callbacks = [];
  runtime.cursor = 0;
  runtime.dirty = false;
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

vi.mock('react', () => ({
  useState: <T,>(initial: T | (() => T)): [T, (next: StateSetter<T>) => void] => {
    const idx = runtime.cursor++;
    if (!(idx in runtime.states)) {
      runtime.states[idx] =
        typeof initial === 'function' ? (initial as () => T)() : initial;
    }
    const setState = (next: StateSetter<T>) => {
      const prev = runtime.states[idx] as T;
      const resolved =
        typeof next === 'function' ? (next as (p: T) => T)(prev) : next;
      if (!Object.is(prev, resolved)) {
        runtime.states[idx] = resolved;
        runtime.dirty = true;
      }
    };
    return [runtime.states[idx] as T, setState];
  },
  useRef: <T,>(initial: T): { current: T } => {
    const idx = runtime.cursor++;
    if (!runtime.refs[idx]) {
      runtime.refs[idx] = { current: initial };
    }
    return runtime.refs[idx] as { current: T };
  },
  useCallback: <T extends (...args: never[]) => unknown>(
    fn: T,
    deps: ReadonlyArray<unknown>
  ): T => {
    const idx = runtime.cursor++;
    const existing = runtime.callbacks[idx];
    if (!existing || !depsEqual(existing.deps, deps)) {
      runtime.callbacks[idx] = { fn, deps };
    }
    return runtime.callbacks[idx].fn as T;
  },
  useEffect: (
    callback: () => void | (() => void),
    deps?: ReadonlyArray<unknown>
  ): void => {
    const idx = runtime.cursor++;
    const existing = runtime.effects[idx];
    if (!existing || !deps || !depsEqual(existing.deps, deps)) {
      runtime.effects[idx] = {
        deps,
        cleanup: existing?.cleanup,
        callback,
        pending: true,
      };
    }
  },
}));

// Importato dopo vi.mock('react') così usa il runner reale sopra
import { useDynamicPageSize } from './useDynamicPageSize';

// --- Fake DOM + MutationObserver + ResizeObserver fedeli al browser ---
interface FakeChildNode {
  key: string;
  offsetHeight: number;
  placeholder: boolean;
  getAttribute: (name: string) => string | null;
}

interface FakeContainerElement {
  clientWidth: number;
  clientHeight: number;
  children: FakeChildNode[];
  firstElementChild: FakeChildNode | null;
}

class FakeMutationObserver {
  static active: Set<FakeMutationObserver> = new Set();
  private readonly callback: () => void;
  private target: FakeContainerElement | null = null;
  disconnected = false;

  constructor(callback: () => void) {
    this.callback = callback;
  }

  observe(target: FakeContainerElement): void {
    this.target = target;
    this.disconnected = false;
    FakeMutationObserver.active.add(this);
  }

  disconnect(): void {
    this.target = null;
    this.disconnected = true;
    FakeMutationObserver.active.delete(this);
  }

  static notifyChildListChange(target: FakeContainerElement): number {
    let triggered = 0;
    for (const obs of Array.from(FakeMutationObserver.active)) {
      if (obs.target === target && !obs.disconnected) {
        obs.callback();
        triggered += 1;
      }
    }
    return triggered;
  }
}

class FakeResizeObserver {
  static active: Set<FakeResizeObserver> = new Set();
  private readonly callback: () => void;
  private target: FakeContainerElement | null = null;

  constructor(callback: () => void) {
    this.callback = callback;
  }

  observe(target: FakeContainerElement): void {
    this.target = target;
    FakeResizeObserver.active.add(this);
  }

  disconnect(): void {
    this.target = null;
    FakeResizeObserver.active.delete(this);
  }

  static notifyResize(target: FakeContainerElement): void {
    for (const obs of Array.from(FakeResizeObserver.active)) {
      if (obs.target === target) {
        obs.callback();
      }
    }
  }
}

function makeFakeRow(offsetHeight: number, placeholder = false, key = 'row'): FakeChildNode {
  return {
    key,
    offsetHeight,
    placeholder,
    getAttribute: (name: string) =>
      name === 'data-archive-placeholder' && placeholder ? 'true' : null,
  };
}

function createFakeContainer(width: number, height: number): FakeContainerElement {
  return {
    clientWidth: width,
    clientHeight: height,
    children: [],
    firstElementChild: null,
  };
}

function setContainerRows(
  container: FakeContainerElement,
  rows: FakeChildNode[]
): { changed: boolean; observerCalls: number } {
  const prevSig = container.children
    .map((c) => `${c.key}:${c.offsetHeight}:${c.placeholder ? 'p' : 'r'}`)
    .join(',');
  const nextSig = rows
    .map((c) => `${c.key}:${c.offsetHeight}:${c.placeholder ? 'p' : 'r'}`)
    .join(',');
  container.children = rows;
  container.firstElementChild = rows[0] ?? null;
  if (prevSig === nextSig) {
    return { changed: false, observerCalls: 0 };
  }
  const observerCalls = FakeMutationObserver.notifyChildListChange(container);
  return { changed: true, observerCalls };
}

function flushEffects(): void {
  for (const eff of runtime.effects) {
    if (eff && eff.pending) {
      eff.pending = false;
      if (typeof eff.cleanup === 'function') {
        eff.cleanup();
      }
      eff.cleanup = eff.callback();
    }
  }
}

function renderHook<T>(fn: () => T): T {
  runtime.cursor = 0;
  runtime.dirty = false;
  const result = fn();
  flushEffects();
  return result;
}

describe('useDynamicPageSize — anti-freeze pagination & variable row height regression', () => {
  const originalMutationObserver = globalThis.MutationObserver;
  const originalResizeObserver = globalThis.ResizeObserver;

  beforeEach(() => {
    resetHookRuntime();
    FakeMutationObserver.active.clear();
    FakeResizeObserver.active.clear();
    globalThis.MutationObserver = FakeMutationObserver as unknown as typeof MutationObserver;
    globalThis.ResizeObserver = FakeResizeObserver as unknown as typeof ResizeObserver;
  });

  afterEach(() => {
    resetHookRuntime();
    globalThis.MutationObserver = originalMutationObserver;
    globalThis.ResizeObserver = originalResizeObserver;
  });

  it('non entra mai in loop infinito scorrendo tutte le 36 pagine avanti e indietro con prodotti senza prezzo (49px vs 58px)', () => {
    // Esatta distribuzione reale di test-smart (285 prodotti, 7 senza prezzo a 49px)
    const noPriceIndices = new Set([0, 56, 80, 82, 125, 175, 188]);
    const catalog = Array.from({ length: 285 }, (_, idx) => ({
      id: idx + 1,
      height: noPriceIndices.has(idx) ? 49 : 58,
    }));

    // Esatto container desktop 1440x782 (bodyH=468) che dava 36 pagine e bloccava pag 8 (Coca cola, idx 56) e pag 11 (Fagioli, idx 80)
    const container = createFakeContainer(1180, 468);
    const invoke = () =>
      useDynamicPageSize({
        rowHeight: 50,
        defaultPageSize: 10,
        minItems: 3,
        maxItems: 30,
      });

    let hook = renderHook(invoke);
    hook.containerRef(container as unknown as HTMLDivElement);
    hook = renderHook(invoke);

    const settlePage = (page: number): { pageSize: number; totalPages: number; loops: number } => {
      let loops = 0;
      const MAX_LOOPS = 25;
      while (loops < MAX_LOOPS) {
        loops += 1;
        const { paginatedItems, totalPages } = paginate(catalog, page, hook.pageSize);
        const rows = paginatedItems.map((item) => makeFakeRow(item.height, false, `p-${item.id}`));
        setContainerRows(container, rows);
        if (!runtime.dirty) {
          return { pageSize: hook.pageSize, totalPages, loops };
        }
        hook = renderHook(invoke);
      }
      return {
        pageSize: hook.pageSize,
        totalPages: paginate(catalog, page, hook.pageSize).totalPages,
        loops,
      };
    };

    // Scorrimento AVANTI: tutte le 36 pagine (inclusa pagina 8 con Coca cola e pagina 11 con Fagioli red kidney)
    for (let page = 1; page <= 36; page += 1) {
      const res = settlePage(page);
      expect(res.loops, `loop infinito andando avanti a pagina ${page}`).toBeLessThan(5);
    }

    // Scorrimento INDIETRO: dalla 36 fino alla 1
    for (let page = 36; page >= 1; page -= 1) {
      const res = settlePage(page);
      expect(res.loops, `loop infinito tornando indietro a pagina ${page}`).toBeLessThan(5);
    }

    // Verifica anche stabilità costante di pageSize=8 / totalPages=36 fin da pagina 1
    const p1 = settlePage(1);
    expect(p1.pageSize).toBe(8);
    expect(p1.totalPages).toBe(36);
  });

  it('non entra mai in loop neppure con righe di altezze anomale o estreme (16px..260px) su qualsiasi pagina', () => {
    const anomalousHeights = [16, 28, 49, 58, 72, 110, 260, 40, 58, 58];
    const catalog = Array.from({ length: 180 }, (_, idx) => ({
      id: idx + 1,
      height: anomalousHeights[idx % anomalousHeights.length],
    }));

    const container = createFakeContainer(1200, 500);
    const invoke = () =>
      useDynamicPageSize({
        rowHeight: 50,
        defaultPageSize: 8,
        minItems: 3,
        maxItems: 30,
      });

    let hook = renderHook(invoke);
    hook.containerRef(container as unknown as HTMLDivElement);
    hook = renderHook(invoke);

    const totalPagesInit = paginate(catalog, 1, hook.pageSize).totalPages;
    for (let page = 1; page <= Math.min(totalPagesInit, 30); page += 1) {
      let loops = 0;
      while (loops < 20) {
        loops += 1;
        const { paginatedItems } = paginate(catalog, page, hook.pageSize);
        setContainerRows(
          container,
          paginatedItems.map((it) => makeFakeRow(it.height, false, `a-${it.id}`))
        );
        if (!runtime.dirty) break;
        hook = renderHook(invoke);
      }
      expect(loops, `loop anomalo a pagina ${page}`).toBeLessThan(5);
    }
  });

  it('ignora il placeholder di caricamento (spinner 210px) e misura correttamente appena arrivano le righe reali', () => {
    const container = createFakeContainer(1180, 468);
    const invoke = () =>
      useDynamicPageSize({
        rowHeight: 50,
        defaultPageSize: 10,
        minItems: 3,
        maxItems: 30,
      });

    let hook = renderHook(invoke);
    hook.containerRef(container as unknown as HTMLDivElement);
    hook = renderHook(invoke);

    // Stato loading: 1 solo div centrato da 210px marcato placeholder
    setContainerRows(container, [makeFakeRow(210, true)]);
    if (runtime.dirty) hook = renderHook(invoke);
    // Non deve collassare a minItems=3 per colpa dello spinner!
    expect(hook.pageSize).toBeGreaterThanOrEqual(8);

    // Arrivano le righe reali: prima riga 49px, resto 58px -> deve misurare 58px -> pageSize = 8
    setContainerRows(container, [
      makeFakeRow(49),
      makeFakeRow(58),
      makeFakeRow(58),
      makeFakeRow(58),
    ]);
    if (runtime.dirty) hook = renderHook(invoke);
    expect(hook.pageSize).toBe(8);
  });

  it('aggiorna pageSize al ridimensionamento finestra e blocca oscillazioni ResizeObserver (footer toggle)', () => {
    const container = createFakeContainer(1180, 468);
    const invoke = () =>
      useDynamicPageSize({
        rowHeight: 50,
        defaultPageSize: 10,
        minItems: 3,
        maxItems: 30,
      });

    let hook = renderHook(invoke);
    hook.containerRef(container as unknown as HTMLDivElement);
    hook = renderHook(invoke);

    setContainerRows(container, [makeFakeRow(58), makeFakeRow(58), makeFakeRow(58)]);
    if (runtime.dirty) hook = renderHook(invoke);
    expect(hook.pageSize).toBe(8);

    // Resize verticale verso l'alto: da 468px a 640px -> floor(636 / 58) = 10
    container.clientHeight = 640;
    FakeResizeObserver.notifyResize(container);
    if (runtime.dirty) hook = renderHook(invoke);
    expect(hook.pageSize).toBe(10);

    // Simulazione oscillazione ResizeObserver (es. footer paginazione che compare/scompare sul bordo)
    let resizeChanges = 0;
    for (let i = 0; i < 10; i += 1) {
      container.clientHeight = i % 2 === 0 ? 468 : 530;
      FakeResizeObserver.notifyResize(container);
      if (runtime.dirty) {
        resizeChanges += 1;
        hook = renderHook(invoke);
      }
    }
    expect(resizeChanges).toBeLessThan(5);
  });
});
