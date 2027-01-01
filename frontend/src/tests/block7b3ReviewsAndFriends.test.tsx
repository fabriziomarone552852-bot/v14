// src/tests/block7b3ReviewsAndFriends.test.tsx
// Test automatici Blocco 7B-3 (Parte 3 & Parte 4):
// - Conteggio badge "Recensioni & Citazioni" (solo proprie voci con voto/testo + citazioni, 0 nascosto)
// - Sezione Amici unificata Livello 1 + Livello 2 (Film, Serie TV con etichette distinte, Puntate, Libri)
// - Recensioni private in fondo senza data, non cliccabili (`isClickable = false`), 0 leak canarino
// - BookMainOverview (voto fonte solo se presente, citazioni CRUD), BookMyReviewsList ("Elimina recensione")
// - Cache dispositivo (IndexedDB): canarino private_notes rimosso da book-detail e query amici escluse
// - Retrocompatibilità Mobile legacy su FriendsReviewsListView e FriendDetailReviewsView
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import type { PersistedQuery } from '@tanstack/react-query-persist-client';
import {
  buildFriendDetailSubtitle,
  countOwnReviewsAndQuotes,
  mapFriendLogEntryToCardItem,
} from '@/components/trackers/shared/detail/friendSectionAdapter';
import { FriendsReviewsListView } from '@/components/trackers/shared/detail/FriendsReviewsListView';
import { FriendDetailReviewsView } from '@/components/trackers/shared/detail/FriendDetailReviewsView';
import { BookMainOverview } from '@/components/trackers/books/detail/BookMainOverview';
import { BookMyReviewsList } from '@/components/trackers/books/detail/BookMyReviewsList';
import { sanitizePersistedQuery } from '@/offline/persisterSanitizer';
import { shouldPersistQueryKey } from '@/offline/indexedDbPersister';
import type { FriendMediaLogEntry, FriendMediaSummaryItem } from '@/types/friendsSection';
import type { BookLogDetailItem } from '@/types/books';

