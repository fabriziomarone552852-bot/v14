// src/tests/block7b4Fixes.test.tsx
// Test mirati Blocco 7B-4:
// 1) BookOwnershipModal ("Le mie edizioni"): multi-edizione carta/eBook, badge "In lettura", "La mia edizione non c'è".
// 2) BookReviewForm: riga unica identica a MovieReviewForm (Edizione + DatePicker con X + Privacy), anno preservato.
// 3) PageLoadingState: timeout anti-caricamento infinito + retryActiveQueries che sblocca onlineManager e rilancia query.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider, onlineManager } from '@tanstack/react-query';

vi.mock('react-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-dom')>();
  return {
    ...actual,
    createPortal: (node: React.ReactNode) => node,
  };
});

vi.mock('@/hooks/trackers/useMediaReviewTags', () => ({
  useMediaReviewTags: () => ({ mediaTags: [], createMediaTag: vi.fn(), isCreating: false }),
}));

import { BookOwnershipModal } from '@/components/trackers/books/detail/BookOwnershipModal';
import { BookReviewForm } from '@/components/trackers/books/detail/BookReviewForm';
import PageLoadingState, { retryActiveQueries } from '@/components/shared/feedback/PageLoadingState';
import { QueryLoadIssueBanner } from '@/components/shared/feedback/QueryLoadIssueBanner';
import {
  buildBookReviewEditionOptions,
  formatBookEditionShortLabel,
  resolveDefaultReviewEditionId,
} from '@/utils/bookEditionLabelUtils';
import type { BookEditionDetailItem, BookOwnershipItem } from '@/types/books';

const makeEdition = (overrides: Partial<BookEditionDetailItem>): BookEditionDetailItem => ({
  id: 1,
  work_id: 100,
  title: 'Harry Potter',
  subtitle: null,
  authors: ['J. K. Rowling'],
  publisher: 'Salani',
  published_date: '1998',
  published_year: 1998,
  language: 'it',
  format: 'paper',
  binding_detail: 'hardcover',
  page_count: 304,
  audio_duration_minutes: null,
  isbn_10: null,
  isbn_13: '9788877827029',
  cover_url: null,
  cover_source: null,
  source: 'apple_books',
  source_url: null,
  apple_track_id: null,
  google_books_id: null,
  openlibrary_edition_key: null,
  is_default_italian: true,
  ...overrides,
});

const makeOwnership = (overrides: Partial<BookOwnershipItem>): BookOwnershipItem => ({
  id: 1,
  book_work_id: 100,
  book_edition_id: 10,
  owned_format: 'paper',
  copies_count: 1,
  location_label: null,
  loaned_to: null,
  loaned_at: null,
  loan_notes: null,
  obtained_at: '2026-01-01T00:00:00Z',
  created_at: '2026-01-01T00:00:00Z',
  ...overrides,
});

