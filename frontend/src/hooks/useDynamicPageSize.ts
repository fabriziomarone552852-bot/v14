// src/hooks/useDynamicPageSize.ts
import { useState, useEffect, useCallback } from 'react';

interface UseDynamicPageSizeOptions {
  rowHeight: number | ((width: number) => number);
  headerHeight?: number | ((width: number) => number);
  safetyBuffer?: number;
  columns?: number | ((width: number) => number);
  minItems?: number;
  maxItems?: number;
  defaultPageSize?: number;
  /** Impostare a false per griglie multi-riga in cui firstElementChild è l'intera griglia e non una singola riga */
  measureFirstChild?: boolean;
}

const WIDTH_CHANGE_TOLERANCE_PX = 2;
const PLACEHOLDER_SINGLE_CHILD_RATIO = 2.2;
const MAX_MEASURED_ROW_RATIO = 2.5;
const RAPID_OSCILLATION_WINDOW_MS = 350;
const MAX_RAPID_REVERSALS = 2;

interface MeasuredRowsSample {
  maxHeight: number;
  validCount: number;
}

function measureValidRows(element: HTMLElement, baseRowHeight: number): MeasuredRowsSample | null {
  const children = Array.from(element.children) as HTMLElement[];
  if (children.length === 0) return null;

  const validHeights: number[] = [];
  for (const child of children) {
    if (child.getAttribute?.('data-archive-placeholder') === 'true') {
      continue;
    }
    const h = child.offsetHeight;
    if (h <= 0) continue;
    // Ignora contenitori placeholder singoli (spinner caricamento, stato vuoto o errore centrato)
    if (children.length === 1 && h > baseRowHeight * PLACEHOLDER_SINGLE_CHILD_RATIO) {
      continue;
    }
    validHeights.push(h);
  }

  if (validHeights.length === 0) return null;

  const rawMax = Math.max(baseRowHeight, ...validHeights);
  const cappedMax = Math.min(rawMax, Math.round(baseRowHeight * MAX_MEASURED_ROW_RATIO));
  return {
    maxHeight: cappedMax,
    validCount: validHeights.length,
  };
}

