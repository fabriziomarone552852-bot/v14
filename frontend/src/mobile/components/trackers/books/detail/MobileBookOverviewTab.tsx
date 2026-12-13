// src/mobile/components/trackers/books/detail/MobileBookOverviewTab.tsx
import React, { useState } from 'react';
import { BookOpen, Check, Pencil } from 'lucide-react';
import { sanitizeDecimalString, parseDecimalValue } from '@/utils/decimalUtils';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';
import { findTrackedBookForRecommendation } from '@/utils/bookRecommendationsUtils';
import {
  getBookFormatLabel,
  type Book,
  type BookRecommendationItem,
  type BookUpdatePayload,
} from '@/types/books';

export interface MobileBookOverviewTabProps {
  book: Book;
  isTracked: boolean;
  isAdding?: boolean;
  allBooks: Book[];
  recommendations: BookRecommendationItem[];
  isLoadingRecommendations: boolean;
  onSelectRecommendation: (rec: BookRecommendationItem) => void;
  onToggleLibrary: () => void;
  onUpdateBook: (payload: BookUpdatePayload) => void;
}

export const MobileBookOverviewTab: React.FC<MobileBookOverviewTabProps> = ({
  book,
  isTracked,
  isAdding = false,
  allBooks,
  recommendations,
  isLoadingRecommendations,
  onSelectRecommendation,
  onToggleLibrary,
  onUpdateBook,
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

  const handleSaveEdition = () => {
    const parsedPages = pagesOverride.trim() ? parseInt(pagesOverride, 10) || 0 : 0;
    const parsedPos = seriesPos.trim() ? parseDecimalValue(seriesPos, 0) || null : null;
    onUpdateBook({
      total_pages_override: parsedPages,
      italy_release_date: italyDate || null,
      custom_series_name: seriesName.trim() || null,
      custom_series_position: parsedPos,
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
    <div className="flex flex-col gap-5 pb-6 animate-fadeIn select-none">
      {/* 1. AZIONE LIBRERIA (se non ancora tracciato) */}
      {!isTracked && (
        <section className="bg-white rounded-2xl p-3.5 border border-gray-200/80 shadow-2xs flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 min-w-0">
            <BookOpen className="w-4 h-4 text-blue-600 shrink-0" />
            <span className="text-xs font-bold text-gray-700">
              Aggiungi questo libro alla tua libreria
            </span>
          </div>
          <button
            type="button"
            disabled={isAdding}
            onClick={onToggleLibrary}
            className="w-9 h-9 flex items-center justify-center rounded-xl transition-all cursor-pointer shadow-xs active:scale-95 shrink-0 bg-white border-2 border-dashed border-gray-300 text-gray-500 hover:border-blue-500 hover:text-blue-600"
            title="Aggiungi alla libreria"
            aria-label="Aggiungi alla libreria"
          >
            {isAdding ? (
              <span className="w-4 h-4 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" />
            ) : (
              <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M12 4v16m8-8H4" />
              </svg>
            )}
          </button>
        </section>
      )}

      {/* 2. INFORMAZIONI GENERALI E TRAMA (identico a MobileMovieOverviewTab) */}
      <section className="flex flex-col gap-2 px-1">
        {book.subtitle && <p className="text-sm italic text-gray-800">{book.subtitle}</p>}

        <div className="flex items-center gap-1.5 flex-wrap text-xs text-gray-500 font-medium">
          {releaseYear && <span className="font-semibold text-gray-600">{releaseYear}</span>}
          {effPages ? <span>{releaseYear ? '• ' : ''}{effPages} pag.</span> : null}
          {book.authors_text && (
            <span className="font-semibold text-gray-600">
              {(releaseYear || effPages) ? '• ' : ''}
              {book.authors_text}
            </span>
          )}
        </div>

        <div className="text-sm text-gray-700 leading-relaxed font-normal mt-0.5">
          {book.overview ? (
            <p className="whitespace-pre-line">{book.overview}</p>
          ) : (
            <p className="italic text-xs text-gray-400">Nessuna trama disponibile.</p>
          )}
        </div>
      </section>

      {/* 3. EDIZIONE & DETTAGLI */}
      <section className="bg-white rounded-2xl p-3.5 border border-gray-200/80 shadow-2xs flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-black uppercase tracking-wider text-gray-700">
            Edizione & Dettagli
          </h3>
          {isTracked && (
            <button
              type="button"
              onClick={() => setIsEditingEdition((v) => !v)}
              className="inline-flex items-center gap-1 text-xs font-bold text-blue-600 cursor-pointer"
            >
              <Pencil className="w-3.5 h-3.5" />
              <span>{isEditingEdition ? 'Chiudi' : 'Personalizza'}</span>
            </button>
          )}
        </div>

        {!isEditingEdition ? (
          <div className="grid grid-cols-2 gap-3 text-xs">
            <div>
              <p className="text-[10px] font-bold uppercase text-gray-400">Editore</p>
              <p className="font-bold text-gray-800 truncate">{book.publisher || '—'}</p>
            </div>
            <div>
              <p className="text-[10px] font-bold uppercase text-gray-400">Uscita IT</p>
              <p className="font-bold text-gray-800">
                {book.italy_release_date
                  ? new Date(book.italy_release_date).toLocaleDateString('it-IT')
                  : book.published_year || '—'}
              </p>
            </div>
            <div>
              <p className="text-[10px] font-bold uppercase text-gray-400">ISBN</p>
              <p className="font-bold text-gray-800 truncate">
                {book.isbn_13 || book.isbn_10 || '—'}
              </p>
            </div>
            <div>
              <p className="text-[10px] font-bold uppercase text-gray-400">
                {book.series_name ? 'Saga' : book.preferred_format ? 'Formato' : 'Lingua'}
              </p>
              <p className="font-bold text-gray-800 truncate">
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
          <div className="space-y-2.5">
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[10px] font-bold text-gray-500 mb-1">Pagine</label>
                <input
                  type="text"
                  inputMode="numeric"
                  value={pagesOverride}
                  onChange={(e) => setPagesOverride(e.target.value.replace(/[^0-9]/g, ''))}
                  placeholder="Es. 380"
                  className="w-full px-3 py-1.5 rounded-xl border border-gray-200 bg-gray-50 text-xs font-semibold"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold text-gray-500 mb-1">Uscita IT</label>
                <input
                  type="date"
                  value={italyDate}
                  onChange={(e) => setItalyDate(e.target.value)}
                  className="w-full px-2.5 py-1.5 rounded-xl border border-gray-200 bg-gray-50 text-xs font-semibold"
                />
              </div>
            </div>
            <div className="grid grid-cols-3 gap-2.5">
              <div className="col-span-2">
                <label className="block text-[10px] font-bold text-gray-500 mb-1">Saga</label>
                <input
                  type="text"
                  value={seriesName}
                  onChange={(e) => setSeriesName(e.target.value)}
                  placeholder="Es. Dune"
                  className="w-full px-3 py-1.5 rounded-xl border border-gray-200 bg-gray-50 text-xs font-semibold"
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
                  className="w-full px-3 py-1.5 rounded-xl border border-gray-200 bg-gray-50 text-xs font-semibold"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setIsEditingEdition(false)}
                className="px-3 py-1.5 rounded-xl text-xs font-bold text-gray-600 bg-gray-100 cursor-pointer"
              >
                Annulla
              </button>
              <button
                type="button"
                onClick={handleSaveEdition}
                className="px-4 py-1.5 rounded-xl text-xs font-bold bg-blue-600 text-white cursor-pointer"
              >
                Salva
              </button>
            </div>
          </div>
        )}
      </section>

      {/* 4. CONSIGLIATI / CORRELATI (scorrimento orizzontale come MobileMovieOverviewTab) */}
      {(isLoadingRecommendations || recommendations.length > 0) && (
        <section className="flex flex-col gap-2.5">
          <h3 className="text-xs font-black uppercase tracking-wider text-gray-700 px-1">
            Consigliati
          </h3>
          <div className="flex gap-3 overflow-x-auto pb-2 px-1 modal-scrollbar">
            {isLoadingRecommendations ? (
              Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className="w-24 shrink-0 flex flex-col gap-1.5 animate-pulse">
                  <div className="aspect-[2/3] w-full rounded-xl bg-gray-200" />
                  <div className="h-2.5 bg-gray-200 rounded w-4/5" />
                </div>
              ))
            ) : (
              recommendations.slice(0, 12).map((rec) => {
                const coverUrl = resolveTrackerImageUrl(rec.cover_url, 'w300');
                const tracked = findTrackedBookForRecommendation(rec, allBooks);
                return (
                  <button
                    key={rec.id}
                    type="button"
                    onClick={() => onSelectRecommendation(rec)}
                    className="w-24 shrink-0 flex flex-col gap-1 text-left active:scale-95 transition-transform cursor-pointer focus:outline-none"
                  >
                    <div className="relative aspect-[2/3] w-full rounded-xl overflow-hidden bg-gray-100 border border-gray-200/90 shadow-2xs">
                      {coverUrl ? (
                        <img
                          src={coverUrl}
                          alt={rec.title}
                          className="w-full h-full object-cover"
                          loading="lazy"
                        />
                      ) : (
                        <div className="w-full h-full flex flex-col items-center justify-center p-2 bg-slate-100 text-slate-400">
                          <BookOpen className="w-5 h-5" />
                        </div>
                      )}
                      {tracked && (
                        <div className="absolute top-1 right-1 w-5 h-5 rounded-full bg-emerald-600 text-white flex items-center justify-center shadow-sm border border-white">
                          <Check className="w-3 h-3 stroke-[3]" />
                        </div>
                      )}
                    </div>
                    <p className="text-[11px] font-bold text-gray-800 line-clamp-2 leading-tight">
                      {rec.title}
                    </p>
                  </button>
                );
              })
            )}
          </div>
        </section>
      )}
    </div>
  );
};

export default MobileBookOverviewTab;
