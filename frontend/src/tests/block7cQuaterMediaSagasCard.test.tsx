// frontend/src/tests/block7cQuaterMediaSagasCard.test.tsx
// Test mirati Blocco 7C-QUATER:
// - Riquadro Saghe unico `MediaSagasStatsCard` usato da Film (`FranchiseTrackerList`) e Libri (`BookAuthorsSagasStatsView`).
// - Verifica tutti i casi: saga da finire, completata, senza totale ("2 letti"), nome lungo, copertina mancante,
//   molte saghe (scroll interno), nessuna saga, periodo scelto, numeri dei Film identici a prima e stile "I tuoi autori".
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MediaSagasStatsCard, type MediaSagaCardItem } from '@/components/trackers/shared/stats/MediaSagasStatsCard';
import { FranchiseTrackerList } from '@/components/trackers/shared/stats/FranchiseTrackerList';
import { BookAuthorsSagasStatsView } from '@/components/trackers/books/stats/BookAuthorsSagasStatsView';
import type { Movie } from '@/types/movies';
import type { BookAuthorsSagasStatsResponse } from '@/types/bookStats';

const mockMovieCollectionsSummary = vi.fn();
const mockBookAuthorsSagasQuery = vi.fn();

vi.mock('@/hooks/queries/useMovieQueries', () => ({
  useMovieCollectionsSummary: (...args: unknown[]) => mockMovieCollectionsSummary(...args),
}));

vi.mock('@/hooks/queries/useBookQueries', () => ({
  useBookAuthorsSagasStats: (...args: unknown[]) => mockBookAuthorsSagasQuery(...args),
}));

function makeMovie(partial: Partial<Movie> & { tmdb_id: number; title: string }): Movie {
  return {
    id: partial.tmdb_id,
    original_title: partial.title,
    overview: '',
    poster_path: partial.poster_path ?? null,
    backdrop_path: null,
    release_date: '2020-01-01',
    runtime: 120,
    genres: 'Azione',
    vote_average: 7.5,
    status: partial.status ?? 'watched',
    rating: null,
    notes: null,
    added_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    collection_id: partial.collection_id ?? null,
    collection_name: partial.collection_name ?? null,
    collection_poster_path: partial.collection_poster_path ?? null,
    collection_backdrop_path: null,
    watch_count: partial.status === 'watched' ? 1 : 0,
    ...partial,
  } as Movie;
}

