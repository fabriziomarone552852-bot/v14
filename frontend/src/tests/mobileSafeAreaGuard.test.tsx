// src/tests/mobileSafeAreaGuard.test.tsx
import fs from 'node:fs';
import path from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { SystemBarsStyle } from '@capacitor/core';
import { MobileFullscreenModalShell } from '@/mobile/components/common/MobileFullscreenModalShell';
import { MobileTrackerDetailBanner } from '@/mobile/components/trackers/shared/detail/MobileTrackerDetailBanner';
import { MobileEpisodeDetailBanner } from '@/mobile/components/trackers/series/detail/MobileEpisodeDetailBanner';
import { MobileCinemaDetailBanner } from '@/mobile/components/trackers/movies/cinema/MobileCinemaDetailBanner';
import { MobileTrackerDetailBottomBar } from '@/mobile/components/trackers/shared/detail/MobileTrackerDetailBottomBar';
import { MobileTrackerStatsModalShell } from '@/mobile/components/trackers/shared/stats/MobileTrackerStatsModalShell';
import { MobileTrackerPaginationDots } from '@/mobile/components/trackers/shared/MobileTrackerPaginationDots';
import { PersonDetailHeader } from '@/components/trackers/shared/detail/PersonDetailHeader';
import {
  getEffectiveStatusBarIconTone,
  parseZIndexPriority,
  registerStatusBarLayer,
  resetStatusBarManagerForTests,
  setStatusBarNativeAdapterForTests,
} from '@/utils/statusBarManager';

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

const ALLOWED_NON_FULLSCREEN_FIXED_INSET_FILES = new Set<string>([
  'mobile/components/common/MobileFullscreenModalShell.tsx',
  'mobile/components/common/MobileDateSwipeOverlay.tsx',
  'mobile/components/MobileDrawer.tsx',
  'mobile/components/calendar/MobileMonthDayPopup.tsx',
  'mobile/components/calendar/MobileWeekEventPopup.tsx',
  'mobile/components/header/MobileHeaderSpeedDial.tsx',
  'mobile/components/shopping/MobileShoppingListSelector.tsx',
  'mobile/components/trackers/shared/catalog/MobileTrackerCatalogEyeMenu.tsx',
  'mobile/components/trackers/shared/stats/MobileStatsActionSpeedDial.tsx',
]);

