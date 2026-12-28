// src/utils/statusBarManager.ts
import { useEffect, useRef } from 'react';
import { Capacitor, SystemBars, SystemBarsStyle, SystemBarType } from '@capacitor/core';

/**
 * Colore desiderato per le icone della barra di stato di sistema:
 * - 'dark': icone SCURE su schermate chiare o quando la foto in alto manca (default dell'app).
 * - 'light': icone BIANCHE su schermate con foto in alto o testata scura.
 */
export type StatusBarIconTone = 'dark' | 'light';

interface RegisteredStatusBarLayer {
  id: number;
  tone: StatusBarIconTone;
  priority: number;
}

export interface StatusBarLayerHandle {
  id: number;
  updateTone: (nextTone: StatusBarIconTone) => void;
  unregister: () => void;
}

export interface StatusBarNativeAdapter {
  isNative: () => boolean;
  setStatusBarStyle: (style: SystemBarsStyle) => Promise<void> | void;
}

const DEFAULT_TONE: StatusBarIconTone = 'dark';

const defaultNativeAdapter: StatusBarNativeAdapter = {
  isNative: () => Capacitor.isNativePlatform(),
  setStatusBarStyle: (style: SystemBarsStyle) =>
    SystemBars.setStyle({
      bar: SystemBarType.StatusBar,
      style,
    }),
};

let activeAdapter: StatusBarNativeAdapter = defaultNativeAdapter;
let nextLayerId = 1;
let lastAppliedTone: StatusBarIconTone | null = null;
const layers: RegisteredStatusBarLayer[] = [];

/**
 * Converte il colore delle icone desiderato nello stile atteso da Capacitor SystemBars:
 * - icone BIANCHE ('light') -> SystemBarsStyle.Dark (sfondo scuro -> Android lightStatusBars=false)
 * - icone SCURE ('dark') -> SystemBarsStyle.Light (sfondo chiaro -> Android lightStatusBars=true)
 */
export function mapIconToneToCapacitorStyle(tone: StatusBarIconTone): SystemBarsStyle {
  return tone === 'light' ? SystemBarsStyle.Dark : SystemBarsStyle.Light;
}

/**
 * Ricava una priorità numerica coerente da una classe Tailwind z-index (es. 'z-[10030]', 'z-50').
 */
export function parseZIndexPriority(zIndexClass?: string, fallback = 1000): number {
  if (!zIndexClass) return fallback;
  const bracketMatch = zIndexClass.match(/z-\[(\d+)\]/);
  if (bracketMatch) {
    return Number.parseInt(bracketMatch[1], 10);
  }
  const tokenMatch = zIndexClass.match(/\bz-(\d+)\b/);
  if (tokenMatch) {
    return Number.parseInt(tokenMatch[1], 10);
  }
  return fallback;
}

function sortLayers(): void {
  layers.sort((a, b) => {
    if (b.priority !== a.priority) return b.priority - a.priority;
    return b.id - a.id;
  });
}

export function getEffectiveStatusBarIconTone(): StatusBarIconTone {
  return layers.length > 0 ? layers[0].tone : DEFAULT_TONE;
}

function applyEffectiveTone(): void {
  const nextTone = getEffectiveStatusBarIconTone();
  if (typeof document !== 'undefined' && document.documentElement) {
    document.documentElement.dataset.statusBarIcons = nextTone;
  }

  if (nextTone === lastAppliedTone) {
    return;
  }
  lastAppliedTone = nextTone;

  if (!activeAdapter.isNative()) {
    return;
  }

  const capStyle = mapIconToneToCapacitorStyle(nextTone);
  try {
    const result = activeAdapter.setStatusBarStyle(capStyle);
    if (result && typeof (result as Promise<void>).catch === 'function') {
      void (result as Promise<void>).catch(() => {
        // Non bloccare mai la UI se la chiamata nativa fallisce o viene interrotta
      });
    }
  } catch {
    // Fallback silenzioso fuori contesto nativo
  }
}

/**
 * Registra una schermata o finestra nello stack centrale della barra di stato.
 * L'elemento con priorità più alta (e, a parità di priorità, l'ultimo aperto in ordine LIFO)
 * determina il colore delle icone visibili.
 */
export function registerStatusBarLayer(
  tone: StatusBarIconTone,
  priority = 1000
): StatusBarLayerHandle {
  const id = nextLayerId++;
  const entry: RegisteredStatusBarLayer = { id, tone, priority };
  layers.push(entry);
  sortLayers();
  applyEffectiveTone();

  return {
    id,
    updateTone: (nextTone: StatusBarIconTone) => {
      if (entry.tone === nextTone) return;
      entry.tone = nextTone;
      applyEffectiveTone();
    },
    unregister: () => {
      const idx = layers.findIndex((item) => item.id === id);
      if (idx !== -1) {
        layers.splice(idx, 1);
        applyEffectiveTone();
      }
    },
  };
}

/**
 * Hook React per collegare una schermata/modale al gestore centrale della barra di stato.
 * Quando `enabled` è true, registra un layer con la priorità indicata e aggiorna `tone` in place
 * senza alterare la posizione nello stack se lo stato interno cambia (es. foto trovata/mancante).
 */
export function useStatusBarStyle(
  tone: StatusBarIconTone,
  enabled = true,
  priority = 1000
): void {
  const handleRef = useRef<StatusBarLayerHandle | null>(null);
  const latestToneRef = useRef<StatusBarIconTone>(tone);
  latestToneRef.current = tone;

  useEffect(() => {
    if (!enabled) {
      handleRef.current = null;
      return;
    }
    const handle = registerStatusBarLayer(latestToneRef.current, priority);
    handleRef.current = handle;
    return () => {
      handleRef.current = null;
      handle.unregister();
    };
  }, [enabled, priority]);

  useEffect(() => {
    if (!enabled) return;
    handleRef.current?.updateTone(tone);
  }, [tone, enabled]);
}

/**
 * Utility riservata ai test automatici per verificare il comportamento stack + adapter nativo.
 */
export function setStatusBarNativeAdapterForTests(adapter: StatusBarNativeAdapter | null): void {
  activeAdapter = adapter ?? defaultNativeAdapter;
}

export function resetStatusBarManagerForTests(): void {
  layers.length = 0;
  nextLayerId = 1;
  lastAppliedTone = null;
  activeAdapter = defaultNativeAdapter;
  if (typeof document !== 'undefined' && document.documentElement) {
    delete document.documentElement.dataset.statusBarIcons;
  }
}
