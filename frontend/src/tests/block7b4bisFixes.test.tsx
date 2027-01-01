import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { BookCatalogSections } from '@/components/trackers/books/BookCatalogSections';
import { buildOrderedBookSearchCards } from '@/components/trackers/books/BookSearchResultsView';
import { BookSagaTab } from '@/components/trackers/books/detail/BookSagaTab';
import { pickPreferredEdition } from '@/utils/bookDisplayUtils';
import type {
  BookSearchResult,
  BookSearchVisualGroup,
  BookSummaryItem,
} from '@/types/books';
import type { BookSagaFullItem } from '@/types/bookSocial';

function makeBook(overrides: Partial<BookSummaryItem> = {}): BookSummaryItem {
  return {
    tracking_id: 1,
    work_id: 10,
    edition_id: 100,
    title: 'Libro di prova',
    authors: ['Autore Test'],
    genres: 'Fantasy',
    cover_url: 'https://example.invalid/cover.jpg',
    cover_source: 'apple_books',
    status: 'to_read',
    is_rereading: false,
    current_cycle_number: 1,
    preferred_format: 'paper',
    edition_format: 'paper',
    edition_language: 'it',
    isbn_13: null,
    progress_unit: 'pages',
    current_page: 0,
    progress_percent: 0,
    current_minutes: 0,
    effective_total_pages: 320,
    effective_total_minutes: null,
    total_pages_override: null,
    total_minutes_override: null,
    my_rating: null,
    read_count: 0,
    owned_formats: [],
    is_obtained: false,
    sagas: [],
    first_published_year: 1999,
    italy_release_date: null,
    personal_italy_release_date: null,
    started_rome_date: null,
    last_finished_rome_date: null,
    added_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
    ...overrides,
  };
}

function makeSearchItem(overrides: Partial<BookSearchResult> = {}): BookSearchResult {
  return {
    external_id: 'a-1',
    apple_track_id: '100',
    google_books_id: null,
    open_library_key: null,
    openlibrary_work_id: null,
    openlibrary_edition_key: null,
    openlibrary_cover_id: null,
    isbn_10: null,
    isbn_13: '9788804680604',
    source: 'apple_books',
    source_url: null,
    format: 'paper',
    title: 'Il problema dei tre corpi',
    subtitle: null,
    authors: ['Cixin Liu'],
    overview: null,
    overview_source: null,
    publisher: 'Mondadori',
    published_date: '2017',
    italy_release_date: null,
    published_year: 2017,
    page_count: 392,
    language: 'it',
    genres: 'Fantascienza',
    cover_url: 'https://example.invalid/c.jpg',
    cover_source: 'apple_books',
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
    visual_group_key: 'grp-tre-corpi',
    ...overrides,
  };
}

