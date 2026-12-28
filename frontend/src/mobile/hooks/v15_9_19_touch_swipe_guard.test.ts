import fs from 'node:fs';
import path from 'node:path';
import { afterEach, describe, expect, it } from 'vitest';
import * as backManager from '@/utils/backButtonManager';

function collectTsxFiles(dir: string): string[] {
  const out: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      out.push(...collectTsxFiles(full));
    } else if (entry.isFile() && entry.name.endsWith('.tsx')) {
      out.push(full);
    }
  }
  return out;
}

const SWIPE_AREA_FILES = [
  // 1-7: le 7 viste con useMobileHorizontalSlidePages
  'src/mobile/views/MobileTVSeriesView.tsx',
  'src/mobile/views/MobileMovieView.tsx',
  'src/mobile/views/MobileBookView.tsx',
  'src/mobile/views/MobileDayView.tsx',
  'src/mobile/views/MobileWeekView.tsx',
  'src/mobile/views/MobileMonthView.tsx',
  'src/mobile/views/MobileYearView.tsx',
  // 8-11: le 4 aree con swipe locale
  'src/mobile/components/home/briefing/MobileRotatingBriefingStrip.tsx',
  'src/mobile/components/trackers/movies/MobileMovieUpcomingSlide.tsx',
  'src/mobile/components/trackers/movies/MobileMovieStreamingFallbackView.tsx',
  'src/mobile/components/trackers/shared/stats/MobileTrackerStatsCalendarModal.tsx',
];

const FRONTEND_ROOT = path.resolve(__dirname, '../../..');

afterEach(() => {
  const reset = (backManager as Record<string, unknown>).resetBackButtonManagerForTests;
  if (typeof reset === 'function') {
    (reset as () => void)();
  }
});

