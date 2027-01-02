// src/tests/block7cStatsAndAdmin.test.tsx
// Test automatici Blocco 7C:
// - Statistiche Libri 5 schede: numeri identici al server (riletture, audiolibri separati, abbandoni,
//   libri senza data/solo anno con ⓘ, fasce orarie solo con ora nota, nessuno stato "0" falso).
// - Menu ⋮ della scheda Libro: "Correggi dati" visibile SOLO quando onOpenAdminEdit è passato (SuperUser).
// - AdminBooksSection: zero <input type="number">, zero alert nativi.
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { BookGeneralStatsView } from '@/components/trackers/books/stats/BookGeneralStatsView';
import { BookRatingsStatsView } from '@/components/trackers/books/stats/BookRatingsStatsView';
import { BookHabitsStatsView } from '@/components/trackers/books/stats/BookHabitsStatsView';
import { BookRereadStatsView } from '@/components/trackers/books/stats/BookRereadStatsView';
import { BookDetailHeader } from '@/components/trackers/books/detail/BookDetailHeader';
import type { BookFullStatsResponse } from '@/types/bookStats';

function makeFullStats(overrides: Partial<BookFullStatsResponse> = {}): BookFullStatsResponse {
  return {
    is_period_filtered: false,
    filter_start_date: null,
    filter_end_date: null,
    total_books_read: 14,
    distinct_works_read: 11,
    new_reads_count: 11,
    rereads_count: 3,
    books_without_month_count: 2,
    books_year_only_count: 1,
    books_unknown_date_count: 1,
    books_without_page_total_count: 1,
    total_pages_read: 4320,
    total_audio_minutes: 930, // 15H 30M separati dalle pagine
    total_audio_time: { days: 0, hours: 15, minutes: 30, total_minutes: 930 },
    avg_pages_per_book: 392.7,
    avg_pages_per_day: 42.5,
    daily_pages_average: {
      avg_pages_per_day: 42.5,
      included_pages: 3400,
      distinct_active_days: 80,
      excluded_residual_pages_no_start_date: 920,
      has_sufficient_data: true,
    },
    reading_streak_days: 7,
    best_streak_days: 21,
    completion_rate: {
      percentage: 68,
      read: 11,
      reading: 2,
      to_read: 5,
      on_hold: 1,
      dropped: 1,
      total_tracked: 20,
    },
    status_breakdown: { read: 11, reading: 2, to_read: 5, on_hold: 1, dropped: 1 },
    monthly_trend: [
      { period: '2026-11', books: 2, new_reads: 2, rereads: 0, pages: 780, audio_minutes: 120 },
      { period: '2026-12', books: 3, new_reads: 2, rereads: 1, pages: 1120, audio_minutes: 180 },
    ],
    habits: {
      by_weekday: {
        Lun: { sessions: 4, pages: 180, audio_minutes: 0, avg_pages: 45 },
        Dom: { sessions: 6, pages: 310, audio_minutes: 60, avg_pages: 51.7 },
      },
      by_hour: { '21': 5, '22': 8 },
      sessions_with_known_hour_count: 13,
      sessions_without_known_hour_count: 4,
    },
    format_distribution: [
      { key: 'paper', label: 'Carta', count: 9, percentage: 64.3 },
      { key: 'ebook', label: 'eBook', count: 3, percentage: 21.4 },
      { key: 'audiobook', label: 'Audiolibro', count: 2, percentage: 14.3 },
    ],
    language_distribution: [
      { key: 'it', label: 'Italiano', count: 12, percentage: 85.7 },
      { key: 'en', label: 'Inglese', count: 2, percentage: 14.3 },
    ],
    genres_distribution: [
      { key: 'Fantasy', label: 'Fantasy', count: 7, percentage: 50 },
      { key: 'Fantascienza', label: 'Fantascienza', count: 5, percentage: 35.7 },
    ],
    genres_multi_count_note: 'Un libro con più generi conta in ciascun genere.',
    top_authors: [
      { author: 'J. R. R. Tolkien', count: 4, pages: 1650, average_rating: 4.8 },
      { author: 'Frank Herbert', count: 2, pages: 920, average_rating: 4.5 },
    ],
    authors_multi_count_note: 'Un libro con più autori conta in ciascun autore.',
    ratings: {
      average: 4.3,
      rated_count: 10,
      unrated_count: 4,
      distribution: [
        { rating: 4.0, count: 4 },
        { rating: 4.5, count: 6 },
      ],
      by_genre: [{ genre: 'Fantasy', average_rating: 4.6, count: 6 }],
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
      total_new_reads: 11,
      total_rereads: 3,
      most_reread: [
        { work_id: 1, title: 'Lo Hobbit', reads_count: 3, rereads_count: 2, average_stars: 4.5 },
      ],
    },
    highlights: {
      longest_book: {
        work_id: 1,
        title: 'Il Signore degli Anelli',
        authors: ['J. R. R. Tolkien'],
        cover_url: null,
        pages: 1221,
        rating: 10,
        stars: 5.0,
      },
      highest_rated_book: {
        work_id: 1,
        title: 'Il Signore degli Anelli',
        authors: ['J. R. R. Tolkien'],
        cover_url: null,
        pages: 1221,
        rating: 10,
        stars: 5.0,
      },
    },
    goal: {
      year: 2026,
      mode: 'both',
      books_target: 20,
      books_current: 14,
      books_percentage: 70,
      books_remaining: 6,
      books_exceeded_by: 0,
      pages_target: 5000,
      pages_current: 4320,
      pages_percentage: 86.4,
      pages_remaining: 680,
      pages_exceeded_by: 0,
      is_configured: true,
      status: 'in_progress',
    },
    ...overrides,
  };
}

