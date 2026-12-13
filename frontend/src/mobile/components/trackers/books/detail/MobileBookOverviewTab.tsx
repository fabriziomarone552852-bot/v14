// src/mobile/components/trackers/books/detail/MobileBookOverviewTab.tsx
import React from 'react';
import { BookOpen, Check } from 'lucide-react';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';
import { findTrackedBookForRecommendation } from '@/utils/bookRecommendationsUtils';
import {
  getBookFormatLabel,
  type Book,
  type BookRecommendationItem,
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
}) => {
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
          {effPages ? (
            <span>
              {releaseYear ? '• ' : ''}
              {effPages} pag.
            </span>
          ) : null}
          {book.authors_text && (
            <span className="inline-flex items-center gap-1 font-semibold text-gray-600">
              {(releaseYear || effPages) && <span className="font-medium text-gray-500">•</span>}
              <span aria-hidden="true" className="shrink-0">
                ✍️
              </span>
              <span>{book.authors_text}</span>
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

      {/* 3. EDIZIONE & DETTAGLI (solo lettura; modifica spostata nel menu Opzioni ⋮) */}
      <section className="bg-white rounded-2xl p-3.5 border border-gray-200/80 shadow-2xs flex flex-col gap-3">
        <h3 className="text-xs font-black uppercase tracking-wider text-gray-700">
          Edizione & Dettagli
        </h3>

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
      </section>

      {/* 4. CONSIGLIATI / CORRELATI */}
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
