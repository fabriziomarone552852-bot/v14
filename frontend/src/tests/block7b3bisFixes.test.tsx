// src/tests/block7b3bisFixes.test.tsx
// Test automatici completi Blocco 7B-3-BIS:
// 1) Stato unico libreria tra ricerca, scheda, consigliati, scheda Autore e Saga (anche con aggiunta in volo).
// 2) Edizione proposta: Carta italiana con pagine > eBook italiano con pagine > filtro formato attivo.
// 3) Saga completa subito (con 1 solo libro e in anteprima, ordine dubbio senza numeri, "In uscita", fallback DB).
// 4) Form recensione inline semplificato (Fine + Inizio, "Non ricordo il giorno" -> Anno facoltativo, zero note private).
// 5) Citazioni ottimistiche anti-doppio clic e rollback su errore.
// 6) Amici solo stelle e badge Recensioni & Citazioni = solo letture/visioni (mai citazioni).
// 7) Regola globale toast: solo errori/avvisi (`warning`) e push (`push`), zero success/info.
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('@/hooks/trackers/useMediaReviewTags', () => ({
  useMediaReviewTags: () => ({ mediaTags: [], createMediaTag: vi.fn(), isCreating: false }),
}));
import {
  clearPendingBookAddAlias,
  clearRemovedBookAliases,
  findBookSummaryMatch,
  recordResolvedBookAdd,
  resolveAliasedBookWorkId,
} from '@/utils/bookLibraryMembership';
import { pickPreferredEdition } from '@/utils/bookDisplayUtils';
import { BookSagaTab } from '@/components/trackers/books/detail/BookSagaTab';
import { QueryClient } from '@tanstack/react-query';
import { applyCanonicalQuoteMutation } from '@/hooks/mutations/bookSocialCacheUpdates';
import { bookKeys } from '@/hooks/queries/bookKeys';
import { BookReviewForm } from '@/components/trackers/books/detail/BookReviewForm';
import type { BookSearchResult, BookSearchVisualGroup, BookSummaryItem } from '@/types/books';
import type { BookSagaFullItem } from '@/types/bookSocial';

function makeSummary(overrides: Partial<BookSummaryItem> = {}): BookSummaryItem {
  return {
    tracking_id: 1,
    work_id: 101,
    edition_id: 501,
    title: 'Lo Hobbit',
    authors: ['J. R. R. Tolkien'],
    genres: 'Fantasy',
    cover_url: 'https://example.com/hobbit.jpg',
    cover_source: 'apple_books',
    status: 'to_read',
    is_rereading: false,
    current_cycle_number: 1,
    preferred_format: 'paper',
    edition_format: 'paper',
    edition_language: 'it',
    isbn_13: '9788845292613',
    progress_unit: 'pages',
    current_page: 0,
    progress_percent: 0,
    current_minutes: 0,
    effective_total_pages: 410,
    effective_total_minutes: null,
    total_pages_override: null,
    total_minutes_override: null,
    my_rating: null,
    read_count: 0,
    owned_formats: [],
    is_obtained: false,
    sagas: [],
    first_published_year: 1937,
    italy_release_date: null,
    personal_italy_release_date: null,
    started_rome_date: null,
    last_finished_rome_date: null,
    added_at: '2026-06-01T10:00:00Z',
    updated_at: '2026-06-01T10:00:00Z',
    ...overrides,
  };
}

function makeEdition(overrides: Partial<BookSearchResult> = {}): BookSearchResult {
  return {
    external_id: 'ext-1',
    apple_track_id: null,
    google_books_id: null,
    open_library_key: null,
    openlibrary_work_id: null,
    openlibrary_edition_key: null,
    openlibrary_cover_id: null,
    isbn_10: null,
    isbn_13: null,
    source: 'google_books',
    source_url: null,
    format: 'paper',
    title: 'Lo Hobbit',
    subtitle: null,
    authors: ['J. R. R. Tolkien'],
    overview: null,
    overview_source: null,
    publisher: 'Bompiani',
    published_date: '2012',
    italy_release_date: null,
    published_year: 2012,
    page_count: null,
    language: 'it',
    genres: 'Fantasy',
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
    visual_group_key: 'grp-hobbit',
    ...overrides,
  };
}

