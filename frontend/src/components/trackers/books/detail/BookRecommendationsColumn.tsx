// src/components/trackers/books/detail/BookRecommendationsColumn.tsx
// Colonna destra "Consigliati" della tab Panoramica Libri:
// - Riusa il componente condiviso TrackerRecommendationCard (titolo sovrapposto in basso su sfumatura,
//   max 2 righe, nessuna etichetta motivo sotto le copertine).
// - Pulsante discreto "Altri libri simili" (Big Book on-demand): MAI chiamato in automatico;
//   il credito a Big Book API compare SOLO dove compaiono i suoi risultati.
import React from 'react';
import { BookOpen, ExternalLink, Loader2, Sparkles } from 'lucide-react';
import { TrackerRecommendationCard } from '@/components/trackers/shared/detail/TrackerRecommendationCard';
import {
  findBookSummaryMatch,
  useBookLibraryRegistryVersion,
} from '@/utils/bookLibraryMembership';
import type { BookSummaryItem, BookWorkRecommendationItem } from '@/types/books';

export interface BookRecommendationsColumnProps {
  recommendations: ReadonlyArray<BookWorkRecommendationItem>;
  allUserBooks?: ReadonlyArray<BookSummaryItem>;
  isLoading: boolean;
  hasError?: boolean;
  onRetry?: () => void;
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

export const BookRecommendationsColumn: React.FC<BookRecommendationsColumnProps> = ({
  recommendations,
  allUserBooks = [],
  isLoading,
  hasError = false,
  onRetry,
  onSelectRecommendation,
  canFetchSimilarLive,
  similarLiveItems,
  similarLiveMessage,
  similarLiveAttributionUrl,
  isFetchingSimilarLive,
  onFetchSimilarLive,
}) => {
  const registryVersion = useBookLibraryRegistryVersion();
  void registryVersion;
  const showBigBookResults = similarLiveItems !== null;

  return (
    <div className="w-[210px] shrink-0 border-l border-gray-200 pl-5 flex flex-col gap-3 overflow-y-auto modal-scrollbar">
      <h3 className="text-xs font-extrabold text-gray-500 uppercase tracking-wider">Consigliati</h3>

      {isLoading && recommendations.length === 0 ? (
        <div className="w-full flex items-center justify-center p-4">
          <span className="text-gray-400 italic text-xs text-center">Caricamento...</span>
        </div>
      ) : hasError && recommendations.length === 0 ? (
        <div className="w-full flex flex-col items-center justify-center gap-2 p-3 text-center">
          <span className="text-gray-500 text-xs">Impossibile caricare i consigliati.</span>
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="px-2.5 py-1 rounded-lg bg-white border border-gray-200 text-[11px] font-bold text-blue-600 hover:bg-blue-50 transition-colors cursor-pointer"
            >
              Riprova
            </button>
          )}
        </div>
      ) : recommendations.length === 0 ? (
        <div className="w-full flex items-center justify-center p-4">
          <span className="text-gray-400 italic text-xs text-center">Nessuna raccomandazione</span>
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-2.5 pb-2">
          {recommendations.slice(0, 6).map((rec) => {
            const liveMatch = findBookSummaryMatch(allUserBooks, {
              workId: rec.open_work_id,
              title: rec.title,
              authors: rec.authors,
              isbn13: rec.isbn_13,
            });
            const inLib = Boolean(liveMatch) || (allUserBooks.length === 0 && rec.in_user_library);
            return (
              <TrackerRecommendationCard
                key={rec.item_key}
                title={rec.title}
                imageUrl={liveMatch?.cover_url || rec.cover_url}
                aspectClass="aspect-[2/3]"
                isInLibrary={inLib}
                inLibraryBadge={inLib ? rec.in_library_badge || 'Nella tua libreria' : null}
                fallbackIcon={<BookOpen className="w-6 h-6 -mt-4 opacity-50" />}
                onClick={() => onSelectRecommendation(rec)}
              />
            );
          })}
        </div>
      )}

      {/* Big Book on-demand (discreto sotto i consigliati, mai automatico; credito solo dove compaiono i risultati) */}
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
                {similarLiveItems.length > 0 && (
                  <a
                    href={similarLiveAttributionUrl || 'https://bigbookapi.com'}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-0.5 text-[10px] text-gray-400 hover:text-blue-600 hover:underline"
                  >
                    Big Book API
                    <ExternalLink className="w-2.5 h-2.5" />
                  </a>
                )}
              </div>

              {similarLiveMessage && (
                <p className="text-[11px] text-gray-500 leading-snug">{similarLiveMessage}</p>
              )}

              {similarLiveItems.length > 0 && (
                <div className="grid grid-cols-2 gap-2.5">
                  {similarLiveItems.slice(0, 6).map((rec) => (
                    <TrackerRecommendationCard
                      key={`bb-${rec.item_key}`}
                      title={rec.title}
                      imageUrl={rec.cover_url}
                      aspectClass="aspect-[2/3]"
                      isInLibrary={rec.in_user_library}
                      inLibraryBadge={rec.in_library_badge}
                      fallbackIcon={<BookOpen className="w-6 h-6 -mt-4 opacity-50" />}
                      onClick={() => onSelectRecommendation(rec)}
                    />
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
};
