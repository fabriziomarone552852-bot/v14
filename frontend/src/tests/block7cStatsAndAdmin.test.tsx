// src/tests/block7cStatsAndAdmin.test.tsx
// Test unitari Blocco 7C / 7C-BIS:
// - Statistiche 5 schede allineate 1:1 a Serie TV e Film (zero icone "i", zero falsi 0, zero calcoli client).
// - Obiettivi predefiniti 24 libri / 7.200 pagine + toggle barra solo numeri assoluti.
// - Streak in corso == record nasconde la nota; nessuna serie in corso -> "Nessuna serie in corso".
// - Permessi UI Admin: "Correggi dati" visibile nel menu ⋮ SOLO per SuperUser.
import React from 'react';
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BookGeneralStatsView } from '@/components/trackers/books/stats/BookGeneralStatsView';
import { BookRatingsStatsView } from '@/components/trackers/books/stats/BookRatingsStatsView';
import { BookHabitsStatsView } from '@/components/trackers/books/stats/BookHabitsStatsView';
import { BookAuthorsSagasStatsView } from '@/components/trackers/books/stats/BookAuthorsSagasStatsView';
import { BookRereadStatsView } from '@/components/trackers/books/stats/BookRereadStatsView';
import { bookKeys } from '@/hooks/queries/bookKeys';
import { formatBookGoalHeader } from '@/utils/bookDisplayUtils';
import { formatCompactCount, formatItalianFullInt } from '@/utils/numberFormatUtils';
import type { BookAuthorsSagasStatsResponse, BookFullStatsResponse } from '@/types/bookStats';

function makeFullStats(overrides: Partial<BookFullStatsResponse> = {}): BookFullStatsResponse {
  return {
    is_period_filtered: false,
    filter_start_date: null,
    filter_end_date: null,
    total_books_read: 5,
    distinct_works_read: 4,
    new_reads_count: 4,
    rereads_count: 1,
    books_without_month_count: 0,
    books_year_only_count: 0,
    books_unknown_date_count: 0,
    books_without_page_total_count: 0,
    total_pages_read: 1450,
    total_audio_minutes: 180,
    avg_pages_per_book: 340,
    avg_pages_per_day: 42.5,
    daily_pages_average: {
      avg_pages_per_day: 42.5,
      included_pages: 1450,
      distinct_active_days: 34,
      excluded_residual_pages_no_start_date: 0,
      has_sufficient_data: true,
    },
    reading_speed_30d: {
      pages_per_day: 25.5,
      pages_in_window: 765,
      window_days: 30,
      is_clamped_since_first_read: false,
    },
    watchlist_forecast: {
      estimated_date: '2027-06-15',
      remaining_pages: 1200,
      daily_pace: 25.5,
    },
    binge_record: {
      max_pages: 185,
      best_day: '2027-01-01',
    },
    recent_windows: {
      books_last_30_days: 2,
      pages_last_30_days: 765,
      books_last_365_days: 5,
      pages_last_365_days: 1450,
    },
    graveyard: {
      abandoned: [{ work_id: 10, title: 'Libro Abbandonato', date: '2026-12-20' }],
      on_hold: [{ work_id: 11, title: 'Libro In Pausa', date: '2026-12-28' }],
    },
    reading_streak_days: 7,
    best_streak_days: 21,
    completion_rate: {
      percentage: 75,
      read: 4,
      reading: 1,
      to_read: 1,
      on_hold: 1,
      dropped: 1,
      total_tracked: 8,
    },
    status_breakdown: { to_read: 1, reading: 1, read: 4, on_hold: 1, dropped: 1 },
    recent_7_days: [
      { label: 'Oggi', pages: 40, audio_minutes: 30 },
      { label: 'Ieri', pages: 25, audio_minutes: 0 },
      { label: 'Giovedì', pages: 0, audio_minutes: 60 },
      { label: 'Mercoledì', pages: 15, audio_minutes: 0 },
      { label: 'Martedì', pages: 50, audio_minutes: 0 },
      { label: 'Lunedì', pages: 20, audio_minutes: 0 },
      { label: 'Domenica', pages: 0, audio_minutes: 0 },
    ],
    time_is_audiobook_only: true,
    monthly_trend: [
      { period: '2027-01', books: 2, new_reads: 1, rereads: 1, pages: 765, audio_minutes: 180 },
    ],
    time_trend: {
      '2027': [
        { period: 'Gen', pages: 765, books: 2, audio_minutes: 180 },
        { period: 'Feb', pages: 0, books: 0, audio_minutes: 0 },
      ],
    },
    format_distribution: [
      { key: 'paper', label: 'Carta', count: 3, percentage: 60 },
      { key: 'audiobook', label: 'Audiolibro', count: 2, percentage: 40 },
    ],
    genres_distribution: [
      { key: 'Fantasy', label: 'Fantasy', count: 4, percentage: 50 },
      { key: 'Fantascienza', label: 'Fantascienza', count: 3, percentage: 37.5 },
    ],
    genres_completed_distribution: [
      { key: 'Fantasy', label: 'Fantasy', count: 2, percentage: 50 },
    ],
    ratings: {
      average: 4.3,
      rated_count: 4,
      unrated_count: 1,
      distribution: [
        { rating: 4.0, count: 2 },
        { rating: 4.5, count: 2 },
      ],
      by_genre: [{ genre: 'Fantasy', average_rating: 4.6, count: 3 }],
      top_rated_books: [
        {
          work_id: 1,
          title: 'Il Signore degli Anelli',
          authors: ['J. R. R. Tolkien'],
          cover_url: null,
          pages: 1221,
          rating: 10,
          stars: 5.0,
        },
      ],
    },
    reread: {
      total_new_reads: 4,
      total_rereads: 1,
      most_reread: [
        { work_id: 1, title: 'Lo Hobbit', reads_count: 3, rereads_count: 2, average_stars: 4.5 },
      ],
      guilty_pleasures: [
        { work_id: 2, title: 'Guilty Book', reads_count: 2, average_stars: 2.5 },
      ],
    },
    goal: {
      year: 2027,
      mode: 'both',
      books_target: 24,
      books_current: 5,
      books_percentage: 20.8,
      books_remaining: 19,
      books_exceeded_by: 0,
      pages_target: 7200,
      pages_current: 1450,
      pages_percentage: 20.1,
      pages_remaining: 5750,
      pages_exceeded_by: 0,
      is_configured: true,
      status: 'in_progress',
    },
    ...overrides,
  };
}

