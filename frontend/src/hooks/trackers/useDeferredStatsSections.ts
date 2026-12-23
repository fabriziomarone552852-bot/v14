import { useEffect, useState } from 'react';

/**
 * Monta immediatamente al 1° frame la sezione visibile above-the-fold (Panoramica)
 * e accoda al frame successivo (`requestAnimationFrame`) le sezioni sotto la piega
 * (Valutazioni, Abitudini, Rewatch), dimezzando il tempo di commit iniziale su mobile.
 */
export function useDeferredStatsSections(isOpen: boolean, hasStats: boolean): boolean {
  const [showBelowFold, setShowBelowFold] = useState<boolean>(false);

  useEffect(() => {
    if (!isOpen || !hasStats) {
      setShowBelowFold(false);
      return;
    }

    const rafId = requestAnimationFrame(() => {
      setShowBelowFold(true);
    });

    return () => {
      cancelAnimationFrame(rafId);
    };
  }, [isOpen, hasStats]);

  return isOpen && hasStats && showBelowFold;
}
