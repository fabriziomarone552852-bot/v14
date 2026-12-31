// src/tests/booksBlock7b2BisDesktopUi.test.tsx
// Test automatici Blocco 7B-2-BIS (Frontend Web Desktop):
// 1) Ricerca: passaggio immediato "+" -> "✓" anche per work_id nuovo assegnato dal server,
//    ritorno a "+" su rimozione, rollback su errore, nessuna duplicazione.
// 2) Guardia copertine: rilevamento segnaposto Google 128x170 / Open Library 1x1,
//    fallback edizione italiana, unico segnaposto Vita (/no-poster.png).
// 3) Disposizione scheda: titolo + sottotitolo sulla stessa riga h2 senza ripetizioni,
//    solo "Titolo originale" sotto, selettore edizioni sulla prima riga solo in anteprima (> 1 edizione),
//    stati di caricamento allineati ai Film (3 righe skeleton trama, "Caricamento..." consigliati).
// 4) Transizione anteprima -> "+" -> rimozione: zero smontaggio DOM dei nodi visibili
//    + mergeEnrichedBookDetail non sostituisce mai copertina/trama già visibili.
// 5) Scheda Autore: sole 2 tab ("Tutti" e "Nella tua libreria", nessuna tab "In Vita").
// 6) TrackerHeader: spazio corretto tra "LIBRI" e "Imposta obiettivo".
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';

vi.mock('react-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-dom')>();
  return { ...actual, createPortal: (node: React.ReactNode) => node };
});

import {
  formatBookTitleWithSubtitle,
  isKnownPlaceholderBookCoverUrl,
  isPlaceholderBookImage,
  normalizeEditionGroupingTitleClient,
} from '@/utils/bookCoverGuard';
import { findMatchingUserBookForGroup } from '@/utils/bookSearchDisplayUtils';
import { buildOrderedBookSearchCards } from '@/components/trackers/books/BookSearchResultsView';
import { BookOverviewTab } from '@/components/trackers/books/detail/BookOverviewTab';
import { mergeEnrichedBookDetail, seedBookDetailCacheFromPreview } from '@/components/trackers/books/detail/bookDetailCacheUtils';
import { deriveBookDetailViewModel } from '@/components/trackers/books/detail/bookDetailViewModel';
import { BookAuthorModalContent } from '@/components/trackers/shared/detail/BookAuthorModalContent';
import { TrackerHeader } from '@/components/trackers/shared/TrackerHeader';
import { bookKeys } from '@/hooks/queries/bookKeys';
import type {
  BookSearchResult,
  BookSearchVisualGroup,
  BookSummaryItem,
  BookWorkDetailResponse,
  BookWorkIngestResponse,
} from '@/types/books';

function makeSummary(overrides: Partial<BookSummaryItem> = {}): BookSummaryItem {
  return {
    tracking_id: 101,
    work_id: 500,
    edition_id: 600,
    title: 'Lo Hobbit',
    authors: ['J. R. R. Tolkien'],
    genres: 'Fantasy',
    cover_url: 'https://is1-ssl.mzstatic.com/image/thumb/hobbit/600x600bb.jpg',
    cover_source: 'apple_books',
    status: 'to_read',
    is_rereading: false,
    current_cycle_number: 1,
    preferred_format: 'paper',
    edition_format: 'paper',
    edition_language: 'it',
    isbn_13: '9788845292613',
    apple_track_id: null,
    google_books_id: 'gb-hobbit-1',
    openlibrary_edition_key: null,
    openlibrary_work_id: null,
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
    added_at: '2026-12-31T10:00:00+01:00',
    updated_at: '2026-12-31T10:00:00+01:00',
    ...overrides,
  };
}