describe('v15.9.19 Blocco 1.4 — Gesti Android dinamici, 3 pulsanti, zero back handler permanenti, 11 aree', () => {
  it('exposes back-stack inspection APIs in backButtonManager (count, top check, last execution timestamp)', () => {
    const mod = backManager as Record<string, unknown>;
    expect(typeof mod.getActiveBackHandlerCount).toBe('function');
    expect(typeof mod.hasActiveBackHandler).toBe('function');
    expect(typeof mod.getLastBackExecutedAt).toBe('function');
    expect(typeof mod.isTopBackHandler).toBe('function');
  });

  it('reads Android WindowInsetsCompat.Type.systemGestures() dynamically in MainActivity.java', () => {
    const javaPath = path.join(
      FRONTEND_ROOT,
      'android/app/src/main/java/com/smartagenda/app/MainActivity.java'
    );
    const src = fs.readFileSync(javaPath, 'utf8');
    expect(src).toContain('WindowInsetsCompat.Type.systemGestures()');
    expect(src).toContain('__VITA_SYSTEM_GESTURE_INSETS__');
    expect(src).toContain('--vita-gesture-inset-left');
    expect(src).toContain('--vita-gesture-inset-right');
  });

  it('wires onTouchCancel in ALL 11 swipeable areas so OS-cancelled edge gestures never trigger swipes', () => {
    for (const rel of SWIPE_AREA_FILES) {
      const full = path.join(FRONTEND_ROOT, rel);
      const src = fs.readFileSync(full, 'utf8');
      expect(src, `${rel} deve gestire onTouchCancel`).toContain('onTouchCancel=');
    }
  });

  it('Precisazione 6: guarantees ZERO base views register a permanent useBackHandler(true, ...)', () => {
    const viewsDir = path.join(FRONTEND_ROOT, 'src/mobile/views');
    const desktopPagesDir = path.join(FRONTEND_ROOT, 'src/pages');
    const pageFiles = [
      ...(fs.existsSync(viewsDir) ? collectTsxFiles(viewsDir) : []),
      ...(fs.existsSync(desktopPagesDir) ? collectTsxFiles(desktopPagesDir) : []),
    ];

    const offenders: string[] = [];
    for (const file of pageFiles) {
      const src = fs.readFileSync(file, 'utf8');
      if (/useBackHandler\s*\(\s*true\b/.test(src)) {
        offenders.push(path.relative(FRONTEND_ROOT, file));
      }
    }
    expect(offenders).toEqual([]);
  });

  it('guards edge touches using dynamic OS gesture insets, allows 0px edges in 3-button mode, and blocks portals/modals/cooldown', async () => {
    const guardPath = path.join(FRONTEND_ROOT, 'src/mobile/hooks/touchSwipeGuard.ts');
    expect(fs.existsSync(guardPath), 'touchSwipeGuard.ts deve esistere').toBe(true);

    const guard = await import('./touchSwipeGuard');
    const origWindow = (globalThis as Record<string, unknown>).window;
    const origNode = (globalThis as Record<string, unknown>).Node;

    class FakeNode {
      private children: FakeNode[] = [];
      append(c: FakeNode) {
        this.children.push(c);
      }
      contains(other: unknown): boolean {
        return other === this || this.children.some((c) => c.contains(other));
      }
    }

    const makeTouchEvent = (
      clientX: number,
      clientY: number,
      opts?: { touchesCount?: number; outsidePortal?: boolean; identifier?: number }
    ) => {
      const container = new FakeNode();
      const inside = new FakeNode();
      container.append(inside);
      const portalOutside = new FakeNode();
      const target = opts?.outsidePortal ? portalOutside : inside;
      const count = opts?.touchesCount ?? 1;
      const touch = { clientX, clientY, identifier: opts?.identifier ?? 0 };
      const touches = Array.from({ length: count }, (_, idx) => ({
        clientX: clientX + idx * 10,
        clientY,
        identifier: (opts?.identifier ?? 0) + idx,
      }));
      return {
        currentTarget: container,
        target,
        touches,
        changedTouches: [touch],
      } as unknown as React.TouchEvent;
    };

    try {
      (globalThis as Record<string, unknown>).Node = FakeNode;
      const fakeWin: Record<string, unknown> = {
        innerWidth: 400,
        __VITA_SYSTEM_GESTURE_INSETS__: { left: 32, right: 32, source: 'android' },
      };
      (globalThis as Record<string, unknown>).window = fakeWin;

      // 1) Sensibilita' media (32px): entrambi i bordi bloccati, centro accettato
      expect(guard.shouldAcceptSwipeStart(makeTouchEvent(15, 200))).toBeNull();
      expect(guard.shouldAcceptSwipeStart(makeTouchEvent(385, 200))).toBeNull();
      expect(guard.shouldAcceptSwipeStart(makeTouchEvent(200, 200))).not.toBeNull();

      // 2) Sensibilita' alta (48px): segue l'inset dinamico, NON 32px fissi!
      fakeWin.__VITA_SYSTEM_GESTURE_INSETS__ = { left: 48, right: 48, source: 'android' };
      expect(guard.shouldAcceptSwipeStart(makeTouchEvent(40, 200))).toBeNull();
      expect(guard.shouldAcceptSwipeStart(makeTouchEvent(360, 200))).toBeNull();
      expect(guard.shouldAcceptSwipeStart(makeTouchEvent(60, 200))).not.toBeNull();

      // 3) Sensibilita' bassa (20px): 28px e' accettato!
      fakeWin.__VITA_SYSTEM_GESTURE_INSETS__ = { left: 20, right: 20, source: 'android' };
      expect(guard.shouldAcceptSwipeStart(makeTouchEvent(28, 200))).not.toBeNull();
      expect(guard.shouldAcceptSwipeStart(makeTouchEvent(12, 200))).toBeNull();

      // 4) Modalita' 3 pulsanti Android (left=0, right=0): nessuna fascia bordo bloccata!
      fakeWin.__VITA_SYSTEM_GESTURE_INSETS__ = { left: 0, right: 0, source: 'android' };
      expect(guard.shouldAcceptSwipeStart(makeTouchEvent(8, 200))).not.toBeNull();
      expect(guard.shouldAcceptSwipeStart(makeTouchEvent(392, 200))).not.toBeNull();

      // 5) Multi-touch rifiutato
      expect(guard.shouldAcceptSwipeStart(makeTouchEvent(200, 200, { touchesCount: 2 }))).toBeNull();

      // 6) Evento proveniente da portal esterno al container rifiutato
      expect(guard.shouldAcceptSwipeStart(makeTouchEvent(200, 200, { outsidePortal: true }))).toBeNull();

      // 7) Modale aperto sopra (back handler attivo) -> swipe sulla base bloccato
      const unregModal1 = backManager.registerBackHandler(() => true, 10);
      expect(guard.shouldAcceptSwipeStart(makeTouchEvent(200, 200))).toBeNull();

      // 8) Modale annidato (es. MobileTrackerStatsCalendarModal aperto sopra Stats Modal -> stack depth 2):
      //    con ownerBackHandlerId in cima allo stack, lo swipe interno al calendario FUNZIONA!
      const handleCal = guard.registerSwipeableModalBackHandler(() => true, 20);
      expect(
        guard.shouldAcceptSwipeStart(makeTouchEvent(200, 200), {
          ownerBackHandlerId: handleCal.id,
          hasNestedOverlay: false,
        })
      ).not.toBeNull();
      // Se pero' c'e' un overlay interno aperto (es. giorno selezionato o DatePicker) -> bloccato!
      expect(
        guard.shouldAcceptSwipeStart(makeTouchEvent(200, 200), {
          ownerBackHandlerId: handleCal.id,
          hasNestedOverlay: true,
        })
      ).toBeNull();

      // 9) Subito dopo executeBackHandler() (chiusura modale col gesto indietro): cooldown attivo -> bloccato!
      const startBeforeBack = guard.shouldAcceptSwipeStart(makeTouchEvent(200, 200), {
        ownerBackHandlerId: handleCal.id,
      });
      expect(startBeforeBack).not.toBeNull();
      expect(backManager.executeBackHandler()).toBe(true);
      handleCal.unregister();
      unregModal1();
      expect(
        guard.shouldAcceptSwipeEnd(makeTouchEvent(320, 200), startBeforeBack)
      ).toBeNull();
      expect(guard.shouldAcceptSwipeStart(makeTouchEvent(200, 200))).toBeNull();
    } finally {
      (globalThis as Record<string, unknown>).window = origWindow;
      (globalThis as Record<string, unknown>).Node = origNode;
    }
  });
});
