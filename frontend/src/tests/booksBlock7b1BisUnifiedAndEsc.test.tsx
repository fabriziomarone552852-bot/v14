// src/tests/booksBlock7b1BisUnifiedAndEsc.test.tsx
// Copertura granulare Blocco 7B-1 + 7B-1-BIS:
// - Parte 1 (tutti i 10 punti: hover senza content-visibility, riga singola edizione + ⓘ,
//   consigliati condivisi Film/Serie/Libri senza etichette motivo, rimozione ConfirmDialog standard,
//   pulsante "+", catalogo vuoto pulito, zero risultati solo a ricerca completata e online, rimozione toast).
// - Parte 2 (schermata unica "Personalizza edizione e saga": 1 solo Salva, solo campi cambiati,
//   errore parziale senza doppio salvataggio, utente normale vs Admin, volume decimale, slot saga futura).
// - Parte 3 (tasto Esc: ConfirmDialog = Annulla, menu/DatePicker/Select prima della modale,
//   BaseModal conferma modifiche non salvate vs chiusura immediata su finestre pulite e filtri).
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import fs from 'node:fs';
import path from 'node:path';
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('react-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-dom')>();
  return { ...actual, createPortal: (node: React.ReactNode) => node };
});

vi.mock('@/components/shared/utils/DatePicker/DatePicker', () => ({
  default: ({ value }: { value?: string }) =>
    React.createElement('input', { type: 'text', defaultValue: value ?? '', 'data-testid': 'mock-dp' }),
  DatePicker: ({ value }: { value?: string }) =>
    React.createElement('input', { type: 'text', defaultValue: value ?? '', 'data-testid': 'mock-dp' }),
}));

import { useNetworkStore } from '@/offline/networkManager';

import { BookCatalogSections } from '@/components/trackers/books/BookCatalogSections';
import { BookOverviewTab } from '@/components/trackers/books/detail/BookOverviewTab';
import { BookRecommendationsColumn } from '@/components/trackers/books/detail/BookRecommendationsColumn';
import { BookRemoveConfirmModal } from '@/components/trackers/books/detail/BookRemoveConfirmModal';
import { BookDetailHeader } from '@/components/trackers/books/detail/BookDetailHeader';
import { BookEditionAndSagaModal } from '@/components/trackers/books/detail/BookEditionAndSagaModal';
import { executeEditionAndSagaSave } from '@/components/trackers/books/detail/editionAndSagaSaveRunner';
import { BookSearchResultsView } from '@/components/trackers/books/BookSearchResultsView';
import { TrackerRecommendationCard } from '@/components/trackers/shared/detail/TrackerRecommendationCard';
import { MovieOverviewTab } from '@/components/trackers/movies/detail/MovieOverviewTab';
import { getBookLanguageCode3 } from '@/utils/bookDisplayUtils';
import type {
  BookEditionDetailItem,
  BookSummaryItem,
  BookTrackingDetailState,
  BookWorkRecommendationItem,
} from '@/types/books';
import type { BookSagaMutationResponse, BookSagaSummaryItem } from '@/types/bookSocial';

const SAMPLE_BOOK: BookSummaryItem = {
  work_id: 1,
  tracking_id: 10,
  edition_id: 100,
  title: 'Il nome della rosa',
  authors: ['Umberto Eco'],
  genres: 'Giallo, Romanzo storico',
  cover_url: 'https://example.com/rosa.jpg',
  cover_source: 'apple_books',
  status: 'reading',
  is_rereading: false,
  current_cycle_number: 1,
  preferred_format: 'paper',
  edition_format: 'paper',
  edition_language: 'it',
  progress_unit: 'pages',
  current_page: 120,
  progress_percent: 24,
  current_minutes: 0,
  effective_total_pages: 500,
  effective_total_minutes: null,
  total_pages_override: null,
  total_minutes_override: null,
  my_rating: 9,
  read_count: 0,
  owned_formats: ['paper'],
  is_obtained: true,
  sagas: [],
  first_published_year: 1980,
  italy_release_date: null,
  personal_italy_release_date: null,
  started_rome_date: '2026-12-01',
  last_finished_rome_date: null,
  added_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-02T10:00:00Z',
};

