/**
 * Test Blocco 7A (Web Desktop Libri: Libreria vuota/3/500 libri, filtri combinati,
 * ricerca/gruppi/edizioni/anteprima/doppioni/manuale/ISBN/fonti spente, Aggiorna carta/eBook/audio,
 * L'ho letto, Conflitto, Scheda provvisoria, Film/Serie TV invariati).
 */
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('react-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-dom')>();
  return { ...actual, createPortal: (node: React.ReactNode) => node };
});

vi.mock('@/config/featureFlags', () => ({
  BOOKS_RELEASE_ENABLED: false,
  ENABLE_BOOKS_TRACKER: true,
  isDevBooksPreviewActive: () => true,
}));

vi.mock('@/api/booksApi', () => ({
  booksApi: {
    searchLocal: vi.fn(),
    searchExternal: vi.fn(),
    completePendingSearch: vi.fn(),
    getSummary: vi.fn(),
    getDashboardStats: vi.fn(),
    getDailyQuote: vi.fn(),
    getPreview: vi.fn(),
    getWorkDetail: vi.fn(),
    getGoogleOverview: vi.fn(),
    addWork: vi.fn(),
    createManualWork: vi.fn(),
    updateProgress: vi.fn(),
    updateSession: vi.fn(),
    completeRead: vi.fn(),
    updateYearlyGoal: vi.fn(),
  },
}));

import { booksApi } from '@/api/booksApi';
import { TrackerHeader } from '@/components/trackers/shared/TrackerHeader';
import { TopBookCards } from '@/components/trackers/books/TopBookCards';
import { BookCatalogSections } from '@/components/trackers/books/BookCatalogSections';
import { BookSearchResultsView } from '@/components/trackers/books/BookSearchResultsView';
import {
  BookAddChoiceModal,
  buildAddPayloadFromSearchResult,
} from '@/components/trackers/books/BookAddChoiceModal';
import { BookManualCreateModal } from '@/components/trackers/books/BookManualCreateModal';
import { BookReadingSidebarWidget } from '@/components/trackers/books/BookReadingSidebarWidget';
import { BookProgressModal } from '@/components/trackers/books/BookProgressModal';
import {
  BookSessionCorrectionPrompt,
  BookSuggestFinishPrompt,
  buildValidatedProgressPayload,
} from '@/components/trackers/books/BookProgressFollowUpPrompts';
import { BookReadCompleteModal } from '@/components/trackers/books/BookReadCompleteModal';
import { BookConflictModal } from '@/components/trackers/books/BookConflictModal';
import { BookGoalModal } from '@/components/trackers/books/BookGoalModal';
import { BookQuoteWidget } from '@/components/trackers/books/BookQuoteWidget';
import { createBookProgressiveSearchController } from '@/hooks/queries/useBookProgressiveSearch';
import { useBookSyncConflictStore } from '@/offline/bookSyncConflictStore';
import {
  DEFAULT_BOOK_LIBRARY_FILTERS,
  filterAndSortBooks,
  formatBookGoalHeader,
  formatBookNativeProgress,
  type BookLibraryFilters,
} from '@/utils/bookDisplayUtils';
import type {
  BookPaginatedSearch,
  BookSearchResult,
  BookSearchVisualGroup,
  BookSummaryItem,
} from '@/types/books';
import type { BookYearlyGoalResponse } from '@/types/bookStats';

function makeBook(overrides: Partial<BookSummaryItem> & { work_id: number; title: string }): BookSummaryItem {
  return {
    tracking_id: overrides.work_id * 10,
    edition_id: overrides.work_id * 100,
    authors: ['Umberto Eco'],
    genres: 'Giallo, Romanzo storico',
    cover_url: null,
    cover_source: null,
    status: 'to_read',
    is_rereading: false,
    current_cycle_number: 1,
    preferred_format: 'paper',
    edition_format: 'paper',
    edition_language: 'it',
    progress_unit: 'pages',
    current_page: 0,
    progress_percent: 0,
    current_minutes: 0,
    effective_total_pages: 500,
    effective_total_minutes: null,
    total_pages_override: null,
    total_minutes_override: null,
    my_rating: null,
    read_count: 0,
    owned_formats: [],
    is_obtained: false,
    sagas: [],
    first_published_year: 1980,
    italy_release_date: null,
    personal_italy_release_date: null,
    started_rome_date: null,
    last_finished_rome_date: null,
    added_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
    ...overrides,
  };
}

