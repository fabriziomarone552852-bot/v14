// frontend/src/components/shared/form/HorizontalTagStrip.tsx
import React, { useCallback, useEffect, useRef, useState } from 'react';

export interface HorizontalTagStripProps {
  children: React.ReactNode;
  /** Usato per ricalcolare lo stato di overflow quando cambiano i tag figli. */
  itemsKey?: number | string;
}

interface ScrollMetrics {
  canScroll: boolean;
  thumbWidthPct: number;
  thumbLeftPct: number;
}

/**
 * Strip orizzontale a riga singola per i tag:
 * nasconde la scrollbar nativa del browser (evitando qualsiasi spostamento verticale
 * dei chip o spessori diversi tra Chrome/Firefox) e mostra una linea indicatrice
 * ultrasottile (1.5px) in sovrapposizione sul bordo inferiore.
 */
export const HorizontalTagStrip: React.FC<HorizontalTagStripProps> = ({
  children,
  itemsKey,
}) => {
  const scrollRef = useRef<HTMLDivElement>(null);
  const [metrics, setMetrics] = useState<ScrollMetrics>({
    canScroll: false,
    thumbWidthPct: 0,
    thumbLeftPct: 0,
  });

  const updateMetrics = useCallback(() => {
    const el = scrollRef.current;
    if (!el) return;
    const { scrollWidth, clientWidth, scrollLeft } = el;
    const canScroll = scrollWidth > clientWidth + 1;
    if (!canScroll || scrollWidth === 0) {
      setMetrics({ canScroll: false, thumbWidthPct: 0, thumbLeftPct: 0 });
      return;
    }
    const thumbWidthPct = Math.max(12, Math.min(100, (clientWidth / scrollWidth) * 100));
    const maxScroll = scrollWidth - clientWidth;
    const scrollRatio = maxScroll > 0 ? Math.min(1, Math.max(0, scrollLeft / maxScroll)) : 0;
    const thumbLeftPct = scrollRatio * (100 - thumbWidthPct);
    setMetrics({ canScroll: true, thumbWidthPct, thumbLeftPct });
  }, []);

  useEffect(() => {
    updateMetrics();
  }, [updateMetrics, itemsKey]);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    const observer = new ResizeObserver(() => updateMetrics());
    observer.observe(el);
    return () => observer.disconnect();
  }, [updateMetrics]);

  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    const el = scrollRef.current;
    if (!el || !metrics.canScroll) return;
    if (e.deltaY !== 0) {
      el.scrollLeft += e.deltaY;
    }
  };

  return (
    <div className="relative flex-1 min-w-0 group/tagstrip">
      <div
        ref={scrollRef}
        onScroll={updateMetrics}
        onWheel={handleWheel}
        className="w-full flex items-center gap-2 overflow-x-auto no-scrollbar py-0.5"
      >
        {children}
      </div>

      {metrics.canScroll && (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute left-0 right-0 -bottom-1 h-[3px] rounded-full bg-gray-200/60 opacity-0 group-hover/tagstrip:opacity-100 transition-opacity duration-200"
        >
          <div
            className="h-full rounded-full bg-gray-400/90 transition-[width] duration-150"
            style={{
              width: `${metrics.thumbWidthPct}%`,
              marginLeft: `${metrics.thumbLeftPct}%`,
            }}
          />
        </div>
      )}
    </div>
  );
};

export default HorizontalTagStrip;