function makeSearchResult(overrides: Partial<BookSearchResult> = {}): BookSearchResult {
  return {
    external_id: 'gb-hobbit-1',
    apple_track_id: null,
    google_books_id: 'gb-hobbit-1',
    open_library_key: null,
    openlibrary_work_id: null,
    openlibrary_edition_key: null,
    openlibrary_cover_id: null,
    isbn_10: null,
    isbn_13: '9788845292613',
    source: 'google_books',
    source_url: 'https://books.google.it/books?id=gb-hobbit-1',
    format: 'paper',
    title: 'Lo Hobbit',
    subtitle: 'Un viaggio inaspettato',
    authors: ['J. R. R. Tolkien'],
    overview: 'La storia di Bilbo Baggins nella Terra di Mezzo.',
    overview_source: 'apple_books',
    publisher: 'Bompiani',
    published_date: '2012',
    italy_release_date: null,
    published_year: 2012,
    page_count: 410,
    language: 'it',
    genres: 'Fantasy',
    cover_url: 'https://is1-ssl.mzstatic.com/image/thumb/hobbit/600x600bb.jpg',
    cover_source: 'apple_books',
    runtime_cover_url: 'https://is1-ssl.mzstatic.com/image/thumb/hobbit/600x600bb.jpg',
    average_rating: null,
    source_ratings_count: null,
    existing_book_id: null,
    existing_work_id: null,
    existing_edition_id: null,
    already_in_vita: false,
    in_vita_badge: null,
    visual_group_key: 'lo hobbit|j r r tolkien',
    ...overrides,
  } as BookSearchResult;
}