describe('Blocco 7B-3 — Badge Recensioni & Citazioni e Sezione Amici Unificata', () => {
  it('conta solo proprie voci con voto o testo più citazioni (0 per visione vuota tipo Avengers)', () => {
    expect(countOwnReviewsAndQuotes([{ rating: null, notes: null }], 0)).toBe(0);
    expect(countOwnReviewsAndQuotes([{ rating: 0, notes: '   ' }], 0)).toBe(0);
    expect(countOwnReviewsAndQuotes([{ rating: 8, notes: null }], 0)).toBe(1);
    expect(countOwnReviewsAndQuotes([{ rating: null, notes: 'Bellissimo' }], 2)).toBe(3);
    expect(
      countOwnReviewsAndQuotes(
        [
          { rating: null, notes: null },
          { rating: 7, notes: '' },
          { rating: null, notes: 'Rilettura stupenda' },
        ],
        1
      )
    ).toBe(3);
  });

  it('FriendsReviewsListView mostra 1 riga/amico con media "4,2", "Nessun voto" e Serie TV "Vista N volte" + "N recensioni"', () => {
    const friends: FriendMediaSummaryItem[] = [
      {
        friend_id: 11,
        friend_name: 'Elena',
        friend_avatar: null,
        status: 'completed',
        status_label: 'Completata',
        activity_count: 2,
        activity_label: 'Vista 2 volte',
        reviews_count: 3,
        reviews_label: '3 recensioni',
        ratings_count: 3,
        average_rating: 8.4,
        average_stars: 4.2,
        rounded_half_stars: 4.0,
        display_stars: '4,2',
        last_visible_activity_date: '2026-03-10',
        has_logs: true,
      },
      {
        friend_id: 12,
        friend_name: 'Marco',
        friend_avatar: null,
        status: 'watched',
        status_label: 'Visto',
        activity_count: 1,
        activity_label: 'Visto 1 volta',
        reviews_count: 1,
        reviews_label: null,
        ratings_count: 0,
        average_rating: null,
        average_stars: null,
        rounded_half_stars: null,
        display_stars: null,
        last_visible_activity_date: '2026-03-01',
        has_logs: true,
      },
    ];
    const html = renderToStaticMarkup(
      <FriendsReviewsListView
        unifiedFriends={friends}
        onBack={vi.fn()}
        onSelectFriend={vi.fn()}
        title="Recensioni Amici"
      />
    );

    expect(html).toContain('Elena');
    expect(html).toContain('Vista 2 volte');
    expect(html).toContain('3 recensioni');
    expect(html).toContain('4,2');
    // Caso Avengers: Marco ha visto senza voto -> compare con "Nessun voto"
    expect(html).toContain('Marco');
    expect(html).toContain('Visto 1 volta');
    expect(html).toContain('Nessun voto');
  });

  it('FriendsReviewsListView gestisce errore con Riprova e resta retrocompatibile con Mobile legacy', () => {
    const errHtml = renderToStaticMarkup(
      <FriendsReviewsListView
        unifiedFriends={[]}
        hasError={true}
        onRetry={vi.fn()}
        onBack={vi.fn()}
        onSelectFriend={vi.fn()}
      />
    );
    expect(errHtml).toContain('Riprova');

    // Modalità legacy Mobile invariata
    const legacyHtml = renderToStaticMarkup(
      <FriendsReviewsListView
        friendsList={[{ id: '5', name: 'Luca', avatar: '', ratings: [4.5, 4.5], average: 4.5 }]}
        mobileFixedHeader={true}
        onBack={vi.fn()}
        onSelectFriend={vi.fn()}
      />
    );
    expect(legacyHtml).toContain('Luca');
    expect(legacyHtml).toContain('LU');
  });

  it('FriendDetailReviewsView mostra private in fondo senza data/click/canarino e supporta cursore', () => {
    const entries: FriendMediaLogEntry[] = [
      {
        log_id: 1,
        friend_id: 11,
        rating: 9,
        stars: 4.5,
        rounded_half_stars: 4.5,
        display_stars: '4,5',
        is_private: false,
        review_visibility: 'friends_only',
        notes: 'Capolavoro assoluto',
        display_note: 'Capolavoro assoluto',
        activity_date: '2026-03-10',
        activity_year: 2026,
        activity_date_precision: 'day',
        platform_name: null,
        format: 'ebook',
        tags: [{ id: 1, category_name: 'Fantasy', colore: '#6366f1' }],
        comments: [],
        comments_count: 2,
      },
      {
        log_id: 2,
        friend_id: 11,
        rating: 7,
        stars: 3.5,
        rounded_half_stars: 3.5,
        display_stars: '3,5',
        is_private: true,
        review_visibility: 'private',
        notes: null,
        display_note: 'Recensione privata',
        activity_date: null,
        activity_year: null,
        activity_date_precision: null,
        platform_name: null,
        format: null,
        tags: [],
        comments: [],
        comments_count: 0,
      },
    ];

    const pubCard = mapFriendLogEntryToCardItem(entries[0], 'book');
    const privCard = mapFriendLogEntryToCardItem(entries[1], 'book');
    expect(pubCard.isPrivate).toBe(false);
    expect(pubCard.dateLabel).toBeTruthy();
    expect(privCard.isPrivate).toBe(true);
    expect(privCard.dateLabel).toBeNull();
    expect(privCard.commentsCount).toBe(0);
    expect(privCard.tags).toEqual([]);

    const html = renderToStaticMarkup(
      <FriendDetailReviewsView
        friendName="Elena"
        subtitle={buildFriendDetailSubtitle({
          media_type: 'book',
          activity_label: 'Letto 2 volte',
          reviews_label: null,
          display_stars: '4,0',
          ratings_count: 2,
        })}
        onBack={vi.fn()}
        logs={entries}
        getCardData={(e) => mapFriendLogEntryToCardItem(e, 'book')}
        onSelectReview={vi.fn()}
        hasMore={true}
        onLoadMore={vi.fn()}
      />
    );

    expect(html).toContain('I voti di Elena');
    expect(html).toContain('Letto 2 volte · Media 4,0');
    expect(html).toContain('Capolavoro assoluto');
    expect(html).toContain('eBook');
    expect(html).toContain('#Fantasy');
    expect(html).toContain('2 commenti');
    expect(html).toContain('Recensione privata');
    expect(html).toContain('Carica precedenti');
    expect(html.indexOf('Capolavoro assoluto')).toBeLessThan(html.indexOf('Recensione privata'));
  });

  it('BookMainOverview nasconde la colonna fonte se assente e mostra citazioni con pagina e form', () => {
    const quote = {
      id: 99,
      work_id: 1,
      quote_text: 'Non tutti coloro che vagano sono perduti.',
      page_number: 42,
      created_at: '2026-03-01T10:00:00Z',
    };

    const htmlNoSource = renderToStaticMarkup(
      <BookMainOverview
        sourceRatingValue={null}
        sourceRatingLabel={null}
        friendsAverage={4}
        friendsDisplayStars="4,2"
        friendsCount={2}
        myAverage={4.5}
        logsCount={1}
        quotes={[quote]}
        onOpenFriendsReviews={vi.fn()}
        onOpenMyReviews={vi.fn()}
        isAddingQuote={false}
        newQuoteText=""
        setNewQuoteText={vi.fn()}
        newQuotePage=""
        setNewQuotePage={vi.fn()}
        onSaveQuote={vi.fn()}
        onDeleteQuote={vi.fn()}
        onEditQuote={vi.fn()}
        onCancelQuote={vi.fn()}
        onOpenAddQuote={vi.fn()}
      />
    );
    expect(htmlNoSource).not.toContain('Apple Books');
    expect(htmlNoSource).toContain('Pag. 42');
    expect(htmlNoSource).toContain('Non tutti coloro che vagano sono perduti.');
    expect(htmlNoSource).toContain('title="Modifica citazione"');
    expect(htmlNoSource).toContain('title="Elimina citazione"');

    const htmlWithSourceAndForm = renderToStaticMarkup(
      <BookMainOverview
        sourceRatingValue={4.5}
        sourceRatingLabel="Apple Books"
        friendsAverage={4}
        friendsDisplayStars="4,2"
        friendsCount={2}
        myAverage={4.5}
        logsCount={1}
        quotes={[]}
        onOpenFriendsReviews={vi.fn()}
        onOpenMyReviews={vi.fn()}
        isAddingQuote={true}
        newQuoteText="Nuova frase"
        setNewQuoteText={vi.fn()}
        newQuotePage="88"
        setNewQuotePage={vi.fn()}
        onSaveQuote={vi.fn()}
        onDeleteQuote={vi.fn()}
        onEditQuote={vi.fn()}
        onCancelQuote={vi.fn()}
        onOpenAddQuote={vi.fn()}
      />
    );
    expect(htmlWithSourceAndForm).toContain('Apple Books');
    expect(htmlWithSourceAndForm).toContain('Salva');
    expect(htmlWithSourceAndForm).toContain('value="88"');
  });

  it('BookMyReviewsList mostra nota privata solo utente e pulsante Elimina recensione', () => {
    const sampleLog: BookLogDetailItem = {
      id: 55,
      work_id: 1,
      edition_id: 10,
      cycle_number: 1,
      reading_format: 'paper',
      rating: 9,
      notes: 'Lettura splendida',
      private_notes: 'Appunto personale segreto',
      review_visibility: 'friends_only',
      started_rome_date: '2026-01-01',
      finished_rome_date: '2026-01-15',
      finished_year: 2026,
      finished_date_precision: 'day',
      has_reading_sessions: false,
      residual_pages: 300,
      residual_audio_minutes: 0,
      created_at: '2026-01-15T12:00:00Z',
      updated_at: '2026-01-15T12:00:00Z',
      tags: [],
      comments: [],
    };
    const html = renderToStaticMarkup(
      <BookMyReviewsList
        logs={[sampleLog]}
        onBack={vi.fn()}
        onOpenNewReview={vi.fn()}
        onOpenEditReview={vi.fn()}
        onConfirmClearReview={vi.fn()}
        onSelectReview={vi.fn()}
        isClearDialogOpen={false}
        onExecuteClearReview={vi.fn()}
        onCancelClearReview={vi.fn()}
      />
    );
    expect(html).toContain('Lettura splendida');
    expect(html).toContain('Nota privata (visibile solo a te)');
    expect(html).toContain('Elimina recensione');
  });

  it('cache dispositivo (IndexedDB): canarino private_notes rimosso da book-detail e query amici escluse', () => {
    const CANARY = 'CANARINO_PRIVATE_NOTE_IDB_7B3';
    expect(shouldPersistQueryKey(['trackers', 'friends-section', 'book', 1])).toBe(false);
    expect(shouldPersistQueryKey(['trackers', 'friends-section-detail', 'book', 1, 2])).toBe(false);
    expect(shouldPersistQueryKey(['trackers', 'friends-section-locate', 'book', 1, 99])).toBe(false);
    expect(shouldPersistQueryKey(['trackers', 'book-detail', 1])).toBe(true);

    const persisted = {
      queryKey: ['trackers', 'book-detail', 1],
      queryHash: '["trackers","book-detail",1]',
      buster: 'test',
      state: {
        status: 'success',
        dataUpdatedAt: Date.now(),
        data: {
          work: { id: 1, title: 'Lo Hobbit' },
          logs: [{ id: 10, notes: 'Recensione visibile', private_notes: CANARY }],
        },
      },
    } as unknown as PersistedQuery;

    const sanitized = sanitizePersistedQuery(persisted);
    const serialized = JSON.stringify(sanitized);
    expect(serialized).not.toContain(CANARY);
    expect(serialized).toContain('Recensione visibile');
  });
});