function makeSearchResult(overrides: Partial<BookSearchResult>): BookSearchResult {
  return {
    external_id: 'ap-1',
    apple_track_id: 'ap-1',
    google_books_id: null,
    open_library_key: null,
    openlibrary_work_id: null,
    openlibrary_edition_key: null,
    openlibrary_cover_id: null,
    isbn_10: null,
    isbn_13: '9788845292613',
    source: 'apple_books',
    source_url: 'https://books.apple.com/it/book/id1',
    format: 'paper',
    title: 'Il nome della rosa',
    subtitle: null,
    authors: ['Umberto Eco'],
    overview: 'Trama del libro.',
    overview_source: 'apple_books',
    publisher: 'Bompiani',
    published_date: '1980',
    italy_release_date: null,
    published_year: 1980,
    page_count: 512,
    language: 'it',
    genres: 'Giallo, Romanzo storico',
    cover_url: null,
    cover_source: null,
    runtime_cover_url: null,
    average_rating: null,
    source_ratings_count: null,
    existing_book_id: null,
    existing_work_id: null,
    existing_edition_id: null,
    already_in_vita: false,
    in_vita_badge: null,
    match_kind: null,
    candidate_existing_work_id: null,
    candidate_existing_work_title: null,
    visual_group_key: 'grp-eco',
    ...overrides,
  };
}