describe('Blocco 7B-4-BIS — Saga, Ricerca cofanetti/pagine sospette e Voto in griglia', () => {
  it('Punto 4: il volume aperto riconosce sempre sé stesso anche con "Ediz. a colori", "(illustrata)" e titolo originale', () => {
    const azkabanBook = makeBook({
      work_id: 30501,
      title: 'Harry Potter e il prigioniero di Azkaban. Ediz. a colori',
      authors: ['J. K. Rowling'],
      status: 'read',
      read_count: 1,
    });

    const saga: BookSagaFullItem = {
      saga_id: 7,
      saga_qid: 'Q8337',
      name: 'Harry Potter',
      source_url: 'https://www.wikidata.org/wiki/Q8337',
      order_is_uncertain: false,
      source_unavailable: false,
      total_volumes: 2,
      read_count: 1,
      in_library_count: 1,
      volumes: [
        {
          item_key: 'wd:Q1',
          wikidata_qid: 'Q1',
          work_id: null,
          title: 'Harry Potter e la pietra filosofale',
          original_title: "Harry Potter and the Philosopher's Stone",
          authors: ['J. K. Rowling'],
          position: '1',
          published_year: 1997,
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
          title: 'Harry Potter e il prigioniero di Azkaban',
          original_title: 'Harry Potter and the Prisoner of Azkaban',
          authors: ['J. K. Rowling'],
          position: '3',
          published_year: 1999,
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
          is_current: true,
        },
      ],
    };

    const html = renderToStaticMarkup(
      <BookSagaTab
        sagas={[saga]}
        isLoading={false}
        currentWorkId={30501}
        allUserBooks={[azkabanBook]}
        onSelectVolume={vi.fn()}
        onQuickAddVolume={vi.fn()}
      />
    );

    // Il volume 3 aperto mostra la spunta verde "Nella tua libreria", stato "Letto" e l'anello blu di evidenziazione
    expect(html).toContain('ring-blue-500');
    expect(html).toContain('border-green-500');
    expect(html).toContain('bg-emerald-500');
    expect(html).toContain('title="Nella tua libreria"');
    expect(html).toContain('>Letto<');
  });

  it('Punto 6: trilogie/cofanetti e fumetti vanno dopo il romanzo singolo e le pagine fuori scala (1831) vengono declassate senza modificare i dati', () => {
    const trilogyGroup: BookSearchVisualGroup = {
      group_key: 'grp:trilogy:boxset',
      display_title: 'Il problema dei tre corpi - Trilogia',
      display_authors: ['Cixin Liu'],
      in_vita_badge: null,
      existing_vita_work_id: null,
      items: [makeSearchItem({ title: 'Il problema dei tre corpi - Trilogia', page_count: 1831, format: 'ebook' })],
    };
    const novelGroup: BookSearchVisualGroup = {
      group_key: 'grp:novel',
      display_title: 'Il problema dei tre corpi',
      display_authors: ['Cixin Liu'],
      in_vita_badge: null,
      existing_vita_work_id: null,
      items: [makeSearchItem({ title: 'Il problema dei tre corpi', page_count: 392, format: 'paper' })],
    };
    const comicGroup: BookSearchVisualGroup = {
      group_key: 'grp:comic:adaptation',
      display_title: 'Il problema dei tre corpi. Il romanzo a fumetti',
      display_authors: ['Cixin Liu'],
      in_vita_badge: null,
      existing_vita_work_id: null,
      items: [makeSearchItem({ title: 'Il problema dei tre corpi. Il romanzo a fumetti', page_count: 120 })],
    };

    const ordered = buildOrderedBookSearchCards(
      'Il problema dei tre corpi',
      [trilogyGroup, comicGroup, novelGroup],
      [],
      []
    );
    expect(ordered[0].key).toBe('grp:grp:novel');
    expect(ordered[1].key).toBe('grp:grp:trilogy:boxset');
    expect(ordered[2].key).toBe('grp:grp:comic:adaptation');

    // Se l'utente cerca esplicitamente "trilogia", la trilogia non viene penalizzata
    const orderedExplicit = buildOrderedBookSearchCards(
      'Il problema dei tre corpi trilogia',
      [trilogyGroup, novelGroup],
      [],
      []
    );
    expect(orderedExplicit[0].key).toBe('grp:grp:trilogy:boxset');

    // Outlier pagine dentro lo stesso gruppo: 1831 viene declassato rispetto a 408, senza toccare page_count
    const outlierEd = makeSearchItem({ format: 'paper', page_count: 1831, isbn_13: '9788804680604' });
    const normalEd1 = makeSearchItem({ format: 'ebook', page_count: 412, isbn_13: '9788804680605' });
    const normalEd2 = makeSearchItem({ format: 'paper', page_count: 408, isbn_13: '9788804680606' });
    const picked = pickPreferredEdition([outlierEd, normalEd1, normalEd2]);
    expect(picked.page_count).toBe(408);
    expect(outlierEd.page_count).toBe(1831);
  });

  it('Punto 5: la griglia mostra il voto ★ solo se presente e si aggiorna subito al cambio/rimozione su tutti i 5 stati', () => {
    const books: BookSummaryItem[] = [
      makeBook({ work_id: 1, title: 'Da leggere', status: 'to_read', my_rating: null }),
      makeBook({ work_id: 2, title: 'In lettura', status: 'reading', current_page: 120, effective_total_pages: 300, progress_percent: 40 }),
      makeBook({ work_id: 3, title: 'Letto con voto', status: 'read', read_count: 2, my_rating: 9.0 }),
      makeBook({ work_id: 4, title: 'Letto senza voto', status: 'read', read_count: 1, my_rating: null }),
      makeBook({ work_id: 5, title: 'In pausa', status: 'on_hold', progress_percent: 25 }),
      makeBook({ work_id: 6, title: 'Abbandonato', status: 'dropped', progress_percent: 15 }),
    ];

    const htmlWithRating = renderToStaticMarkup(
      <BookCatalogSections books={books} onOpenBook={vi.fn()} />
    );

    expect(htmlWithRating).toContain('★ 4,5');
    expect(htmlWithRating.match(/★ /g)?.length).toBe(1);
    expect(htmlWithRating).toContain('border-gray-400');
    expect(htmlWithRating).toContain('border-yellow-400');
    expect(htmlWithRating).toContain('border-green-500');
    expect(htmlWithRating).toContain('border-orange-400');
    expect(htmlWithRating).toContain('border-red-500');

    // Rimuovendo il voto, sparisce subito senza ricaricare
    const updated = books.map((b) => (b.work_id === 3 ? { ...b, my_rating: null } : b));
    const htmlWithoutRating = renderToStaticMarkup(
      <BookCatalogSections books={updated} onOpenBook={vi.fn()} />
    );
    expect(htmlWithoutRating).not.toContain('★ ');
  });
});
