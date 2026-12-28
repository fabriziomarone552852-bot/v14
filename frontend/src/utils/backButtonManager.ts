// src/utils/backButtonManager.ts
import { useEffect, useRef } from 'react';
import { App as CapApp } from '@capacitor/app';
import { Capacitor } from '@capacitor/core';

export type BackHandlerCallback = () => boolean | void;

interface RegisteredHandler {
  id: number;
  callback: BackHandlerCallback;
  priority: number;
}

export interface BackHandlerRegistration {
  id: number;
  unregister: () => void;
}

let nextId = 1;
let lastBackExecutedAt = 0;
const handlers: RegisteredHandler[] = [];

/**
 * Registra un gestore del tasto Indietro restituendo sia l'ID nello stack LIFO
 * sia la funzione di cleanup.
 */
export function registerBackHandlerWithId(
  callback: BackHandlerCallback,
  priority = 10
): BackHandlerRegistration {
  const id = nextId++;
  const entry: RegisteredHandler = {
    id,
    callback,
    priority,
  };

  handlers.push(entry);

  // Ordina: priorità decrescente, poi ordine di apertura decrescente (LIFO deterministico tramite id monotono)
  handlers.sort((a, b) => {
    if (b.priority !== a.priority) return b.priority - a.priority;
    return b.id - a.id;
  });

  return {
    id,
    unregister: () => {
      const idx = handlers.findIndex((h) => h.id === id);
      if (idx !== -1) {
        handlers.splice(idx, 1);
      }
    },
  };
}

/**
 * Registra un gestore del tasto Indietro.
 * I gestori vengono eseguiti in rigoroso ordine LIFO ("ultimo aperto → primo chiuso"),
 * con supporto opzionale a livelli di priorità espliciti.
 * Ritorna una funzione di cleanup per de-registrare il gestore.
 */
export function registerBackHandler(callback: BackHandlerCallback, priority = 10): () => void {
  return registerBackHandlerWithId(callback, priority).unregister;
}

export function getActiveBackHandlerCount(): number {
  return handlers.length;
}

export function hasActiveBackHandler(): boolean {
  return handlers.length > 0;
}

export function isTopBackHandler(handlerId: number | null | undefined): boolean {
  if (typeof handlerId !== 'number' || handlers.length === 0) return false;
  return handlers[0].id === handlerId;
}

export function getLastBackExecutedAt(): number {
  return lastBackExecutedAt;
}

export function resetBackButtonManagerForTests(): void {
  handlers.length = 0;
  lastBackExecutedAt = 0;
}

/**
 * Esegue il gestore in cima allo stack.
 * Ritorna `true` se un overlay/modale ha gestito l'evento, `false` se lo stack era vuoto.
 */
export function executeBackHandler(): boolean {
  if (handlers.length === 0) return false;

  // Prendi il primo gestore (ultimo aperto / priorità più alta)
  const top = handlers[0];
  try {
    const result = top.callback();
    // Se esplicitamente ritorna false, non è stato gestito
    if (result === false) {
      return false;
    }
    lastBackExecutedAt = Date.now();
    return true;
  } catch (err) {
    console.error("Errore durante l'esecuzione del backHandler:", err);
    return false;
  }
}

/**
 * Hook React per registrare un gestore di chiusura quando `isOpen` è true.
 * Mantiene `onBack` in un ref così che i re-render dei componenti sullo sfondo
 * non resettino mai l'ordine reale di apertura nello stack LIFO.
 */
export function useBackHandler(
  isOpen: boolean,
  onBack: BackHandlerCallback,
  priority = 10
): void {
  const callbackRef = useRef<BackHandlerCallback>(onBack);
  callbackRef.current = onBack;

  useEffect(() => {
    if (!isOpen) return;
    const unregister = registerBackHandler(() => callbackRef.current(), priority);
    return () => {
      unregister();
    };
  }, [isOpen, priority]);
}

/**
 * Variante di `useBackHandler` che espone in un ref l'ID nello stack del modale corrente,
 * utile per i modali con swipe interno (es. calendario mobile) che devono restare scorrevoli
 * quando sono in cima allo stack ma bloccarsi se un altro dialog si apre sopra di loro.
 */
export function useBackHandlerRef(
  isOpen: boolean,
  onBack: BackHandlerCallback,
  priority = 10
): React.RefObject<number | null> {
  const callbackRef = useRef<BackHandlerCallback>(onBack);
  callbackRef.current = onBack;
  const handlerIdRef = useRef<number | null>(null);

  useEffect(() => {
    if (!isOpen) {
      handlerIdRef.current = null;
      return;
    }
    const reg = registerBackHandlerWithId(() => callbackRef.current(), priority);
    handlerIdRef.current = reg.id;
    return () => {
      handlerIdRef.current = null;
      reg.unregister();
    };
  }, [isOpen, priority]);

  return handlerIdRef;
}

/**
 * Inizializza il listener nativo del tasto Back di Capacitor (Android).
 * Se nessun modale o overlay è aperto, richiama `onFallbackNavigation`.
 */
export function initCapacitorBackButton(
  onFallbackNavigation: () => void
): () => void {
  if (!Capacitor.isNativePlatform()) {
    return () => {};
  }

  let disposed = false;
  let cleanupListener: (() => void) | null = null;

  CapApp.addListener('backButton', () => {
    const handled = executeBackHandler();
    if (!handled) {
      onFallbackNavigation();
    }
  })
    .then((handle) => {
      if (disposed) {
        void handle.remove();
        return;
      }
      cleanupListener = () => {
        void handle.remove();
      };
    })
    .catch((err) => {
      console.error('Impossibile registrare backButton listener di Capacitor:', err);
    });

  return () => {
    disposed = true;
    if (cleanupListener) {
      cleanupListener();
    }
  };
}