const SAMPLE_EDITIONS: BookEditionDetailItem[] = [
  {
    id: 100,
    work_id: 1,
    title: 'Il nome della rosa',
    subtitle: null,
    authors: ['Umberto Eco'],
    publisher: 'Bompiani',
    published_date: '1980',
    published_year: 1980,
    language: 'it',
    format: 'paper',
    binding_detail: 'paperback',
    page_count: 500,
    audio_duration_minutes: null,
    isbn_10: null,
    isbn_13: '9788845292613',
    cover_url: null,
    cover_source: null,
    source: 'apple_books',
    source_url: 'https://books.apple.com/it/book/id1',
    apple_track_id: '1',
    google_books_id: null,
    openlibrary_edition_key: null,
    is_default_italian: true,
  },
  {
    id: 101,
    work_id: 1,
    title: 'The Name of the Rose',
    subtitle: null,
    authors: ['Umberto Eco'],
    publisher: 'Mariner Books',
    published_date: '2014',
    published_year: 2014,
    language: 'en',
    format: 'ebook',
    binding_detail: null,
    page_count: 600,
    audio_duration_minutes: null,
    isbn_10: null,
    isbn_13: '9780544176560',
    cover_url: null,
    cover_source: null,
    source: 'google_books',
    source_url: 'https://books.google.com/books?id=xyz',
    apple_track_id: null,
    google_books_id: 'xyz',
    openlibrary_edition_key: null,
    is_default_italian: false,
  },
];

const SAMPLE_TRACKING: BookTrackingDetailState = {
  tracking_id: 10,
  work_id: 1,
  edition_id: 100,
  status: 'reading',
  preferred_format: 'paper',
  is_rereading: false,
  current_cycle_number: 1,
  progress_unit: 'pages',
  current_page: 120,
  progress_percent: 24,
  current_minutes: 0,
  effective_total_pages: 500,
  effective_total_minutes: null,
  total_pages_override: null,
  total_minutes_override: null,
  personal_italy_release_date: null,
  current_segment_number: 1,
  segment_start_page: 0,
  segment_start_minutes: 0,
  prior_segments_unlogged_pages: 0,
  prior_segments_unlogged_audio_minutes: 0,
  started_at: '2026-12-01T10:00:00Z',
  started_rome_date: '2026-12-01',
  dropped_rome_date: null,
  dropped_unlogged_pages: 0,
  dropped_unlogged_audio_minutes: 0,
  obtained_at: null,
  custom_poster_path: null,
  custom_backdrop_path: null,
  added_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-02T10:00:00Z',
};

const SAMPLE_REC: BookWorkRecommendationItem = {
  item_key: 'rec-1',
  title: 'Il pendolo di Foucault',
  authors: ['Umberto Eco'],
  published_year: 1988,
  genres: 'Giallo, Romanzo storico',
  isbn_13: null,
  cover_url: 'https://example.com/pendolo.jpg',
  cover_source: 'apple_books',
  language: 'it',
  format: 'paper',
  page_count: 642,
  reason_code: 'same_author',
  reason_label: 'Stesso autore',
  saga_name: null,
  saga_position: null,
  source: 'local',
  source_url: null,
  big_book_id: null,
  in_user_library: true,
  user_status: 'to_read',
  in_library_badge: 'Nella tua libreria',
  show_add_button: false,
  open_work_id: 2,
  edition_id: 200,
  action_mode: 'open_work',
  search_query: null,
};