describe('Blocco 7B-4 — Le mie edizioni, Nuova recensione 1:1 Film e Riprova anti-blocco', () => {
  const originalWindow = globalThis.window;
  const originalDocument = globalThis.document;

  beforeEach(() => {
    (globalThis as unknown as { window: { innerWidth: number; innerHeight: number } }).window = {
      innerWidth: 1280,
      innerHeight: 800,
    };
    (globalThis as unknown as { document: { body: Record<string, never> } }).document = {
      body: {},
    };
  });

  afterEach(() => {
    (globalThis as unknown as { window: typeof originalWindow }).window = originalWindow;
    (globalThis as unknown as { document: typeof originalDocument }).document = originalDocument;
  });

  it('1) Ordinamento ed etichetta breve edizioni per Nuova Recensione e Le mie edizioni', () => {
    const ed1 = makeEdition({ id: 10, format: 'paper', publisher: 'Salani', published_year: 1998 });
    const ed2 = makeEdition({ id: 11, format: 'paper', publisher: 'Salani Illustrata', published_year: 2015 });
    const ed3 = makeEdition({ id: 12, format: 'ebook', publisher: 'Pottermore', published_year: 2012 });

    expect(formatBookEditionShortLabel(ed1)).toBe('Carta · Salani · 1998');
    expect(formatBookEditionShortLabel(ed3)).toBe('eBook · Pottermore · 2012');

    const ownerships: BookOwnershipItem[] = [
      makeOwnership({ id: 1, owned_format: 'paper', copies_count: 2, book_edition_id: 11 }),
    ];
    expect(resolveDefaultReviewEditionId([ed1, ed2, ed3], ownerships, 10)).toBe(10);
    expect(resolveDefaultReviewEditionId([ed1, ed2, ed3], ownerships, null)).toBe(11);

    const opts = buildBookReviewEditionOptions([ed1, ed2, ed3], ownerships, 10);
    expect(opts.map((o) => o.edition.id)).toEqual([11, 10, 12]);
    expect(opts[0].isOwned).toBe(true);
    expect(opts[1].isReading).toBe(true);
  });

  it('2) BookOwnershipModal ("Le mie edizioni"): 2 edizioni carta + 1 eBook, badge In lettura e La mia edizione non c e', () => {
    const ed1 = makeEdition({ id: 10, format: 'paper', publisher: 'Salani', published_year: 1998 });
    const ed2 = makeEdition({ id: 11, format: 'paper', publisher: 'Mondadori', published_year: 2015 });
    const ed3 = makeEdition({ id: 12, format: 'ebook', publisher: 'Pottermore', published_year: 2020 });
    const ownerships: BookOwnershipItem[] = [
      makeOwnership({ id: 1, owned_format: 'paper', copies_count: 2, book_edition_id: 10 }),
      makeOwnership({ id: 2, owned_format: 'paper', copies_count: 1, book_edition_id: 11 }),
      makeOwnership({ id: 3, owned_format: 'ebook', copies_count: 1, book_edition_id: 12 }),
    ];

    const html = renderToStaticMarkup(
      <BookOwnershipModal
        isOpen={true}
        onClose={vi.fn()}
        workId={100}
        bookTitle="Harry Potter"
        editions={[ed1, ed2, ed3]}
        activeReadingEditionId={10}
        ownerships={ownerships}
        onUpsertOwnership={vi.fn()}
        onDeleteOwnership={vi.fn()}
        onAddEdition={vi.fn()}
      />
    );
    expect(html).toContain('Le mie edizioni');
    expect(html).toContain('Edizioni possedute (3)');
    expect(html).toContain('Carta · Salani · 1998');
    expect(html).toContain('Carta · Mondadori · 2015');
    expect(html).toContain('eBook · Pottermore · 2020');
    expect(html).toContain('In lettura');
    expect(html).toContain('La mia edizione non c&#x27;è');
  });

  it('3) BookReviewForm: unica riga 1:1 Film (Edizione + DatePicker con X + Privacy) e conservazione Anno YYYY', () => {
    const ed1 = makeEdition({ id: 10, format: 'paper', publisher: 'Salani', published_year: 1998 });
    const htmlDay = renderToStaticMarkup(
      <BookReviewForm
        editingLogId={null}
        onBack={vi.fn()}
        finishDate="2027-01-01"
        setFinishDate={vi.fn()}
        editions={[ed1]}
        ownerships={[]}
        activeReadingEditionId={10}
        selectedEditionId={10}
        onSelectEdition={vi.fn()}
        readingFormat="paper"
        visibility="friends_only"
        setVisibility={vi.fn()}
        rating={4.5}
        setRating={vi.fn()}
        review="Ottimo"
        setReview={vi.fn()}
        selectedTagIds={[]}
        onChangeTagIds={vi.fn()}
        onSave={vi.fn()}
      />
    );
    expect(htmlDay).toContain('Nuova Recensione');
    expect(htmlDay).toContain('Carta · Salani · 1998');
    expect(htmlDay).toContain('01/01/2027');
    expect(htmlDay).toContain('Rimuovi data');
    expect(htmlDay).not.toContain('Inizio (facoltativo)');
    expect(htmlDay).not.toContain('Non ricordo il giorno');
    expect(htmlDay).not.toContain('Anno (facoltativo)');
    expect(htmlDay).not.toContain('Note private');

    const htmlYear = renderToStaticMarkup(
      <BookReviewForm
        editingLogId={55}
        onBack={vi.fn()}
        finishDate=""
        setFinishDate={vi.fn()}
        preservedYear={2023}
        editions={[ed1]}
        ownerships={[]}
        selectedEditionId={10}
        onSelectEdition={vi.fn()}
        readingFormat="paper"
        visibility="friends_only"
        setVisibility={vi.fn()}
        rating={4}
        setRating={vi.fn()}
        review=""
        setReview={vi.fn()}
        selectedTagIds={[]}
        onChangeTagIds={vi.fn()}
        onSave={vi.fn()}
      />
    );
    expect(htmlYear).toContain('Modifica Recensione');
    expect(htmlYear).toContain('Anno 2023');
  });

  it('4) PageLoadingState e retryActiveQueries: banner Riprova e rilancio query bloccate', async () => {
    const qc = new QueryClient();
    const cancelSpy = vi.spyOn(qc, 'cancelQueries').mockResolvedValue();
    const refetchSpy = vi.spyOn(qc, 'refetchQueries').mockResolvedValue();
    const onlineSpy = vi.spyOn(onlineManager, 'setOnline');

    const loadingHtml = renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <PageLoadingState messages={['Caricamento pagina...']} slowTimeoutMs={5000} />
      </QueryClientProvider>
    );
    expect(loadingHtml).toContain('Caricamento pagina...');

    const bannerHtml = renderToStaticMarkup(
      <QueryLoadIssueBanner
        message="Il server sta impiegando troppo tempo a rispondere."
        onRetry={vi.fn()}
      />
    );
    expect(bannerHtml).toContain('Riprova');

    await retryActiveQueries(qc);
    expect(onlineSpy).toHaveBeenCalledWith(true);
    expect(cancelSpy).toHaveBeenCalledWith({ type: 'active' });
    expect(refetchSpy).toHaveBeenCalledWith({ type: 'active' });
  });
});
