import fs from 'node:fs';
import path from 'node:path';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { QueryClient, QueryClientProvider, QueryObserver } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import {
  isDiaryContainerScrollableUpwards,
  shouldAutoFillDiaryOlderHistory,
} from '@/mobile/components/trackers/series/diary/hooks/useDiaryHistoryScroll';
import MobileTVSeriesDiarySlide from '@/mobile/components/trackers/series/MobileTVSeriesDiarySlide';
import * as diaryLogicModule from '@/mobile/components/trackers/series/diary/hooks/useMobileTVDiaryLogic';
import { CalendarDayWatchList } from '@/components/trackers/shared/stats/CalendarDayWatchList';
import { buildCalendarDaySeriesGroups } from '@/components/trackers/shared/stats/calendarDayGrouping';
import { SeriesCalendarStatsView } from '@/components/trackers/series/stats/SeriesCalendarStatsView';
import { MediaStatsCalendarGrid } from '@/components/trackers/shared/stats/MediaStatsCalendarGrid';
import { MobileTrackerStatsCalendarModal } from '@/mobile/components/trackers/shared/stats/MobileTrackerStatsCalendarModal';
import { getMovieWatchCalendarQueryOptions } from '@/hooks/queries/useMovieQueries';
import { getCalendarMonthBounds } from '@/hooks/trackers/watchCalendarPrefetchUtils';
import { PeopleAutocompleteInput } from '@/components/trackers/shared/PeopleAutocompleteInput';
import { PeopleSuggestionsDropdown } from '@/components/trackers/shared/PeopleSuggestionsDropdown';
import {
  buildPeopleFilterValue,
  resolvePeopleInputKeyAction,
  splitCommittedAndDraftPeople,
} from '@/utils/trackerPeopleUtils';
import type { MovieWatchCalendarItem } from '@/types/movies';
import type { TMDBEpisode } from '@/types/trackers';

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

