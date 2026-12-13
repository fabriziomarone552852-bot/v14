// src/components/trackers/books/detail/BookOverviewTab.tsx
import React from 'react';
import { BookRecommendationsColumn } from './BookRecommendationsColumn';
import {
  getBookFormatLabel,
  type Book,
  type BookRecommendationItem,
} from '@/types/books';

interface BookOverviewTabProps {
  book: Book;
  allBooks: Book[];
  recommendations: BookRecommendationItem[];
  isLoadingRecommendations: boolean;
  onSelectRecommendation: (rec: BookRecommendationItem) => void;
  onAuthorClick?: (author: string) => void;
}

export const BookOverviewTab: React.FC<BookOverviewTabProps> = ({
  book,
  allBooks,
  recommendations,
  isLoadingRecommendations,
  onSelectRecommendation,
  onAuthorClick,
}) => {
  const releaseYear = book.published_year
    ? String(book.published_year)
    : book.italy_release_date
    ? book.italy_release_date.slice(0, 4)
    : undefined;
  const effPages = book.effective_page_count || book.page_count;

  return (
    <div className="flex h-full min-w-0 animate-fadeIn overflow-hidden">
      {/* Colonna Sinistra: Metadati, Titolo, Trama e Scheda Edizione (identico a MovieOverviewTab) */}
      <div className="flex-1 min-w-0 flex flex-col pr-6 h-full">
        {/* Metadati rapidi: Anno • Pagine • Autori cliccabili */}
        <div className="flex items-center gap-2 text-xs text-gray-500 font-medium mb-1 flex-wrap shrink-0">
          {releaseYear && <span>{releaseYear}</span>}
          {effPages ? (
            <span>
              {releaseYear ? '• ' : ''}
              {effPages} pag.
            </span>
          ) : null}
          {book.authors && book.authors.length > 0 && (
            <span className="inline-flex items-center gap-1 flex-wrap">
              {(releaseYear || effPages) && <span>•</span>}
              <span aria-hidden="true" className="shrink-0">
                ✍️
              </span>
              {book.authors.map((author, idx) => (
                <React.Fragment key={author}>
                  {idx > 0 && <span>,</span>}
                  {onAuthorClick ? (
                    <button
                      type="button"
                      onClick={() => onAuthorClick(author)}
                      className="font-semibold text-gray-700 hover:text-blue-600 hover:underline transition-colors cursor-pointer"
                    >
                      {author}
                    </button>
                  ) : (
                    <span className="font-semibold text-gray-700">{author}</span>
                  )}
                </React.Fragment>
              ))}
            </span>
          )}
        </div>

        {/* Titolo e Sottotitolo */}
        <div className="mb-4 shrink-0">
          <h2 className="text-2xl font-extrabold text-gray-900 leading-tight">{book.title}</h2>
          {book.subtitle && (
            <p className="text-sm text-gray-500 italic mt-0.5">{book.subtitle}</p>
          )}
        </div>

        {/* Trama Scrollabile */}
        <div className="flex-1 min-h-0 overflow-y-auto modal-scrollbar pr-2 mb-3 text-gray-700 leading-relaxed text-sm">
          {book.overview ? (
            <p className="whitespace-pre-line">{book.overview}</p>
          ) : (
            <p className="italic text-gray-400">Nessuna trama disponibile.</p>
          )}
        </div>

        {/* Scheda Edizione & Dettagli (solo lettura; modifica spostata nel menu 3 puntini) */}
        <div className="shrink-0 border-t border-gray-200 pt-3">
          <h3 className="text-xs font-extrabold text-gray-500 uppercase tracking-wider mb-2">
            Edizione & Dettagli
          </h3>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
            <div>
              <p className="text-[10px] font-bold uppercase text-gray-400">Editore</p>
              <p className="font-semibold text-gray-800 truncate" title={book.publisher || ''}>
                {book.publisher || '—'}
              </p>
            </div>
            <div>
              <p className="text-[10px] font-bold uppercase text-gray-400">Uscita IT</p>
              <p className="font-semibold text-gray-800">
                {book.italy_release_date
                  ? new Date(book.italy_release_date).toLocaleDateString('it-IT')
                  : book.published_year || '—'}
              </p>
            </div>
            <div>
              <p className="text-[10px] font-bold uppercase text-gray-400">ISBN</p>
              <p className="font-semibold text-gray-800 truncate">
                {book.isbn_13 || book.isbn_10 || '—'}
              </p>
            </div>
            <div>
              <p className="text-[10px] font-bold uppercase text-gray-400">
                {book.series_name ? 'Saga' : book.preferred_format ? 'Formato' : 'Lingua'}
              </p>
              <p className="font-semibold text-gray-800 truncate">
                {book.series_name
                  ? `${book.series_name}${
                      book.series_position !== null && book.series_position !== undefined
                        ? ` #${book.series_position}`
                        : ''
                    }`
                  : book.preferred_format
                  ? getBookFormatLabel(book.preferred_format)
                  : (book.language || '—').toUpperCase()}
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* Colonna Destra: Consigliati / Correlati */}
      <BookRecommendationsColumn
        recommendations={recommendations}
        isLoading={isLoadingRecommendations}
        allBooks={allBooks}
        onSelectRecommendation={onSelectRecommendation}
      />
    </div>
  );
};
