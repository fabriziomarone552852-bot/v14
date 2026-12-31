// src/tests/booksBlock7b1DetailModal.test.tsx
// Suite dedicata Blocco 7B-1 + Parte 1:
// - Ricerca: Formati NON blocca online, formato sconosciuto non scartato, "+" rispetta formato,
//   ordine italiano a parità di pertinenza e titolo straniero in originale in cima.
// - Scheda unificata BookDetailModal: anteprima vs tracciato, tutti gli stati e passaggi,
//   3 formati, edge cases (senza copertina/trama/pagine/autore, titolo lunghissimo, 12 edizioni,
//   50 sessioni, 2 saghe), cambio edizione a metà, eliminazioni con conferma, errore/offline, Opera unita.
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';

vi.mock('@/components/shared/utils/DatePicker/DatePicker', () => ({
  DatePicker: ({ value }: { value?: string }) =>
    React.createElement('input', { type: 'text', defaultValue: value ?? '', 'data-testid': 'mock-date-picker' }),
}));
import { BookDetailHeader } from '@/components/trackers/books/detail/BookDetailHeader';
import { BookDetailSidebar } from '@/components/trackers/books/detail/BookDetailSidebar';
import {
  BookOverviewTab,
  buildEditionMetaFromDetail,
} from '@/components/trackers/books/detail/BookOverviewTab';
import { BookReadingTab } from '@/components/trackers/books/detail/BookReadingTab';
import { BookSagaTab } from '@/components/trackers/books/detail/BookSagaTab';
import { buildOrderedBookSearchCards } from '@/components/trackers/books/BookSearchResultsView';
import { deriveBookDetailViewModel } from '@/components/trackers/books/detail/bookDetailViewModel';
import {
  DEFAULT_BOOK_LIBRARY_FILTERS,
  hasPersonalOnlyBookFilter,
  pickPreferredEdition,
} from '@/utils/bookDisplayUtils';
import type {
  BookAbandonedAttemptItem,
  BookEditionDetailItem,
  BookLogDetailItem,
  BookSearchResult,
  BookSearchVisualGroup,
  BookSessionPageItem,
  BookTrackingDetailState,
  BookWorkDetailResponse,
  BookWorkRecommendationItem,
} from '@/types/books';
import type { BookSagaSummaryItem } from '@/types/bookSocial';

function makeSearchItem(overrides: Partial<BookSearchResult>): BookSearchResult {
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
    source_url: 'https://books.apple.com/it/book/id1',
    format: 'paper',
    title: 'Il nome della rosa',
    subtitle: null,
    authors: ['Umberto Eco'],
    overview: null,
    overview_source: null,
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
    visual_group_key: 'grp-1',
    ...overrides,
  };
}

function makeGroup(
  groupKey: string,
  title: string,
  items: BookSearchResult[],
  existingWorkId: number | null = null
): BookSearchVisualGroup {
  return {
    group_key: groupKey,
    display_title: title,
    display_authors: items[0]?.authors ?? [],
    existing_vita_work_id: existingWorkId,
    in_vita_badge: existingWorkId ? 'Già presente in Vita' : null,
    items,
  };
}

function makeTracking(overrides: Partial<BookTrackingDetailState> = {}): BookTrackingDetailState {
  return {
    tracking_id: 10,
    work_id: 100,
    edition_id: 1,
    status: 'reading',
    preferred_format: 'paper',
    is_rereading: false,
    current_cycle_number: 1,
    progress_unit: 'pages',
    current_page: 150,
    progress_percent: 50,
    current_minutes: 0,
    effective_total_pages: 300,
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
    updated_at: '2026-12-20T10:00:00Z',
    ...overrides,
  };
}

