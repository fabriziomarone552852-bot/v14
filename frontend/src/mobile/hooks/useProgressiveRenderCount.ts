// src/mobile/hooks/useProgressiveRenderCount.ts
import { useEffect, useRef, useState } from 'react';

export interface UseProgressiveRenderCountOptions {
  totalCount: number;
  initialCount?: number;
  step?: number;
  resetKey?: string | number;
}

export interface UseProgressiveRenderCountResult {
  visibleCount: number;
  hasMore: boolean;
  sentinelRef: React.RefObject<HTMLDivElement | null>;
}

/**
 * Custom hook DRY per il rendering progressivo a scaglioni delle griglie lunghe su mobile
 * (es. 763 film o 216 serie TV), caricando il blocco successivo via IntersectionObserver
 * allo scroll senza bloccare il primo frame di apertura.
 */
export function useProgressiveRenderCount({
  totalCount,
  initialCount = 60,
  step = 60,
  resetKey = '',
}: UseProgressiveRenderCountOptions): UseProgressiveRenderCountResult {
  const [visibleCount, setVisibleCount] = useState<number>(() =>
    Math.min(initialCount, Math.max(totalCount, initialCount))
  );
  const sentinelRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setVisibleCount(initialCount);
  }, [resetKey, initialCount]);

  const hasMore = visibleCount < totalCount;

  useEffect(() => {
    if (!hasMore) return;
    const node = sentinelRef.current;
    if (!node || typeof IntersectionObserver === 'undefined') return;

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVisibleCount((prev) => Math.min(totalCount, prev + step));
        }
      },
      { rootMargin: '400px 0px' }
    );

    observer.observe(node);
    return () => observer.disconnect();
  }, [hasMore, step, totalCount]);

  return {
    visibleCount,
    hasMore,
    sentinelRef,
  };
}