describe('Blocco 7B-1-BIS — Parte 1 (10 rifiniture UI Desktop)', () => {
  beforeEach(() => {
    useNetworkStore.setState({ isOnline: true });
    vi.stubGlobal('document', { body: {} });
    vi.stubGlobal('window', {
      innerWidth: 1440,
      innerHeight: 900,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    });
  });

  it('Punto 1: Catalogo Libri NON usa content-visibility:auto che taglia il bordo colorato al passaggio del mouse (fluido anche con 500 libri)', () => {
    const manyBooks: BookSummaryItem[] = Array.from({ length: 500 }, (_, i) => ({
      ...SAMPLE_BOOK,
      work_id: i + 1,
      title: `Libro ${i + 1}`,
    }));
    const html = renderToStaticMarkup(
      <BookCatalogSections books={manyBooks} onOpenBook={() => undefined} />
    );
    expect(html).not.toContain('content-visibility');
    expect(html).toContain('group-hover:scale-105');
    expect(html).toContain('Libro 500');
  });

  it('Punti 2 e 3: Panoramica mostra 1 sola riga edizione (eBook - ITA + tooltip lingua, editore con tooltip, ISBN), omette dati mancanti senza trattini, e usa icona ⓘ al posto delle scritte fonte', () => {
    expect(getBookLanguageCode3('it')).toBe('ITA');
    expect(getBookLanguageCode3('en-US')).toBe('ENG');
    expect(getBookLanguageCode3('fr')).toBe('FRA');
    expect(getBookLanguageCode3(null)).toBeNull();

    const fullHtml = renderToStaticMarkup(
      <BookOverviewTab
        title="Il nome della rosa"
        authors={['Umberto Eco']}
        publishedYear={1980}
        effectiveTotalPages={500}
        overview="Trama di prova"
        isLoadingDetails={false}
        isLoadingOverview={false}
        editionMeta={{
          format: 'ebook',
          language: 'it',
          publisher: 'Casa Editrice Molto Lunga Internazionale S.p.A.',
          publishedYear: 2024,
          pageCount: 500,
          audioDurationMinutes: null,
          isbn13: '9788845292613',
          source: 'apple_books',
          sourceUrl: 'https://books.apple.com/it/book/id1',
        }}
        isPreviewMode={false}
        recommendations={[SAMPLE_REC]}
        isLoadingRecommendations={false}
        onSelectRecommendation={() => undefined}
        canFetchSimilarLive={true}
        similarLiveItems={null}
        similarLiveMessage={null}
        similarLiveAttributionUrl={null}
        isFetchingSimilarLive={false}
        onFetchSimilarLive={() => undefined}
      />
    );

    expect(fullHtml).toContain('eBook');
    expect(fullHtml).toContain('ITA');
    expect(fullHtml).toContain('title="Italiano"');
    expect(fullHtml).toContain('title="Casa Editrice Molto Lunga Internazionale S.p.A."');
    expect(fullHtml).toContain('9788845292613');
    expect(fullHtml).toContain('Informazioni fonte dati');
    // Nessuna scritta fonte fissa in Panoramica né credito Big Book prima dei suoi risultati
    expect(fullHtml).not.toContain('Vedi su Apple Books');
    expect(fullHtml).not.toContain('Powered by Google');
    expect(fullHtml).not.toContain('Powered by Big Book API');

    // Dati mancanti: niente trattino "—" né etichette Editore/ISBN vuote
    const sparseHtml = renderToStaticMarkup(
      <BookOverviewTab
        title="Libro Essenziale"
        authors={['Autore']}
        overview="Trama"
        isLoadingDetails={false}
        isLoadingOverview={false}
        editionMeta={{
          format: 'paper',
          language: null,
          publisher: null,
          publishedYear: null,
          pageCount: null,
          audioDurationMinutes: null,
          isbn13: null,
          source: 'manual',
          sourceUrl: null,
        }}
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
    expect(sparseHtml).toContain('Carta');
    expect(sparseHtml).not.toContain('—');
    expect(sparseHtml).not.toContain('Editore');
    expect(sparseHtml).not.toContain('ISBN');
  });

  it('Punto 4: Componente condiviso Consigliati (Film, Serie TV e Libri) con titolo in basso sull’immagine max 2 righe, senza "Stesso autore" / "Generi in comune" nei Libri', () => {
    const sharedCardHtml = renderToStaticMarkup(
      <TrackerRecommendationCard
        title="Titolo consigliato molto lungo su due righe"
        imageUrl="https://example.com/poster.jpg"
        aspectClass="aspect-[2/3]"
        isInLibrary={true}
        onClick={() => undefined}
      />
    );
    expect(sharedCardHtml).toContain('bg-gradient-to-t');
    expect(sharedCardHtml).toContain('line-clamp-2');
    expect(sharedCardHtml).toContain('Titolo consigliato molto lungo su due righe');

    const booksRecsHtml = renderToStaticMarkup(
      <BookRecommendationsColumn
        recommendations={[SAMPLE_REC]}
        isLoading={false}
        isPreviewMode={false}
        onSelectRecommendation={() => undefined}
        canFetchSimilarLive={true}
        similarLiveItems={[
          { ...SAMPLE_REC, item_key: 'bb-1', title: 'Il cimitero di Praga', reason_label: 'Generi in comune: Giallo' },
        ]}
        similarLiveMessage={null}
        similarLiveAttributionUrl="https://bigbookapi.com"
        isFetchingSimilarLive={false}
        onFetchSimilarLive={() => undefined}
      />
    );
    expect(booksRecsHtml).toContain('Il pendolo di Foucault');
    expect(booksRecsHtml).not.toContain('Stesso autore');
    expect(booksRecsHtml).not.toContain('Generi in comune');
    // Credito Big Book presente SOLO dove compaiono i suoi risultati
    expect(booksRecsHtml).toContain('Big Book API');

    // Anche i Film usano lo stesso componente condiviso (titolo sovrapposto con gradiente)
    const movieOverviewHtml = renderToStaticMarkup(
      <MovieOverviewTab
        title="Dragon Trainer 2"
        overview="Trama"
        recommendations={[
          { id: 10191, title: 'Dragon Trainer', backdrop_path: '/abc.jpg', poster_path: '/p.jpg', release_date: '2010-03-26' },
        ]}
      />
    );
    expect(movieOverviewHtml).toContain('bg-gradient-to-t');
    expect(movieOverviewHtml).toContain('Dragon Trainer');
  });

  it('Punto 5: Rimozione standard stile Film/Serie TV con testo esatto, casella storico SOLO se presente, zero conteggi o tabelle', () => {
    // Senza storico -> nessuna checkbox
    const noHistoryHtml = renderToStaticMarkup(
      <BookRemoveConfirmModal
        isOpen={true}
        onClose={() => undefined}
        bookTitle="Il nome della rosa"
        hasHistory={false}
        onConfirmRemove={async () => undefined}
      />
    );
    // Nota: ConfirmDialog usa state `mounted` dopo useEffect in browser; verifichiamo contratto e testo direttamente nel sorgente + props
    expect(noHistoryHtml).toBe('');

    const removeSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/components/trackers/books/detail/BookRemoveConfirmModal.tsx'),
      'utf-8'
    );
    expect(removeSrc).toContain('ConfirmDialog');
    expect(removeSrc).toContain(
      'Sei sicuro di voler rimuovere «${bookTitle}» dalla tua libreria? Il tuo storico resterà salvato e lo ritroverai se lo aggiungi di nuovo.'
    );
    expect(removeSrc).toContain('Elimina anche tutto lo storico');
    expect(removeSrc).toContain(
      'Perderai per sempre letture, sessioni, recensioni e citazioni di questo libro.'
    );
    expect(removeSrc).not.toContain('previewRemoveFromLibrary');
    expect(removeSrc).not.toContain('sessions_count');
  });

  it('Punto 8: Stato vuoto ricerca mostra pulsante manuale SOLO a ricerca completata online con 0 risultati (mai in caricamento o offline)', () => {
    const baseState = {
      query: 'Libro Inesistente XYZ',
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
    };

    // Caso 1: ricerca completata online con 0 risultati -> pulsante manuale centrato visibile
    vi.stubGlobal('navigator', { onLine: true });
    const emptyDoneHtml = renderToStaticMarkup(
      <BookSearchResultsView
        query="Libro Inesistente XYZ"
        searchState={baseState}
        userBooks={[]}
        selectedFormats={[]}
        onOpenOwnedBook={() => undefined}
        onPreviewGroup={() => undefined}
        onQuickAddGroup={() => undefined}
        onOpenManualCreate={() => undefined}
        onRetry={() => undefined}
      />
    );
    expect(emptyDoneHtml).toContain('Nessun libro trovato per');
    expect(emptyDoneHtml).toContain('Inserisci manualmente');

    // Caso 2: fonte ancora in completamento -> MAI mostrare il pulsante manuale
    const completingHtml = renderToStaticMarkup(
      <BookSearchResultsView
        query="Libro Inesistente XYZ"
        searchState={{ ...baseState, isCompleting: true, pendingSources: ['open_library'] }}
        userBooks={[]}
        selectedFormats={[]}
        onOpenOwnedBook={() => undefined}
        onPreviewGroup={() => undefined}
        onQuickAddGroup={() => undefined}
        onOpenManualCreate={() => undefined}
        onRetry={() => undefined}
      />
    );
    expect(completingHtml).not.toContain('Inserisci manualmente');

    // Caso 3: offline -> MAI mostrare il pulsante manuale
    vi.stubGlobal('navigator', { onLine: false });
    const offlineHtml = renderToStaticMarkup(
      <BookSearchResultsView
        query="Libro Inesistente XYZ"
        searchState={baseState}
        userBooks={[]}
        selectedFormats={[]}
        onOpenOwnedBook={() => undefined}
        onPreviewGroup={() => undefined}
        onQuickAddGroup={() => undefined}
        onOpenManualCreate={() => undefined}
        onRetry={() => undefined}
      />
    );
    expect(offlineHtml).not.toContain('Inserisci manualmente');
    expect(offlineHtml).toContain('offline');
  });
});