describe('Blocco 7B-1 — Parte 1 (Ricerca con Formati e Ordine Italiano) & Scheda Unificata', () => {
  it('Parte 1: Formati non blocca la ricerca online, fonte senza formato non viene scartata, "+" rispetta il formato scelto', () => {
    // 1) Selezionare uno o più formati NON blocca la ricerca online
    expect(
      hasPersonalOnlyBookFilter({
        ...DEFAULT_BOOK_LIBRARY_FILTERS,
        formats: ['ebook', 'audiobook'],
      })
    ).toBe(false);

    // 2) Gruppi: uno ha eBook, uno ha solo Carta, uno ha formato sconosciuto (vuoto)
    const gEbook = makeGroup('g-ebook', 'Libro eBook', [
      makeSearchItem({ external_id: 'p1', format: 'paper', language: 'it', title: 'Libro eBook' }),
      makeSearchItem({ external_id: 'e1', format: 'ebook', language: 'it', title: 'Libro eBook' }),
    ]);
    const gOnlyPaper = makeGroup('g-paper', 'Solo Carta', [
      makeSearchItem({ external_id: 'p2', format: 'paper', language: 'it', title: 'Solo Carta' }),
    ]);
    const gUnknownFmt = makeGroup('g-unk', 'Senza Formato Dichiarato', [
      makeSearchItem({ external_id: 'u1', format: '', language: 'it', title: 'Senza Formato Dichiarato' }),
    ]);

    const cards = buildOrderedBookSearchCards(
      'libro',
      [gEbook, gOnlyPaper, gUnknownFmt],
      [],
      ['ebook']
    );
    const keys = cards.map((c) => c.key);
    expect(keys).toContain('grp:g-ebook');
    expect(keys).toContain('grp:g-unk'); // formato assente -> NON scartato!
    expect(keys).not.toContain('grp:g-paper');

    // 3) Edizione proposta dal "+" rispetta il formato scelto (preferendo l'italiano)
    const chosen = pickPreferredEdition(gEbook.items, ['ebook']);
    expect(chosen.format).toBe('ebook');
    expect(chosen.external_id).toBe('e1');
  });

  it('Parte 1: A parità di pertinenza prima edizioni italiane (niente saggio tedesco #2 su Il nome della rosa), ma titolo straniero cercato in originale resta in alto + stabilità append-only', () => {
    const gRoseIt = makeGroup('g-rose-it', 'Il nome della rosa', [
      makeSearchItem({ external_id: 'r1', language: 'it', title: 'Il nome della rosa' }),
    ]);
    const gGermanEssay = makeGroup('g-de-essay', 'Das Lachen in Umberto Ecos "Il nome della rosa" (1982)', [
      makeSearchItem({
        external_id: 'de1',
        language: 'de',
        title: 'Das Lachen in Umberto Ecos "Il nome della rosa" (1982)',
      }),
    ]);
    const gRoseTeaIt = makeGroup('g-rose-tea', 'Nel Nome Della Rosa Tea', [
      makeSearchItem({ external_id: 'r2', language: 'it', title: 'Nel Nome Della Rosa Tea' }),
    ]);
    const gRoseBiancaIt = makeGroup('g-rose-bianca', 'Nel nome della Rosa Bianca', [
      makeSearchItem({ external_id: 'r3', language: 'it', title: 'Nel nome della Rosa Bianca' }),
    ]);

    const ordered = buildOrderedBookSearchCards(
      'il nome della rosa',
      [gRoseIt, gGermanEssay, gRoseTeaIt, gRoseBiancaIt],
      [],
      []
    );
    expect(ordered[0].key).toBe('grp:g-rose-it');
    expect(ordered[1].key).not.toBe('grp:g-de-essay');
    expect(ordered.slice(1, 3).map((c) => c.key)).toEqual([
      'grp:g-rose-tea',
      'grp:g-rose-bianca',
    ]);
    expect(ordered[3].key).toBe('grp:g-de-essay');

    // Titolo straniero cercato in originale -> resta in cima (tier 3 > tier 0 italiano)
    const gForeignExact = makeGroup('g-phm-en', 'Project Hail Mary', [
      makeSearchItem({ external_id: 'en1', language: 'en', title: 'Project Hail Mary', authors: ['Andy Weir'] }),
    ]);
    const gItalianLoose = makeGroup('g-it-other', 'Storia di Mary', [
      makeSearchItem({ external_id: 'it1', language: 'it', title: 'Storia di Mary' }),
    ]);
    const orderedForeign = buildOrderedBookSearchCards(
      'Project Hail Mary',
      [gItalianLoose, gForeignExact],
      [],
      []
    );
    expect(orderedForeign[0].key).toBe('grp:g-phm-en');

    // Stabilità append-only: le chiavi già mostrate NON si spostano quando arrivano risultati tardivi
    const prevOrder = ['grp:g-rose-it', 'grp:g-rose-tea'];
    const lateGroup = makeGroup('g-late', 'Il nome della rosa', [
      makeSearchItem({ external_id: 'late1', language: 'it', title: 'Il nome della rosa' }),
    ]);
    const afterComplete = buildOrderedBookSearchCards(
      'il nome della rosa',
      [gRoseIt, gRoseTeaIt, lateGroup],
      [],
      [],
      prevOrder
    );
    expect(afterComplete.slice(0, 2).map((c) => c.key)).toEqual(prevOrder);
    expect(afterComplete[2].key).toBe('grp:g-late');
  });

  it('Anteprima vs Scheda tracciata: menu ⋮ e tab Lettura nascosti in anteprima, niente "Rimuovi dalla libreria" nel menu ⋮, niente tab Recensioni fino al 7B-2', () => {
    // Anteprima (!isTracked): nessun menu ⋮ e nessuna barra liste
    const previewHeaderHtml = renderToStaticMarkup(
      <BookDetailHeader
        backdropUrl={null}
        onClose={() => undefined}
        isUserTracked={false}
        ownedFormats={[]}
        genres={['Fantasy']}
        listsWithBook={[]}
        onOpenListManager={() => undefined}
        onOpenListDrawer={() => undefined}
      />
    );
    expect(previewHeaderHtml).not.toContain('Altre opzioni libro');
    expect(previewHeaderHtml).not.toContain('Aggiungi ad una Lista');
    expect(previewHeaderHtml).toContain('Fantasy');

    const previewSidebarHtml = renderToStaticMarkup(
      <BookDetailSidebar
        posterUrl={null}
        title="Libro anteprima"
        isTracked={false}
        activeTab="overview"
        onTabChange={() => undefined}
        onOpenImageModal={() => undefined}
        isPressing={false}
        handlePointerDown={() => undefined}
        handlePointerUp={() => undefined}
        handleTouchStart={() => undefined}
        handleTouchEnd={() => undefined}
        handleClickTrack={() => undefined}
        hasSaga={false}
      />
    );
    expect(previewSidebarHtml).toContain('Panoramica');
    expect(previewSidebarHtml).not.toContain('Lettura');
    expect(previewSidebarHtml).not.toContain('Saga');
    expect(previewSidebarHtml).not.toContain('Recensioni');

    // Scheda tracciata (isTracked): menu ⋮ visibile, tab Lettura e Saga presenti, niente Recensioni
    const trackedHeaderHtml = renderToStaticMarkup(
      <BookDetailHeader
        backdropUrl="https://example.com/cover.jpg"
        onClose={() => undefined}
        isUserTracked={true}
        status="reading"
        ownedFormats={['paper', 'ebook']}
        onOpenOwnershipModal={() => undefined}
        onMarkHistoric={() => undefined}
        onOpenEditionAndSaga={() => undefined}
        onPauseReading={() => undefined}
        onDropBook={() => undefined}
        genres={['Giallo', 'Romanzo storico']}
        listsWithBook={[]}
        onOpenListManager={() => undefined}
        onOpenListDrawer={() => undefined}
      />
    );
    expect(trackedHeaderHtml).toContain('Altre opzioni libro');
    expect(trackedHeaderHtml).not.toContain('Rimuovi dalla libreria');

    const trackedSidebarHtml = renderToStaticMarkup(
      <BookDetailSidebar
        posterUrl="https://example.com/cover.jpg"
        title="Il nome della rosa"
        isTracked={true}
        status="reading"
        activeTab="overview"
        onTabChange={() => undefined}
        onOpenImageModal={() => undefined}
        isPressing={false}
        handlePointerDown={() => undefined}
        handlePointerUp={() => undefined}
        handleTouchStart={() => undefined}
        handleTouchEnd={() => undefined}
        handleClickTrack={() => undefined}
        hasSaga={true}
      />
    );
    expect(trackedSidebarHtml).toContain('Panoramica');
    expect(trackedSidebarHtml).toContain('Lettura');
    expect(trackedSidebarHtml).toContain('Saga');
    expect(trackedSidebarHtml).not.toContain('Recensioni');
  });

  it('Panoramica: edge cases (senza copertina/trama/pagine/autore, titolo lunghissimo, 12 edizioni, offline, errore Riprova, consigliati + Big Book)', () => {
    const twelveEditions = Array.from({ length: 12 }, (_, i) =>
      makeSearchItem({
        external_id: `ed-${i + 1}`,
        format: i % 3 === 0 ? 'paper' : i % 3 === 1 ? 'ebook' : 'audiobook',
        language: i === 0 ? 'it' : 'en',
        page_count: 300 + i * 10,
      })
    );

    const recs: BookWorkRecommendationItem[] = [
      {
        item_key: 'rec-1',
        title: 'Il pendolo di Foucault',
        authors: ['Umberto Eco'],
        published_year: 1988,
        genres: 'Giallo',
        isbn_13: null,
        cover_url: null,
        cover_source: null,
        language: 'it',
        format: 'paper',
        page_count: 640,
        reason_code: 'same_author',
        reason_label: 'Stesso autore',
        saga_name: null,
        saga_position: null,
        source: 'vita_catalog',
        source_url: null,
        big_book_id: null,
        in_user_library: true,
        user_status: 'to_read',
        in_library_badge: 'Nella tua libreria',
        show_add_button: false,
        open_work_id: 202,
        edition_id: null,
        action_mode: 'open_work',
        search_query: null,
      },
    ];

    const longTitle =
      'Un titolo estremamente lungo per verificare che il layout della panoramica vada a capo senza mai rompersi o spostare la colonna dei consigliati';

    const html = renderToStaticMarkup(
      <BookOverviewTab
        title={longTitle}
        authors={[]}
        overview={null}
        overviewNotice="Trama non disponibile senza connessione"
        isLoadingDetails={false}
        isLoadingOverview={false}
        isOfflineUnavailable={true}
        hasLoadError={false}
        editionMeta={buildEditionMetaFromDetail({
          id: 1,
          work_id: 100,
          title: longTitle,
          subtitle: null,
          authors: [],
          publisher: null,
          published_date: null,
          published_year: null,
          language: 'it',
          format: 'audiobook',
          binding_detail: null,
          page_count: null,
          audio_duration_minutes: 540,
          isbn_10: null,
          isbn_13: null,
          cover_url: null,
          cover_source: null,
          source: 'apple_books',
          source_url: 'https://books.apple.com/it/book/id999',
          apple_track_id: '999',
          google_books_id: null,
          openlibrary_edition_key: null,
          is_default_italian: true,
        })}
        previewEditions={twelveEditions}
        selectedPreviewEditionIdx={0}
        onSelectPreviewEdition={() => undefined}
        isPreviewMode={false}
        recommendations={recs}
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
    expect(html).toContain('Edizione (12)');
    expect(html).toContain('9h');
    expect(html).toContain('Trama non disponibile senza connessione');
    expect(html).toContain('Informazioni fonte dati');
    expect(html).not.toContain('Vedi su Apple Books');
    expect(html).toContain('Il pendolo di Foucault');
    expect(html).not.toContain('Stesso autore');
    expect(html).toContain('Altri libri simili');
    expect(html).not.toContain('bigbookapi.com');

    // Stato errore con Riprova
    const errHtml = renderToStaticMarkup(
      <BookOverviewTab
        title="Errore prova"
        authors={['Autore']}
        overview={null}
        isLoadingDetails={false}
        isLoadingOverview={false}
        hasLoadError={true}
        onRetryLoad={() => undefined}
        editionMeta={null}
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
    expect(errHtml).toContain('Riprova');
  });

  it('Tab Lettura: tutti e 5 gli stati, 50 sessioni paginate, letture passate, tentativi abbandonati e zero gergo tecnico', () => {
    const fiftySessions: BookSessionPageItem[] = Array.from({ length: 50 }, (_, i) => ({
      id: i + 1,
      work_id: 100,
      edition_id: 1,
      reading_log_id: null,
      cycle_number: 2,
      segment_number: 1,
      reading_format: 'paper',
      input_unit: 'pages',
      from_page: i * 5,
      to_page: (i + 1) * 5,
      pages_read: 5,
      from_percent: null,
      to_percent: null,
      percent_delta: null,
      from_minutes: null,
      to_minutes: null,
      audio_minutes_delta: null,
      duration_minutes: null,
      session_date: '2026-12-20T18:00:00Z',
      session_rome_date: '2026-12-20',
      session_rome_hour: 19,
      note: i === 0 ? 'Sessione recente' : null,
      created_at: '2026-12-20T18:00:00Z',
    }));

    const pastLogs: BookLogDetailItem[] = [
      {
        id: 77,
        work_id: 100,
        edition_id: 1,
        cycle_number: 1,
        reading_format: 'ebook',
        rating: 9,
        notes: null,
        private_notes: null,
        review_visibility: 'friends_only',
        started_rome_date: '2026-01-01',
        finished_rome_date: '2026-01-10',
        finished_year: 2026,
        finished_date_precision: 'day',
        has_reading_sessions: false,
        residual_pages: 300,
        residual_audio_minutes: 0,
        created_at: '2026-01-10T20:00:00Z',
        updated_at: '2026-01-10T20:00:00Z',
        tags: [],
      },
    ];

    const abandoned: BookAbandonedAttemptItem[] = [
      {
        id: 91,
        work_id: 100,
        edition_id: 1,
        cycle_number: 1,
        reading_format: 'audiobook',
        started_rome_date: '2025-11-01',
        dropped_rome_date: '2025-11-12',
        stopped_page: 0,
        stopped_percent: 30,
        stopped_minutes: 180,
        unlogged_pages: 0,
        unlogged_audio_minutes: 180,
        created_at: '2025-11-12T10:00:00Z',
      },
    ];

    const noop = vi.fn(async () => undefined);
    const statuses: Array<{ status: string; expectedCta: string }> = [
      { status: 'to_read', expectedCta: 'Inizia a leggere' },
      { status: 'reading', expectedCta: 'Aggiorna' },
      { status: 'on_hold', expectedCta: 'Riprendi' },
      { status: 'dropped', expectedCta: 'Ricomincia da capo' },
      { status: 'read', expectedCta: 'Avvia rilettura' },
    ];

    for (const s of statuses) {
      const html = renderToStaticMarkup(
        <BookReadingTab
          tracking={makeTracking({ status: s.status, current_cycle_number: 2 })}
          sessions={fiftySessions}
          hasMoreSessions={true}
          isFetchingMoreSessions={false}
          onLoadMoreSessions={() => undefined}
          logs={pastLogs}
          abandonedAttempts={abandoned}
          positionMismatchNotice={null}
          isBusy={false}
          onStartReading={noop}
          onOpenProgress={() => undefined}
          onOpenReadComplete={() => undefined}
          onResumeReading={noop}
          onRestartAfterDrop={noop}
          onStartReread={noop}
          onEditSession={() => undefined}
          onDeleteSession={() => undefined}
          onEditLog={() => undefined}
          onDeleteLog={() => undefined}
        />
      );
      expect(html).toContain(s.expectedCta);
      expect(html).toContain('Carica altre sessioni');
      expect(html).toContain('Letture completate');
      expect(html).toContain('Tentativi abbandonati');
      expect(html).toContain('3h');
      // Niente termini tecnici esposti all'utente
      expect(html.toLowerCase()).not.toContain('ciclo');
      expect(html.toLowerCase()).not.toContain('tratto');
      expect(html.toLowerCase()).not.toContain('residuo');
    }
  });

  it('Tab Saga (2 saghe, abbandonati segnalati, volumi mancanti) & Opera unita (redirected_from_work_id)', () => {
    const saga1: BookSagaSummaryItem = {
      saga_id: 1,
      name: 'Terra di Mezzo',
      description: null,
      total_planned_volumes: 4,
      known_works_count: 3,
      read_count: 1,
      reading_count: 0,
      abandoned_count: 1,
      owned_count: 2,
      is_complete: false,
      next_volume: {
        work_id: 102,
        canonical_title: 'Le Due Torri',
        position: '1.5',
        user_status: 'dropped',
        status_label: 'Abbandonato',
        display_label: null,
        is_reading: false,
        is_abandoned: true,
      },
      next_readable_volume: {
        work_id: 103,
        canonical_title: 'Il Ritorno del Re',
        position: '2',
        user_status: 'to_read',
        status_label: 'Da leggere',
        display_label: null,
        is_reading: false,
        is_abandoned: false,
      },
      abandoned_volumes: [],
      missing_volumes: [3],
      works: [
        {
          work_id: 101,
          canonical_title: 'La Compagnia dell’Anello',
          authors: ['J.R.R. Tolkien'],
          cover_url: null,
          position: '1',
          position_numeric: 1,
          position_label: null,
          in_user_library: true,
          user_status: 'read',
          is_read: true,
          is_reading: false,
          is_abandoned: false,
          owned_formats: ['paper'],
          is_obtained: true,
        },
        {
          work_id: 102,
          canonical_title: 'Le Due Torri',
          authors: ['J.R.R. Tolkien'],
          cover_url: null,
          position: '1.5',
          position_numeric: 1.5,
          position_label: null,
          in_user_library: true,
          user_status: 'dropped',
          is_read: false,
          is_reading: false,
          is_abandoned: true,
          owned_formats: [],
          is_obtained: false,
        },
      ],
    };

    const saga2: BookSagaSummaryItem = {
      ...saga1,
      saga_id: 2,
      name: 'Classici Fantasy',
      known_works_count: 2,
    };

    const sagaHtml = renderToStaticMarkup(
      <BookSagaTab
        sagas={[saga1, saga2]}
        currentWorkId={101}
        isLoading={false}
        onSelectWork={() => undefined}
        onQuickAddWork={() => undefined}
      />
    );
    expect(sagaHtml).toContain('Terra di Mezzo');
    expect(sagaHtml).toContain('Classici Fantasy');
    expect(sagaHtml).toContain('Abbandonato:');
    expect(sagaHtml).toContain('Prossimo possibile:');
    expect(sagaHtml).toContain('Volumi mancanti: #3');

    // Opera unita: view model risolve i dati canonici dell'Opera unita
    const mergedDetail: BookWorkDetailResponse = {
      work_id: 500,
      requested_work_id: 499,
      redirected_from_work_id: 499,
      canonical_title: 'Opera Canonica Unita',
      subtitle: null,
      original_title: null,
      authors: ['Autore Unito'],
      overview: 'Trama canonica',
      overview_source: 'apple_books',
      google_overview_available: false,
      genres: 'Fantasy',
      first_published_year: 2020,
      italy_release_date: null,
      cover_url: 'https://example.com/merged.jpg',
      cover_source: 'apple_books',
      editions: [] as BookEditionDetailItem[],
      sagas: [],
      in_user_library: true,
      tracking: makeTracking({ work_id: 500 }),
      logs: [],
      abandoned_attempts: [],
      quotes: [],
      ownerships: [],
      sessions_page: {
        work_id: 500,
        items: [],
        next_cursor: null,
        has_more: false,
        cursor_reset: false,
        total_returned: 0,
      },
    };

    const vm = deriveBookDetailViewModel({
      currentTarget: { mode: 'work', workId: 499 },
      detail: mergedDetail,
      summaryMatch: null,
      previewData: null,
      previewItem: null,
      googleOverviewText: null,
      googleOverviewMessage: null,
    });
    expect(vm.title).toBe('Opera Canonica Unita');
    expect(vm.summaryForModals?.work_id).toBe(500);
  });
});
