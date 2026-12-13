// src/components/trackers/books/detail/BookRecommendationsColumn.tsx
import React from 'react';
import { BookOpen, Check } from 'lucide-react';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';
import { findTrackedBookForRecommendation } from '@/utils/bookRecommendationsUtils';
import type { Book, BookRecommendationItem } from '@/types/books';

interface BookRecommendationsColumnProps {
  recommendations: BookRecommendationItem[];
  isLoading: boolean;
  allBooks: Book[];
  onSelectRecommendation: (rec: BookRecommendationItem) => void;
}

export const BookRecommendationsColumn: React.FC<BookRecommendationsColumnProps> = ({
  recommendations,
  isLoading,
  allBooks,
  onSelectRecommendation,
}) => {
  return (
    <div className="w-[215px] shrink-0 border-l border-gray-200 pl-5 flex flex-col gap-3 overflow-y-auto modal-scrollbar">
      <h3 className="text-xs font-extrabold text-gray-500 uppercase tracking-wider">
        Consigliati
      </h3>

      {isLoading ? (
        <div className="grid grid-cols-2 gap-2.5 pb-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="flex flex-col gap-1.5 animate-pulse">
              <div className="aspect-[2/3] w-full rounded-lg bg-gray-200" />
              <div className="h-2.5 bg-gray-200 rounded w-4/5" />
            </div>
          ))}
        </div>
      ) : recommendations.length === 0 ? (
        <div className="w-full flex items-center justify-center p-4">
          <span className="text-gray-400 italic text-xs text-center">
            Nessuna raccomandazione
          </span>
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-2.5 pb-4">
          {recommendations.slice(0, 12).map((rec) => {
            const coverUrl = resolveTrackerImageUrl(rec.cover_url, 'w300');
            const tracked = findTrackedBookForRecommendation(rec, allBooks);

            return (
              <button
                key={rec.id}
                type="button"
                onClick={() => onSelectRecommendation(rec)}
                className="group cursor-pointer flex flex-col gap-1 text-left focus:outline-none"
                title={
                  tracked
                    ? `${rec.title} (Già in libreria)`
                    : `${rec.title} — Clicca per anteprima`
                }
              >
                <div className="relative aspect-[2/3] w-full rounded-lg overflow-hidden bg-gray-100 shadow-xs border border-gray-200 transition-all group-hover:shadow-md group-hover:border-blue-400">
                  {coverUrl ? (
                    <img
                      src={coverUrl}
                      alt={rec.title}
                      className="w-full h-full object-cover transition-transform duration-300 group-hover:scale-105"
                      loading="lazy"
                    />
                  ) : (
                    <div className="w-full h-full flex flex-col items-center justify-center p-2 bg-gradient-to-br from-slate-100 to-slate-200 text-slate-400">
                      <BookOpen className="w-5 h-5 mb-1" />
                      <span className="text-[9px] font-bold text-center line-clamp-2 text-slate-500">
                        {rec.title}
                      </span>
                    </div>
                  )}

                  {tracked && (
                    <div
                      className="absolute top-1 right-1 w-5 h-5 rounded-full bg-emerald-600 text-white flex items-center justify-center shadow-sm border border-white"
                      title="Già nella tua libreria"
                    >
                      <Check className="w-3 h-3 stroke-[3]" />
                    </div>
                  )}
                </div>

                <p className="text-[11px] font-semibold text-gray-800 line-clamp-2 leading-tight group-hover:text-blue-600 transition-colors">
                  {rec.title}
                </p>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
};