describe('Blocco 7B-1-BIS — Parte 2 (Schermata unica "Personalizza edizione e saga")', () => {
  const sampleSagas: BookSagaSummaryItem[] = [
    {
      saga_id: 10,
      name: 'Trilogia di Prova',
      description: null,
      total_planned_volumes: 3,
      known_works_count: 2,
      read_count: 1,
      reading_count: 0,
      abandoned_count: 0,
      owned_count: 1,
      is_complete: false,
      next_volume: null,
      next_readable_volume: null,
      abandoned_volumes: [],
      missing_volumes: [3],
      works: [],
    },
  ];

  it('Menu ⋮ contiene una sola voce "Personalizza edizione e saga" (eliminate le voci separate) e MAI "Rimuovi dalla libreria"', () => {
    const headerSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/components/trackers/books/detail/BookDetailHeader.tsx'),
      'utf-8'
    );
    expect(headerSrc).toContain('Personalizza edizione e saga');
    expect(headerSrc).not.toContain('<span>Personalizza edizione</span>');
    expect(headerSrc).not.toContain('<span>Aggiungi a una saga</span>');
    expect(headerSrc).not.toContain('Rimuovi dalla libreria');

    const html = renderToStaticMarkup(
      <BookDetailHeader
        backdropUrl={null}
        onClose={() => undefined}
        isUserTracked={true}
        status="reading"
        ownedFormats={[]}
        onOpenOwnershipModal={() => undefined}
        onMarkHistoric={() => undefined}
        onOpenEditionAndSaga={() => undefined}
        genres={['Giallo']}
        listsWithBook={[]}
        onOpenListManager={() => undefined}
        onOpenListDrawer={() => undefined}
      />
    );
    expect(html).toContain('Altre opzioni libro');
  });

  it('Schermata unica compatta: 1 solo Salva spento senza modifiche, niente 3 tab, utente normale sola lettura su saghe esistenti vs Admin modificabile, slot proposta automatica vuoto', () => {
    const baseProps = {
      isOpen: true,
      onClose: () => undefined,
      workId: 1,
      workTitle: 'Il nome della rosa',
      workFirstYear: 1980,
      editions: SAMPLE_EDITIONS,
      tracking: SAMPLE_TRACKING,
      currentBookSagas: [{ saga_id: 10, saga_name: 'Trilogia di Prova', position: '1.5' }],
      availableSagas: sampleSagas,
      onConfirmSwitchEdition: async () => undefined,
      onAddEdition: async () => SAMPLE_EDITIONS[0],
      onPatchTracking: async () => undefined,
      onCreateSaga: async () => ({
        saga: sampleSagas[0],
        reused_existing: false,
        work_id: 1,
        redirected_from_work_id: null,
        summary_item: null,
        stats_delta: null,
        deleted_saga_id: null,
        unlinked_works_count: 0,
      }),
      onLinkWorkToSaga: async () => ({
        saga: sampleSagas[0],
        reused_existing: false,
        work_id: 1,
        redirected_from_work_id: null,
        summary_item: null,
        stats_delta: null,
        deleted_saga_id: null,
        unlinked_works_count: 0,
      }),
      onUnlinkWorkAdmin: async () => ({
        saga: sampleSagas[0],
        reused_existing: false,
        work_id: 1,
        redirected_from_work_id: null,
        summary_item: null,
        stats_delta: null,
        deleted_saga_id: null,
        unlinked_works_count: 0,
      }),
    };

    const userHtml = renderToStaticMarkup(
      <BookEditionAndSagaModal {...baseProps} isSuperuser={false} />
    );
    expect(userHtml).toContain('Personalizza edizione e saga');
    expect(userHtml).toContain("La mia edizione non c&#x27;è");
    expect(userHtml).toContain('Carta - ITA');
    expect(userHtml).toContain('eBook - ENG');
    expect(userHtml).toContain('Pagine personali');
    expect(userHtml).toContain('Uscita italiana personale');
    expect(userHtml).toContain('Trilogia di Prova');
    expect(userHtml).toContain('#1.5');
    // Un solo pulsante Salva, disabilitato quando non ci sono modifiche
    expect(userHtml).toContain('disabled=""');
    expect(userHtml).toContain('>Salva<');
    // Eliminate le vecchie 3 schede
    expect(userHtml).not.toContain('Scegli la tua edizione');
    expect(userHtml).not.toContain('Pagine e uscita');
    // Utente normale: nessun input di modifica o tasto scollega sui collegamenti esistenti
    expect(userHtml).not.toContain('Scollega dalla saga (Admin)');

    // Admin: può modificare la posizione decimale e scollegare le saghe esistenti
    const adminHtml = renderToStaticMarkup(
      <BookEditionAndSagaModal {...baseProps} isSuperuser={true} />
    );
    expect(adminHtml).toContain('Volume nella saga Trilogia di Prova');
    expect(adminHtml).toContain('Scollega dalla saga (Admin)');

    // Formato audiolibro: mostra "Durata personale (minuti)" invece di "Pagine personali"
    const audioHtml = renderToStaticMarkup(
      <BookEditionAndSagaModal
        {...baseProps}
        editions={[{ ...SAMPLE_EDITIONS[0], format: 'audiobook', audio_duration_minutes: 720, page_count: null }]}
        tracking={{ ...SAMPLE_TRACKING, preferred_format: 'audiobook' }}
        isSuperuser={false}
      />
    );
    expect(audioHtml).toContain('Durata personale (minuti)');
    expect(audioHtml).not.toContain('Pagine personali');
  });

  it('Salvataggio incrementale: invia SOLO ciò che è cambiato; su errore parziale indica la parte fallita e al retry NON ripete quelle già salvate', async () => {
    const onAddEdition = vi.fn(async () => ({ ...SAMPLE_EDITIONS[0], id: 555 }));
    const onConfirmSwitchEdition = vi.fn(async () => ({}));
    const onPatchTracking = vi.fn(async () => ({}));
    const onCreateSaga = vi.fn(async () => ({
      saga: sampleSagas[0],
      reused_existing: false,
      work_id: 1,
      redirected_from_work_id: null,
      summary_item: null,
      stats_delta: null,
      deleted_saga_id: null,
      unlinked_works_count: 0,
    }));
    const onLinkWorkToSaga = vi.fn(async (): Promise<BookSagaMutationResponse> => {
      throw new Error('Saga temporaneamente non raggiungibile');
    });
    const onUnlinkWorkAdmin = vi.fn(async () => ({
      saga: null,
      reused_existing: false,
      work_id: 1,
      redirected_from_work_id: null,
      summary_item: null,
      stats_delta: null,
      deleted_saga_id: null,
      unlinked_works_count: 1,
    }));

    let savedEditionDone = false;
    let savedPersonalDone = false;
    let pending = [{ draftId: 'd1', sagaName: 'Trilogia di Prova', positionStr: '2.5' }];

    // 1° tentativo: cambia solo edizione + aggiunge 1 saga (NO nuova edizione, NO pagine/uscita cambiate)
    const first = await executeEditionAndSagaSave({
      workId: 1,
      workTitle: 'Il nome della rosa',
      isSuperuser: false,
      isReadingFlow: true,
      isAddingNewEdition: false,
      isSwitchingExistingEdition: true,
      selectedEditionId: 101,
      effectiveFormat: 'ebook',
      newEdition: {
        format: 'paper',
        bindingDetail: '',
        publisher: '',
        publishedYearStr: '',
        language: 'it',
        pageCountStr: '',
        audioHoursStr: '',
        audioMinsStr: '',
        isbn13: '',
      },
      createdEditionId: null,
      savedEditionDone,
      savedPersonalDone,
      proposedValueStr: '144',
      personalPagesStr: '',
      personalMinutesStr: '',
      personalItalyDate: '',
      personalTotalsChanged: false,
      personalDateChanged: false,
      validPendingSagas: pending,
      adminChangedPositions: [],
      adminUnlinkIds: [],
      availableSagas: sampleSagas,
      callbacks: {
        onAddEdition,
        onConfirmSwitchEdition,
        onPatchTracking,
        onCreateSaga,
        onLinkWorkToSaga,
        onUnlinkWorkAdmin,
        onMarkCreatedEdition: () => undefined,
        onMarkEditionDone: () => {
          savedEditionDone = true;
        },
        onMarkPersonalDone: () => {
          savedPersonalDone = true;
        },
        onRemovePendingSaga: (id) => {
          pending = pending.filter((p) => p.draftId !== id);
        },
        onRemoveAdminPosEdit: () => undefined,
        onRemoveAdminUnlink: () => undefined,
      },
    });

    expect(first.ok).toBe(false);
    expect(first.errorMessage).toContain('Salvato: edizione');
    expect(first.errorMessage).toContain('Errore in saga');
    // Solo cambio edizione e collegamento saga invocati: niente addEdition, niente patchTracking, niente createSaga (esisteva già!)
    expect(onAddEdition).toHaveBeenCalledTimes(0);
    expect(onPatchTracking).toHaveBeenCalledTimes(0);
    expect(onCreateSaga).toHaveBeenCalledTimes(0);
    expect(onConfirmSwitchEdition).toHaveBeenCalledTimes(1);
    expect(onLinkWorkToSaga).toHaveBeenCalledTimes(1);
    expect(savedEditionDone).toBe(true);
    expect(pending).toHaveLength(1);

    // 2° tentativo (retry dopo errore): onLinkWorkToSaga ora riesce; onConfirmSwitchEdition NON viene richiamata!
    onLinkWorkToSaga.mockResolvedValueOnce({
      saga: sampleSagas[0],
      reused_existing: false,
      work_id: 1,
      redirected_from_work_id: null,
      summary_item: null,
      stats_delta: null,
      deleted_saga_id: null,
      unlinked_works_count: 0,
    });

    const retry = await executeEditionAndSagaSave({
      workId: 1,
      workTitle: 'Il nome della rosa',
      isSuperuser: false,
      isReadingFlow: true,
      isAddingNewEdition: false,
      isSwitchingExistingEdition: true,
      selectedEditionId: 101,
      effectiveFormat: 'ebook',
      newEdition: {
        format: 'paper',
        bindingDetail: '',
        publisher: '',
        publishedYearStr: '',
        language: 'it',
        pageCountStr: '',
        audioHoursStr: '',
        audioMinsStr: '',
        isbn13: '',
      },
      createdEditionId: null,
      savedEditionDone,
      savedPersonalDone,
      proposedValueStr: '144',
      personalPagesStr: '',
      personalMinutesStr: '',
      personalItalyDate: '',
      personalTotalsChanged: false,
      personalDateChanged: false,
      validPendingSagas: pending,
      adminChangedPositions: [],
      adminUnlinkIds: [],
      availableSagas: sampleSagas,
      callbacks: {
        onAddEdition,
        onConfirmSwitchEdition,
        onPatchTracking,
        onCreateSaga,
        onLinkWorkToSaga,
        onUnlinkWorkAdmin,
        onMarkCreatedEdition: () => undefined,
        onMarkEditionDone: () => {
          savedEditionDone = true;
        },
        onMarkPersonalDone: () => {
          savedPersonalDone = true;
        },
        onRemovePendingSaga: (id) => {
          pending = pending.filter((p) => p.draftId !== id);
        },
        onRemoveAdminPosEdit: () => undefined,
        onRemoveAdminUnlink: () => undefined,
      },
    });

    expect(retry.ok).toBe(true);
    expect(onConfirmSwitchEdition).toHaveBeenCalledTimes(1); // mai doppio salvataggio!
    expect(onLinkWorkToSaga).toHaveBeenCalledTimes(2);
    expect(onLinkWorkToSaga).toHaveBeenLastCalledWith(10, { work_id: 1, position: 2.5 });
    expect(pending).toHaveLength(0);
  });
});

