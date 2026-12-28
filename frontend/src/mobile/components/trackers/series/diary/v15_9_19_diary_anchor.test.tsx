import fs from 'node:fs';
import path from 'node:path';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import MobileTVSeriesDiarySlide from '@/mobile/components/trackers/series/MobileTVSeriesDiarySlide';
import * as diaryLogicModule from '@/mobile/components/trackers/series/diary/hooks/useMobileTVDiaryLogic';
import * as diaryScrollModule from '@/mobile/components/trackers/series/diary/hooks/useDiaryHistoryScroll';
import type { TMDBEpisode } from '@/types/trackers';

function buildDiaryBaseState(): ReturnType<typeof diaryLogicModule.useMobileTVDiaryLogic> {
  const sampleEpisode: TMDBEpisode = {
    id: 501,
    series_tmdb_id: 1396,
    season_number: 1,
    episode_number: 1,
    title: 'Pilot',
    air_date: '2008-01-20',
  };
  const sampleSeries = {
    id: 1,
    tmdb_id: 1396,
    title: 'Breaking Bad',
    poster_path: '/bb.jpg',
    status: 'watching',
  };
  return {
    nextToWatch: [
      {
        series: sampleSeries,
        episode: sampleEpisode,
        remainingAfter: 5,
        lastActivityDate: new Date('2026-12-20T21:00:00Z'),
      },
    ],
    onHold: [],
    unstarted: [],
    watchedHistory: [
      {
        logId: 101,
        series: sampleSeries,
        episode: sampleEpisode,
        watchedAt: '2026-12-20T21:00:00Z',
        watchedDateStr: '20/12/2026',
      },
    ],
    isInitialLoading: false,
    isDataReady: true,
    hasOlderHistory: true,
    isFetchingOlderHistory: false,
    isFetchOlderHistoryError: false,
    handleLoadOlderHistory: vi.fn(),
    handleToggleWatch: vi.fn(),
    rewatchConfirmTarget: null,
    setRewatchConfirmTarget: vi.fn(),
    handleConfirmSingleWatch: vi.fn(),
    handleConfirmRewatchSeries: vi.fn(),
    quickWatchTarget: null,
    handleCloseQuickWatch: vi.fn(),
    handleConfirmQuickWatch: vi.fn(),
  };
}

describe('v15.9.19 Blocco 1.3 — Home Serie TV sempre ancorata a "I prossimi da guardare" + 3 eccezioni', () => {
  it('applies `relative` positioning on the diary scroll container so anchor.offsetTop is container-relative', () => {
    vi.spyOn(diaryLogicModule, 'useMobileTVDiaryLogic').mockReturnValue(buildDiaryBaseState());
    const qc = new QueryClient();
    const html = renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <MobileTVSeriesDiarySlide
          series={[]}
          activePageIndex={1}
          onOpenEpisode={vi.fn()}
          onOpenSeriesDetail={vi.fn()}
        />
      </QueryClientProvider>
    );
    // Il div scorrevole con `overflow-y-auto` deve avere anche `relative` affinche' offsetTop sia relativo al contenitore
    const scrollDivMatch = html.match(/<div[^>]*overflow-y-auto[^>]*>/);
    expect(scrollDivMatch).not.toBeNull();
    expect(scrollDivMatch?.[0]).toContain('relative');
    vi.restoreAllMocks();
  });

  it('exports pure helpers for the 3 exceptions (history detail return, <60s background, active scroll/inertia)', () => {
    const mod = diaryScrollModule as Record<string, unknown>;

    // 1) Eccezione < 60s vs >= 60s al rientro dall'app in background
    expect(typeof mod.shouldReanchorOnAppResume).toBe('function');
    const shouldReanchorOnAppResume = mod.shouldReanchorOnAppResume as (awayMs: number) => boolean;
    expect(shouldReanchorOnAppResume(0)).toBe(false);
    expect(shouldReanchorOnAppResume(59_999)).toBe(false);
    expect(shouldReanchorOnAppResume(60_000)).toBe(true);
    expect(shouldReanchorOnAppResume(120_000)).toBe(true);

    // 2) Riconoscimento evento scroll asincrono post-rAF (non deve avvelenare userHasScrolledManually)
    expect(typeof mod.isGenuineManualDiaryScroll).toBe('function');
    const isGenuineManualDiaryScroll = mod.isGenuineManualDiaryScroll as (params: {
      isProgrammaticScroll: boolean;
      isPointerActive: boolean;
      hasRecentUserInput: boolean;
      currentScrollTop: number;
      lastProgrammaticScrollTop: number | null;
    }) => boolean;

    // Evento scroll asincrono di WebView dopo rAF alla stessa posizione di alignToAnchor -> NON manuale!
    expect(
      isGenuineManualDiaryScroll({
        isProgrammaticScroll: false,
        isPointerActive: false,
        hasRecentUserInput: false,
        currentScrollTop: 640,
        lastProgrammaticScrollTop: 640,
      })
    ).toBe(false);

    // Tocco utente che sposta lo scroll -> manuale!
    expect(
      isGenuineManualDiaryScroll({
        isProgrammaticScroll: false,
        isPointerActive: true,
        hasRecentUserInput: true,
        currentScrollTop: 580,
        lastProgrammaticScrollTop: 640,
      })
    ).toBe(true);

    // 3) Guardia anti-riancoraggio durante scorrimento o inerzia (Precisazione 4)
    expect(typeof mod.canPerformProgrammaticReanchor).toBe('function');
    const canPerformProgrammaticReanchor = mod.canPerformProgrammaticReanchor as (params: {
      isPointerActive: boolean;
      isUserScrollingOrInertia: boolean;
    }) => boolean;
    expect(canPerformProgrammaticReanchor({ isPointerActive: true, isUserScrollingOrInertia: false })).toBe(false);
    expect(canPerformProgrammaticReanchor({ isPointerActive: false, isUserScrollingOrInertia: true })).toBe(false);
    expect(canPerformProgrammaticReanchor({ isPointerActive: false, isUserScrollingOrInertia: false })).toBe(true);
  });

  it('wires history-origin preservation, >=60s app resume, ResizeObserver and scrollend inertia guard in source', () => {
    const viewSrc = fs.readFileSync(
      path.resolve(__dirname, '../../../../views/MobileTVSeriesView.tsx'),
      'utf8'
    );
    const reenterHookSrc = fs.readFileSync(
      path.resolve(__dirname, './hooks/useDiaryReenterAnchorTrigger.ts'),
      'utf8'
    );
    const scrollHookSrc = fs.readFileSync(
      path.resolve(__dirname, './hooks/useDiaryHistoryScroll.ts'),
      'utf8'
    );

    expect(viewSrc).toContain('useDiaryReenterAnchorTrigger');
    expect(viewSrc).toContain('reenterTrigger');
    expect(reenterHookSrc).toContain('visibilitychange');
    expect(reenterHookSrc).toContain('shouldReanchorOnAppResume');
    expect(scrollHookSrc).toContain('ResizeObserver');
    expect(scrollHookSrc).toContain('scrollend');
  });
});