function renderWithQuery(node: React.ReactElement): string {
  const qc = new QueryClient();
  return renderToStaticMarkup(<QueryClientProvider client={qc}>{node}</QueryClientProvider>);
}

describe('Blocco 7C-BIS — Obiettivi 24/7200, Statistiche allineate a Serie TV e Permessi Admin', () => {
  it('Obiettivi predefiniti 24/7200 e barra in soli numeri assoluti (libri <-> pagine, mai %)', () => {
    const defBooks = formatBookGoalHeader(undefined, 'books');
    const defPages = formatBookGoalHeader(undefined, 'pages');
    expect(defBooks.label).toBe('Obiettivo Annuale di Libri');
    expect(defBooks.displayText).toBe('0 / 24 libri');
    expect(defPages.label).toBe('Obiettivo Annuale di Pagine');
    expect(defPages.displayText).toBe('0 / 7.200 pagine');

    const stats = makeFullStats();
    expect(formatBookGoalHeader(stats.goal, 'books').displayText).toBe('5 / 24 libri');
    expect(formatBookGoalHeader(stats.goal, 'pages').displayText).toBe('1.450 / 7.200 pagine');

    // Regola 7C-TER numeri grandi >= 10.000 (arrotondamento SEMPRE per difetto, virgola, max 1 decimale)
    expect(formatCompactCount(9999)).toBe('9.999');
    expect(formatCompactCount(10000)).toBe('10K');
    expect(formatCompactCount(10099)).toBe('10K');
    expect(formatCompactCount(10250)).toBe('10,2K');
    expect(formatCompactCount(10299)).toBe('10,2K');
    expect(formatCompactCount(125000)).toBe('125K');
    expect(formatItalianFullInt(10250)).toBe('10.250');

    const bigGoalHeader = formatBookGoalHeader(
      { ...stats.goal, pages_current: 10250, pages_target: 12000 },
      'pages'
    );
    expect(bigGoalHeader.displayText).toBe('10,2K / 12K pagine');
    expect(bigGoalHeader.tooltipText).toBe('10.250 / 12.000 pagine');
  });

  it('Generale, Voti, Abitudini, Autori e saghe e Rilettura rispecchiano Serie TV/Film senza icone info', () => {
    const stats = makeFullStats();

    const generalHtml = renderToStaticMarkup(<BookGeneralStatsView stats={stats} />);
    expect(generalHtml).toContain('Velocità di lettura');
    expect(generalHtml).toContain('25,5 pagine / giorno');
    expect(generalHtml).toContain('MEDIA DEGLI ULTIMI 30 GIORNI');
    expect(generalHtml).toContain('Completamento');
    expect(generalHtml).toContain('Proiezioni Future');
    expect(generalHtml).toContain('Binge record');
    expect(generalHtml).toContain('185 PAG.');
    expect(generalHtml).toContain('Negli ultimi 30 giorni');
    expect(generalHtml).toContain('Negli ultimi 365 giorni');
    expect(generalHtml).toContain('Il Cimitero dei Libri');
    expect(generalHtml).toContain('Abbandonati');
    expect(generalHtml).toContain('In pausa');
    expect(generalHtml).toContain('Libro Abbandonato');
    expect(generalHtml).not.toContain('Autori Più Letti');
    expect(generalHtml).not.toContain('Lingue Lette');

    // Con filtro periodo: velocità mostra "MEDIA DEL PERIODO" e streak mostra "MIGLIORE NEL PERIODO" senza "In corso"
    const periodStats = makeFullStats({
      is_period_filtered: true,
      reading_speed_30d: {
        pages_per_day: 12.4,
        pages_in_window: 372,
        window_days: 30,
        is_clamped_since_first_read: false,
        is_period_average: true,
      },
      best_streak_days: 4,
      reading_streak_days: 7,
    });
    const periodGenHtml = renderToStaticMarkup(<BookGeneralStatsView stats={periodStats} />);
    expect(periodGenHtml).toContain('12,4 pagine / giorno');
    expect(periodGenHtml).toContain('MEDIA DEL PERIODO');
    const periodHabHtml = renderWithQuery(<BookHabitsStatsView stats={periodStats} />);
    expect(periodHabHtml).toContain('4 giorni');
    expect(periodHabHtml).toContain('MIGLIORE NEL PERIODO');
    expect(periodHabHtml).not.toContain('In corso:');

    const ratingsHtml = renderToStaticMarkup(<BookRatingsStatsView stats={stats} />);
    expect(ratingsHtml).not.toContain('LETTURE VOTATE');
    expect(ratingsHtml).not.toContain('Libro Più Votato');
    expect(ratingsHtml).toContain('Il Profilo del Critico');
    expect(ratingsHtml).toContain('Hall of Fame (Top 10)');
    expect(ratingsHtml).toContain('Top 5 Generi (Per Voto Medio)');
    expect(ratingsHtml).toContain('4.6 ★');

    const habitsHtml = renderWithQuery(<BookHabitsStatsView stats={stats} />);
    expect(habitsHtml).toContain('Ultimi 7 Giorni');
    expect(habitsHtml).toContain('Pagine');
    expect(habitsHtml).toContain('Ascolto');
    expect(habitsHtml).toContain('Andamento Mensile 2027');
    expect(habitsHtml).toContain('Obiettivo annuale: 5 / 24 libri · 1.450 / 7.200 pagine');
    expect(habitsHtml).not.toContain('Obiettivo pagine annuale');
    expect(habitsHtml).not.toContain('Obiettivo libri annuale');
    expect(habitsHtml).toContain('I Tuoi Generi Preferiti (Top 5)');
    expect(habitsHtml).toContain('Giorni consecutivi');
    expect(habitsHtml).toContain('Record: 21 giorni');
    expect(habitsHtml).toContain('In corso: 7 giorni');
    expect(habitsHtml).toContain('Media pagine per libro');
    expect(habitsHtml).toContain('340 pagine');
    expect(habitsHtml).toContain('Top Formato');

    // Streak in corso == record -> la nota "In corso" scompare!
    const equalStreakHtml = renderWithQuery(
      <BookHabitsStatsView stats={makeFullStats({ reading_streak_days: 15, best_streak_days: 15 })} />
    );
    expect(equalStreakHtml).toContain('Record: 15 giorni');
    expect(equalStreakHtml).not.toContain('In corso:');
    expect(equalStreakHtml).not.toContain('Nessuna serie in corso');

    // Nuova scheda "Autori e saghe"
    const qcAuthors = new QueryClient();
    const authorsPayload: BookAuthorsSagasStatsResponse = {
      is_period_filtered: false,
      filter_start_date: null,
      filter_end_date: null,
      total_distinct_books_read: 4,
      authors: [
        {
          author_key: 'j r r tolkien',
          display_name: 'J. R. R. Tolkien',
          photo_url: null,
          books_count: 2,
          percentage: 50,
          last_read_date: '2026-05-01',
          context_work_id: 1,
        },
      ],
      in_progress_sagas: [
        {
          saga_id: 10,
          name: 'Terra di Mezzo',
          cover_url: null,
          read_volumes: 1,
          total_volumes: 3,
          total_reliable: true,
          percentage: 33.3,
          is_completed: false,
          next_volume_title: 'Le due torri',
          next_volume_position: '2',
          last_read_work_id: 1,
          last_read_date: '2026-05-01',
        },
        {
          saga_id: 11,
          name: 'Collana Senza Totale',
          cover_url: null,
          read_volumes: 3,
          total_volumes: null,
          total_reliable: false,
          percentage: null,
          is_completed: false,
          next_volume_title: null,
          next_volume_position: null,
          last_read_work_id: 2,
          last_read_date: '2026-04-01',
        },
      ],
      completed_sagas: [],
    };
    qcAuthors.setQueryData(bookKeys.authorsSagasStats(null, null), authorsPayload);
    const authorsHtml = renderToStaticMarkup(
      <QueryClientProvider client={qcAuthors}>
        <BookAuthorsSagasStatsView
          periodRange={{ preset: 'all', startDate: null, endDate: null }}
          isPeriodFiltered={false}
        />
      </QueryClientProvider>
    );
    expect(authorsHtml).toContain('I tuoi autori');
    expect(authorsHtml).toContain('J. R. R. Tolkien');
    expect(authorsHtml).toContain('2 libri');
    expect(authorsHtml).toContain('50%');
    expect(authorsHtml).toContain('Le tue saghe');
    expect(authorsHtml).toContain('Terra di Mezzo');
    expect(authorsHtml).toContain('1 / 3 volumi');
    expect(authorsHtml).toContain('Le due torri');
    expect(authorsHtml).toContain('Collana Senza Totale');
    expect(authorsHtml).toContain('3 letti');

    const rereadHtml = renderToStaticMarkup(<BookRereadStatsView stats={stats} />);
    expect(rereadHtml).toContain('Comfort Zone');
    expect(rereadHtml).toContain('Lo Hobbit');
    expect(rereadHtml).toContain('Il Test del Tempo');
    expect(rereadHtml).toContain('Guilty Book');
    expect(rereadHtml).toContain('Esplorazione vs Nostalgia');
    expect(rereadHtml).toContain('Nuove letture');
    expect(rereadHtml).toContain('Riletture');
  });

  it('Stato vuoto onesto: nessun dato mostra "—", nessuna data inventata, singolare/plurale', () => {
    const emptyStats = makeFullStats({
      total_books_read: 0,
      new_reads_count: 0,
      rereads_count: 0,
      avg_pages_per_book: null,
      reading_speed_30d: { pages_per_day: null, pages_in_window: 0, window_days: 30, is_clamped_since_first_read: false },
      watchlist_forecast: { estimated_date: null, remaining_pages: 0, daily_pace: null },
      binge_record: { max_pages: 0, best_day: null },
      graveyard: { abandoned: [], on_hold: [] },
      reading_streak_days: 0,
      best_streak_days: 1,
      format_distribution: [],
      genres_distribution: [],
      genres_completed_distribution: [],
      ratings: { average: null, rated_count: 0, unrated_count: 0, distribution: [], by_genre: [], top_rated_books: [] },
      reread: { total_new_reads: 0, total_rereads: 0, most_reread: [], guilty_pleasures: [] },
    });

    const genHtml = renderToStaticMarkup(<BookGeneralStatsView stats={emptyStats} />);
    expect(genHtml).toContain('—');
    expect(genHtml).toContain('Nessun libro abbandonato. Sei un vero completista!');

    const habHtml = renderWithQuery(<BookHabitsStatsView stats={emptyStats} />);
    expect(habHtml).toContain('Record: 1 giorno');
    expect(habHtml).toContain('Nessuna serie in corso');

    const rereadHtml = renderToStaticMarkup(<BookRereadStatsView stats={emptyStats} />);
    expect(rereadHtml).toContain('Nessun guilty pleasure trovato.');
  });

  it('Menu ⋮ della scheda Libro: voce "Correggi dati" protetta per soli SuperUser e zero icone info in stats', async () => {
    const fs = await import('node:fs');
    const path = await import('node:path');
    const modalSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/components/trackers/books/detail/BookDetailModal.tsx'),
      'utf-8'
    );
    const headerSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/components/trackers/books/detail/BookDetailHeader.tsx'),
      'utf-8'
    );
    expect(modalSrc).toContain('isSuperUser && logic.canonicalWorkId ? () => setIsAdminEditOpen(true) : undefined');
    expect(headerSrc).toContain('{onOpenAdminEdit && (');
    expect(headerSrc).toContain('Correggi dati');
    expect(
      fs.existsSync(path.resolve(process.cwd(), 'src/components/trackers/books/stats/BookStatsInfoHint.tsx'))
    ).toBe(false);
    expect(
      fs.existsSync(path.resolve(process.cwd(), 'src/components/trackers/books/stats/BookHabitsGoalCards.tsx'))
    ).toBe(false);
  });
});
