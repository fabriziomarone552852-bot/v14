// src/mobile/components/trackers/series/diary/hooks/useDiaryReenterAnchorTrigger.ts
import { useCallback, useEffect, useRef, useState } from 'react';
import { App as CapApp } from '@capacitor/app';
import { Capacitor } from '@capacitor/core';
import { shouldReanchorOnAppResume } from './useDiaryHistoryScroll';
import type { DiaryDetailOrigin } from '../../MobileTVSeriesDiarySlide';

export interface UseDiaryReenterAnchorTriggerParams {
  activePageIndex: number;
  detailModalOpen: boolean;
  anyOtherModalOpen: boolean;
}

/**
 * Calcola il segnale `reenterTrigger` per riancorare la Home Serie TV su "I prossimi da guardare"
 * entrando o tornando da qualsiasi punto, rispettando esattamente le 2 eccezioni di navigazione:
 * 1. Dettaglio aperto dallo storico (`origin === 'history'`) e chiuso direttamente -> resta dov'era.
 * 2. Uscita dall'app per meno di 60 secondi -> resta dov'era; >= 60s -> riancora.
 */
export function useDiaryReenterAnchorTrigger({
  activePageIndex,
  detailModalOpen,
  anyOtherModalOpen,
}: UseDiaryReenterAnchorTriggerParams) {
  const [reenterTrigger, setReenterTrigger] = useState(0);

  const detailOpenedFromHistoryRef = useRef(false);
  const hadNonHistoryModalOpenRef = useRef(false);
  const anyModalOpen = detailModalOpen || anyOtherModalOpen;
  const prevAnyModalOpenRef = useRef(anyModalOpen);
  const prevActivePageRef = useRef(activePageIndex);
  const hiddenAtMsRef = useRef<number | null>(null);
  const activePageRef = useRef(activePageIndex);
  const anyModalOpenRef = useRef(anyModalOpen);

  activePageRef.current = activePageIndex;
  anyModalOpenRef.current = anyModalOpen;

  const markDetailOpenOrigin = useCallback((origin?: DiaryDetailOrigin) => {
    detailOpenedFromHistoryRef.current = origin === 'history';
  }, []);

  // Qualsiasi modale non-storico (Ricerca, Catalogo, Statistiche, Liste, Random) annulla l'eccezione storico
  useEffect(() => {
    if (anyOtherModalOpen) {
      hadNonHistoryModalOpenRef.current = true;
      detailOpenedFromHistoryRef.current = false;
    }
  }, [anyOtherModalOpen]);

  // Chiusura di tutti i modali sopra la Home Serie TV
  useEffect(() => {
    const wasOpen = prevAnyModalOpenRef.current;
    prevAnyModalOpenRef.current = anyModalOpen;
    if (!wasOpen || anyModalOpen) return;

    const preserveFromHistory =
      detailOpenedFromHistoryRef.current && !hadNonHistoryModalOpenRef.current;
    detailOpenedFromHistoryRef.current = false;
    hadNonHistoryModalOpenRef.current = false;

    if (!preserveFromHistory && activePageRef.current === 1) {
      setReenterTrigger((n) => n + 1);
    }
  }, [anyModalOpen]);

  // Rientro sulla slide 1 (Diario) da Timeline (0) o Dashboard (2)
  useEffect(() => {
    const prevPage = prevActivePageRef.current;
    prevActivePageRef.current = activePageIndex;
    if (prevPage !== 1 && activePageIndex === 1) {
      detailOpenedFromHistoryRef.current = false;
      hadNonHistoryModalOpenRef.current = false;
      setReenterTrigger((n) => n + 1);
    }
  }, [activePageIndex]);

  // Uscita e rientro dall'app: < 60s mantiene posizione, >= 60s riancora
  useEffect(() => {
    const onHide = () => {
      if (hiddenAtMsRef.current === null) {
        hiddenAtMsRef.current = Date.now();
      }
    };
    const onShow = () => {
      const hiddenAt = hiddenAtMsRef.current;
      hiddenAtMsRef.current = null;
      if (hiddenAt === null) return;
      const awayMs = Date.now() - hiddenAt;
      if (
        shouldReanchorOnAppResume(awayMs) &&
        activePageRef.current === 1 &&
        !anyModalOpenRef.current
      ) {
        setReenterTrigger((n) => n + 1);
      }
    };

    const handleVisibilityChange = () => {
      if (document.visibilityState === 'hidden') {
        onHide();
      } else if (document.visibilityState === 'visible') {
        onShow();
      }
    };

    if (typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', handleVisibilityChange);
    }

    let disposed = false;
    let removeCapListener: (() => void) | null = null;
    if (Capacitor.isNativePlatform()) {
      CapApp.addListener('appStateChange', ({ isActive }) => {
        if (!isActive) {
          onHide();
        } else {
          onShow();
        }
      })
        .then((handle) => {
          if (disposed) {
            void handle.remove();
            return;
          }
          removeCapListener = () => {
            void handle.remove();
          };
        })
        .catch(() => undefined);
    }

    return () => {
      disposed = true;
      if (typeof document !== 'undefined') {
        document.removeEventListener('visibilitychange', handleVisibilityChange);
      }
      if (removeCapListener) {
        removeCapListener();
      }
    };
  }, []);

  return {
    reenterTrigger,
    markDetailOpenOrigin,
  };
}
