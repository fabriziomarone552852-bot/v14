// src/tests/booksFeatureFlagBlock1.test.tsx
import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import {
  BOOKS_RELEASE_ENABLED,
  ENABLE_BOOKS_TRACKER,
  resolveBooksTrackerEnabled,
} from '@/config/featureFlags';
import { TrackersNavSection } from '@/components/navigation/TrackersNavSection';
import { PreferencesSection } from '@/components/settings/PreferencesSection';
import { MobileHeaderTrackerSwitcher } from '@/mobile/components/header/MobileHeaderTrackerSwitcher';
import { MobileDrawerNavLinks } from '@/mobile/components/drawer/MobileDrawerNavLinks';

vi.mock('@/context/AuthContext', () => ({
  useAuth: () => ({
    user: {
      id: 1,
      username: 'tester',
      is_superuser: true,
      module_preferences: { agenda: true, shopping: true, trackers: true },
    },
  }),
}));

const SRC_ROOT = path.resolve(__dirname, '..');

describe('v15.10.0 Blocco 1 — Spegnimento sezione Libri e blindatura preview DEV', () => {
  it('mantiene BOOKS_RELEASE_ENABLED = false e impedisce attivazione in qualsiasi build prod', () => {
    expect(BOOKS_RELEASE_ENABLED).toBe(false);
    expect(ENABLE_BOOKS_TRACKER).toBe(false);

    // Anche con VITE_DEV_PREVIEW_BOOKS='true', in build di pubblicazione (PROD=true o DEV=false) resta SEMPRE false
    expect(
      resolveBooksTrackerEnabled(false, {
        DEV: false,
        PROD: true,
        VITE_DEV_PREVIEW_BOOKS: 'true',
      })
    ).toBe(false);
    expect(
      resolveBooksTrackerEnabled(false, {
        DEV: true,
        PROD: true,
        VITE_DEV_PREVIEW_BOOKS: 'true',
      })
    ).toBe(false);
    expect(
      resolveBooksTrackerEnabled(false, {
        DEV: true,
        PROD: false,
        VITE_DEV_PREVIEW_BOOKS: undefined,
      })
    ).toBe(false);

    // Solo in vite dev locale con flag esplicito si accende per le prove su PC
    expect(
      resolveBooksTrackerEnabled(false, {
        DEV: true,
        PROD: false,
        VITE_DEV_PREVIEW_BOOKS: 'true',
      })
    ).toBe(true);
  });

  it('nasconde completamente la voce Libri nei menu Desktop e nelle Preferenze', () => {
    const navHtml = renderToStaticMarkup(
      <MemoryRouter initialEntries={['/trackers/serie-tv']}>
        <TrackersNavSection isSidebarOpen={true} getNavLinkClass={() => ''} />
      </MemoryRouter>
    );
    expect(navHtml).toContain('/trackers/serie-tv');
    expect(navHtml).toContain('/trackers/film');
    expect(navHtml).not.toContain('/trackers/libri');
    expect(navHtml).not.toContain('>Libri<');

    const prefHtml = renderToStaticMarkup(
      <PreferencesSection
        defaultStartupPage=""
        onDefaultStartupPageChange={vi.fn()}
        modulePreferences={{ agenda: true, shopping: true, trackers: true }}
        onModulePreferenceChange={vi.fn()}
      />
    );
    expect(prefHtml).toContain('Trackers Media (TV/Film)');
    expect(prefHtml).not.toContain('TV/Film/Libri');
  });

  it('nasconde completamente la voce Libri nello switcher e nel drawer Mobile', () => {
    const switcherHtml = renderToStaticMarkup(
      <MemoryRouter initialEntries={['/trackers/serie-tv']}>
        <MobileHeaderTrackerSwitcher />
      </MemoryRouter>
    );
    expect(switcherHtml).toContain('/trackers/serie-tv');
    expect(switcherHtml).toContain('/trackers/film');
    expect(switcherHtml).not.toContain('/trackers/libri');
    expect(switcherHtml).toContain('grid-cols-2');

    const drawerHtml = renderToStaticMarkup(
      <MemoryRouter initialEntries={['/trackers/serie-tv']}>
        <MobileDrawerNavLinks
          isAgendaActive={false}
          isActive={(p) => p === '/trackers/serie-tv'}
          isSuperuser={true}
          onClose={vi.fn()}
        />
      </MemoryRouter>
    );
    expect(drawerHtml).toContain('/trackers/serie-tv');
    expect(drawerHtml).toContain('/trackers/film');
    expect(drawerHtml).not.toContain('/trackers/libri');
  });

  it('garantisce che /trackers/libri sia protetta da redirect verso /trackers/serie-tv sia su Web sia su Mobile', () => {
    const desktopRouterSrc = fs.readFileSync(path.join(SRC_ROOT, 'router/AppRouter.tsx'), 'utf-8');
    const mobileRouterSrc = fs.readFileSync(
      path.join(SRC_ROOT, 'mobile/routes/MobileRoutes.tsx'),
      'utf-8'
    );

    expect(desktopRouterSrc).toMatch(
      /path="\/trackers\/libri"[\s\S]*?ENABLE_BOOKS_TRACKER\s*\?\s*<BookPage\s*\/>\s*:\s*<Navigate\s+to="\/trackers\/serie-tv"\s+replace\s*\/>/
    );
    expect(mobileRouterSrc).toMatch(
      /path="\/trackers\/libri"[\s\S]*?ENABLE_BOOKS_TRACKER\s*\?[\s\S]*?<MobileBookView\s*\/>[\s\S]*?:[\s\S]*?<Navigate\s+to="\/trackers\/serie-tv"\s+replace\s*\/>/
    );

    // Verifica runtime del ramo route con ENABLE_BOOKS_TRACKER === false
    const routeCheckHtml = renderToStaticMarkup(
      <MemoryRouter initialEntries={['/trackers/libri']}>
        <Routes>
          <Route
            path="/trackers/libri"
            element={ENABLE_BOOKS_TRACKER ? <div>BOOKS_ACTIVE</div> : <div>REDIRECT_TO_TV</div>}
          />
        </Routes>
      </MemoryRouter>
    );
    expect(routeCheckHtml).toContain('REDIRECT_TO_TV');
    expect(routeCheckHtml).not.toContain('BOOKS_ACTIVE');
  });

  it('verifica la presenza della guardia statica DEV && !PROD in featureFlags.ts', () => {
    const ffSrc = fs.readFileSync(path.join(SRC_ROOT, 'config/featureFlags.ts'), 'utf-8');
    expect(ffSrc).toContain('import.meta.env.DEV');
    expect(ffSrc).toContain('!import.meta.env.PROD');
    expect(ffSrc).toMatch(/export\s+const\s+BOOKS_RELEASE_ENABLED\s*=\s*false\s*;/);
  });
});
