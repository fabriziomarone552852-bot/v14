// src/components/trackers/books/detail/BookOverviewTab.tsx
import React, { useState } from 'react';
import { Pencil } from 'lucide-react';
import { sanitizeDecimalString, parseDecimalValue } from '@/utils/decimalUtils';
import { BookRecommendationsColumn } from './BookRecommendationsColumn';
import {
  BOOK_FORMAT_OPTIONS,
  getBookFormatLabel,
  type Book,
  type BookReadingFormat,
  type BookRecommendationItem,
  type BookUpdatePayload,
} from '@/types/books';

interface BookOverviewTabProps {
  book: Book;
  isTracked: boolean;
  allBooks: Book[];
  recommendations: BookRecommendationItem[];
  isLoadingRecommendations: boolean;
  onSelectRecommendation: (rec: BookRecommendationItem) => void;
  onUpdateBook: (payload: BookUpdatePayload) => void;
  onAuthorClick?: (author: string) => void;
}

export const BookOverviewTab: React.FC<BookOverviewTabProps> = ({
  book,
  isTracked,
  allBooks,
  recommendations,
  isLoadingRecommendations,
  onSelectRecommendation,
  onUpdateBook,
  onAuthorClick,
}) => {
  const [isEditingEdition, setIsEditingEdition] = useState(false);
  const [pagesOverride, setPagesOverride] = useState(
    String(book.total_pages_override ?? book.page_count ?? '')
  );
  const [italyDate, setItalyDate] = useState(book.italy_release_date || '');
  const [seriesName, setSeriesName] = useState(book.custom_series_name ?? book.series_name ?? '');
  const [seriesPos, setSeriesPos] = useState(
    book.custom_series_position !== null && book.custom_series_position !== undefined
      ? String(book.custom_series_position)
      : book.series_position !== null && book.series_position !== undefined
      ? String(book.series_position)
      : ''
  );
  const [preferredFormat, setPreferredFormat] = useState<BookReadingFormat | ''>(
    (book.preferred_format as BookReadingFormat) || ''
  );

  const handleSaveEdition = () => {
    const parsedPages = pagesOverride.trim() ? parseInt(pagesOverride, 10) || 0 : 0;
    const parsedPos = seriesPos.trim() ? parseDecimalValue(seriesPos, 0) || null : null;
    onUpdateBook({
      total_pages_override: parsedPages,
      italy_release_date: italyDate || null,
      custom_series_name: seriesName.trim() || null,
      custom_series_position: parsedPos,
      preferred_format: preferredFormat || null,
    });
    setIsEditingEdition(false);
  };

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
          {effPages ? <span>{releaseYear ? '• ' : ''}{effPages} pag.</span> : null}
          {book.authors && book.authors.length > 0 && (
            <span className="inline-flex items-center gap-1 flex-wrap">
              {(releaseYear || effPages) && <span>•</span>}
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

        {/* Scheda Edizione Personale (Footer compatto) */}
        <div className="shrink-0 border-t border-gray-200 pt-3">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-xs font-extrabold text-gray-500 uppercase tracking-wider">
              Edizione & Dettagli
            </h3>
            {isTracked && (
              <button
                type="button"
                onClick={() => setIsEditingEdition((v) => !v)}
                className="inline-flex items-center gap-1 text-[11px] font-bold text-blue-600 hover:underline cursor-pointer"
              >
                <Pencil className="w-3 h-3" />
                <span>{isEditingEdition ? 'Chiudi' : 'Personalizza'}</span>
              </button>
            )}
          </div>

          {!isEditingEdition ? (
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
          ) : (
            <div className="bg-white rounded-xl border border-gray-200 p-3 space-y-2.5">
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                <div>
                  <label className="block text-[10px] font-bold text-gray-500 mb-1">Pagine</label>
                  <input
                    type="text"
                    inputMode="numeric"
                    value={pagesOverride}
                    onChange={(e) => setPagesOverride(e.target.value.replace(/[^0-9]/g, ''))}
                    placeholder="Es. 380"
                    className="w-full px-2.5 py-1 rounded-lg border border-gray-200 text-xs font-semibold"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-bold text-gray-500 mb-1">Uscita IT</label>
                  <input
                    type="date"
                    value={italyDate}
                    onChange={(e) => setItalyDate(e.target.value)}
                    className="w-full px-2 py-1 rounded-lg border border-gray-200 text-xs font-semibold"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-bold text-gray-500 mb-1">Formato</label>
                  <select
                    value={preferredFormat}
                    onChange={(e) => setPreferredFormat(e.target.value as BookReadingFormat | '')}
                    className="w-full px-2 py-1 rounded-lg border border-gray-200 text-xs font-semibold bg-white"
                  >
                    <option value="">Nessuno</option>
                    {BOOK_FORMAT_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-[10px] font-bold text-gray-500 mb-1">Saga</label>
                  <input
                    type="text"
                    value={seriesName}
                    onChange={(e) => setSeriesName(e.target.value)}
                    placeholder="Es. Dune"
                    className="w-full px-2.5 py-1 rounded-lg border border-gray-200 text-xs font-semibold"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-bold text-gray-500 mb-1">Vol. #</label>
                  <input
                    type="text"
                    inputMode="decimal"
                    value={seriesPos}
                    onChange={(e) => setSeriesPos(sanitizeDecimalString(e.target.value))}
                    placeholder="1"
                    className="w-full px-2.5 py-1 rounded-lg border border-gray-200 text-xs font-semibold"
                  />
                </div>
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setIsEditingEdition(false)}
                  className="px-3 py-1 rounded-lg text-xs font-bold text-gray-600 hover:bg-gray-100 cursor-pointer"
                >
                  Annulla
                </button>
                <button
                  type="button"
                  onClick={handleSaveEdition}
                  className="px-3.5 py-1 rounded-lg text-xs font-bold bg-blue-600 text-white hover:bg-blue-700 cursor-pointer"
                >
                  Salva
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Colonna Destra: Consigliati / Correlati (identico a MovieOverviewTab) */}
      <BookRecommendationsColumn
        recommendations={recommendations}
        isLoading={isLoadingRecommendations}
        allBooks={allBooks}
        onSelectRecommendation={onSelectRecommendation}
      />
    </div>
  );
};
