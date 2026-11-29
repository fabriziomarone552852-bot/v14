// src/components/trackers/shared/useRandomTrackerModalLogic.ts
import { useState, useEffect } from 'react';
import { useConfirm } from '@/context/ConfirmContext';
import { resolveImageUrl } from '@/utils/imageUtils';
import { useBackHandler } from '@/utils/backButtonManager';
import type { RandomMediaItem } from './RandomTrackerModal';

export type RandomExtractionPhase = 'SELECTION' | 'ROTATING' | 'QUESTION' | 'RESULT';

interface UseRandomTrackerModalLogicProps<T extends RandomMediaItem> {
  isOpen: boolean;
  onClose: () => void;
  items: T[];
  emptyMessage: string;
  noUnstartedMessage: string;
  isUnstartedItem?: (item: T) => boolean;
}

export function useRandomTrackerModalLogic<T extends RandomMediaItem>({
  isOpen,
  onClose,
  items,
  emptyMessage,
  noUnstartedMessage,
  isUnstartedItem,
}: UseRandomTrackerModalLogicProps<T>) {
  const [phase, setPhase] = useState<RandomExtractionPhase>('SELECTION');
  const [targetItem, setTargetItem] = useState<T | null>(null);
  const [currentDisplay, setCurrentDisplay] = useState<T | null>(null);
  const { confirm } = useConfirm();

  // Mantiene registrato il gestore per tutta l'apertura: durante l'animazione assorbe il Back senza cambiare pagina
  useBackHandler(
    isOpen,
    () => {
      if (phase === 'ROTATING' || phase === 'QUESTION') {
        return true;
      }
      if (phase === 'RESULT' && items.length > 0) {
        setPhase('SELECTION');
        setTargetItem(null);
        return true;
      }
      onClose();
      return true;
    },
    10
  );

  useEffect(() => {
    if (isOpen) {
      if (items.length === 0) {
        setPhase('RESULT');
        return () => {};
      }
      setPhase('SELECTION');

      const rotationInterval = setInterval(() => {
        const randomItem = items[Math.floor(Math.random() * items.length)];
        setCurrentDisplay(randomItem);
      }, 150);

      return () => {
        clearInterval(rotationInterval);
      };
    }
    setPhase('SELECTION');
    setTargetItem(null);
    setCurrentDisplay(null);
    return undefined;
  }, [isOpen, items]);

  const handleStartExtraction = (mode: 'ALL' | 'UNWATCHED') => {
    let pool = items;
    if (mode === 'UNWATCHED') {
      pool = items.filter((s) => {
        if (isUnstartedItem) return isUnstartedItem(s);
        const st = s.status?.toLowerCase();
        return (
          st === 'to_watch' ||
          st === 'plan_to_watch' ||
          st === 'planned' ||
          st === 'unstarted' ||
          st === 'to_read' ||
          st === 'to_play'
        );
      });
    }

    if (pool.length === 0) {
      confirm({
        title: 'Nessun Elemento',
        message: mode === 'UNWATCHED' ? noUnstartedMessage : emptyMessage,
        isDestructive: false,
        hideCancel: true,
        hideConfirm: true,
        autoCloseMs: 3000,
        onConfirm: () => {},
      });
      return;
    }

    const finalTarget = pool[Math.floor(Math.random() * pool.length)];
    setTargetItem(finalTarget);
    setPhase('ROTATING');

    const rotationInterval = setInterval(() => {
      const randomItem = pool[Math.floor(Math.random() * pool.length)];
      setCurrentDisplay(randomItem);
    }, 100);

    setTimeout(() => {
      clearInterval(rotationInterval);
      setPhase('QUESTION');
    }, 1500);

    setTimeout(() => {
      setPhase('RESULT');
    }, 2500);
  };

  const getPoster = (item: T | null): string | null => {
    if (!item) return null;
    if (item.custom_poster_path) return resolveImageUrl(item.custom_poster_path);
    return item.poster_path ? `https://image.tmdb.org/t/p/w500${item.poster_path}` : null;
  };

  const activeItem = phase === 'RESULT' ? targetItem : currentDisplay;
  const activePoster = getPoster(activeItem);

  return {
    phase,
    targetItem,
    currentDisplay,
    activeItem,
    activePoster,
    getPoster,
    handleStartExtraction,
  };
}
