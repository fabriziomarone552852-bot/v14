// src/mobile/hooks/touchSwipeGuard.ts
import type React from 'react';
import {
  getActiveBackHandlerCount,
  getLastBackExecutedAt,
  isTopBackHandler,
  registerBackHandlerWithId,
  type BackHandlerCallback,
  type BackHandlerRegistration,
} from '@/utils/backButtonManager';

export interface SystemGestureInsets {
  left: number;
  right: number;
  source: 'android' | 'fallback';
}

export interface SwipeStartPoint {
  x: number;
  y: number;
  identifier: number;
}

export interface SwipeGuardOptions {
  /**
   * Per i modali con swipe interno (es. calendario mobile): ID del proprio back handler.
   * Se e' in cima allo stack, lo swipe interno e' consentito anche a profondita' >= 2;
   * se qualcosa si apre sopra di lui, viene bloccato.
   */
  ownerBackHandlerId?: number | null;
  /** Flag esplicito per overlay locali montati dentro il componente (es. DatePicker o DayDetail). */
  hasNestedOverlay?: boolean;
}

export const BACK_GESTURE_COOLDOWN_MS = 400;
export const FALLBACK_WEB_EDGE_ZONE_PX = 24;

interface WindowWithGestureInsets {
  innerWidth?: number;
  __VITA_SYSTEM_GESTURE_INSETS__?: {
    left?: unknown;
    right?: unknown;
    source?: unknown;
  };
}

function parseFiniteNonNeg(value: unknown): number | null {
  if (typeof value === 'number' && Number.isFinite(value) && value >= 0) {
    return value;
  }
  if (typeof value === 'string') {
    const num = Number.parseFloat(value);
    if (Number.isFinite(num) && num >= 0) {
      return num;
    }
  }
  return null;
}

/**
 * Restituisce l'ampiezza dinamica delle fasce bordo per il gesto "Indietro" di sistema:
 * - su Android APK legge `WindowInsetsCompat.Type.systemGestures()` esposto da `MainActivity.java`:
 *   in navigazione a gesti segue la sensibilita' scelta dall'utente (es. 20/32/48px);
 *   in navigazione a 3 pulsanti Android restituisce `{ left: 0, right: 0 }` (nessun bordo bloccato);
 * - fuori da Android (browser mobile/PWA) applica un margine sicuro di fallback (`24px`).
 */
export function getSystemGestureEdgeZones(): SystemGestureInsets {
  if (typeof window !== 'undefined') {
    const win = window as unknown as WindowWithGestureInsets;
    const raw = win.__VITA_SYSTEM_GESTURE_INSETS__;
    if (raw && typeof raw === 'object') {
      const left = parseFiniteNonNeg(raw.left);
      const right = parseFiniteNonNeg(raw.right);
      if (left !== null && right !== null) {
        return {
          left,
          right,
          source: raw.source === 'android' ? 'android' : 'fallback',
        };
      }
    }
  }

  if (typeof document !== 'undefined' && document.documentElement) {
    const style = document.documentElement.style;
    const cssLeft = parseFiniteNonNeg(style.getPropertyValue('--vita-gesture-inset-left'));
    const cssRight = parseFiniteNonNeg(style.getPropertyValue('--vita-gesture-inset-right'));
    if (cssLeft !== null && cssRight !== null) {
      return { left: cssLeft, right: cssRight, source: 'android' };
    }
  }

  return {
    left: FALLBACK_WEB_EDGE_ZONE_PX,
    right: FALLBACK_WEB_EDGE_ZONE_PX,
    source: 'fallback',
  };
}

function isBlockedByOverlayOrBackStack(options?: SwipeGuardOptions): boolean {
  if (options?.hasNestedOverlay) return true;

  const lastBack = getLastBackExecutedAt();
  if (lastBack > 0 && Date.now() - lastBack < BACK_GESTURE_COOLDOWN_MS) {
    return true;
  }

  const activeCount = getActiveBackHandlerCount();
  if (activeCount === 0) return false;

  if (typeof options?.ownerBackHandlerId === 'number') {
    return !isTopBackHandler(options.ownerBackHandlerId);
  }

  return true;
}

function isEventFromOutsideContainer(e: React.TouchEvent): boolean {
  const currentTarget = e.currentTarget as unknown as { contains?: (node: unknown) => boolean } | null;
  const target = e.target as unknown;
  if (!currentTarget || typeof currentTarget.contains !== 'function' || !target) {
    return false;
  }
  if (typeof Node !== 'undefined' && target instanceof Node) {
    return !currentTarget.contains(target);
  }
  return false;
}

export function shouldAcceptSwipeStart(
  e: React.TouchEvent,
  options?: SwipeGuardOptions
): SwipeStartPoint | null {
  if (!e.touches || e.touches.length !== 1) return null;
  if (isBlockedByOverlayOrBackStack(options)) return null;
  if (isEventFromOutsideContainer(e)) return null;

  const touch = e.touches[0];
  if (!touch) return null;

  const edge = getSystemGestureEdgeZones();
  const viewportWidth =
    typeof window !== 'undefined' && typeof window.innerWidth === 'number' && window.innerWidth > 0
      ? window.innerWidth
      : 390;

  if (edge.left > 0 && touch.clientX < edge.left) {
    return null;
  }
  if (edge.right > 0 && touch.clientX > viewportWidth - edge.right) {
    return null;
  }

  return {
    x: touch.clientX,
    y: touch.clientY,
    identifier: typeof touch.identifier === 'number' ? touch.identifier : 0,
  };
}

export function shouldAcceptSwipeEnd(
  e: React.TouchEvent,
  start: SwipeStartPoint | null,
  options?: SwipeGuardOptions
): { deltaX: number; deltaY: number } | null {
  if (!start) return null;
  if (isBlockedByOverlayOrBackStack(options)) return null;
  if (isEventFromOutsideContainer(e)) return null;
  if (!e.changedTouches || e.changedTouches.length === 0) return null;

  let matched = e.changedTouches[0];
  for (let i = 0; i < e.changedTouches.length; i += 1) {
    const candidate = e.changedTouches[i];
    if (candidate && candidate.identifier === start.identifier) {
      matched = candidate;
      break;
    }
  }
  if (!matched) return null;

  return {
    deltaX: matched.clientX - start.x,
    deltaY: matched.clientY - start.y,
  };
}

export function registerSwipeableModalBackHandler(
  callback: BackHandlerCallback,
  priority = 20
): BackHandlerRegistration {
  return registerBackHandlerWithId(callback, priority);
}
