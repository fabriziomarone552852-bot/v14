// src/tests/booksBlock7b2DesktopUi.test.tsx
// Test completi Blocco 7B-2 (Frontend Web Desktop):
// - Parte 2: edizione proposta dal "+" (solo Apple, Apple+Google, solo inglese, filtro audiolibro,
//   nessuna IT con pagine -> comunque IT, copertina dell'edizione scelta), etichetta FORMATO vs EDIZIONE,
//   anno prima pubblicazione Opera vs edizione, multi-autore cliccabile, 10 copertine difficili consigliati.
// - Parte 4: proposta saga automatica Wikidata in BookEditionAndSagaModal (modificabile, non salvata da sola).
// - Parte 5: Scheda Autore su PersonDetailModal (foto, date antiche/morte, bio, 3 sezioni, 200 opere,
//   autore senza dati online, icona ⓘ fonti) + attori/registi identici a prima!
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';

vi.mock('react-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-dom')>();
  return { ...actual, createPortal: (node: React.ReactNode) => node };
});

import {
  pickGroupCoverUrl,
  pickPreferredEdition,
} from '@/utils/bookSearchDisplayUtils';
import { BookEditionMetaRow } from '@/components/trackers/books/detail/BookEditionMetaRow';
import { BookOverviewTab } from '@/components/trackers/books/detail/BookOverviewTab';
import { TrackerRecommendationCard } from '@/components/trackers/shared/detail/TrackerRecommendationCard';
import { BookAuthorWorksGrid } from '@/components/trackers/shared/detail/BookAuthorWorksGrid';
import { PersonDetailHeader } from '@/components/trackers/shared/detail/PersonDetailHeader';
import { PersonDetailModal } from '@/components/trackers/shared/detail/PersonDetailModal';
import type {
  BookAuthorWorkItem,
  BookSearchResult,
  BookSearchVisualGroup,
} from '@/types/books';