describe('Blocco 7A — Web Desktop Libri (UI, Filtri, Ricerca, Progressi, Conflitti, 500 libri)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal('document', { body: {} });
    vi.stubGlobal('window', {
      innerWidth: 1440,
      innerHeight: 900,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    });
    useBookSyncConflictStore.getState().clear();
  });

  it('Testata Libri (senza Statistiche, mai 0 su 0) vs Testata Film/Serie TV (invariata con Statistiche)', () => {
    const unconfiguredGoal: BookYearlyGoalResponse = {
      year: 2026,
      mode: 'books',
      books_target: null,
      books_current: 0,
      books_percentage: null,
      books_remaining: null,
      books_exceeded_by: 0,
      pages_target: null,
      pages_current: 0,
      pages_percentage: null,
      pages_remaining: null,
      pages_exceeded_by: 0,
      is_configured: false,
      status: 'not_set',
    };
    const goalHeader = formatBookGoalHeader(unconfiguredGoal);
    expect(goalHeader.displayText).toBe('Imposta obiettivo');

    const booksHeaderHtml = renderToStaticMarkup(
      <TrackerHeader
        title="Libri"
        goalLabel="Obiettivo Lettura 2026"
        goalPercent={goalHeader.percent}
        goalViewType="fraction"
        onToggleGoalViewType={() => undefined}
        currentCount={0}
        goalTotal={0}
        goalDisplayText={goalHeader.displayText}
        goalSubtext={goalHeader.subtext}
        hideStatsButton={true}
        onOpenStats={() => undefined}
        onOpenRandom={() => undefined}
        randomButtonLabelTop="Cosa leggere oggi?"
        randomButtonLabelBottom="Scegliamo un libro per te!"
      />
    );
    expect(booksHeaderHtml).toContain('Libri');
    expect(booksHeaderHtml).toContain('Imposta obiettivo');
    expect(booksHeaderHtml).not.toContain('0/0');
    expect(booksHeaderHtml).not.toContain('Vedi Statistiche');
    expect(booksHeaderHtml).toContain('Cosa leggere oggi?');

    // Film / Serie TV invariati
    const moviesHeaderHtml = renderToStaticMarkup(
      <TrackerHeader
        title="Film"
        goalLabel="Obiettivo Annuale di Film"
        goalPercent={50}
        goalViewType="fraction"
        onToggleGoalViewType={() => undefined}
        currentCount={10}
        goalTotal={20}
        onOpenStats={() => undefined}
        onOpenRandom={() => undefined}
        statsButtonTitle="Vedi Statistiche Film"
      />
    );
    expect(moviesHeaderHtml).toContain('Vedi Statistiche Film');
    expect(moviesHeaderHtml).toContain('10/20');
    expect(moviesHeaderHtml).toContain('Non sai cosa guardare?');

    // Modalità goal entrambi (libri + pagine)
    const bothGoal = formatBookGoalHeader({
      ...unconfiguredGoal,
      mode: 'both',
      books_target: 20,
      books_current: 8,
      books_percentage: 40,
      pages_target: 6000,
      pages_current: 2400,
      pages_percentage: 40,
      is_configured: true,
      status: 'in_progress',
    });
    expect(bothGoal.displayText).toContain('8/20 libri');
    expect(bothGoal.displayText).toContain('pag.');
    expect(bothGoal.percent).toBe(40);
  });

  it('TopBookCards oneste su libreria vuota e popolate correttamente con 3 libri', () => {
    const emptyHtml = renderToStaticMarkup(<TopBookCards books={[]} onOpenBook={() => undefined} />);
    expect(emptyHtml).toContain('Nessun libro aggiunto');
    expect(emptyHtml).toContain('Nessun libro posseduto');
    expect(emptyHtml).toContain('Nessun libro letto');

    const populated = [
      makeBook({ work_id: 1, title: 'Dune', status: 'reading', is_obtained: true, owned_formats: ['paper'] }),
      makeBook({ work_id: 2, title: 'Fondazione', status: 'read', my_rating: 9, read_count: 1, last_finished_rome_date: '2026-12-10' }),
    ];
    const popHtml = renderToStaticMarkup(<TopBookCards books={populated} onOpenBook={() => undefined} />);
    expect(popHtml).toContain('Dune');
    expect(popHtml).toContain('Fondazione');
    expect(popHtml).toContain('4,5');
  });

  it('Libreria 3 e 500 libri: filtri combinati, ricerca accent-insensitive, titoli lunghi, autori multipli, copertina assente', () => {
    const books3 = [
      makeBook({
        work_id: 1,
        title: 'L’isola del giorno prima — Edizione Integrale Annotata Molto Lunga Per Verificare Layout',
        authors: ['Umberto Eco', 'Mario Rossi', 'Lucia Bianchi'],
        status: 'reading',
        preferred_format: 'paper',
        current_page: 120,
        effective_total_pages: 480,
        progress_percent: 25,
        is_obtained: true,
        owned_formats: ['paper'],
        genres: 'Romanzo storico',
        sagas: [{ saga_id: 1, saga_name: 'Classici Italiani', position: '1' }],
      }),
      makeBook({
        work_id: 2,
        title: 'Caffè espresso a Parigi',
        authors: ['Èlena Ferrante'],
        status: 'to_read',
        preferred_format: 'ebook',
        edition_format: 'ebook',
        edition_language: 'en',
        genres: 'Narrativa',
      }),
      makeBook({
        work_id: 3,
        title: 'Project Hail Mary',
        authors: ['Andy Weir'],
        status: 'read',
        preferred_format: 'audiobook',
        edition_format: 'audiobook',
        progress_unit: 'minutes',
        current_minutes: 970,
        effective_total_minutes: 970,
        progress_percent: 100,
        my_rating: 9.5,
        read_count: 1,
        genres: 'Fantascienza',
      }),
    ];

    // Ricerca accent-insensitive su titolo e autore
    const byAccent = filterAndSortBooks(
      books3,
      { ...DEFAULT_BOOK_LIBRARY_FILTERS, keyword: 'caffe' },
      'all',
      null
    );
    expect(byAccent.map((b) => b.work_id)).toEqual([2]);

    const byAuthorAccent = filterAndSortBooks(
      books3,
      { ...DEFAULT_BOOK_LIBRARY_FILTERS, keyword: 'elena' },
      'all',
      null
    );
    expect(byAuthorAccent.map((b) => b.work_id)).toEqual([2]);

    // Filtri combinati: formato + posseduto + saga
    const combinedFilters: BookLibraryFilters = {
      ...DEFAULT_BOOK_LIBRARY_FILTERS,
      formats: ['paper'],
      obtainedFilter: 'obtained',
      sagas: ['Classici Italiani'],
    };
    expect(filterAndSortBooks(books3, combinedFilters, 'all', null).map((b) => b.work_id)).toEqual([1]);

    // Formattazione progresso nativo (pagine e ore/minuti)
    expect(formatBookNativeProgress(books3[0])).toBe('25% · 120/480 pag.');
    expect(formatBookNativeProgress(books3[2])).toBe('100% · 16h 10m / 16h 10m');

    // Render con copertina assente -> segnaposto tipografico con titolo e autore (mai broken img)
    const html3 = renderToStaticMarkup(
      <BookCatalogSections books={books3} onOpenBook={() => undefined} />
    );
    expect(html3).toContain('data-testid="book-cover-fallback"');
    expect(html3).toContain('Umberto Eco, Mario Rossi, Lucia Bianchi');
    expect(html3).toContain('16h 10m / 16h 10m');

    // 500 libri: render rapido e completo
    const books500 = Array.from({ length: 500 }, (_, i) =>
      makeBook({
        work_id: i + 1,
        title: `Libro ${i + 1}`,
        status: i < 15 ? 'reading' : i < 250 ? 'to_read' : 'read',
      })
    );
    const html500 = renderToStaticMarkup(
      <BookCatalogSections books={books500} onOpenBook={() => undefined} />
    );
    expect(html500).toContain('Libro 1');
    expect(html500).toContain('Libro 500');
    expect(html500).toContain('content-visibility:auto');
    expect(html500).toContain('In lettura');
    expect(html500).toContain('Da leggere');
    expect(html500).toContain('Letti');
  });

  it('Ricerca progressiva: ordine sezioni, fonti spente, ISBN errato, scelta edizione e "È un libro diverso"', async () => {
    const ctrl = createBookProgressiveSearchController();
    // 1) ISBN errato -> nessuna chiamata esterna, messaggio chiaro
    await ctrl.search('978-88-452-9261-9');
    expect(ctrl.getState().error).toBeTruthy();
    expect(booksApi.searchExternal).not.toHaveBeenCalled();

    // 2) Ricerca valida con fonte Google spenta e gruppo già presente in Vita + gruppo esterno
    const groupVita: BookSearchVisualGroup = {
      group_key: 'grp-vita-20',
      display_title: 'Il pendolo di Foucault',
      display_authors: ['Umberto Eco'],
      existing_vita_work_id: 20,
      in_vita_badge: 'Già presente in Vita',
      items: [
        makeSearchResult({
          title: 'Il pendolo di Foucault',
          language: 'it',
          candidate_existing_work_id: 20,
          candidate_existing_work_title: 'Il pendolo di Foucault',
        }),
        makeSearchResult({
          external_id: 'ol-2',
          source: 'open_library',
          title: "Foucault's Pendulum",
          language: 'en',
          candidate_existing_work_id: 20,
        }),
      ],
    };
    const groupExt: BookSearchVisualGroup = {
      group_key: 'grp-ext-30',
      display_title: 'Baudolino',
      display_authors: ['Umberto Eco'],
      existing_vita_work_id: null,
      in_vita_badge: null,
      items: [
        makeSearchResult({
          external_id: 'ap-30',
          apple_track_id: 'ap-30',
          isbn_13: '9788845247361',
          title: 'Baudolino',
          language: 'it',
          visual_group_key: 'grp-ext-30',
        }),
      ],
    };
    const page: BookPaginatedSearch = {
      page: 1,
      total_pages: 1,
      total_results: 3,
      provider: 'multi',
      local_matches_count: 1,
      can_create_manual: true,
      normalized_isbn_13: null,
      notice: null,
      sources_status: { apple_books: 'ok', google_books: 'unavailable', open_library: 'ok' },
      pending_sources: [],
      unavailable_sources: ['google_books'],
      results: [...groupVita.items, ...groupExt.items],
      groups: [groupVita, groupExt],
    };

    vi.mocked(booksApi.searchLocal).mockResolvedValue({
      ...page,
      results: [],
      groups: [],
      unavailable_sources: [],
    });
    vi.mocked(booksApi.searchExternal).mockResolvedValue(page);
    await ctrl.search('Eco');

    const userBooks = [makeBook({ work_id: 1, title: 'Il nome della rosa', authors: ['Umberto Eco'] })];
    const searchHtml = renderToStaticMarkup(
      <BookSearchResultsView
        query="Eco"
        searchState={ctrl.getState()}
        userBooks={userBooks}
        onOpenOwnedBook={() => undefined}
        onPreviewItem={() => undefined}
        onAddItem={() => undefined}
        onOpenManualCreate={() => undefined}
        onRetry={() => undefined}
      />
    );
    // Ordine garantito: Nella tua libreria -> Già presente in Vita -> Risultati esterni
    const idxOwned = searchHtml.indexOf('Nella tua libreria');
    const idxVita = searchHtml.indexOf('Già presente in Vita');
    const idxExt = searchHtml.indexOf('Risultati esterni');
    expect(idxOwned).toBeGreaterThan(-1);
    expect(idxVita).toBeGreaterThan(idxOwned);
    expect(idxExt).toBeGreaterThan(idxVita);
    expect(searchHtml).toContain('Google Books');
    expect(searchHtml).toContain('Mostra 2 edizioni');
    expect(searchHtml).toContain('Vedi su Apple Books');

    // Modale scelta edizione & "È un libro diverso"
    const choiceHtml = renderToStaticMarkup(
      <BookAddChoiceModal
        isOpen={true}
        onClose={() => undefined}
        group={groupVita}
        initialItem={groupVita.items[0]}
        isSubmitting={false}
        onConfirmAdd={async () => undefined}
      />
    );
    expect(choiceHtml).toContain('Usa il libro già presente in Vita');
    expect(choiceHtml).toContain('È un libro diverso');
    expect(choiceHtml).toContain('proposta italiana predefinita');

    // Payload "È un libro diverso" non invia mai trama/copertina Google
    const googleItem = makeSearchResult({
      source: 'google_books',
      google_books_id: 'gb-1',
      overview: 'Trama Google vietata in DB',
      overview_source: 'google_books',
      cover_url: 'https://books.google.com/thumb',
      cover_source: 'google_books',
    });
    const payloadNew = buildAddPayloadFromSearchResult(googleItem, { forceNewWork: true });
    expect(payloadNew.force_new_work).toBe(true);
    expect(payloadNew.external_data?.overview).toBeNull();
    expect(payloadNew.external_data?.cover_url).toBeNull();
  });

  it('Aggiorna (carta, eBook, audiolibro), fine libro, correzione indietro, L\'ho letto, Conflitto e Manuale', () => {
    const paperBook = makeBook({ work_id: 50, title: 'Dune', status: 'reading', preferred_format: 'paper', current_page: 250, effective_total_pages: 600 });
    const ebookBook = makeBook({ work_id: 51, title: 'Neuromante', status: 'reading', preferred_format: 'ebook', progress_unit: 'percent', progress_percent: 45, effective_total_pages: null });
    const audioBook = makeBook({ work_id: 52, title: 'Sapiens Audio', status: 'reading', preferred_format: 'audiobook', progress_unit: 'minutes', current_minutes: 90, effective_total_minutes: 600 });

    // Validazione payload carta (virgola/punto), eBook (%) e audiolibro (ore+minuti)
    const paperRes = buildValidatedProgressPayload({
      book: paperBook, format: 'paper', unit: 'pages', valueStr: '300',
      hoursStr: '', minutesStr: '', totalPagesStr: '600', totalHoursStr: '', totalMinsStr: '',
      dateStr: '2026-12-20', correctionOnly: false,
    });
    expect(paperRes.error).toBeNull();
    expect(paperRes.payload?.value).toBe(300);

    const ebookRes = buildValidatedProgressPayload({
      book: ebookBook, format: 'ebook', unit: 'percent', valueStr: '52,5',
      hoursStr: '', minutesStr: '', totalPagesStr: '320', totalHoursStr: '', totalMinsStr: '',
      dateStr: '2026-12-20', correctionOnly: false,
    });
    expect(ebookRes.error).toBeNull();
    expect(ebookRes.payload?.value).toBe(52.5);
    expect(ebookRes.payload?.total_pages_override).toBe(320);

    const audioRes = buildValidatedProgressPayload({
      book: audioBook, format: 'audiobook', unit: 'minutes', valueStr: '',
      hoursStr: '2', minutesStr: '15', totalPagesStr: '', totalHoursStr: '10', totalMinsStr: '0',
      dateStr: '2026-12-20', correctionOnly: true,
    });
    expect(audioRes.error).toBeNull();
    expect(audioRes.payload?.value).toBe(135);
    expect(audioRes.payload?.record_session).toBe(false);

    // Zero <input type="number"> in tutti i modali Libri!
    const progressHtml = renderToStaticMarkup(
      <BookProgressModal
        isOpen={true}
        onClose={() => undefined}
        book={audioBook}
        isSubmitting={false}
        onSubmitProgress={async () => {
          throw new Error('noop');
        }}
        onCorrectSession={async () => {
          throw new Error('noop');
        }}
        onOpenMarkAsRead={() => undefined}
      />
    );
    expect(progressHtml).not.toContain('type="number"');
    expect(progressHtml).toContain('Ore raggiunte');
    expect(progressHtml).toContain('Solo correggi posizione');

    // Prompt "L'hai finito?" e "Vuoi correggere anche la sessione?"
    const finishPromptHtml = renderToStaticMarkup(
      <BookSuggestFinishPrompt book={paperBook} onClose={() => undefined} onConfirmMarkAsRead={() => undefined} />
    );
    expect(finishPromptHtml).toContain('L’hai finito?');

    const corrPromptHtml = renderToStaticMarkup(
      <BookSessionCorrectionPrompt
        suggestion={{
          session_id: 901,
          session_rome_date: '2026-12-20',
          current_from_page: 100,
          current_to_page: 250,
          current_pages_read: 150,
          proposed_to_page: 150,
          proposed_pages_read: 50,
          current_from_minutes: null,
          current_to_minutes: null,
          current_audio_minutes_delta: 0,
          proposed_to_minutes: null,
          proposed_audio_minutes_delta: null,
          current_to_percent: null,
          proposed_to_percent: null,
          message: 'Posizione inferiore alle pagine registrate.',
        }}
        isSubmitting={false}
        error={null}
        onLeaveAsIs={() => undefined}
        onConfirmCorrection={() => undefined}
      />
    );
    expect(corrPromptHtml).toContain('Vuoi correggere anche la sessione?');

    // Modale L'ho letto, Goal, Manuale, Sidebar e Quote
    const readHtml = renderToStaticMarkup(
      <BookReadCompleteModal
        isOpen={true}
        onClose={() => undefined}
        book={paperBook}
        isSubmitting={false}
        onConfirmRead={async () => {
          throw new Error('noop');
        }}
      />
    );
    expect(readHtml).toContain('Data completa');
    expect(readHtml).toContain('Solo anno');
    expect(readHtml).toContain('Data sconosciuta');
    expect(readHtml).toContain('Data di inizio (facoltativa)');
    expect(readHtml).not.toContain('type="number"');

    const manualHtml = renderToStaticMarkup(
      <BookManualCreateModal
        isOpen={true}
        onClose={() => undefined}
        isSaving={false}
        onCreate={async () => undefined}
      />
    );
    expect(manualHtml).toContain('Titolo *');
    expect(manualHtml).toContain('Autore *');
    expect(manualHtml).not.toContain('type="number"');

    const goalHtml = renderToStaticMarkup(
      <BookGoalModal
        isOpen={true}
        onClose={() => undefined}
        goal={undefined}
        year={2026}
        isSaving={false}
        onSave={async () => undefined}
      />
    );
    expect(goalHtml).not.toContain('type="number"');

    const sidebarHtml = renderToStaticMarkup(
      <BookReadingSidebarWidget
        readingBooks={[paperBook]}
        onOpenBook={() => undefined}
        onOpenProgress={() => undefined}
        onOpenReadComplete={() => undefined}
      />
    );
    expect(sidebarHtml).toContain('In lettura ora');
    expect(sidebarHtml).toContain('Aggiorna');
    expect(sidebarHtml).toContain('L’ho letto');

    const quoteHtml = renderToStaticMarkup(
      <BookQuoteWidget
        dailyQuote={{
          id: 1,
          work_id: 50,
          book_title: 'Dune',
          authors: ['Frank Herbert'],
          cover_url: null,
          quote_text: 'La paura uccide la mente.',
          page_number: 42,
          created_at: '2026-12-01T10:00:00Z',
          updated_at: null,
        }}
        isQuoteExpanded={false}
        setIsQuoteExpanded={() => undefined}
      />
    );
    expect(quoteHtml).toContain('La paura uccide la mente.');

    // Conflitto multi-dispositivo
    useBookSyncConflictStore.getState().addConflict({
      id: 'c-1',
      workId: 50,
      conflict: {
        code: 'STALE_PROGRESS_CONFLICT',
        work_id: 50,
        server_status: 'reading',
        server_cycle_number: 1,
        server_page: 300,
        server_minutes: 0,
        server_percent: 50,
        server_updated_at: '2026-12-20T12:00:00Z',
        client_unit: 'pages',
        client_value: 200,
        client_session_rome_date: '2026-12-19',
        message: 'Conflitto',
      },
      originalPayload: { unit: 'pages', value: 200 },
    });
    const pendingConflict = useBookSyncConflictStore.getState().conflicts[0];
    expect(pendingConflict).toBeTruthy();
    const conflictHtml = renderToStaticMarkup(
      <QueryClientProvider client={new QueryClient()}>
        <BookConflictModal
          books={[paperBook]}
          conflictOverride={pendingConflict}
          onForceUseLocal={async () => undefined}
          onKeepServer={() => undefined}
        />
      </QueryClientProvider>
    );
    expect(conflictHtml).toContain('Mantieni quella del server');
    expect(conflictHtml).toContain('Usa questa');
    expect(conflictHtml).toContain('Pagina 300');
    expect(conflictHtml).toContain('Pagina 200');
  });
});