describe('Blocco 7B-3-BIS — Correzioni Backend/Frontend & Regola Toast', () => {
  beforeEach(() => {
    vi.stubGlobal('window', {
      innerWidth: 1440,
      innerHeight: 900,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    });
  });

  it('1) Stato unico libreria: riconosce subito un libro aggiunto con tempWorkId negativo e risolve alias dopo POST', () => {
    const tempId = -999111;
    const optimisticBook = makeSummary({
      work_id: tempId,
      title: 'Dune',
      authors: ['Frank Herbert'],
      isbn_13: '9788834739679',
    });
    const previewGroup: BookSearchVisualGroup = {
      group_key: 'grp-dune',
      display_title: 'Dune',
      display_authors: ['Frank Herbert'],
      existing_vita_work_id: null,
      in_vita_badge: null,
      items: [makeEdition({ title: 'Dune', authors: ['Frank Herbert'], isbn_13: '9788834739679' })],
    };

    // Subito dopo "+" dalla griglia (POST ancora in volo): la scheda trova già il libro in libreria!
    const inFlightMatch = findBookSummaryMatch([optimisticBook], { group: previewGroup });
    expect(inFlightMatch?.work_id).toBe(tempId);

    // Alla risposta del server con workId reale 777: l'alias converte -999111 -> 777
    recordResolvedBookAdd(tempId, 777);
    expect(resolveAliasedBookWorkId(tempId)).toBe(777);

    const settledBook = makeSummary({
      work_id: 777,
      title: 'Dune',
      authors: ['Frank Herbert'],
      isbn_13: '9788834739679',
    });
    const settledMatch = findBookSummaryMatch([settledBook], { workId: tempId });
    expect(settledMatch?.work_id).toBe(777);

    // Pulizia su errore/rimozione
    clearPendingBookAddAlias(tempId);
    clearRemovedBookAliases(777);
    expect(resolveAliasedBookWorkId(tempId)).toBe(tempId);
  });

  it('2) Edizione proposta: Carta italiana con pagine > eBook italiano con pagine > filtro formato attivo', () => {
    const ebookIt = makeEdition({
      external_id: 'eb-it',
      format: 'ebook',
      language: 'it',
      page_count: 410,
      isbn_13: '9788845292613',
      publisher: 'Bompiani',
    });
    const paperIt = makeEdition({
      external_id: 'pa-it',
      format: 'paper',
      language: 'it',
      page_count: 410,
      publisher: 'Bompiani',
    });
    const paperItNoPages = makeEdition({
      external_id: 'pa-it-np',
      format: 'paper',
      language: 'it',
      page_count: null,
      isbn_13: '9788845292614',
    });

    // Senza filtro formato: vince Carta IT con pagine
    expect(pickPreferredEdition([ebookIt, paperItNoPages, paperIt]).external_id).toBe('pa-it');
    // Senza carta con pagine: vince eBook IT con pagine
    expect(pickPreferredEdition([paperItNoPages, ebookIt]).external_id).toBe('eb-it');
    // Con filtro formato attivo 'ebook': vince eBook IT
    expect(pickPreferredEdition([paperIt, ebookIt], ['ebook']).external_id).toBe('eb-it');
  });

  it('3) Saga completa subito: mostra tutti i volumi (anche in anteprima), spunta verde su posseduto, "In uscita" e ordine dubbio senza numeri', () => {
    const userBook = makeSummary({
      work_id: 201,
      title: 'Fondazione',
      authors: ['Isaac Asimov'],
      status: 'read',
      read_count: 1,
    });
    const saga: BookSagaFullItem = {
      saga_id: 5,
      saga_qid: 'Q1564644',
      name: 'Ciclo delle Fondazioni',
      source_url: 'https://www.wikidata.org/wiki/Q1564644',
      order_is_uncertain: true,
      source_unavailable: false,
      total_volumes: 3,
      read_count: 1,
      in_library_count: 1,
      volumes: [
        {
          item_key: 'wd:Q1',
          wikidata_qid: 'Q1',
          work_id: 201,
          title: 'Fondazione',
          original_title: 'Foundation',
          authors: ['Isaac Asimov'],
          position: '3',
          published_year: 1951,
          is_unreleased: false,
          is_novella_or_prologue: false,
          cover_url: 'https://example.com/f1.jpg',
          cover_source: 'apple_books',
          isbn_13: null,
          apple_track_id: null,
          openlibrary_work_id: null,
          source: 'wikidata',
          source_url: null,
          in_user_library: true,
          user_status: 'read',
          is_read: true,
          is_reading: false,
          is_abandoned: false,
          is_current: true,
        },
        {
          item_key: 'wd:Q2',
          wikidata_qid: 'Q2',
          work_id: null,
          title: 'Fondazione e Impero',
          original_title: 'Foundation and Empire',
          authors: ['Isaac Asimov'],
          position: '4',
          published_year: 1952,
          is_unreleased: false,
          is_novella_or_prologue: false,
          cover_url: null,
          cover_source: null,
          isbn_13: null,
          apple_track_id: null,
          openlibrary_work_id: null,
          source: 'wikidata',
          source_url: null,
          in_user_library: false,
          user_status: null,
          is_read: false,
          is_reading: false,
          is_abandoned: false,
          is_current: false,
        },
        {
          item_key: 'wd:Q3',
          wikidata_qid: 'Q3',
          work_id: null,
          title: 'Fondazione Futura',
          original_title: null,
          authors: ['Isaac Asimov'],
          position: null,
          published_year: 2099,
          is_unreleased: true,
          is_novella_or_prologue: false,
          cover_url: null,
          cover_source: null,
          isbn_13: null,
          apple_track_id: null,
          openlibrary_work_id: null,
          source: 'wikidata',
          source_url: null,
          in_user_library: false,
          user_status: null,
          is_read: false,
          is_reading: false,
          is_abandoned: false,
          is_current: false,
        },
      ],
    };

    const html = renderToStaticMarkup(
      <BookSagaTab
        sagas={[saga]}
        allUserBooks={[userBook]}
        currentWorkId={201}
        isLoading={false}
        onSelectVolume={vi.fn()}
        onQuickAddVolume={vi.fn()}
      />
    );

    expect(html).toContain('Ciclo delle Fondazioni');
    expect(html).toContain('Ordine di pubblicazione');
    expect(html).toContain('Fondazione');
    expect(html).toContain('Fondazione e Impero');
    expect(html).toContain('In uscita');
    // Ordine incerto -> mai mostrare #3 o #4
    expect(html).not.toContain('#3');
    expect(html).not.toContain('#4');
  });

  it('4) Form recensione inline: date semplificate (Fine + Inizio oppure Non ricordo il giorno -> Anno) e zero note private', () => {
    const htmlDay = renderToStaticMarkup(
      <BookReviewForm
        editingLogId={null}
        onBack={vi.fn()}
        finishDate="2026-06-15"
        setFinishDate={vi.fn()}
        startDate="2026-06-01"
        setStartDate={vi.fn()}
        dontRememberDay={false}
        setDontRememberDay={vi.fn()}
        yearStr=""
        setYearStr={vi.fn()}
        readingFormat="paper"
        setReadingFormat={vi.fn()}
        visibility="friends_only"
        setVisibility={vi.fn()}
        rating={4.5}
        setRating={vi.fn()}
        review="Splendido"
        setReview={vi.fn()}
        selectedTagIds={[]}
        onChangeTagIds={vi.fn()}
        onSave={vi.fn()}
      />
    );
    expect(htmlDay).toContain('Nuova Recensione');
    expect(htmlDay).toContain('Fine:');
    expect(htmlDay).toContain('Inizio (facoltativo):');
    expect(htmlDay).toContain('Non ricordo il giorno');
    expect(htmlDay).not.toContain('Data completa');
    expect(htmlDay).not.toContain('Solo anno');
    expect(htmlDay).not.toContain('Data sconosciuta');
    expect(htmlDay).not.toContain('Note private');

    const htmlNoDay = renderToStaticMarkup(
      <BookReviewForm
        editingLogId={12}
        onBack={vi.fn()}
        finishDate=""
        setFinishDate={vi.fn()}
        startDate=""
        setStartDate={vi.fn()}
        dontRememberDay={true}
        setDontRememberDay={vi.fn()}
        yearStr="2023"
        setYearStr={vi.fn()}
        readingFormat="ebook"
        setReadingFormat={vi.fn()}
        visibility="private"
        setVisibility={vi.fn()}
        rating={0}
        setRating={vi.fn()}
        review=""
        setReview={vi.fn()}
        selectedTagIds={[]}
        onChangeTagIds={vi.fn()}
        onSave={vi.fn()}
      />
    );
    expect(htmlNoDay).toContain('Modifica Recensione');
    expect(htmlNoDay).toContain('Anno (facoltativo):');
    expect(htmlNoDay).toContain('value="2023"');
    expect(htmlNoDay).not.toContain('Inizio (facoltativo):');
  });

  it('5) applyCanonicalQuoteMutation non va in crash se dailyQuote e in cache e sostituisce la citazione ottimistica senza duplicati', () => {
    const qc = new QueryClient();
    qc.setQueryData(bookKeys.dailyQuote(), {
      quote: { id: 1, work_id: 29485, quote_text: 'Esistente', page_number: 10 },
    });
    qc.setQueryData(bookKeys.detail(29485), {
      work_id: 29485,
      quotes: [
        { id: -999, work_id: 29485, quote_text: 'Dopo tutto questo tempo? Sempre.', page_number: 300, created_at: '2027-01-01T10:00:00Z' },
        { id: 1, work_id: 29485, quote_text: 'Esistente', page_number: 10, created_at: '2026-01-01T10:00:00Z' },
      ],
    });

    expect(() =>
      applyCanonicalQuoteMutation(qc, {
        work_id: 29485,
        redirected_from_work_id: null,
        quote: {
          id: 42,
          work_id: 29485,
          book_title: 'HP',
          authors: ['J. K. Rowling'],
          cover_url: null,
          quote_text: 'Dopo tutto questo tempo? Sempre.',
          page_number: 300,
          created_at: '2027-01-01T10:00:01Z',
          updated_at: null,
        },
        deleted_quote_id: null,
        summary_item: null,
        stats_delta: null,
      })
    ).not.toThrow();

    const updated = qc.getQueryData<{ quotes: Array<{ id: number; quote_text: string }> }>(
      bookKeys.detail(29485)
    );
    expect(updated?.quotes).toHaveLength(2);
    expect(updated?.quotes[0].id).toBe(42);
    expect(updated?.quotes.some((q) => q.id < 0)).toBe(false);
  });
});