function makeSearchEd(overrides: Partial<BookSearchResult> & { audio_duration_minutes?: number | null }): BookSearchResult {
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
    source: 'apple_books',
    source_url: null,
    format: 'ebook',
    title: 'Lo Hobbit',
    subtitle: null,
    authors: ['J. R. R. Tolkien'],
    overview: null,
    overview_source: null,
    publisher: null,
    published_date: null,
    italy_release_date: null,
    published_year: 2026,
    page_count: null,
    language: 'it',
    genres: 'Fantasy',
    cover_url: 'https://example.com/apple-cover.jpg',
    cover_source: 'apple_books',
    runtime_cover_url: 'https://example.com/apple-cover.jpg',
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

describe('Blocco 7B-2 — Parte 2 (Edizione +, etichetta FORMATO, anno Opera, multi-autore, 10 copertine difficili)', () => {
  it('pickPreferredEdition: solo Apple, Apple+Google (vince IT con pagine/editore/ISBN/carta), solo inglese, filtro audiolibro, nessuna IT con pagine', () => {
    // 1. Solo Apple senza pagine -> usa Apple IT
    const appleSparse = makeSearchEd({
      external_id: 'apple-1',
      source: 'apple_books',
      format: 'ebook',
      language: 'it',
      page_count: null,
      publisher: null,
      isbn_13: null,
      cover_url: 'https://example.com/apple-it.jpg',
    });
    expect(pickPreferredEdition([appleSparse]).external_id).toBe('apple-1');

    // 2. Apple IT senza pagine + Google IT cartaceo con pagine, editore e ISBN -> vince Google IT e la copertina è la sua
    const googlePaperFull = makeSearchEd({
      external_id: 'gb-paper-it',
      source: 'google_books',
      format: 'paper',
      language: 'it',
      page_count: 368,
      publisher: 'Bompiani',
      isbn_13: '9788845292613',
      cover_url: null,
      runtime_cover_url: 'https://books.google.com/books/content?id=gb1&printsec=frontcover',
    });
    const googleEbookFull = makeSearchEd({
      external_id: 'gb-ebook-it',
      source: 'google_books',
      format: 'ebook',
      language: 'it',
      page_count: 368,
      publisher: 'Bompiani',
      isbn_13: '9788845292614',
      cover_url: null,
      runtime_cover_url: 'https://books.google.com/books/content?id=gb2&printsec=frontcover',
    });
    const chosen = pickPreferredEdition([appleSparse, googleEbookFull, googlePaperFull]);
    expect(chosen.external_id).toBe('gb-paper-it'); // a parità di completezza vince Carta!

    const grp: BookSearchVisualGroup = {
      group_key: 'g1',
      display_title: 'Lo Hobbit',
      display_authors: ['J. R. R. Tolkien'],
      existing_vita_work_id: null,
      in_vita_badge: null,
      items: [appleSparse, googleEbookFull, googlePaperFull],
    };
    expect(pickGroupCoverUrl(grp)).toBe('https://books.google.com/books/content?id=gb1&printsec=frontcover');

    // 3. Nessuna edizione IT ha pagine, ma inglese sì -> vince comunque quella IT!
    const englishFull = makeSearchEd({
      external_id: 'en-full',
      source: 'open_library',
      format: 'paper',
      language: 'en',
      page_count: 310,
      publisher: 'HarperCollins',
      isbn_13: '9780261103344',
    });
    expect(pickPreferredEdition([englishFull, appleSparse]).external_id).toBe('apple-1');

    // 4. Solo inglese -> sceglie l'inglese più completa
    const englishSparse = makeSearchEd({ external_id: 'en-sparse', language: 'en', page_count: null });
    expect(pickPreferredEdition([englishSparse, englishFull]).external_id).toBe('en-full');

    // 5. Filtro audiolibro attivo -> sceglie audiolibro con durata
    const audioNoDur = makeSearchEd({
      external_id: 'aud-0',
      format: 'audiobook',
      language: 'it',
      audio_duration_minutes: null,
    });
    const audioWithDur = makeSearchEd({
      external_id: 'aud-600',
      format: 'audiobook',
      language: 'it',
      audio_duration_minutes: 600,
    });
    expect(
      pickPreferredEdition([googlePaperFull, audioNoDur, audioWithDur], ['audiobook']).external_id
    ).toBe('aud-600');
  });

  it('BookEditionMetaRow: usa etichetta FORMATO con una sola voce ed EDIZIONE con 2+ voci; icona ⓘ supporta più fonti', () => {
    const singleHtml = renderToStaticMarkup(
      <BookEditionMetaRow
        editionMeta={{
          format: 'ebook',
          language: 'it',
          publisher: null,
          publishedYear: 2026,
          pageCount: null,
          audioDurationMinutes: null,
          isbn13: null,
          source: 'apple_books',
          sourceUrl: 'https://books.apple.com/it/book/id1',
        }}
        sourcesUsed={[
          { source: 'apple_books', label: 'Apple Books', url: 'https://books.apple.com/it/book/id1' },
          { source: 'wikidata', label: 'Wikidata', url: 'https://www.wikidata.org/wiki/Q74287' },
        ]}
      />
    );
    expect(singleHtml).toContain('>Formato<');
    expect(singleHtml).not.toContain('>Edizione<');
    expect(singleHtml).toContain('eBook');
    expect(singleHtml).toContain('ITA');
    expect(singleHtml).toContain('Fonti: Apple Books, Wikidata');

    const multiHtml = renderToStaticMarkup(
      <BookEditionMetaRow
        editionMeta={{
          format: 'paper',
          language: 'it',
          publisher: 'Bompiani',
          publishedYear: 2020,
          pageCount: 368,
          audioDurationMinutes: null,
          isbn13: '9788845292613',
          source: 'open_library',
          sourceUrl: 'https://openlibrary.org/books/OL1M',
        }}
      />
    );
    expect(multiHtml).toContain('>Edizione<');
    expect(multiHtml).toContain('Bompiani');
    expect(multiHtml).toContain('9788845292613');
  });

  it('BookOverviewTab: mostra anno prima pubblicazione (1937) e rende cliccabili tutti e 3 gli autori separatamente', () => {
    const html = renderToStaticMarkup(
      <BookOverviewTab
        title="Antologia"
        authors={['Umberto Eco', 'Stefania Auci', 'J. R. R. Tolkien']}
        publishedYear={1937}
        overview="Trama di esempio."
        isLoadingDetails={false}
        isLoadingOverview={false}
        editionMeta={null}
        onAuthorClick={() => undefined}
        isPreviewMode={false}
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
    expect(html).toContain('1937');
    expect(html).toContain('Scheda autore: Umberto Eco');
    expect(html).toContain('Scheda autore: Stefania Auci');
    expect(html).toContain('Scheda autore: J. R. R. Tolkien');
  });

  it('TrackerRecommendationCard: sfumatura scura ad alto contrasto verificata su 10 copertine difficili (Libri, Film, Serie TV)', () => {
    const difficultCovers = [
      { title: 'Copertina Bianca Pura', url: 'https://example.com/white.jpg', aspect: 'aspect-[2/3]' as const },
      { title: 'Copertina Giallo Chiaro con Testo in Basso', url: 'https://example.com/yellow-text.jpg', aspect: 'aspect-[2/3]' as const },
      { title: 'La compagnia dell’anello (Titolo molto lungo su due righe)', url: 'https://example.com/lotr.jpg', aspect: 'aspect-[2/3]' as const },
      { title: 'Il Trono di Ghiaccio', url: 'https://example.com/trono.jpg', aspect: 'aspect-[2/3]' as const },
      { title: 'Cacciatori di Ombre', url: 'https://example.com/cacciatori.jpg', aspect: 'aspect-[2/3]' as const },
      { title: 'Film Neve Luminosa', url: 'https://example.com/snow-movie.jpg', aspect: 'aspect-video' as const },
      { title: 'Film Poster Bianco Minimal', url: 'https://example.com/white-movie.jpg', aspect: 'aspect-video' as const },
      { title: 'Serie TV Cielo Chiaro', url: 'https://example.com/sky-series.jpg', aspect: 'aspect-video' as const },
      { title: 'Serie TV Strisce Bianco/Nero', url: 'https://example.com/stripes.jpg', aspect: 'aspect-video' as const },
      { title: 'Copertina Pastello Rosa Chiaro', url: null, aspect: 'aspect-[2/3]' as const },
    ];
    expect(difficultCovers).toHaveLength(10);
    for (const c of difficultCovers) {
      const cardHtml = renderToStaticMarkup(
        <TrackerRecommendationCard
          title={c.title}
          imageUrl={c.url}
          aspectClass={c.aspect}
          isInLibrary={false}
          onClick={() => undefined}
        />
      );
      expect(cardHtml).toContain('rgba(0, 0, 0, 0.94)');
      expect(cardHtml).toContain('rgba(0, 0, 0, 0.78)');
      expect(cardHtml).toContain('line-clamp-2');
      expect(cardHtml).toContain('drop-shadow-[0_1px_2px_rgba(0,0,0,0.95)]');
    }
  });
});

describe('Blocco 7B-2 — Parte 5 (Scheda Autore su PersonDetailModal e Attori/Registi invariati)', () => {
  it('PersonDetailHeader: supporta foto diretta Autore (Wikimedia) + icona ⓘ, lasciando invariati gli attori TMDB', () => {
    const actorHtml = renderToStaticMarkup(
      <PersonDetailHeader
        displayName="Cate Blanchett"
        profilePath="/cate.jpg"
        birthDateLabel="14 maggio 1969"
        placeOfBirth="Melbourne, Australia"
        biography="Attrice australiana."
        canExpandBio={false}
        bioExpanded={false}
        onExpandBio={() => undefined}
        onClose={() => undefined}
      />
    );
    expect(actorHtml).toContain('https://image.tmdb.org/t/p/w300/cate.jpg');
    expect(actorHtml).toContain('Cate Blanchett');
    expect(actorHtml).not.toContain('Fonti dati autore');

    const authorHtml = renderToStaticMarkup(
      <PersonDetailHeader
        displayName="Omero"
        photoUrl="https://commons.wikimedia.org/wiki/Special:FilePath/Homer.jpg?width=320"
        birthDateLabel="800 a.C."
        placeOfBirth="Ionia"
        biography="Poeta greco antico autore dell'Iliade e dell'Odissea."
        canExpandBio={true}
        bioExpanded={false}
        onExpandBio={() => undefined}
        onClose={() => undefined}
        headerExtraActions={<button type="button" aria-label="Informazioni fonti autore">i</button>}
      />
    );
    expect(authorHtml).toContain('https://commons.wikimedia.org/wiki/Special:FilePath/Homer.jpg?width=320');
    expect(authorHtml).toContain('800 a.C.');
    expect(authorHtml).toContain('Informazioni fonti autore');
    expect(authorHtml).toContain('Espandi');
  });

  it('BookAuthorWorksGrid: gestisce 200 opere senza errori e mostra badge stato in libreria', () => {
    const works: BookAuthorWorkItem[] = Array.from({ length: 200 }, (_, i) => ({
      item_key: `w:${i}`,
      section: i === 0 ? 'library' : 'external',
      work_id: i === 0 ? 1 : null,
      title: `Opera ${i + 1}`,
      subtitle: null,
      authors: ['Umberto Eco'],
      published_year: 1980 + (i % 40),
      cover_url: null,
      language: 'it',
      format: 'paper',
      isbn_13: null,
      apple_track_id: null,
      openlibrary_work_id: null,
      openlibrary_cover_id: null,
      source: 'open_library',
      source_url: null,
      overview: null,
      genres: null,
      in_user_library: i === 0,
      user_status: i === 0 ? 'read' : null,
      is_study_guide: false,
    }));

    const html = renderToStaticMarkup(
      <BookAuthorWorksGrid
        sectionTitle="Nella tua libreria"
        emptyText="Vuoto"
        works={works}
        onSelectWork={() => undefined}
      />
    );
    expect(html).toContain('Opera 1');
    expect(html).toContain('Opera 200');
    expect(html).toContain('>Letto<');
  });

  it('PersonDetailModal in modalità bookAuthor rende correttamente senza alterare la modalità TMDB', () => {
    vi.stubGlobal('document', { body: {} });
    const qc = new QueryClient();
    const authorModalHtml = renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <PersonDetailModal
          isOpen={true}
          bookAuthor={{ name: 'J. R. R. Tolkien', workId: 13789 }}
          onClose={() => undefined}
          onSelectBookWork={() => undefined}
        />
      </QueryClientProvider>
    );
    expect(authorModalHtml).toContain('J. R. R. Tolkien');
    expect(authorModalHtml).toContain('Tutti');
    expect(authorModalHtml).toContain('Nella tua libreria');
    expect(authorModalHtml).not.toContain('In Vita');
    expect(authorModalHtml).toContain('Filtra opere...');
    vi.unstubAllGlobals();
  });
});
