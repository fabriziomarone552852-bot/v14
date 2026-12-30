// src/components/trackers/books/detail/BookRecommendationsColumn.tsx
// Colonna destra "Consigliati" della tab Panoramica Libri:
// - Motore di Vita predefinito con copertine cliccabili, spunta verde se già in libreria e motivo discreto.
// - Pulsante discreto "Altri libri simili" (Big Book on-demand): MAI chiamato in automatico,
//   risultati tenuti solo nello stato locale della scheda aperta e scartati alla chiusura,
//   con link visibile a bigbookapi.com.
import React, { useState } from 'react';
import { BookOpen, Check, ExternalLink, Loader2, Sparkles } from 'lucide-react';
import type { BookWorkRecommendationItem } from '@/types/books';

export interface BookRecommendationsColumnProps {
  recommendations: ReadonlyArray<BookWorkRecommendationItem>;
  isLoading: boolean;
  isPreviewMode: boolean;
  onSelectRecommendation: (rec: BookWorkRecommendationItem) => void;
  // Big Book on-demand (solo al click su "Altri libri simili")
  canFetchSimilarLive: boolean;
  similarLiveItems: ReadonlyArray<BookWorkRecommendationItem> | null;
  similarLiveMessage: string | null;
  similarLiveAttributionUrl: string | null;
  isFetchingSimilarLive: boolean;
  onFetchSimilarLive: () => void;
}

const RecommendationPosterCard: React.FC<{
  rec: BookWorkRecommendationItem;
  onSelect: () => void;
}> = ({ rec, onSelect }) => {
  const [imgFailed, setImgFailed] = useState(false);

  return (
    <button
      type="button"
      onClick={onSelect}
      className="group cursor-pointer flex flex-col gap-1 text-left focus:outline-none"
      title={
        rec.in_user_library
          ? `${rec.title} (${rec.in_library_badge || 'Nella tua libreria'})`
          : `${rec.title}${rec.reason_label ? ` — ${rec.reason_label}` : ''}`
      }
    >
      <div className="relative aspect-[2/3] w-full rounded-lg overflow-hidden bg-gray-100 shadow-xs border border-gray-200 transition-all group-hover:shadow-md group-hover:border-blue-400">
        {rec.cover_url && !imgFailed ? (
          <img
            src={rec.cover_url}
            alt={rec.title}
            onError={() => setImgFailed(true)}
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

        {rec.in_user_library && (
          <div
            className="absolute top-1 right-1 w-5 h-5 rounded-full bg-emerald-600 text-white flex items-center justify-center shadow-sm border border-white"
            title={rec.in_library_badge || 'Nella tua libreria'}
          >
            <Check className="w-3 h-3 stroke-[3]" />
          </div>
        )}
      </div>

      <p className="text-[11px] font-semibold text-gray-800 line-clamp-2 leading-tight group-hover:text-blue-600 transition-colors">
        {rec.title}
      </p>
      {rec.reason_label && (
        <p className="text-[10px] text-gray-400 line-clamp-1 leading-tight" title={rec.reason_label}>
          {rec.reason_label}
        </p>
      )}
    </button>
  );
};

export const BookRecommendationsColumn: React.FC<BookRecommendationsColumnProps> = ({
  recommendations,
  isLoading,
  isPreviewMode,
  onSelectRecommendation,
  canFetchSimilarLive,
  similarLiveItems,
  similarLiveMessage,
  similarLiveAttributionUrl,
  isFetchingSimilarLive,
  onFetchSimilarLive,
}) => {
  const showBigBookResults = similarLiveItems !== null;

  return (
    <div className="w-[210px] shrink-0 border-l border-gray-200 pl-5 flex flex-col gap-3 overflow-y-auto modal-scrollbar">
      <h3 className="text-xs font-extrabold text-gray-500 uppercase tracking-wider">Consigliati</h3>

      {isPreviewMode ? (
        <p className="text-xs text-gray-400 italic py-4">
          Aggiungi il libro o apri un libro già presente in Vita per vedere i consigliati.
        </p>
      ) : isLoading ? (
        <div className="grid grid-cols-2 gap-2.5 pb-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="flex flex-col gap-1.5 animate-pulse">
              <div className="aspect-[2/3] w-full rounded-lg bg-gray-200" />
              <div className="h-2.5 bg-gray-200 rounded w-4/5" />
            </div>
          ))}
        </div>
      ) : recommendations.length === 0 ? (
        <div className="w-full flex items-center justify-center py-4">
          <span className="text-gray-400 italic text-xs text-center">Nessun consiglio disponibile</span>
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-2.5 pb-2">
          {recommendations.slice(0, 6).map((rec) => (
            <RecommendationPosterCard
              key={rec.item_key}
              rec={rec}
              onSelect={() => onSelectRecommendation(rec)}
            />
          ))}
        </div>
      )}

      {/* Big Book on-demand (discreto sotto i consigliati, mai automatico) */}
      {canFetchSimilarLive && (
        <div className="pt-2 border-t border-gray-200/80 flex flex-col gap-2.5 pb-4">
          {!showBigBookResults ? (
            <button
              type="button"
              disabled={isFetchingSimilarLive}
              onClick={onFetchSimilarLive}
              className="w-full inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-white border border-gray-200 text-[11px] font-bold text-gray-700 hover:border-blue-300 hover:text-blue-600 disabled:opacity-50 transition-colors cursor-pointer"
            >
              {isFetchingSimilarLive ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin text-blue-600" />
                  <span>Ricerca...</span>
                </>
              ) : (
                <>
                  <Sparkles className="w-3.5 h-3.5 text-indigo-500" />
                  <span>Altri libri simili</span>
                </>
              )}
            </button>
          ) : (
            <>
              <div className="flex items-center justify-between gap-1">
                <span className="text-[10px] font-extrabold uppercase tracking-wider text-gray-500">
                  Altri simili
                </span>
                <a
                  href={similarLiveAttributionUrl || 'https://bigbookapi.com'}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-0.5 text-[10px] text-gray-400 hover:text-blue-600 hover:underline"
                >
                  Big Book API
                  <ExternalLink className="w-2.5 h-2.5" />
                </a>
              </div>

              {similarLiveMessage && (
                <p className="text-[11px] text-gray-500 leading-snug">{similarLiveMessage}</p>
              )}

              {similarLiveItems.length > 0 && (
                <div className="grid grid-cols-2 gap-2.5">
                  {similarLiveItems.slice(0, 6).map((rec) => (
                    <RecommendationPosterCard
                      key={`bb-${rec.item_key}`}
                      rec={rec}
                      onSelect={() => onSelectRecommendation(rec)}
                    />
                  ))}
                </div>
              )}
            </>
          )}

          {!showBigBookResults && (
            <a
              href="https://bigbookapi.com"
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center justify-center gap-1 text-[10px] text-gray-400 hover:text-blue-600 hover:underline"
            >
              <span>Powered by Big Book API</span>
              <ExternalLink className="w-2.5 h-2.5" />
            </a>
          )}
        </div>
      )}
    </div>
  );
};