describe('v15.9.19.1 / v15.9.19.2 — Guardie Automatiche Android Edge-to-Edge, ActionBar, Safe-Area & StatusBar', () => {
  const mobileTsxFiles = walkFiles(path.join(SRC_ROOT, 'mobile'), new Set(['.tsx'])).filter(
    (f) => !f.includes('.test.')
  );
  const allSrcTsFiles = walkFiles(SRC_ROOT, new Set(['.ts', '.tsx'])).filter(
    (f) => !f.includes('.test.')
  );

  afterEach(() => {
    resetStatusBarManagerForTests();
  });

  it('impedisce il ritorno della ActionBar nativa, ordine errato in MainActivity e sovrascrittura decorView', () => {
    const mainActivityPath = path.join(
      FRONTEND_ROOT,
      'android/app/src/main/java/com/smartagenda/app/MainActivity.java'
    );
    const javaSrc = fs.readFileSync(mainActivityPath, 'utf-8');

    // Regressione v15.9.19: mai attaccare setOnApplyWindowInsetsListener su decorView
    expect(javaSrc).not.toMatch(
      /setOnApplyWindowInsetsListener\s*\(\s*(decorView|getWindow\(\)\.getDecorView\(\))/
    );

    // Regressione v15.9.19.1: super.onCreate(savedInstanceState) DEVE precedere EdgeToEdge.enable(...)
    // e qualsiasi accesso a getDecorView(), così BridgeActivity applica AppTheme.NoActionBar prima
    // di gonfiare il DecorView (niente ActionBar nativa né splash deformato in alto).
    const onCreateStart = javaSrc.indexOf('public void onCreate(Bundle savedInstanceState)');
    const superIdx = javaSrc.indexOf('super.onCreate(savedInstanceState)', onCreateStart);
    const edgeIdx = javaSrc.indexOf('EdgeToEdge.enable(', onCreateStart);
    const onCreateBeforeSuper = javaSrc.slice(onCreateStart, superIdx);

    expect(onCreateStart).toBeGreaterThan(-1);
    expect(superIdx).toBeGreaterThan(onCreateStart);
    expect(edgeIdx).toBeGreaterThan(superIdx);
    expect(onCreateBeforeSuper).not.toContain('EdgeToEdge.enable');
    expect(onCreateBeforeSuper).not.toContain('getDecorView');
    expect(javaSrc).not.toContain('getSupportActionBar');

    // Mantiene la lettura dinamica di systemGestures() e la gestione della rotazione
    expect(javaSrc).toContain('WindowInsetsCompat.Type.systemGestures()');
    expect(javaSrc).toContain('__VITA_SYSTEM_GESTURE_INSETS__');
    expect(javaSrc).toContain('onConfigurationChanged');

    // Temi Android: nessuna ActionBar su NoActionBar e NoActionBarLaunch, splash intatto
    const stylesXml = fs.readFileSync(
      path.join(FRONTEND_ROOT, 'android/app/src/main/res/values/styles.xml'),
      'utf-8'
    );
    const launchThemeBlock = stylesXml.match(
      /<style name="AppTheme\.NoActionBarLaunch"[\s\S]*?<\/style>/
    )?.[0];
    expect(launchThemeBlock).toBeDefined();
    expect(launchThemeBlock).toContain('@drawable/splash');
    expect(launchThemeBlock).toContain('<item name="windowActionBar">false</item>');
    expect(launchThemeBlock).toContain('<item name="windowNoTitle">true</item>');
    expect(launchThemeBlock).toContain(
      '<item name="postSplashScreenTheme">@style/AppTheme.NoActionBar</item>'
    );

    const manifestXml = fs.readFileSync(
      path.join(FRONTEND_ROOT, 'android/app/src/main/AndroidManifest.xml'),
      'utf-8'
    );
    expect(manifestXml).toMatch(/android:name="\.MainActivity"[\s\S]*?android:theme="@style\/AppTheme\.NoActionBarLaunch"/);
  });

  it('verifica viewport-fit=cover, SystemBars CSS, --vita-safe-* e unico gestore statusBarManager', () => {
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

    // Nessun file fuori da statusBarManager.ts può chiamare direttamente SystemBars.setStyle
    const directStatusBarCallers = allSrcTsFiles
      .filter((f) => toRelPosix(f) !== 'utils/statusBarManager.ts')
      .filter((f) => fs.readFileSync(f, 'utf-8').includes('SystemBars.setStyle'))
      .map(toRelPosix);
    expect(directStatusBarCallers).toEqual([]);
  });

  it('vieta nuovi modali mobile full-screen fuori da MobileFullscreenModalShell e usi sparsi di env(safe-area-inset-*)', () => {
    const syntheticBadModal =
      '<div className="fixed inset-0 z-[10030] bg-white flex flex-col h-[100dvh] w-full">Header</div>';
    expect(findUnsafeFullscreenMobileModals(syntheticBadModal, 'mobile/SyntheticBadModal.tsx')).toEqual([
      'mobile/SyntheticBadModal.tsx:1',
    ]);

    const violations: string[] = [];
    const dialogViolations: string[] = [];
    const sheetViolations: string[] = [];

    for (const file of mobileTsxFiles) {
      const rel = toRelPosix(file);
      if (ALLOWED_NON_FULLSCREEN_FIXED_INSET_FILES.has(rel)) continue;
      const src = fs.readFileSync(file, 'utf-8');
      violations.push(...findUnsafeFullscreenMobileModals(src, rel));

      if (!src.includes('fixed inset-0')) continue;
      const lines = src.split('\n');
      let hasCentered = false;
      let hasSheet = false;
      for (let i = 0; i < lines.length; i += 1) {
        if (!lines[i].includes('fixed inset-0')) continue;
        const snippet = lines.slice(Math.max(0, i - 1), Math.min(lines.length, i + 4)).join(' ');
        if (snippet.includes('items-center') && snippet.includes('justify-center')) hasCentered = true;
        if (snippet.includes('justify-end')) hasSheet = true;
      }
      if (hasCentered && !src.includes('safe-dialog-viewport')) dialogViolations.push(rel);
      if (hasSheet && (!src.includes('safe-sheet-max-h') || !src.includes('--vita-safe-bottom'))) {
        sheetViolations.push(rel);
      }
    }

    const randomModalSrc = fs.readFileSync(
      path.join(SRC_ROOT, 'components/trackers/shared/RandomTrackerModal.tsx'),
      'utf-8'
    );
    expect(randomModalSrc).toContain('MobileFullscreenModalShell');
    expect(randomModalSrc).not.toContain('fixed inset-0');

    const rawEnvUsers = allSrcTsFiles
      .filter((f) => f.endsWith('.tsx') && fs.readFileSync(f, 'utf-8').includes('env(safe-area-inset-'))
      .map(toRelPosix);

    expect(violations).toEqual([]);
    expect(dialogViolations).toEqual([]);
    expect(sheetViolations).toEqual([]);
    expect(rawEnvUsers).toEqual([]);
  });

  it('gestisce lo stack centrale delle icone barra di stato (foto -> bianche, chiaro/mancante -> scure, finestre impilate)', () => {
    const appliedStyles: SystemBarsStyle[] = [];
    setStatusBarNativeAdapterForTests({
      isNative: () => true,
      setStatusBarStyle: (style) => {
        appliedStyles.push(style);
      },
    });

    expect(parseZIndexPriority('z-[10030]')).toBe(10030);
    expect(parseZIndexPriority('z-50')).toBe(50);
    expect(getEffectiveStatusBarIconTone()).toBe('dark');

    // 1. Apro dettaglio Serie TV con foto (z-[10020]) -> icone BIANCHE (SystemBarsStyle.Dark)
    const seriesLayer = registerStatusBarLayer('light', 10020);
    expect(getEffectiveStatusBarIconTone()).toBe('light');
    expect(appliedStyles).toEqual([SystemBarsStyle.Dark]);

    // 2. Sopra apro finestra Tag chiara (z-[10038]) -> icone SCURE (SystemBarsStyle.Light)
    const tagLayer = registerStatusBarLayer('dark', 10038);
    expect(getEffectiveStatusBarIconTone()).toBe('dark');
    expect(appliedStyles).toEqual([SystemBarsStyle.Dark, SystemBarsStyle.Light]);

    // 3. Chiudo Tag -> torna automaticamente Serie TV con foto -> icone BIANCHE
    tagLayer.unregister();
    expect(getEffectiveStatusBarIconTone()).toBe('light');
    expect(appliedStyles).toEqual([
      SystemBarsStyle.Dark,
      SystemBarsStyle.Light,
      SystemBarsStyle.Dark,
    ]);

    // 4. Nella stessa finestra passo a un episodio SENZA foto -> updateTone('dark') -> icone SCURE
    seriesLayer.updateTone('dark');
    expect(getEffectiveStatusBarIconTone()).toBe('dark');
    expect(appliedStyles.at(-1)).toBe(SystemBarsStyle.Light);

    // 5. Torno alla serie CON foto -> icone BIANCHE; poi chiudo tutto -> default SCURE
    seriesLayer.updateTone('light');
    expect(getEffectiveStatusBarIconTone()).toBe('light');
    seriesLayer.unregister();
    expect(getEffectiveStatusBarIconTone()).toBe('dark');
    expect(appliedStyles.at(-1)).toBe(SystemBarsStyle.Light);
  });

  it('verifica barra puntini edge-to-edge, scrim non bloccante su foto e fallback chiaro se foto mancante', () => {
    // 1. Barra puntini Home Serie TV/Film/Libri: sfondo fino in fondo, zero rounded-b-2xl sospeso
    const dotsHtml = renderToStaticMarkup(
      <MobileTrackerPaginationDots activePageIndex={1} onSelectPage={() => {}} />
    );
    expect(dotsHtml).toContain('pb-[calc(var(--vita-safe-bottom)+6px)]');
    expect(dotsHtml).toContain('w-full');
    expect(dotsHtml).not.toContain('rounded-b-2xl');

    const appShellSrc = fs.readFileSync(
      path.join(SRC_ROOT, 'mobile/layouts/MobileAppShell.tsx'),
      'utf-8'
    );
    expect(appShellSrc).toContain("startsWith('/trackers')");
    expect(appShellSrc).toContain('pb-0 px-0');

    // 2. Banner con foto -> scrim scuro leggero pointer-events-none + tasti sotto safe-top
    const bannerWithPhoto = renderToStaticMarkup(
      <MobileTrackerDetailBanner
        backdropUrl="https://example.com/bg.jpg"
        title="Severance"
        genres={['Sci-Fi']}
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
    expect(bannerWithPhoto).toContain('data-testid="status-bar-photo-scrim"');
    expect(bannerWithPhoto).toContain('pointer-events-none');
    expect(bannerWithPhoto).toContain('h-[calc(14rem+var(--vita-safe-top))]');
    expect(bannerWithPhoto).toContain('top-[calc(var(--vita-safe-top)+12px)]');

    // 3. Banner SENZA foto -> nessuno scrim scuro, parte alta chiara per icone scure
    const bannerNoPhoto = renderToStaticMarkup(
      <MobileTrackerDetailBanner
        backdropUrl={null}
        title="Senza Foto"
        genres={[]}
        friends={[]}
        StatusIcon={<span>●</span>}
        statusColor="bg-blue-600"
        onClose={() => {}}
        onOpenFriendsDrawer={() => {}}
      />
    );
    expect(bannerNoPhoto).not.toContain('data-testid="status-bar-photo-scrim"');
    expect(bannerNoPhoto).toContain('from-slate-100');

    // 4. Episodio/Stagione, Cinema e Persona
    const epWithPhoto = renderToStaticMarkup(
      <MobileEpisodeDetailBanner backdropUrl="https://example.com/ep.jpg" title="S01E01" onClose={() => {}} />
    );
    expect(epWithPhoto).toContain('data-testid="status-bar-photo-scrim"');
    const epNoPhoto = renderToStaticMarkup(
      <MobileEpisodeDetailBanner backdropUrl={null} title="S01E02" onClose={() => {}} />
    );
    expect(epNoPhoto).not.toContain('data-testid="status-bar-photo-scrim"');
    expect(epNoPhoto).toContain('from-slate-100');

    const cinemaWithPhoto = renderToStaticMarkup(
      <MobileCinemaDetailBanner title="Dune" backdropUrl="https://example.com/c.jpg" genresList={['Sci-Fi']} onClose={() => {}} />
    );
    expect(cinemaWithPhoto).toContain('data-testid="status-bar-photo-scrim"');

    const personHeader = renderToStaticMarkup(
      <PersonDetailHeader
        displayName="Cillian Murphy"
        canExpandBio={false}
        bioExpanded={false}
        onExpandBio={() => {}}
        onClose={() => {}}
        respectSafeAreaTop={true}
      />
    );
    expect(personHeader).toContain('data-testid="status-bar-photo-scrim"');

    // 5. Shell, BottomBar & Statistiche
    const shellHtml = renderToStaticMarkup(
      <MobileFullscreenModalShell usePortal={false} statusBarIcons="light" topSafeArea="child" bottomSafeArea="shell">
        <div>Contenuto</div>
      </MobileFullscreenModalShell>
    );
    expect(shellHtml).toContain('data-status-bar-icons="light"');
    expect(shellHtml).toContain('pb-safe-bottom');
    expect(shellHtml).not.toContain('pt-safe-top');

    const bottomBarHtml = renderToStaticMarkup(
      <MobileTrackerDetailBottomBar
        activeTab="overview"
        tabs={[{ id: 'overview', label: 'Panoramica', icon: <span>i</span> }]}
        onTabChange={() => {}}
      />
    );
    expect(bottomBarHtml).toContain('pb-[calc(var(--vita-safe-bottom)+10px)]');

    const statsHtml = renderToStaticMarkup(
      <MobileTrackerStatsModalShell isOpen={true} onClose={() => {}} subtitle="Serie TV">
        <div>Grafico</div>
      </MobileTrackerStatsModalShell>
    );
    expect(statsHtml).toContain('data-status-bar-icons="dark"');
    expect(statsHtml).toContain('pt-[calc(var(--vita-safe-top)+12px)]');
  });
});