describe('Blocco 7C-QUATER — Riquadro Saghe unico (Film & Libri)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('Film (FranchiseTrackerList): usa MediaSagasStatsCard con "Le tue saghe", selettore Completate/Da finire e calcoli invariati', () => {
    mockMovieCollectionsSummary.mockReturnValue({
      data: {
        '10': { part_ids: [101, 102, 103, 104], poster_path: '/terrifier.jpg' },
        '20': { part_ids: [201, 202], poster_path: '/done.jpg' },
      },
    });
    const movies: Movie[] = [
      makeMovie({ tmdb_id: 101, title: 'T1', status: 'watched', collection_id: 10, collection_name: 'Terrifier - Collezione' }),
      makeMovie({ tmdb_id: 102, title: 'T2', status: 'watched', collection_id: 10, collection_name: 'Terrifier - Collezione' }),
      makeMovie({ tmdb_id: 103, title: 'T3', status: 'watched', collection_id: 10, collection_name: 'Terrifier - Collezione' }),
      makeMovie({ tmdb_id: 201, title: 'D1', status: 'watched', collection_id: 20, collection_name: 'Saga Finita' }),
      makeMovie({ tmdb_id: 202, title: 'D2', status: 'watched', collection_id: 20, collection_name: 'Saga Finita' }),
    ];

    const html = renderToStaticMarkup(<FranchiseTrackerList movies={movies} />);
    expect(html).toContain('Le tue saghe');
    expect(html).toContain('🪐');
    expect(html).toContain('Saghe e collezioni che stai seguendo');
    expect(html).not.toContain('Franchise Tracker');
    // Selettore nell'ordine "Completate 1 / Da finire 1", apertura su "Da finire"
    expect(html.indexOf('Completate')).toBeLessThan(html.indexOf('Da finire'));
    expect(html).toContain('Terrifier - Collezione');
    expect(html).toContain('3/4');
    expect(html).toContain('from-blue-500 to-indigo-600');
    // Nei Film non c'è "Prossimo:" (collections-summary invia solo part_ids e poster_path)
    expect(html).not.toContain('Prossimo:');
  });

  it('MediaSagasStatsCard: gestisce saga da finire, senza totale, nome lungo, copertina mancante e molte saghe', () => {
    const longName = 'Una saga dal titolo lunghissimo che deve troncarsi ordinatamente senza rompere il layout';
    const items: MediaSagaCardItem[] = [
      {
        key: 1,
        name: 'Harry Potter',
        coverUrl: 'https://example.com/hp.jpg',
        progressBadgeLabel: '2/7',
        percent: 28.6,
        isCompleted: false,
        nextLine: '#2 · Harry Potter e la camera dei segreti',
      },
      {
        key: 2,
        name: longName,
        coverUrl: null,
        progressBadgeLabel: '2 letti',
        percent: null,
        isCompleted: false,
      },
      ...Array.from({ length: 12 }, (_, i) => ({
        key: 100 + i,
        name: `Saga Extra ${i + 1}`,
        coverUrl: null,
        progressBadgeLabel: '1/5',
        percent: 20,
        isCompleted: false,
      })),
    ];

    const html = renderToStaticMarkup(
      <MediaSagasStatsCard
        completedItems={[
          {
            key: 99,
            name: 'Trilogia Completata',
            coverUrl: null,
            progressBadgeLabel: '3/3',
            percent: 100,
            isCompleted: true,
          },
        ]}
        inProgressItems={items}
        fallbackCoverIcon="📚"
      />
    );

    expect(html).toContain('2/7');
    expect(html).toContain('Prossimo:');
    expect(html).toContain('#2 · Harry Potter e la camera dei segreti');
    expect(html).toContain('2 letti');
    expect(html).toContain('truncate');
    expect(html).toContain('overflow-y-auto');
    expect(html).toContain('📚');
  });

  it('Libri (BookAuthorsSagasStatsView): usa MediaSagasStatsCard e stesso stile per I tuoi autori, periodo e stato vuoto', () => {
    const payload: BookAuthorsSagasStatsResponse = {
      is_period_filtered: false,
      filter_start_date: null,
      filter_end_date: null,
      total_distinct_books_read: 2,
      authors: [
        {
          author_key: 'jk rowling',
          display_name: 'J. K. Rowling',
          photo_url: 'https://commons.wikimedia.org/wiki/Special:FilePath/JKRowling.jpg?width=320',
          books_count: 2,
          percentage: 100,
          last_read_date: '2026-12-01',
          context_work_id: 20389,
        },
      ],
      in_progress_sagas: [
        {
          saga_id: 106,
          name: 'Harry Potter',
          cover_url: 'https://example.com/hp1.jpg',
          read_volumes: 2,
          total_volumes: 7,
          total_reliable: true,
          percentage: 28.6,
          is_completed: false,
          next_volume_title: 'Harry Potter e la camera dei segreti',
          next_volume_position: '2',
          last_read_work_id: 20389,
          last_read_date: '2026-12-01',
        },
      ],
      completed_sagas: [],
    };
    mockBookAuthorsSagasQuery.mockReturnValue({
      data: payload,
      isPending: false,
      isFetching: false,
      isPlaceholderData: false,
      isError: false,
      fetchStatus: 'idle',
      refetch: vi.fn(),
    });

    const qc = new QueryClient();
    const html = renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <BookAuthorsSagasStatsView
          periodRange={{ preset: 'all', startDate: null, endDate: null }}
          isPeriodFiltered={false}
        />
      </QueryClientProvider>
    );

    expect(html).toContain('I tuoi autori');
    expect(html).toContain('Gli autori che hai letto di più');
    expect(html).toContain('J. K. Rowling');
    expect(html).toContain('JKRowling.jpg');
    expect(html).toContain('Le tue saghe');
    expect(html).toContain('🪐');
    expect(html).toContain('Saghe e collezioni che stai seguendo');
    expect(html).toContain('Completate');
    expect(html).toContain('Da finire');
    expect(html).toContain('2/7');
    expect(html).toContain('#2 · Harry Potter e la camera dei segreti');

    // Stato vuoto con periodo selezionato
    mockBookAuthorsSagasQuery.mockReturnValue({
      data: {
        ...payload,
        is_period_filtered: true,
        authors: [],
        in_progress_sagas: [],
        completed_sagas: [],
      },
      isPending: false,
      isFetching: false,
      isPlaceholderData: false,
      isError: false,
      fetchStatus: 'idle',
      refetch: vi.fn(),
    });
    const emptyPeriodHtml = renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <BookAuthorsSagasStatsView
          periodRange={{ preset: 'custom', startDate: '2025-01-01', endDate: '2025-12-31' }}
          isPeriodFiltered={true}
        />
      </QueryClientProvider>
    );
    expect(emptyPeriodHtml).toContain('Saghe con almeno un libro finito nel periodo');
    expect(emptyPeriodHtml).toContain('Nessuna saga con libri finiti nel periodo selezionato.');
  });
});
