// src/tests/mobileSafeAreaGuard.test.tsx
import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { MobileFullscreenModalShell } from '@/mobile/components/common/MobileFullscreenModalShell';
import { MobileTrackerDetailBanner } from '@/mobile/components/trackers/shared/detail/MobileTrackerDetailBanner';
import { MobileEpisodeDetailBanner } from '@/mobile/components/trackers/series/detail/MobileEpisodeDetailBanner';
import { MobileCinemaDetailBanner } from '@/mobile/components/trackers/movies/cinema/MobileCinemaDetailBanner';
import { MobileTrackerDetailBottomBar } from '@/mobile/components/trackers/shared/detail/MobileTrackerDetailBottomBar';
import { MobileTrackerStatsModalShell } from '@/mobile/components/trackers/shared/stats/MobileTrackerStatsModalShell';

vi.mock('@/utils/backButtonManager', () => ({
  useBackHandler: vi.fn(),
  useBackHandlerRef: () => ({ current: 1 }),
}));

const FRONTEND_ROOT = path.resolve(__dirname, '../..');
const SRC_ROOT = path.resolve(__dirname, '..');

function walkFiles(dir: string, exts: Set<string>, out: string[] = []): string[] {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      walkFiles(full, exts, out);
    } else if (exts.has(path.extname(entry.name))) {
      out.push(full);
    }
  }
  return out;
}

function toRelPosix(fullPath: string): string {
  return path.relative(SRC_ROOT, fullPath).split(path.sep).join('/');
}

/**
 * Helper pura esportabile/testabile: individua contenitori `fixed inset-0` che aprono un modale
 * mobile full-screen senza passare da `MobileFullscreenModalShell`.
 */
function findUnsafeFullscreenMobileModals(src: string, rel: string): string[] {
  const found: string[] = [];
  if (!src.includes('fixed inset-0')) return found;

  const lines = src.split('\n');
  for (let i = 0; i < lines.length; i += 1) {
    if (!lines[i].includes('fixed inset-0')) continue;
    const snippet = lines.slice(Math.max(0, i - 1), Math.min(lines.length, i + 4)).join(' ');
    const isCenteredDialog =
      snippet.includes('items-center') && snippet.includes('justify-center');
    const isBottomSheet = snippet.includes('justify-end');
    const isBackdropOnly =
      snippet.includes('bg-black/') && !snippet.includes('h-[100dvh]') && !snippet.includes('flex-col');

    if (!isCenteredDialog && !isBottomSheet && !isBackdropOnly) {
      found.push(`${rel}:${i + 1}`);
    }
  }
  return found;
}

/**
 * Classi/file che legittimamente usano `fixed inset-0` in `frontend/src/mobile/`
 * NON come modali full-screen (backdrop oscurato, drawer laterale, bottom sheet, dialog centrato, overlay decorativo).
 */
const ALLOWED_NON_FULLSCREEN_FIXED_INSET_FILES = new Set<string>([
  'mobile/components/common/MobileFullscreenModalShell.tsx', // La shell stessa
  'mobile/components/common/MobileDateSwipeOverlay.tsx', // Effetto onda decorativo pointer-events-none
  'mobile/components/MobileDrawer.tsx', // Side drawer laterale (header/nav/footer gestiscono safe-area)
  'mobile/components/calendar/MobileMonthDayPopup.tsx', // Backdrop click-outside trasparente
  'mobile/components/calendar/MobileWeekEventPopup.tsx', // Backdrop click-outside trasparente
  'mobile/components/header/MobileHeaderSpeedDial.tsx', // Backdrop speed-dial
  'mobile/components/shopping/MobileShoppingListSelector.tsx', // Backdrop click-outside trasparente
  'mobile/components/trackers/shared/catalog/MobileTrackerCatalogEyeMenu.tsx', // Backdrop speed-dial occhio
  'mobile/components/trackers/shared/stats/MobileStatsActionSpeedDial.tsx', // Backdrop speed-dial stats
]);