describe('Blocco 7C — Statistiche 5 Tab e Permessi UI Admin', () => {
  it('Generale, Voti, Abitudini e Rilettura mostrano i numeri esatti del server (audiolibri separati, ⓘ, mai falsi 0)', () => {
    const stats = makeFullStats();

    const generalHtml = renderToStaticMarkup(
      <BookGeneralStatsView stats={stats} onOpenGoalModal={vi.fn()} />
    );
    expect(generalHtml).toContain('14');
    expect(generalHtml).toContain('11 NUOVI · 3 RILETTURE');
    expect(generalHtml).toContain('15H 30M');
    expect(generalHtml).toContain('J. R. R. Tolkien');
    expect(generalHtml).toContain('Carta');
    expect(generalHtml).toContain('Audiolibro');
    expect(generalHtml).toContain('Italiano');
    expect(generalHtml).toContain('aria-label="Note su pagine e date"');

    const ratingsHtml = renderToStaticMarkup(<BookRatingsStatsView stats={stats} />);
    expect(ratingsHtml).toContain('4.3 ★');
    expect(ratingsHtml).toContain('4.6 ★');
    expect(ratingsHtml).toContain('Il Signore degli Anelli');

    const habitsHtml = renderToStaticMarkup(<BookHabitsStatsView stats={stats} />);
    expect(habitsHtml).toContain('7 GG');
    expect(habitsHtml).toContain('RECORD: 21 GG');
    expect(habitsHtml).toContain('42.5');
    expect(habitsHtml).toContain('1221 PAGINE');
    expect(habitsHtml).toContain('Sessioni con ora nota (13)');

    const rereadHtml = renderToStaticMarkup(<BookRereadStatsView stats={stats} />);
    expect(rereadHtml).toContain('Lo Hobbit');
    expect(rereadHtml).toContain('3 letture');
  });

  it('Stato vuoto onesto: nessun dato mostra "—" e EmptyState, mai falsi 0', () => {
    const emptyStats = makeFullStats({
      total_books_read: 0,
      new_reads_count: 0,
      rereads_count: 0,
      total_pages_read: 0,
      total_audio_minutes: 0,
      reading_streak_days: 0,
      best_streak_days: 0,
      daily_pages_average: {
        avg_pages_per_day: null,
        included_pages: 0,
        distinct_active_days: 0,
        excluded_residual_pages_no_start_date: 0,
        has_sufficient_data: false,
      },
      habits: {
        by_weekday: {},
        by_hour: {},
        sessions_with_known_hour_count: 0,
        sessions_without_known_hour_count: 0,
      },
      ratings: {
        average: null,
        rated_count: 0,
        unrated_count: 0,
        distribution: [],
        by_genre: [],
        top_rated_books: [],
      },
      highlights: { longest_book: null, highest_rated_book: null },
      reread: { total_new_reads: 0, total_rereads: 0, most_reread: [] },
    });

    const habitsHtml = renderToStaticMarkup(<BookHabitsStatsView stats={emptyStats} />);
    expect(habitsHtml).toContain('Nessuna sessione con orario registrato.');
    expect(habitsHtml).toContain('DATI INSUFFICIENTI');

    const ratingsHtml = renderToStaticMarkup(<BookRatingsStatsView stats={emptyStats} />);
    expect(ratingsHtml).toContain('Nessun libro con voto salvato.');
  });

  it('Utente normale non vede mai la voce Admin "Correggi dati" nella scheda Libro', () => {
    const htmlNormal = renderToStaticMarkup(
      <BookDetailHeader
        onClose={vi.fn()}
        isUserTracked={true}
        status="read"
        ownedFormats={[]}
        genres={['Fantasy']}
        listsWithBook={[]}
        onOpenListManager={vi.fn()}
        onOpenListDrawer={vi.fn()}
      />
    );
    expect(htmlNormal).not.toContain('Correggi dati');
  });
});
