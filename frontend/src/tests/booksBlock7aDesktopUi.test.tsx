/**
 * Test Blocco 7A / 7A-BIS (Web Desktop Libri allineati 1:1 ai Film:
 * - Testata stessa altezza Film, obiettivo singolo/doppio, mai 0/0, Film/Serie invariati
 * - 3 Top Cards senza sottotitoli extra
 * - Griglia ricerca TMDBMediaCard senza righe/titoli di sezione, ordine miei->Vita->esterni->riassunti/guide
 * - Regole riassunti/guide solo su titolo/sottotitolo, stabilità append-only
 * - Pulsante centrale Formati identico a Piattaforme + icone occhio a destra
 * - Anteprima con scelta edizione compatta + attribuzione in fondo
 * - Colonna laterale: Citazione, In lettura ora compatto condizionale, Calendario differito
 * - "Inizia a leggere" su libri Da leggere con data modificabile
 * - Aggiorna (carta/eBook/audio), fine libro, correzione indietro, L'ho letto, Conflitto, Manuale, 500 libri).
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

vi.mock('@/hooks/trackers/useMediaReviewTags', () => ({
  useMediaReviewTags: () => ({ mediaTags: [], createMediaTag: vi.fn(), isCreating: false }),
}));

vi.mock('@/api/booksApi', () => ({
  booksApi: {
    searchLocal: vi.fn(),
    searchExternal: vi.fn(),
    completePendingSearch: vi.fn(),
    getSummary: vi.fn(),
    getDashboardStats: vi.fn(),
    getDailyQuote: vi.fn(),
    getReadingCalendar: vi.fn(),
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
import {
  BookSearchResultsView,
  buildOrderedBookSearchCards,
} from '@/components/trackers/books/BookSearchResultsView';
import {
  BookAddChoiceModal,
  buildAddPayloadFromSearchResult,
} from '@/components/trackers/books/BookAddChoiceModal';
import { BookOverviewTab } from '@/components/trackers/books/detail/BookOverviewTab';
import { BookLibrary } from '@/components/trackers/books/BookLibrary';
import { BookManualCreateModal } from '@/components/trackers/books/BookManualCreateModal';
import { BookReadingSidebarWidget } from '@/components/trackers/books/BookReadingSidebarWidget';
import { BookSidebarCalendarWidget } from '@/components/trackers/books/BookSidebarCalendarWidget';
import { BookProgressModal } from '@/components/trackers/books/BookProgressModal';
import {
  BookSessionCorrectionPrompt,
  BookSuggestFinishPrompt,
  buildValidatedProgressPayload,
} from '@/components/trackers/books/BookProgressFollowUpPrompts';
import { BookReviewForm } from '@/components/trackers/books/detail/BookReviewForm';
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
  isBookStudyGuideOrSummary,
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

describe('Blocco 7A-BIS — Web Desktop Libri allineati 1:1 ai Film', () => {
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

  it('Testata stessa altezza Film (senza terza riga, senza Statistiche, obiettivo libri/pagine/entrambi) e Film invariati', () => {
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
        goalLabel="Obiettivo Annuale di Libri"
        goalPercent={goalHeader.percent}
        goalViewType="fraction"
        onToggleGoalViewType={() => undefined}
        currentCount={0}
        goalTotal={0}
        goalDisplayText={goalHeader.displayText}
        hideStatsButton={true}
        onOpenStats={() => undefined}
        onOpenRandom={() => undefined}
        randomButtonLabelTop="Cosa leggere oggi?"
        randomButtonLabelBottom="Scegliamo un libro per te!"
      />
    );
    expect(booksHeaderHtml).toContain('Obiettivo Annuale di Libri');
    expect(booksHeaderHtml).toContain('Imposta obiettivo');
    expect(booksHeaderHtml).not.toContain('0/0');
    expect(booksHeaderHtml).not.toContain('Vedi Statistiche');
    expect(booksHeaderHtml).not.toContain('Tocca qui per scegliere');

    // Solo libri: formato compatto "8/15" identico a Film "22/50"
    const booksOnly = formatBookGoalHeader({
      ...unconfiguredGoal,
      mode: 'books',
      books_target: 15,
      books_current: 8,
      books_percentage: 53,
      is_configured: true,
      status: 'in_progress',
    });
    expect(booksOnly.displayText).toBe('8/15');

    // Entrambi: compatto sulla stessa riga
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
    expect(bothGoal.displayText).toContain('8/20');
    expect(bothGoal.displayText).toContain('pag.');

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
  });

  it('TopBookCards: solo etichetta e titolo, nessuna terza frase aggiuntiva', () => {
    const emptyHtml = renderToStaticMarkup(<TopBookCards books={[]} onOpenBook={() => undefined} />);
    expect(emptyHtml).toContain('Nessun libro aggiunto');
    expect(emptyHtml).toContain('Nessun libro posseduto');
    expect(emptyHtml).toContain('Nessun libro letto');
    expect(emptyHtml).not.toContain('Cerca un titolo per iniziare');
    expect(emptyHtml).not.toContain('Nessun formato segnato');

    const populated = [
      makeBook({ work_id: 1, title: 'Dune', status: 'reading', is_obtained: true, owned_formats: ['paper'] }),
      makeBook({ work_id: 2, title: 'Fondazione', status: 'read', my_rating: 9, read_count: 1, last_finished_rome_date: '2026-12-10' }),
    ];
    const popHtml = renderToStaticMarkup(<TopBookCards books={populated} onOpenBook={() => undefined} />);
    expect(popHtml).toContain('Dune');
    expect(popHtml).toContain('Fondazione');
  });

  it('Libreria 3 e 500 libri: ordinamento predefinito last_review_desc, filtri combinati, accent-insensitive, copertina assente', () => {
    const books3 = [
      makeBook({
        work_id: 1,
        title: 'L’isola del giorno prima — Edizione Integrale Annotata Molto Lunga',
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
        last_finished_rome_date: '2026-12-15',
        genres: 'Fantascienza',
      }),
    ];

    expect(DEFAULT_BOOK_LIBRARY_FILTERS.sortBy).toBe('last_review_desc');
    expect(filterAndSortBooks(books3, DEFAULT_BOOK_LIBRARY_FILTERS, 'all', null)[0].work_id).toBe(3);

    expect(
      filterAndSortBooks(books3, { ...DEFAULT_BOOK_LIBRARY_FILTERS, keyword: 'caffe' }, 'all', null).map(
        (b) => b.work_id
      )
    ).toEqual([2]);

    const combinedFilters: BookLibraryFilters = {
      ...DEFAULT_BOOK_LIBRARY_FILTERS,
      formats: ['paper'],
      obtainedFilter: 'obtained',
      sagas: ['Classici Italiani'],
    };
    expect(filterAndSortBooks(books3, combinedFilters, 'all', null).map((b) => b.work_id)).toEqual([1]);
    expect(formatBookNativeProgress(books3[0])).toBe('25% · 120/480 pag.');
    expect(formatBookNativeProgress(books3[2])).toBe('100% · 16h 10m / 16h 10m');

    const html3 = renderToStaticMarkup(
      <BookCatalogSections books={books3} onOpenBook={() => undefined} />
    );
    expect(html3).toContain('data-testid="book-cover-fallback"');
    // Blocco 7C Parte 0: griglia Libri identica a Film e Serie TV (nessuna barra/progresso o stellina sulla card)
    expect(html3).not.toContain('25% · 120/480 pag.');
    expect(html3).not.toContain('★');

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
    expect(html500).not.toContain('content-visibility:auto');
  });

  it('Ricerca a griglia TMDBMediaCard: riassunti/guide in fondo (solo titolo/sottotitolo), stabilità append-only, attribuzione in fondo e anteprima con scelta edizione compatta', async () => {
    // Regole riassunti/guide solo su titolo/sottotitolo (mai autore)
    expect(isBookStudyGuideOrSummary('Il nome della rosa di Umberto Eco (Analisi del libro)')).toBe(true);
    expect(isBookStudyGuideOrSummary('Eco: guida al Nome della rosa')).toBe(true);
    expect(isBookStudyGuideOrSummary('Lo Hobbit', 'Riassunto e analisi dei capitoli')).toBe(true);
    expect(isBookStudyGuideOrSummary('The Hobbit: Study Guide')).toBe(true);
    expect(isBookStudyGuideOrSummary('Il nome della rosa')).toBe(false);
    expect(isBookStudyGuideOrSummary('Guida galattica per gli autostoppisti')).toBe(false);
    expect(isBookStudyGuideOrSummary('Lo Hobbit', 'Edizione illustrata')).toBe(false);

    const ctrl = createBookProgressiveSearchController();
    // ISBN errato -> nessuna chiamata esterna
    await ctrl.search('978-88-452-9261-9');
    expect(ctrl.getState().error).toBeTruthy();
    expect(booksApi.searchExternal).not.toHaveBeenCalled();

    const groupGuide: BookSearchVisualGroup = {
      group_key: 'grp-guide-1',
      display_title: 'Il nome della rosa (Analisi del libro)',
      display_authors: ['Claire Mathot'],
      existing_vita_work_id: null,
      in_vita_badge: null,
      items: [
        makeSearchResult({
          external_id: 'g-1',
          google_books_id: 'g-1',
          source: 'google_books',
          isbn_13: '9782808000001',
          title: 'Il nome della rosa (Analisi del libro)',
          visual_group_key: 'grp-guide-1',
        }),
      ],
    };
    const groupReal: BookSearchVisualGroup = {
      group_key: 'grp-real-1',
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
          visual_group_key: 'grp-real-1',
        }),
        makeSearchResult({
          external_id: 'ol-30',
          source: 'open_library',
          isbn_13: '9780156029063',
          title: 'Baudolino (EN)',
          language: 'en',
          visual_group_key: 'grp-real-1',
        }),
      ],
    };
    const groupVita: BookSearchVisualGroup = {
      group_key: 'grp-vita-20',
      display_title: 'Il pendolo di Foucault',
      display_authors: ['Umberto Eco'],
      existing_vita_work_id: 20,
      in_vita_badge: 'Già presente in Vita',
      items: [
        makeSearchResult({
          external_id: 'ap-20',
          apple_track_id: 'ap-20',
          isbn_13: '9788845292613',
          title: 'Il pendolo di Foucault',
          candidate_existing_work_id: 20,
          visual_group_key: 'grp-vita-20',
        }),
      ],
    };

    const userBooks = [makeBook({ work_id: 1, title: 'Il nome della rosa', authors: ['Umberto Eco'] })];

    // Anche se la fonte restituisce la guida PRIMA dei libri reali, buildOrderedBookSearchCards la mette in fondo!
    const ordered = buildOrderedBookSearchCards(
      'Eco',
      [groupGuide, groupReal, groupVita],
      userBooks,
      []
    );
    expect(ordered.map((c) => c.key)).toEqual([
      'owned:1',
      'grp:grp-vita-20',
      'grp:grp-real-1',
      'grp:grp-guide-1',
    ]);

    // Stabilità append-only: un nuovo risultato arrivato tardi si accoda in fondo senza spostare nulla
    const lateGroup: BookSearchVisualGroup = {
      group_key: 'grp-late-99',
      display_title: 'Il cimitero di Praga',
      display_authors: ['Umberto Eco'],
      existing_vita_work_id: null,
      in_vita_badge: null,
      items: [makeSearchResult({ external_id: 'ol-99', title: 'Il cimitero di Praga', isbn_13: '9788845266225' })],
    };
    const orderedAfterLate = buildOrderedBookSearchCards(
      'Eco',
      [groupGuide, groupReal, groupVita, lateGroup],
      userBooks,
      [],
      ordered.map((c) => c.key)
    );
    expect(orderedAfterLate.slice(0, 4).map((c) => c.key)).toEqual(ordered.map((c) => c.key));
    expect(orderedAfterLate[4].key).toBe('grp:grp-late-99');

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
      results: [...groupGuide.items, ...groupReal.items, ...groupVita.items],
      groups: [groupGuide, groupReal, groupVita],
    };
    vi.mocked(booksApi.searchLocal).mockResolvedValue({ ...page, results: [], groups: [], unavailable_sources: [] });
    vi.mocked(booksApi.searchExternal).mockResolvedValue(page);
    await ctrl.search('Eco');

    const searchHtml = renderToStaticMarkup(
      <BookSearchResultsView
        query="Eco"
        searchState={ctrl.getState()}
        userBooks={userBooks}
        selectedFormats={[]}
        onOpenOwnedBook={() => undefined}
        onPreviewGroup={() => undefined}
        onQuickAddGroup={() => undefined}
        onOpenManualCreate={() => undefined}
        onRetry={() => undefined}
      />
    );
    // Griglia Film: NESSUN titolo di sezione, NESSUN "Mostra N edizioni", NESSUNA riga "Fonti:" o link manuale fisso
    expect(searchHtml).not.toContain('RISULTATI ESTERNI');
    expect(searchHtml).not.toContain('Mostra 2 edizioni');
    expect(searchHtml).toContain('grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5');
    expect(searchHtml).not.toContain('Fonti:');
    expect(searchHtml).not.toContain('Non trovi il libro? Inseriscilo manualmente');

    // Anteprima nella scheda unificata: scelta compatta delle 2 edizioni senza pulsanti di stato/formato
    const previewHtml = renderToStaticMarkup(
      <BookOverviewTab
        title={groupReal.display_title}
        authors={groupReal.display_authors}
        overview="Trama di prova"
        isLoadingDetails={false}
        isLoadingOverview={false}
        editionMeta={null}
        previewEditions={groupReal.items}
        selectedPreviewEditionIdx={0}
        onSelectPreviewEdition={() => undefined}
        isPreviewMode={true}
        recommendations={[]}
        isLoadingRecommendations={false}
        onSelectRecommendation={() => undefined}
        canFetchSimilarLive={false}
        similarLiveItems={null}
        similarLiveMessage={null}
        similarLiveAttributionUrl={null}
        isFetchingSimilarLive={false}
        onFetchSimilarLive={() => undefined}
      />
    );
    expect(previewHtml).toContain('Edizione (2)');
    expect(previewHtml).toContain('Baudolino');

    // Scelta doppione "È un libro diverso" + zero trama/copertina Google nel payload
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

  it('Pulsante "+" manuale (no Formati), Colonna laterale (In lettura + Calendario), Aggiorna, L\'ho letto, Conflitto e Manuale', () => {
    const paperBook = makeBook({ work_id: 50, title: 'Dune', status: 'reading', preferred_format: 'paper', current_page: 250, effective_total_pages: 600 });
    const ebookBook = makeBook({ work_id: 51, title: 'Neuromante', status: 'reading', preferred_format: 'ebook', progress_unit: 'percent', progress_percent: 45, effective_total_pages: null });
    const audioBook = makeBook({ work_id: 52, title: 'Sapiens Audio', status: 'reading', preferred_format: 'audiobook', progress_unit: 'minutes', current_minutes: 90, effective_total_minutes: 600 });

    // Barra BookLibrary: pulsante "+" inserimento manuale al posto di Formati, catalogo vuoto pulito senza link manuale
    const emptyLibHtml = renderToStaticMarkup(
      <BookLibrary
        searchQuery=""
        onSearchChange={() => undefined}
        isOnlineSearchActive={false}
        searchState={{
          query: '',
          isLoadingLocal: false,
          isLoadingExternal: false,
          isCompleting: false,
          groups: [],
          results: [],
          pendingSources: [],
          unavailableSources: [],
          sourcesStatus: {},
          localMatchesCount: 0,
          notice: null,
          error: null,
          canCreateManual: true,
          normalizedIsbn13: null,
          isbnInfo: {
            isIsbnLike: false,
            isValid: false,
            rawCleaned: '',
            isbn10: null,
            isbn13: null,
            errorMessage: null,
          },
        }}
        onRetrySearch={() => undefined}
        selectedFormats={[]}
        hasActiveFilters={false}
        onOpenFilterModal={() => undefined}
        activeTab="all"
        onTabChange={() => undefined}
        allBooks={[]}
        displayBooks={[]}
        onOpenBook={() => undefined}
        onPreviewGroup={() => undefined}
        onQuickAddGroup={() => undefined}
        onOpenManualCreate={() => undefined}
      />
    );
    expect(emptyLibHtml).toContain('Inserisci un libro manualmente');
    expect(emptyLibHtml).not.toContain('>Formati<');
    expect(emptyLibHtml).not.toContain('Inserisci un libro manualmente</button>');

    // In lettura ora nascosto quando vuoto, compatto quando popolato
    expect(
      renderToStaticMarkup(
        <BookReadingSidebarWidget
          readingBooks={[]}
          onOpenBook={() => undefined}
          onOpenProgress={() => undefined}
          onOpenReadComplete={() => undefined}
        />
      )
    ).toBe('');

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

    // Calendario colonna laterale (differito: enabled=false quando isPageReady=false -> 0 chiamate extra)
    const calHtml = renderToStaticMarkup(
      <QueryClientProvider client={new QueryClient()}>
        <BookSidebarCalendarWidget
          books={[paperBook]}
          isPageReady={false}
          onOpenBook={() => undefined}
        />
      </QueryClientProvider>
    );
    expect(calHtml).toContain('L');
    expect(calHtml).toContain('D');
    expect(booksApi.getReadingCalendar).not.toHaveBeenCalled();

    // Validazione payload carta/eBook/audio
    expect(
      buildValidatedProgressPayload({
        book: paperBook, format: 'paper', unit: 'pages', valueStr: '300',
        hoursStr: '', minutesStr: '', totalPagesStr: '600', totalHoursStr: '', totalMinsStr: '',
        dateStr: '2026-12-20', correctionOnly: false,
      }).payload?.value
    ).toBe(300);

    expect(
      buildValidatedProgressPayload({
        book: ebookBook, format: 'ebook', unit: 'percent', valueStr: '52,5',
        hoursStr: '', minutesStr: '', totalPagesStr: '320', totalHoursStr: '', totalMinsStr: '',
        dateStr: '2026-12-20', correctionOnly: false,
      }).payload?.value
    ).toBe(52.5);

    expect(
      buildValidatedProgressPayload({
        book: audioBook, format: 'audiobook', unit: 'minutes', valueStr: '',
        hoursStr: '2', minutesStr: '15', totalPagesStr: '', totalHoursStr: '10', totalMinsStr: '0',
        dateStr: '2026-12-20', correctionOnly: true,
      }).payload?.value
    ).toBe(135);

    // Zero <input type="number"> in tutti i modali
    const progressHtml = renderToStaticMarkup(
      <BookProgressModal
        isOpen={true}
        onClose={() => undefined}
        book={audioBook}
        isSubmitting={false}
        onSubmitProgress={async () => null}
        onCorrectSession={async () => {
          throw new Error('noop');
        }}
        onOpenMarkAsRead={() => undefined}
      />
    );
    expect(progressHtml).not.toContain('type="number"');
    expect(progressHtml).toContain('Ore raggiunte');

    expect(
      renderToStaticMarkup(
        <BookSuggestFinishPrompt book={paperBook} onClose={() => undefined} onConfirmMarkAsRead={() => undefined} />
      )
    ).toContain('L’hai finito?');

    expect(
      renderToStaticMarkup(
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
      )
    ).toContain('Vuoi correggere anche la sessione?');

    const readHtml = renderToStaticMarkup(
      <BookReviewForm
        editingLogId={null}
        onBack={() => undefined}
        finishDate="2026-06-01"
        setFinishDate={() => undefined}
        readingFormat="paper"
        visibility="friends_only"
        setVisibility={() => undefined}
        rating={0}
        setRating={() => undefined}
        review=""
        setReview={() => undefined}
        selectedTagIds={[]}
        onChangeTagIds={() => undefined}
        onSave={() => undefined}
      />
    );
    expect(readHtml).toContain('Nuova Recensione');
    expect(readHtml).toContain('01/06/2026');
    expect(readHtml).toContain('Rimuovi data');
    expect(readHtml).not.toContain('Inizio (facoltativo)');
    expect(readHtml).not.toContain('Non ricordo il giorno');
    expect(readHtml).not.toContain('Data completa');
    expect(readHtml).not.toContain('type="number"');

    const manualHtml = renderToStaticMarkup(
      <BookManualCreateModal isOpen={true} onClose={() => undefined} isSaving={false} onCreate={async () => undefined} />
    );
    expect(manualHtml).not.toContain('type="number"');

    const goalHtml = renderToStaticMarkup(
      <BookGoalModal isOpen={true} onClose={() => undefined} goal={undefined} year={2026} isSaving={false} onSave={async () => undefined} />
    );
    expect(goalHtml).not.toContain('type="number"');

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
  });
});