describe('v15.9.15 Blocco A — UI & Grafica (A.1 - A.5)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('A.1: rimuove "Mostra altri 50 episodi precedenti", auto-carica 1 pagina alla volta quando la lista non e scorrevole e mostra loader / fine storico / Riprova', () => {
    // 1. Simulazione ciclo auto-fill con pochi episodi (lista non scorrevole: scrollHeight <= clientHeight)
    expect(isDiaryContainerScrollableUpwards(320, 740, 140)).toBe(false);
    expect(isDiaryContainerScrollableUpwards(742, 740, 220)).toBe(false);
    expect(isDiaryContainerScrollableUpwards(1200, 740, 8)).toBe(false);
    expect(isDiaryContainerScrollableUpwards(1200, 740, 180)).toBe(true);

    // Passo 1: 1 episodio visto (scrollHeight 320 < clientHeight 740) -> richiede automaticamente la pagina 2
    expect(
      shouldAutoFillDiaryOlderHistory({
        activePageIndex: 1,
        isDataReady: true,
        isAlignedReady: true,
        hasOlderHistory: true,
        isFetchingOlderHistory: false,
        isFetchOlderHistoryError: false,
        scrollHeight: 320,
        clientHeight: 740,
        anchorOffsetTop: 140,
      })
    ).toBe(true);

    // Mentre la pagina 2 e' in volo, NON lancia richieste a catena concorrenti
    expect(
      shouldAutoFillDiaryOlderHistory({
        activePageIndex: 1,
        isDataReady: true,
        isAlignedReady: true,
        hasOlderHistory: true,
        isFetchingOlderHistory: true,
        isFetchOlderHistoryError: false,
        scrollHeight: 320,
        clientHeight: 740,
        anchorOffsetTop: 140,
      })
    ).toBe(false);

    // Passo 2: arriva una pagina piccola (scrollHeight 540 < 740, ancora non scorrevole) -> richiede la pagina 3
    expect(
      shouldAutoFillDiaryOlderHistory({
        activePageIndex: 1,
        isDataReady: true,
        isAlignedReady: true,
        hasOlderHistory: true,
        isFetchingOlderHistory: false,
        isFetchOlderHistoryError: false,
        scrollHeight: 540,
        clientHeight: 740,
        anchorOffsetTop: 360,
      })
    ).toBe(true);

    // Passo 3: la lista riempie lo schermo e diventa scorrevole (scrollHeight 1100 > 740) -> STOP auto-fill
    expect(
      shouldAutoFillDiaryOlderHistory({
        activePageIndex: 1,
        isDataReady: true,
        isAlignedReady: true,
        hasOlderHistory: true,
        isFetchingOlderHistory: false,
        isFetchOlderHistoryError: false,
        scrollHeight: 1100,
        clientHeight: 740,
        anchorOffsetTop: 820,
      })
    ).toBe(false);

    // Stop anche se finisce lo storico o se va in errore (mostrando "Riprova")
    expect(
      shouldAutoFillDiaryOlderHistory({
        activePageIndex: 1,
        isDataReady: true,
        isAlignedReady: true,
        hasOlderHistory: false,
        isFetchingOlderHistory: false,
        isFetchOlderHistoryError: false,
        scrollHeight: 320,
        clientHeight: 740,
        anchorOffsetTop: 140,
      })
    ).toBe(false);
    expect(
      shouldAutoFillDiaryOlderHistory({
        activePageIndex: 1,
        isDataReady: true,
        isAlignedReady: true,
        hasOlderHistory: true,
        isFetchingOlderHistory: false,
        isFetchOlderHistoryError: true,
        scrollHeight: 320,
        clientHeight: 740,
        anchorOffsetTop: 140,
      })
    ).toBe(false);

    // 2. Rendering in caricamento: nessun bottone manuale, usa TimelineLoadingCard
    const spy = vi.spyOn(diaryLogicModule, 'useMobileTVDiaryLogic');
    spy.mockReturnValue({
      ...buildDiaryBaseState(),
      isFetchingOlderHistory: true,
    });
    const loadingHtml = renderToStaticMarkup(
      <MobileTVSeriesDiarySlide
        series={[]}
        activePageIndex={1}
        onOpenEpisode={() => undefined}
        onOpenSeriesDetail={() => undefined}
      />
    );
    expect(loadingHtml).not.toContain('Mostra altri 50 episodi precedenti');
    expect(loadingHtml).toContain('Caricamento in corso...');

    // 3. Fine storico raggiunta
    spy.mockReturnValue({
      ...buildDiaryBaseState(),
      hasOlderHistory: false,
    });
    const endHtml = renderToStaticMarkup(
      <MobileTVSeriesDiarySlide
        series={[]}
        activePageIndex={1}
        onOpenEpisode={() => undefined}
        onOpenSeriesDetail={() => undefined}
      />
    );
    expect(endHtml).toContain('diary-history-start-reached');
    expect(endHtml).toContain('inizio delle puntate viste');

    // 4. Errore caricamento con pulsante Riprova
    spy.mockReturnValue({
      ...buildDiaryBaseState(),
      isFetchOlderHistoryError: true,
    });
    const errorHtml = renderToStaticMarkup(
      <MobileTVSeriesDiarySlide
        series={[]}
        activePageIndex={1}
        onOpenEpisode={() => undefined}
        onOpenSeriesDetail={() => undefined}
      />
    );
    expect(errorHtml).toContain('diary-history-load-error');
    expect(errorHtml).toContain('diary-history-retry-btn');
    expect(errorHtml).toContain('Riprova');
  });

  it('A.2: Calendario Serie TV usa ChevronDown SVG animato (rotate-180 + animate-fadeIn) al posto del carattere testuale ▾', () => {
    const items = Array.from({ length: 26 }, (_, i) => ({
      id: `ep-${i + 1}`,
      title: 'The Office',
      subtitle: `S01E${String(i + 1).padStart(2, '0')}`,
      seriesId: 2316,
      seasonNumber: 1,
    }));

    const collapsedHtml = renderToStaticMarkup(
      <CalendarDayWatchList items={items} variant="desktop" />
    );
    expect(collapsedHtml).not.toContain('▾');
    expect(collapsedHtml).toContain('<svg');
    expect(collapsedHtml).toContain('duration-200');
    expect(collapsedHtml).not.toContain('rotate-180');

    const groupKey = buildCalendarDaySeriesGroups(items)[0].groupKey;
    const expandedHtml = renderToStaticMarkup(
      <CalendarDayWatchList
        items={items}
        variant="desktop"
        initialExpandedKeys={new Set([groupKey])}
      />
    );
    expect(expandedHtml).not.toContain('▾');
    expect(expandedHtml).toContain('rotate-180');
    expect(expandedHtml).toContain('bg-blue-50 text-blue-600');
    expect(expandedHtml).toContain('animate-fadeIn');
  });

  it('A.3: nessun contenitore mobile usa custom-scrollbar; usano fade-scrollbar senza doppie scrollbar nei SelectModalDialog annidati', () => {
    const srcRoot = path.resolve(__dirname, '../..');
    const mobileRoot = path.join(srcRoot, 'mobile');
    const mobileFiles = collectTsxFiles(mobileRoot);
    expect(mobileFiles.length).toBeGreaterThan(50);

    const offenders = mobileFiles.filter((f) =>
      fs.readFileSync(f, 'utf8').includes('custom-scrollbar')
    );
    expect(offenders).toEqual([]);

    // Verifica presenza esplicita di useFadeScrollbar su Home Film e gusci condivisi
    for (const rel of [
      'mobile/layouts/MobileAppShell.tsx',
      'mobile/components/modals/MobileBaseModal.tsx',
      'mobile/components/trackers/movies/MobileMovieUpcomingSlide.tsx',
      'mobile/components/trackers/movies/MobileMovieStreamingFallbackView.tsx',
    ]) {
      const content = fs.readFileSync(path.join(srcRoot, rel), 'utf8');
      expect(content).toContain('useFadeScrollbar');
    }

    // Verifica hideScrollbar sui modali mobile che hanno già uno scroll interno dentro SelectModalDialog
    for (const rel of [
      'mobile/components/trackers/movies/cinema/MobileCinemaProvinceModal.tsx',
      'mobile/components/trackers/movies/cinema/MobileCinemaScheduleModal.tsx',
      'mobile/components/trackers/movies/cinema/MobileMovieShowtimesModal.tsx',
      'mobile/components/trackers/shared/MobileUserStreamingProvidersModal.tsx',
    ]) {
      const content = fs.readFileSync(path.join(srcRoot, rel), 'utf8');
      expect(content).toContain('hideScrollbar');
    }
  });

  it('A.4: overlay solo cerchio sulla sola griglia giorni (Desktop e Mobile), frecce/chiusura libere e cambio mese rapido coerente', async () => {
    vi.stubGlobal('window', {
      innerWidth: 1280,
      innerHeight: 800,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    });
    const qcDesktop = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    vi.spyOn(api, 'get').mockImplementation(() => new Promise(() => undefined));

    const desktopLoading = renderToStaticMarkup(
      <QueryClientProvider client={qcDesktop}>
        <SeriesCalendarStatsView />
      </QueryClientProvider>
    );
    expect(desktopLoading).toContain('desktop-series-calendar-loading');
    expect(desktopLoading).not.toContain('Caricamento...');
    expect(desktopLoading).not.toContain('0 episodi');
    expect(desktopLoading).toContain('Mese precedente');
    expect(desktopLoading).toContain('Mese successivo');

    const mobileLoading = renderToStaticMarkup(
      <MobileTrackerStatsCalendarModal
        isOpen={true}
        onClose={() => undefined}
        subtitle="Visioni Film"
        year={2026}
        month={10}
        monthName="novembre"
        weeks={[[1, 2, 3, 4, 5, 6, 7]]}
        daysMap={{}}
        totalCount={0}
        unitLabel="film"
        isLoading={true}
        goToPrevMonth={() => undefined}
        goToNextMonth={() => undefined}
        goToToday={() => undefined}
        onSelectDate={() => undefined}
      />
    );
    expect(mobileLoading).toContain('mobile-calendar-grid-loading');
    expect(mobileLoading).not.toContain('Caricamento...');
    expect(mobileLoading).not.toContain('0 film');
    // Chiusura finestra, selettore mese/anno DatePicker e ritorno al mese corrente restano fuori dall'overlay
    expect(mobileLoading).toContain('Chiudi finestra calendario');
    expect(mobileLoading).toContain('mobile-calendar-month-picker-trigger');
    expect(mobileLoading).toContain('Seleziona mese e anno');
    expect(mobileLoading).toContain('Torna ad oggi');

    // Verifica anche con "Riprova" visibile (hasLoadIssue = true): frecce mese, selettore mese e chiusura restano attivi e fuori dall'overlay
    const desktopRetry = renderToStaticMarkup(
      <MediaStatsCalendarGrid
        weeks={[[1, 2, 3, 4, 5, 6, 7]]}
        currentMonthDaysMap={{}}
        isCurrentMonth={false}
        todayDayNumber={25}
        isLoading={false}
        hasLoadIssue={true}
        loadIssueMessage="Rete assente"
        onRetryMonth={() => undefined}
        onSelectDay={() => undefined}
      />
    );
    expect(desktopRetry).toContain('desktop-calendar-load-issue');
    expect(desktopRetry).toContain('desktop-calendar-retry-btn');

    const mobileRetry = renderToStaticMarkup(
      <MobileTrackerStatsCalendarModal
        isOpen={true}
        onClose={() => undefined}
        subtitle="Visioni Film"
        year={2026}
        month={10}
        monthName="novembre"
        weeks={[[1, 2, 3, 4, 5, 6, 7]]}
        daysMap={{}}
        totalCount={0}
        unitLabel="film"
        isLoading={false}
        hasLoadIssue={true}
        loadIssueMessage="Rete assente"
        onRetryMonth={() => undefined}
        goToPrevMonth={() => undefined}
        goToNextMonth={() => undefined}
        goToToday={() => undefined}
        onSelectDate={() => undefined}
      />
    );
    expect(mobileRetry).toContain('mobile-calendar-load-issue');
    expect(mobileRetry).toContain('mobile-calendar-retry-btn');
    expect(mobileRetry).toContain('Chiudi finestra calendario');
    expect(mobileRetry).toContain('mobile-calendar-month-picker-trigger');
    expect(mobileRetry).toContain('Torna ad oggi');
    expect(mobileRetry).not.toContain('disabled=""');
    expect(mobileRetry).not.toContain('0 film');

    // Cambio mese rapido Dic -> Nov -> Ott con risposte fuori ordine: resta a schermo Ottobre
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const resolvers = new Map<string, (items: MovieWatchCalendarItem[]) => void>();
    vi.spyOn(api, 'get').mockImplementation((_url: string, cfg?: unknown) => {
      const startDate = (cfg as { params?: { start_date?: string } } | undefined)?.params
        ?.start_date ?? '';
      return new Promise<MovieWatchCalendarItem[]>((resolve) => {
        resolvers.set(startDate, resolve);
      });
    });

    const dec = getCalendarMonthBounds(2026, 11);
    const nov = getCalendarMonthBounds(2026, 10);
    const oct = getCalendarMonthBounds(2026, 9);

    const observer = new QueryObserver<MovieWatchCalendarItem[]>(
      qc,
      getMovieWatchCalendarQueryOptions(dec.startStr, dec.endStr)
    );
    const unsub = observer.subscribe(() => undefined);
    observer.setOptions(getMovieWatchCalendarQueryOptions(nov.startStr, nov.endStr));
    observer.setOptions(getMovieWatchCalendarQueryOptions(oct.startStr, oct.endStr));

    // Risolve prima Ottobre (mese finale scelto), poi arrivano in ritardo Dicembre e Novembre
    resolvers.get(oct.startStr)?.([
      {
        log_id: 9,
        date_str: '2026-10-14',
        movie_tmdb_id: 550,
        movie_title: 'Fight Club',
        watched_at: '2026-10-14T20:00:00Z',
      },
    ]);
    resolvers.get(dec.startStr)?.([]);
    resolvers.get(nov.startStr)?.([
      {
        log_id: 8,
        date_str: '2026-11-02',
        movie_tmdb_id: 680,
        movie_title: 'Pulp Fiction',
        watched_at: '2026-11-02T20:00:00Z',
      },
    ]);

    await vi.waitFor(() => {
      expect(observer.getCurrentResult().isSuccess).toBe(true);
    });
    expect(observer.getCurrentResult().data?.map((m) => m.movie_title)).toEqual(['Fight Club']);
    unsub();
  });

  it('A.5: chip inline in h-[38px], Backspace/rimozione, nomi lunghi, dropdown esterno a overflow-x-auto e rimozione box giallo', () => {
    const split1 = splitCommittedAndDraftPeople('Quentin Tarantino, Leonardo DiCaprio, ');
    expect(split1).toEqual({
      committedChips: ['Quentin Tarantino', 'Leonardo DiCaprio'],
      draftText: '',
    });

    const split2 = splitCommittedAndDraftPeople('Quentin Tarantino, Brad');
    expect(split2).toEqual({
      committedChips: ['Quentin Tarantino'],
      draftText: 'Brad',
    });

    // Rimozione ultima chip con Backspace a campo vuoto (mentre con draft non vuoto non tocca le chip)
    const sampleSuggestions = [
      {
        id: 287,
        name: 'Brad Pitt',
        known_for_department: 'Acting',
        profile_path: null,
        known_for_titles: ['Fight Club'],
      },
      {
        id: 51329,
        name: 'Bradley Cooper',
        known_for_department: 'Acting',
        profile_path: null,
        known_for_titles: ['Maestro'],
      },
    ];

    expect(
      resolvePeopleInputKeyAction({
        key: 'Backspace',
        draftText: 'Br',
        committedChips: split1.committedChips,
        suggestions: sampleSuggestions,
        isDropdownVisible: true,
        highlightedIndex: -1,
      })
    ).toEqual({ type: 'noop' });

    const backspaceOnEmpty = resolvePeopleInputKeyAction({
      key: 'Backspace',
      draftText: '',
      committedChips: split1.committedChips,
      suggestions: [],
      isDropdownVisible: false,
      highlightedIndex: -1,
    });
    expect(backspaceOnEmpty).toEqual({
      type: 'remove_chip',
      chip: 'Leonardo DiCaprio',
      preventDefault: true,
    });
    const afterBackspace = buildPeopleFilterValue(split1.committedChips.slice(0, -1), '');
    expect(afterBackspace).toBe('Quentin Tarantino, ');
    expect(buildPeopleFilterValue([], '')).toBe('');

    // Frecce giu'/su (loop circolare) + Invio su suggerimento evidenziato
    const down1 = resolvePeopleInputKeyAction({
      key: 'ArrowDown',
      draftText: 'Brad',
      committedChips: ['Quentin Tarantino'],
      suggestions: sampleSuggestions,
      isDropdownVisible: true,
      highlightedIndex: -1,
    });
    expect(down1).toEqual({
      type: 'highlight',
      nextIndex: 0,
      openDropdown: true,
      preventDefault: true,
    });

    const upWrap = resolvePeopleInputKeyAction({
      key: 'ArrowUp',
      draftText: 'Brad',
      committedChips: ['Quentin Tarantino'],
      suggestions: sampleSuggestions,
      isDropdownVisible: true,
      highlightedIndex: 0,
    });
    expect(upWrap).toEqual({
      type: 'highlight',
      nextIndex: 1,
      openDropdown: true,
      preventDefault: true,
    });

    const enterHighlighted = resolvePeopleInputKeyAction({
      key: 'Enter',
      draftText: 'Brad',
      committedChips: ['Quentin Tarantino'],
      suggestions: sampleSuggestions,
      isDropdownVisible: true,
      highlightedIndex: 1,
    });
    expect(enterHighlighted).toEqual({
      type: 'select_suggestion',
      person: sampleSuggestions[1],
      preventDefault: true,
    });

    // Esc chiude solo il menu suggerimenti (stopPropagation: true) senza chiudere il modale filtri
    const escOpen = resolvePeopleInputKeyAction({
      key: 'Escape',
      draftText: 'Brad',
      committedChips: ['Quentin Tarantino'],
      suggestions: sampleSuggestions,
      isDropdownVisible: true,
      highlightedIndex: 1,
    });
    expect(escOpen).toEqual({
      type: 'close_dropdown',
      stopPropagation: true,
    });

    // Invio con menu chiuso o senza suggerimenti evidenziati trasforma comunque la bozza in chip
    const enterFreeText = resolvePeopleInputKeyAction({
      key: 'Enter',
      draftText: 'Christopher Nolan',
      committedChips: ['Quentin Tarantino'],
      suggestions: [],
      isDropdownVisible: false,
      highlightedIndex: -1,
    });
    expect(enterFreeText).toEqual({
      type: 'commit_draft',
      token: 'Christopher Nolan',
      preventDefault: true,
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const longName =
      ' Hubert Blaine Wolfeschlegelsteinhausenbergerdorff Sr. Edizione Estesa ';
    const inputHtml = renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <PeopleAutocompleteInput
          value={`${longName.trim()}, Quentin Tarantino, Br`}
          mode="AND"
          onChange={() => undefined}
          onModeChange={() => undefined}
          usePortal={false}
        />
      </QueryClientProvider>
    );
    expect(inputHtml).toContain('h-[38px] min-h-[38px] max-h-[38px]');
    expect(inputHtml).toContain('people-autocomplete-scroll-strip');
    expect(inputHtml).toContain('overflow-x-auto no-scrollbar whitespace-nowrap');
    expect((inputHtml.match(/data-testid="people-inline-chip"/g) || []).length).toBe(2);
    expect(inputHtml).toContain('max-w-[220px]');
    expect(inputHtml).toContain('Rimuovi Quentin Tarantino');
    expect(inputHtml).not.toContain('Filtra la tua libreria locale');

    // Verifica menu suggerimenti: evidenziato da tastiera e posizionabile fuori dalla striscia overflow-x-auto
    const dropdownHtml = renderToStaticMarkup(
      <PeopleSuggestionsDropdown
        dropdownRef={{ current: null }}
        usePortal={false}
        openUpwards={false}
        coords={{ top: 0, bottom: 0, left: 0, right: 0, width: 320 }}
        isFetching={false}
        suggestions={[
          {
            id: 287,
            name: 'Brad Pitt',
            known_for_department: 'Acting',
            profile_path: null,
            known_for_titles: ['Fight Club'],
          },
        ]}
        highlightedIndex={0}
        onSelectPerson={() => undefined}
      />
    );
    expect(dropdownHtml).toContain('people-autocomplete-dropdown');
    expect(dropdownHtml).toContain('data-suggestion-index="0"');
    expect(dropdownHtml).toContain('bg-blue-50');

    // Verifica strutturale nel sorgente: dropdownElement è renderizzato FUORI da people-autocomplete-scroll-strip e box giallo assente
    const srcRoot = path.resolve(__dirname, '../..');
    const peopleSrc = fs.readFileSync(
      path.join(srcRoot, 'components/trackers/shared/PeopleAutocompleteInput.tsx'),
      'utf8'
    );
    const stripIdx = peopleSrc.indexOf('data-testid="people-autocomplete-scroll-strip"');
    const inputEndIdx = peopleSrc.indexOf('</div>', peopleSrc.indexOf('<input', stripIdx));
    const inlineDropdownIdx = peopleSrc.indexOf('{!usePortal && dropdownElement}');
    expect(stripIdx).toBeGreaterThan(0);
    expect(inlineDropdownIdx).toBeGreaterThan(inputEndIdx);

    for (const rel of [
      'components/trackers/shared/PeopleAutocompleteInput.tsx',
      'components/trackers/series/SeriesFilterModal.tsx',
      'components/trackers/movies/MovieFilterModal.tsx',
    ]) {
      const content = fs.readFileSync(path.join(srcRoot, rel), 'utf8');
      expect(content).not.toContain('Filtra la tua libreria locale');
    }
  });
});