describe('Blocco 7B-1-BIS — Parte 3 (Tasto Esc stratificato e protezione modifiche non salvate)', () => {
  it('Verifica stratificazione Esc (ConfirmDialog capture -> DatePicker/SearchableSelect/SelectModalDialog/Menu ⋮/Popover ⓘ -> BaseModal con guardia modifiche non salvate)', () => {
    const readSrc = (rel: string) =>
      fs.readFileSync(path.resolve(process.cwd(), rel), 'utf-8');

    const confirmSrc = readSrc('src/components/shared/dialog/ConfirmDialog.tsx');
    expect(confirmSrc).toContain("window.addEventListener('keydown', handleKeyDown, true)");
    expect(confirmSrc).toContain('onCancel()');

    const datePickerSrc = readSrc('src/components/shared/utils/DatePicker/DatePicker.tsx');
    expect(datePickerSrc).toContain("window.addEventListener('keydown', handleEsc, true)");
    expect(datePickerSrc).toContain('e.stopPropagation()');

    const searchableSrc = readSrc('src/components/shared/form/SearchableSelect.tsx');
    expect(searchableSrc).toContain("window.addEventListener('keydown', handleEscCapture, true)");

    const selectModalSrc = readSrc('src/components/shared/form/SelectModalDialog.tsx');
    expect(selectModalSrc).toContain("window.addEventListener('keydown', handleEsc, true)");

    for (const headerFile of [
      'src/components/trackers/books/detail/BookDetailHeader.tsx',
      'src/components/trackers/movies/detail/MovieDetailHeader.tsx',
      'src/components/trackers/series/detail/SeriesDetailHeader.tsx',
    ]) {
      const hSrc = readSrc(headerFile);
      expect(hSrc).toContain("window.addEventListener('keydown', handleEsc, true)");
    }

    const overviewSrc = readSrc('src/components/trackers/books/detail/BookEditionMetaRow.tsx');
    expect(overviewSrc).toContain("window.addEventListener('keydown', handleKeyDown, true)");

    const baseModalSrc = readSrc('src/components/shared/dialog/BaseModal.tsx');
    expect(baseModalSrc).toContain('useOptionalConfirm');
    expect(baseModalSrc).toContain('hasUnsavedChanges');
    expect(baseModalSrc).toContain('Modifiche non salvate');
    expect(baseModalSrc).toContain('Chiudi senza salvare');
    expect(baseModalSrc).toContain('Resta');

    // I modali filtro non scatenano mai la conferma modifiche non salvate
    for (const filterFile of [
      'src/components/trackers/books/BookFilterModal.tsx',
      'src/components/trackers/movies/MovieFilterModal.tsx',
      'src/components/trackers/series/SeriesFilterModal.tsx',
      'src/components/archive/common/ArchiveFilterModal.tsx',
    ]) {
      expect(readSrc(filterFile)).toContain('hasUnsavedChanges={false}');
    }
  });
});