describe('v15.9.19.1 — Guardie Automatiche Android Edge-to-Edge & Safe-Area Mobile', () => {
  const mobileTsxFiles = walkFiles(path.join(SRC_ROOT, 'mobile'), new Set(['.tsx'])).filter(
    (f) => !f.includes('.test.')
  );
  const allSrcTsxFiles = walkFiles(SRC_ROOT, new Set(['.tsx'])).filter(
    (f) => !f.includes('.test.')
  );

  it('impedisce a MainActivity.java di sovrascrivere il listener WindowInsets del decorView (Capacitor SystemBars)', () => {
    const mainActivityPath = path.join(
      FRONTEND_ROOT,
      'android/app/src/main/java/com/smartagenda/app/MainActivity.java'
    );
    const javaSrc = fs.readFileSync(mainActivityPath, 'utf-8');

    // Regressione v15.9.19: mai attaccare setOnApplyWindowInsetsListener su decorView
    expect(javaSrc).not.toMatch(
      /setOnApplyWindowInsetsListener\s*\(\s*(decorView|getWindow\(\)\.getDecorView\(\))/
    );

    // Deve abilitare EdgeToEdge prima di super.onCreate e mantenere la lettura dinamica di systemGestures()
    const edgeIdx = javaSrc.indexOf('EdgeToEdge.enable(');
    const superIdx = javaSrc.indexOf('super.onCreate(savedInstanceState)');
    expect(edgeIdx).toBeGreaterThan(-1);
    expect(superIdx).toBeGreaterThan(edgeIdx);
    expect(javaSrc).toContain('WindowInsetsCompat.Type.systemGestures()');
    expect(javaSrc).toContain('__VITA_SYSTEM_GESTURE_INSETS__');
    expect(javaSrc).toContain('onConfigurationChanged');
  });

  it('verifica viewport-fit=cover in index.html, SystemBars CSS in capacitor.config.ts e --vita-safe-* in index.css', () => {
    const indexHtml = fs.readFileSync(path.join(FRONTEND_ROOT, 'index.html'), 'utf-8');
    expect(indexHtml).toMatch(/viewport-fit=cover/);

    const capConfig = fs.readFileSync(path.join(FRONTEND_ROOT, 'capacitor.config.ts'), 'utf-8');
    expect(capConfig).toContain('SystemBars:');
    expect(capConfig).toMatch(/insetsHandling:\s*['"]css['"]/);
    expect(capConfig).toMatch(/initialViewportFitValueHint:\s*['"]cover['"]/);

    const indexCss = fs.readFileSync(path.join(SRC_ROOT, 'index.css'), 'utf-8');
    for (const side of ['top', 'right', 'bottom', 'left']) {
      expect(indexCss).toContain(
        `--vita-safe-${side}: max(env(safe-area-inset-${side}, 0px), var(--safe-area-inset-${side}, 0px));`
      );
    }
    expect(indexCss).toContain('.pt-safe-top');
    expect(indexCss).toContain('.pb-safe-bottom');
    expect(indexCss).toContain('.safe-dialog-viewport');
    expect(indexCss).toContain('.safe-sheet-max-h');
  });

  it('vieta di creare nuovi modali mobile full-screen con fixed inset-0 fuori da MobileFullscreenModalShell', () => {
    // Auto-verifica della guardia: un modale full-screen grezzo senza shell deve essere rilevato subito
    const syntheticBadModal =
      '<div className="fixed inset-0 z-[10030] bg-white flex flex-col h-[100dvh] w-full">Header</div>';
    expect(findUnsafeFullscreenMobileModals(syntheticBadModal, 'mobile/SyntheticBadModal.tsx')).toEqual([
      'mobile/SyntheticBadModal.tsx:1',
    ]);

    const violations: string[] = [];

    for (const file of mobileTsxFiles) {
      const rel = toRelPosix(file);
      if (ALLOWED_NON_FULLSCREEN_FIXED_INSET_FILES.has(rel)) continue;

      const src = fs.readFileSync(file, 'utf-8');
      violations.push(...findUnsafeFullscreenMobileModals(src, rel));
    }

    // Anche RandomTrackerModal (fullScreen) deve usare MobileFullscreenModalShell
    const randomModalSrc = fs.readFileSync(
      path.join(SRC_ROOT, 'components/trackers/shared/RandomTrackerModal.tsx'),
      'utf-8'
    );
    expect(randomModalSrc).toContain('MobileFullscreenModalShell');
    expect(randomModalSrc).not.toContain('fixed inset-0');

    expect(violations).toEqual([]);
  });

  it('verifica che tutti i dialog centrati e bottom sheet mobile rispettino safe-area (safe-dialog-viewport / safe-sheet-max-h)', () => {
    const dialogViolations: string[] = [];
    const sheetViolations: string[] = [];

    for (const file of mobileTsxFiles) {
      const rel = toRelPosix(file);
      if (ALLOWED_NON_FULLSCREEN_FIXED_INSET_FILES.has(rel)) continue;

      const src = fs.readFileSync(file, 'utf-8');
      if (!src.includes('fixed inset-0')) continue;

      const lines = src.split('\n');
      let hasCenteredFixedOverlay = false;
      let hasBottomSheetFixedOverlay = false;

      for (let i = 0; i < lines.length; i += 1) {
        if (!lines[i].includes('fixed inset-0')) continue;
        const snippet = lines.slice(Math.max(0, i - 1), Math.min(lines.length, i + 4)).join(' ');
        if (snippet.includes('items-center') && snippet.includes('justify-center')) {
          hasCenteredFixedOverlay = true;
        }
        if (snippet.includes('justify-end')) {
          hasBottomSheetFixedOverlay = true;
        }
      }

      if (hasCenteredFixedOverlay && !src.includes('safe-dialog-viewport')) {
        dialogViolations.push(rel);
      }

      if (hasBottomSheetFixedOverlay) {
        if (!src.includes('safe-sheet-max-h') || !src.includes('--vita-safe-bottom')) {
          sheetViolations.push(rel);
        }
      }
    }

    expect(dialogViolations).toEqual([]);
    expect(sheetViolations).toEqual([]);
  });

  it('vieta usi sparsi di env(safe-area-inset-*) nei componenti TSX (unica fonte di verità in index.css)', () => {
    const rawEnvUsers: string[] = [];
    for (const file of allSrcTsxFiles) {
      const src = fs.readFileSync(file, 'utf-8');
      if (src.includes('env(safe-area-inset-')) {
        rawEnvUsers.push(toRelPosix(file));
      }
    }
    expect(rawEnvUsers).toEqual([]);
  });

  it('verifica il rendering safe-area senza doppio margine su shell, banner tracker, bottom bar e statistiche', () => {
    // 1. MobileFullscreenModalShell: un solo proprietario per lato (zero doppio padding)
    const shellOwnedHtml = renderToStaticMarkup(
      <MobileFullscreenModalShell
        usePortal={false}
        topSafeArea="shell"
        bottomSafeArea="shell"
        horizontalSafeArea="shell"
      >
        <div>Contenuto</div>
      </MobileFullscreenModalShell>
    );
    expect(shellOwnedHtml).toContain('data-mobile-fullscreen-shell="true"');
    expect(shellOwnedHtml).toContain('pt-safe-top');
    expect(shellOwnedHtml).toContain('pb-safe-bottom');
    expect(shellOwnedHtml).toContain('px-safe-x');

    const childOwnedHtml = renderToStaticMarkup(
      <MobileFullscreenModalShell
        usePortal={false}
        topSafeArea="child"
        bottomSafeArea="child"
        horizontalSafeArea="child"
      >
        <div>Banner</div>
      </MobileFullscreenModalShell>
    );
    expect(childOwnedHtml).toContain('data-safe-top-owner="child"');
    expect(childOwnedHtml).not.toContain('pt-safe-top');
    expect(childOwnedHtml).not.toContain('pb-safe-bottom');
    expect(childOwnedHtml).not.toContain('px-safe-x');

    // 2. MobileTrackerDetailBanner: sfondo edge-to-edge + pulsanti ⋮ (Inserimento Storico) e X sotto la status bar
    const bannerHtml = renderToStaticMarkup(
      <MobileTrackerDetailBanner
        backdropUrl="https://example.com/bg.jpg"
        title="Severance"
        genres={['Sci-Fi', 'Thriller']}
        friends={[]}
        StatusIcon={<span>●</span>}
        statusColor="bg-blue-600"
        onClose={() => {}}
        onOpenOptions={() => {}}
        onOpenFriendsDrawer={() => {}}
        onOpenListsDrawer={() => {}}
        optionsTitle="Opzioni serie"
      />
    );
    expect(bannerHtml).toContain('h-[calc(14rem+var(--vita-safe-top))]');
    expect(bannerHtml).toContain('top-[calc(var(--vita-safe-top)+12px)]');
    expect(bannerHtml).toContain('right-[calc(var(--vita-safe-right)+12px)]');
    expect(bannerHtml).toContain('left-[calc(var(--vita-safe-left)+12px)]');
    expect(bannerHtml).toContain('top-[calc(var(--vita-safe-top)+52px)]');
    expect(bannerHtml).toContain('Opzioni serie');

    // 3. Episode & Cinema detail banners
    const epHtml = renderToStaticMarkup(
      <MobileEpisodeDetailBanner title="S01E01" onClose={() => {}} />
    );
    expect(epHtml).toContain('h-[calc(14rem+var(--vita-safe-top))]');
    expect(epHtml).toContain('top-[calc(var(--vita-safe-top)+12px)]');

    const cinemaHtml = renderToStaticMarkup(
      <MobileCinemaDetailBanner
        title="Dune"
        backdropUrl={null}
        genresList={['Sci-Fi']}
        onClose={() => {}}
      />
    );
    expect(cinemaHtml).toContain('h-[calc(14rem+var(--vita-safe-top))]');
    expect(cinemaHtml).toContain('top-[calc(var(--vita-safe-top)+12px)]');

    // 4. Bottom bar tracker
    const bottomBarHtml = renderToStaticMarkup(
      <MobileTrackerDetailBottomBar
        activeTab="overview"
        tabs={[
          { id: 'overview', label: 'Panoramica', icon: <span>i</span> },
          { id: 'seasons', label: 'Stagioni', icon: <span>s</span> },
        ]}
        onTabChange={() => {}}
      />
    );
    expect(bottomBarHtml).toContain('pb-[calc(var(--vita-safe-bottom)+10px)]');

    // 5. Statistiche mobile (header bianco dietro status bar + controlli spostati + bottom protetto dalla shell)
    const statsHtml = renderToStaticMarkup(
      <MobileTrackerStatsModalShell isOpen={true} onClose={() => {}} subtitle="Serie TV">
        <div>Grafico</div>
      </MobileTrackerStatsModalShell>
    );
    expect(statsHtml).toContain('data-mobile-fullscreen-shell="true"');
    expect(statsHtml).toContain('pt-[calc(var(--vita-safe-top)+12px)]');
    expect(statsHtml).toContain('pb-safe-bottom');
  });
});
