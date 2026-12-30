// src/views/BookPage.tsx
// Guscio Desktop Blocco 6 collegato ai nuovi hook Core (`Opera + Edizioni`).
// Protetto da `ENABLE_BOOKS_TRACKER` (false in rilascio; attivabile solo su PC in dev preview).
// All'apertura lancia al massimo 3 richieste (`summary`, `stats`, `dailyQuote`).
import React from 'react';
import PageLoadingState from '@/components/shared/feedback/PageLoadingState';
import PageErrorState from '@/components/shared/feedback/PageErrorState';
import {
  useBookDailyQuote,
  useBookDashboardStats,
  useBooksSummary,
} from '@/hooks/queries/useBookQueries';

const BookPage: React.FC = () => {
  const summaryQuery = useBooksSummary();
  const statsQuery = useBookDashboardStats();
  const dailyQuoteQuery = useBookDailyQuote();

  const isLoading = summaryQuery.isLoading && !summaryQuery.data;
  const isError = summaryQuery.isError && !summaryQuery.data;

  if (isLoading) {
    return <PageLoadingState messages={['Caricamento Libri...']} />;
  }

  if (isError) {
    return (
      <PageErrorState
        message="Errore nel caricamento della libreria Libri."
        onRetry={() => {
          void summaryQuery.refetch();
          void statsQuery.refetch();
          void dailyQuoteQuery.refetch();
        }}
      />
    );
  }

  const books = summaryQuery.data ?? [];
  const stats = statsQuery.data;
  const dailyQuote = dailyQuoteQuery.data?.quote ?? null;

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Libri (Anteprima Core Blocco 6)</h1>
          <p className="text-sm text-slate-500">
            Collegato alle nuove API Opera + Edizioni. Le schermate complete arriveranno dal Blocco 7A.
          </p>
        </div>
        {stats && (
          <div className="text-right text-sm text-slate-600">
            <div>
              In libreria: <strong>{stats.total_books_tracked}</strong>
            </div>
            <div>
              Letti {stats.year}: <strong>{stats.books_read_this_year}</strong>
            </div>
          </div>
        )}
      </header>

      {dailyQuote && (
        <blockquote className="rounded-xl border border-slate-200 bg-white p-4 text-sm italic text-slate-700">
          “{dailyQuote.quote_text}” — <span className="not-italic font-medium">{dailyQuote.book_title}</span>
        </blockquote>
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-4">
        {books.length === 0 ? (
          <p className="text-sm text-slate-500">Nessun libro ancora in libreria.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {books.map((book) => (
              <li key={book.work_id} className="py-2 flex items-center justify-between text-sm">
                <div>
                  <span className="font-medium text-slate-900">{book.title}</span>
                  {book.authors.length > 0 && (
                    <span className="text-slate-500"> — {book.authors.join(', ')}</span>
                  )}
                </div>
                <span className="text-xs text-slate-500">{book.status}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
};

export default BookPage;