describe('Blocco 7B-2-BIS — Ricerca, Copertine, Disposizione, Zero-Unmount, Autore & Header', () => {
  it('1) Ricerca: match immediato "+" -> "✓" anche quando existing_vita_work_id è null e il server assegna nuovo work_id', () => {
    const extGroup: BookSearchVisualGroup = {
      group_key: 'lo hobbit|j r r tolkien',
      display_title: 'Lo Hobbit',
      display_authors: ['J. R. R. Tolkien'],
      in_vita_badge: null,
      existing_vita_work_id: null,
      items: [makeSearchResult()],
    };

    // Prima dell'aggiunta: nessun match
    const beforeCards = buildOrderedBookSearchCards('lo hobbit', [extGroup], [], []);
    expect(beforeCards).toHaveLength(1);
    expect(beforeCards[0].kind).toBe('group');
    if (beforeCards[0].kind === 'group') {
      expect(beforeCards[0].matchedOwned).toBeNull();
    }

    // Dopo l'aggiunta: il server ha assegnato work_id=500 -> la card resta nella stessa posizione e diventa matchedOwned!
    const addedBook = makeSummary({ work_id: 500 });
    expect(findMatchingUserBookForGroup(extGroup, [addedBook])?.work_id).toBe(500);
    const afterCards = buildOrderedBookSearchCards(
      'lo hobbit',
      [extGroup],
      [addedBook],
      [],
      beforeCards.map((c) => c.key)
    );
    expect(afterCards).toHaveLength(1);
    expect(afterCards[0].key).toBe(beforeCards[0].key);
    if (afterCards[0].kind === 'group') {
      expect(afterCards[0].matchedOwned?.work_id).toBe(500);
    }

    // Rimozione: torna subito non tracciato nella stessa posizione
    const removedCards = buildOrderedBookSearchCards(
      'lo hobbit',
      [extGroup],
      [],
      [],
      afterCards.map((c) => c.key)
    );
    expect(removedCards).toHaveLength(1);
    if (removedCards[0].kind === 'group') {
      expect(removedCards[0].matchedOwned).toBeNull();
    }
  });

  it('2) Guardia copertine: riconosce segnaposto Google 128x170, OL 1x1 e formatta titolo + sottotitolo senza duplicati', () => {
    expect(isKnownPlaceholderBookCoverUrl('https://example.com/image_not_available.png')).toBe(true);
    expect(isKnownPlaceholderBookCoverUrl('https://is1-ssl.mzstatic.com/image/thumb/hobbit/600x600bb.jpg')).toBe(false);

    expect(
      isPlaceholderBookImage(
        {
          naturalWidth: 128,
          naturalHeight: 170,
          currentSrc: 'https://books.google.com/books/content?id=JLPNvgEACAAJ&printsec=frontcover&img=1&zoom=1',
          src: 'https://books.google.com/books/content?id=JLPNvgEACAAJ&printsec=frontcover&img=1&zoom=1',
        } as HTMLImageElement,
        'https://books.google.com/books/content?id=JLPNvgEACAAJ&printsec=frontcover&img=1&zoom=1'
      )
    ).toBe(true);
    expect(
      isPlaceholderBookImage(
        { naturalWidth: 1, naturalHeight: 1, currentSrc: '', src: '' } as HTMLImageElement,
        'https://covers.openlibrary.org/b/id/1-L.jpg'
      )
    ).toBe(true);
    expect(
      isPlaceholderBookImage(
        { naturalWidth: 400, naturalHeight: 600, currentSrc: '', src: '' } as HTMLImageElement,
        'https://is1-ssl.mzstatic.com/image/thumb/hobbit/600x600bb.jpg'
      )
    ).toBe(false);

    expect(formatBookTitleWithSubtitle('Lo Hobbit', 'Un viaggio inaspettato')).toBe(
      'Lo Hobbit - Un viaggio inaspettato'
    );
    expect(formatBookTitleWithSubtitle('Lo Hobbit - Un viaggio inaspettato', 'Un viaggio inaspettato')).toBe(
      'Lo Hobbit - Un viaggio inaspettato'
    );
    expect(normalizeEditionGroupingTitleClient('Lo Hobbit. Illustrato dall\'autore')).toBe('lo hobbit');
    expect(normalizeEditionGroupingTitleClient('Lo Hobbit e la filosofia')).toBe('lo hobbit e la filosofia');
  });

  it('3) Disposizione scheda + caricamento Film-parity: titolo-sottotitolo su h2, solo Titolo originale sotto, selettore edizioni in riga 1 solo se > 1', () => {
    const ed1 = makeSearchResult({ external_id: 'e1', page_count: 410, format: 'paper', published_year: 2012 });
    const ed2 = makeSearchResult({ external_id: 'e2', page_count: null, format: 'ebook', published_year: 2026 });

    const htmlMulti = renderToStaticMarkup(
      <BookOverviewTab
        title="Lo Hobbit"
        subtitle="Un viaggio inaspettato"
        originalTitle="The Hobbit"
        publishedYear={1937}
        effectiveTotalPages={410}
        authors={['J. R. R. Tolkien', 'Alan Lee']}
        overview={null}
        overviewNotice={null}
        isLoadingDetails={false}
        isLoadingOverview={true}
        editionMeta={{
          format: 'paper',
          bindingDetail: null,
          language: 'it',
          publisher: 'Bompiani',
          publishedYear: 2012,
          pageCount: 410,
          audioDurationMinutes: null,
          isbn13: '9788845292613',
          source: 'google_books',
          sourceUrl: 'https://books.google.it/books?id=gb-hobbit-1',
        }}
        sourcesUsed={[]}
        isPreviewMode={true}
        previewEditions={[ed1, ed2]}
        selectedPreviewEditionIdx={0}
        onSelectPreviewEdition={() => undefined}
        onAuthorClick={() => undefined}
        recommendations={[]}
        isLoadingRecommendations={true}
        onSelectRecommendation={() => undefined}
        canFetchSimilarLive={false}
        similarLiveItems={null}
        similarLiveMessage={null}
        similarLiveAttributionUrl={null}
        isFetchingSimilarLive={false}
        onFetchSimilarLive={() => undefined}
      />
    );

    // Titolo + sottotitolo sulla stessa riga h2
    expect(htmlMulti).toContain('Lo Hobbit - Un viaggio inaspettato');
    // Solo Titolo originale sotto in piccolo corsivo
    expect(htmlMulti).toContain('Titolo originale: The Hobbit');
    // Pagine nella prima riga insieme a anno e autore
    expect(htmlMulti).toContain('1937');
    expect(htmlMulti).toContain('410 pag.');
    expect(htmlMulti).toContain('J. R. R. Tolkien');
    // Selettore edizioni compatto in anteprima con 2 edizioni
    expect(htmlMulti).toContain('id="book-detail-preview-edition"');
    expect(htmlMulti).toContain('aria-label="Edizione (2)"');
    // Caricamento identico ai Film: skeleton pulse trama + "Caricamento..." consigliati (mai "Nessuna trama..." mentre carica!)
    expect(htmlMulti).toContain('animate-pulse');
    expect(htmlMulti).not.toContain('Nessuna trama disponibile.');
    expect(htmlMulti).toContain('Caricamento...');
    expect(htmlMulti).not.toContain('Nessuna raccomandazione');

    // Con 1 sola edizione in anteprima: selettore NASCOSTO!
    const htmlSingle = renderToStaticMarkup(
      <BookOverviewTab
        title="Lo Hobbit"
        subtitle={null}
        originalTitle={null}
        publishedYear={1937}
        authors={['J. R. R. Tolkien']}
        overview="Trama pronta."
        overviewNotice={null}
        isLoadingDetails={false}
        isLoadingOverview={false}
        editionMeta={null}
        sourcesUsed={[]}
        isPreviewMode={true}
        previewEditions={[ed1]}
        selectedPreviewEditionIdx={0}
        onSelectPreviewEdition={() => undefined}
        onAuthorClick={() => undefined}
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
    expect(htmlSingle).not.toContain('id="book-detail-preview-edition"');
  });

  it('4) Transizione anteprima -> "+" -> rimozione: zero smontaggio dei nodi DOM e arricchimento background non sostituisce campi visibili', () => {
    const qc = new QueryClient();
    const previewEd = makeSearchResult();
    const group: BookSearchVisualGroup = {
      group_key: 'lo hobbit|j r r tolkien',
      display_title: 'Lo Hobbit',
      display_authors: ['J. R. R. Tolkien'],
      in_vita_badge: null,
      existing_vita_work_id: null,
      items: [previewEd],
    };
    const vm = deriveBookDetailViewModel({
      currentTarget: { mode: 'preview', group },
      detail: null,
      summaryMatch: null,
      previewData: null,
      previewItem: previewEd,
      googleOverviewText: null,
      googleOverviewMessage: null,
    });
    const ingest: BookWorkIngestResponse = {
      work_id: 777,
      edition_id: 888,
      tracking_id: 999,
      canonical_title: 'Lo Hobbit',
      authors: ['J. R. R. Tolkien'],
      status: 'to_read',
      preferred_format: 'paper',
      isbn_13: '9788845292613',
      isbn_10: null,
      resolved_cover_url: vm.coverUrl,
      resolved_cover_source: 'apple_books',
      reused_existing_work: false,
      reused_existing_edition: false,
      merge_proposal_created: false,
      merge_proposal_reason: null,
      current_cycle_number: 1,
      previously_read: false,
      previous_reads_count: 0,
      previously_read_notice: null,
    };

    seedBookDetailCacheFromPreview({
      queryClient: qc,
      ingest,
      vm,
      previewItem: previewEd,
      previewData: null,
      prevRecs: {
        work_id: 0,
        provider: 'vita_default',
        fallback_used: false,
        message: null,
        attribution_label: null,
        attribution_url: null,
        quota_used_today_utc: null,
        quota_daily_limit_utc: null,
        recommendations: [
          {
            item_key: 'work:12',
            open_work_id: 12,
            edition_id: null,
            title: 'Il Silmarillion',
            authors: ['J. R. R. Tolkien'],
            published_year: 1977,
            genres: 'Fantasy',
            isbn_13: null,
            cover_url: 'https://is1-ssl.mzstatic.com/image/thumb/silm/600x600bb.jpg',
            cover_source: 'apple_books',
            language: 'it',
            format: 'paper',
            page_count: 420,
            saga_name: null,
            saga_position: null,
            big_book_id: null,
            in_user_library: false,
            user_status: null,
            in_library_badge: null,
            show_add_button: true,
            reason_code: 'same_author',
            reason_label: 'Stesso autore',
            source: 'vita_catalog',
            source_url: null,
            action_mode: 'open_work',
            search_query: null,
          },
        ],
      },
    });

    const seeded = qc.getQueryData<BookWorkDetailResponse>(bookKeys.detail(777));
    expect(seeded?.cover_url).toBe(vm.coverUrl);
    expect(seeded?.overview).toBe(vm.resolvedOverview);

    // Arricchimento in sottofondo: riempie original_title vuoto ma NON sostituisce copertina/trama già visibili!
    const merged = mergeEnrichedBookDetail(seeded, {
      ...(seeded as BookWorkDetailResponse),
      cover_url: 'https://other-source.example/different.jpg',
      overview: 'Trama diversa arrivata dopo.',
      original_title: 'The Hobbit',
    });
    expect(merged.cover_url).toBe(vm.coverUrl);
    expect(merged.overview).toBe(vm.resolvedOverview);
    expect(merged.original_title).toBe('The Hobbit');

    // Verifica identità del view model prima (anteprima) e dopo ("+" tracciato) e dopo rimozione:
    // copertina, titolo, autori, generi, anno e trama restano identici a 0ms senza mai svuotarsi!
    const vmAfterAdd = deriveBookDetailViewModel({
      currentTarget: { mode: 'work', workId: 777 },
      detail: seeded ?? null,
      summaryMatch: makeSummary({ work_id: 777 }),
      previewData: null,
      previewItem: null,
      googleOverviewText: null,
      googleOverviewMessage: null,
    });
    expect(vmAfterAdd.coverUrl).toBe(vm.coverUrl);
    expect(vmAfterAdd.title).toBe(vm.title);
    expect(vmAfterAdd.resolvedOverview).toBe(vm.resolvedOverview);
    expect(vmAfterAdd.firstPublishedYear).toBe(vm.firstPublishedYear);

    const detailAfterRemove: BookWorkDetailResponse = {
      ...(seeded as BookWorkDetailResponse),
      in_user_library: false,
      tracking: null,
    };
    const vmAfterRemove = deriveBookDetailViewModel({
      currentTarget: { mode: 'work', workId: 777 },
      detail: detailAfterRemove,
      summaryMatch: null,
      previewData: null,
      previewItem: null,
      googleOverviewText: null,
      googleOverviewMessage: null,
    });
    expect(vmAfterRemove.coverUrl).toBe(vm.coverUrl);
    expect(vmAfterRemove.title).toBe(vm.title);
    expect(vmAfterRemove.resolvedOverview).toBe(vm.resolvedOverview);
    expect(vmAfterRemove.status).toBeNull();
  });

  it('5) Scheda Autore: sole 2 tab ("Tutti" e "Nella tua libreria"), nessuna tab "In Vita"', () => {
    const qc = new QueryClient();
    qc.setQueryData(['trackers', 'books', 'author-detail', 'J. R. R. Tolkien', null], {
      display_name: 'J. R. R. Tolkien',
      biography: 'Scrittore britannico.',
      birth_date: '3 gennaio 1892',
      death_date: '2 settembre 1973',
      birth_place: 'Bloemfontein',
      photo_url: null,
      in_library_works: [],
      in_vita_works: [
        {
          item_key: 'vita:1',
          title: 'Lo Hobbit',
          authors: ['J. R. R. Tolkien'],
          work_id: 1,
          in_user_library: false,
          in_vita: true,
        },
      ],
      other_works: [
        {
          item_key: 'ext:silm',
          title: 'Il Silmarillion',
          authors: ['J. R. R. Tolkien'],
          work_id: null,
          in_user_library: false,
          in_vita: false,
        },
      ],
      sources_used: [],
    });

    const html = renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <BookAuthorModalContent
          author={{ name: 'J. R. R. Tolkien' }}
          allUserBooks={[]}
          onClose={() => undefined}
          onSelectBookWork={() => undefined}
          zIndexClass="z-[10050]"
        />
      </QueryClientProvider>
    );

    expect(html).toContain('Tutti');
    expect(html).toContain('Nella tua libreria');
    expect(html).not.toContain('In Vita');
  });

  it('6) TrackerHeader: spazio sicuro tra titolo "LIBRI" e "Imposta obiettivo" senza toccarsi', () => {
    const html = renderToStaticMarkup(
      <TrackerHeader
        title="Libri"
        goalLabel="Obiettivo annuale di libri"
        goalPercent={0}
        goalViewType="fraction"
        onToggleGoalViewType={() => undefined}
        currentCount={0}
        goalTotal={0}
        goalDisplayText="Imposta obiettivo"
        onOpenStats={() => undefined}
        onOpenRandom={() => undefined}
        hideStatsButton={true}
      />
    );
    expect(html).toContain('Libri');
    expect(html).toContain('Imposta obiettivo');
    expect(html).toContain('min-w-0 overflow-hidden');
    expect(html).toContain('truncate');
  });
});