export function useDynamicPageSize<T extends HTMLElement = HTMLDivElement>({
  rowHeight,
  headerHeight = 0,
  safetyBuffer = 4,
  columns = 1,
  minItems = 1,
  maxItems = 40,
  defaultPageSize = 8,
  measureFirstChild = true,
}: UseDynamicPageSizeOptions): { containerRef: (node: T | null) => void; pageSize: number } {
  const [pageSize, setPageSize] = useState<number>(defaultPageSize);
  const [element, setElement] = useState<T | null>(null);

  const containerRef = useCallback((node: T | null) => {
    setElement(node);
  }, []);

  useEffect(() => {
    if (!element) return;

    let lockedRowHeight: number | null = null;
    let measuredWidth: number | null = null;
    let mutationObserver: MutationObserver | null = null;

    // Guardia anti-oscillazione per ResizeObserver (es. footer paginazione sul bordo tra 1 e 2 pagine)
    let committedPageSize: number | null = null;
    let previousPageSize: number | null = null;
    let rapidReversalCount = 0;
    let lastTransitionAt = 0;
    let oscillationLockedUntil = 0;

    const disconnectMutationObserver = () => {
      if (mutationObserver) {
        mutationObserver.disconnect();
        mutationObserver = null;
      }
    };

    const ensureMutationObserver = () => {
      if (!measureFirstChild || mutationObserver) return;
      mutationObserver = new MutationObserver(() => {
        calculate('mutation');
      });
      mutationObserver.observe(element, { childList: true });
    };

    const applyStablePageSize = (calculated: number, source: 'init' | 'resize' | 'mutation') => {
      if (source === 'resize') {
        const now = Date.now();
        if (now < oscillationLockedUntil) {
          return;
        }
        if (committedPageSize !== null && calculated !== committedPageSize) {
          if (
            previousPageSize !== null &&
            calculated === previousPageSize &&
            now - lastTransitionAt < RAPID_OSCILLATION_WINDOW_MS
          ) {
            rapidReversalCount += 1;
            if (rapidReversalCount >= MAX_RAPID_REVERSALS) {
              const conservative = Math.min(committedPageSize, calculated);
              oscillationLockedUntil = now + RAPID_OSCILLATION_WINDOW_MS * 2;
              rapidReversalCount = 0;
              committedPageSize = conservative;
              previousPageSize = conservative;
              setPageSize((prev) => (prev !== conservative ? conservative : prev));
              return;
            }
          } else {
            rapidReversalCount = 0;
          }
          previousPageSize = committedPageSize;
          committedPageSize = calculated;
          lastTransitionAt = now;
        } else if (committedPageSize === null) {
          committedPageSize = calculated;
        }
      } else {
        if (committedPageSize !== null && calculated !== committedPageSize) {
          previousPageSize = committedPageSize;
          lastTransitionAt = Date.now();
        }
        committedPageSize = calculated;
      }

      setPageSize((prev) => (prev !== calculated ? calculated : prev));
    };

    const calculate = (source: 'init' | 'resize' | 'mutation') => {
      const height = element.clientHeight;
      const width = element.clientWidth;
      if (height <= 0) return;

      const baseRowHeight = Math.max(
        1,
        typeof rowHeight === 'function' ? rowHeight(width) : rowHeight
      );

      // Se cambia la larghezza del contenitore (resize orizzontale / cambio breakpoint), ricalibra l'altezza riga
      if (
        measuredWidth !== null &&
        Math.abs(width - measuredWidth) >= WIDTH_CHANGE_TOLERANCE_PX
      ) {
        lockedRowHeight = null;
        measuredWidth = width;
        ensureMutationObserver();
      } else if (measuredWidth === null) {
        measuredWidth = width;
      }

      let effectiveRowHeight = baseRowHeight;
      if (measureFirstChild) {
        const sample = measureValidRows(element, baseRowHeight);
        if (sample) {
          // Altezza riga strettamente monotona non-decrescente a parità di larghezza:
          // impedisce matematicamente qualsiasi ciclo ping-pong cambiando pagina con righe di altezze diverse.
          lockedRowHeight =
            lockedRowHeight === null
              ? sample.maxHeight
              : Math.max(lockedRowHeight, sample.maxHeight);

          // Appena misurato un campione reale multi-riga, disconnetti MutationObserver:
          // i cambi pagina non devono mai ricalcolare pageSize.
          if (sample.validCount >= 2) {
            disconnectMutationObserver();
          }
        }
        if (lockedRowHeight !== null) {
          effectiveRowHeight = lockedRowHeight;
        }
      }

      const effectiveHeaderHeight =
        typeof headerHeight === 'function' ? headerHeight(width) : headerHeight;
      const availableHeight = Math.max(0, height - effectiveHeaderHeight - safetyBuffer);
      const rows = Math.floor(availableHeight / effectiveRowHeight);

      let cols = 1;
      if (typeof columns === 'function') {
        cols = columns(width);
      } else if (typeof columns === 'number') {
        cols = columns;
      }

      const calculated = Math.max(minItems, Math.min(maxItems, Math.max(1, rows) * cols));
      applyStablePageSize(calculated, source);
    };

    // Osserva i figli finché non viene misurato un campione reale multi-riga (poi si disconnette)
    ensureMutationObserver();
    calculate('init');

    const resizeObserver = new ResizeObserver(() => {
      calculate('resize');
    });
    resizeObserver.observe(element);

    return () => {
      resizeObserver.disconnect();
      disconnectMutationObserver();
    };
  }, [element, rowHeight, headerHeight, safetyBuffer, columns, minItems, maxItems, measureFirstChild]);

  return { containerRef, pageSize };
}

export default useDynamicPageSize;
