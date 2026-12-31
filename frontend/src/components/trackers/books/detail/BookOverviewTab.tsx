// src/components/trackers/books/detail/BookOverviewTab.tsx
// Tab Panoramica della scheda Libro allineata 1:1 a MovieOverviewTab:
// - Sinistra: riga Anno • Pagine/Durata • ✍️ autore cliccabile; titolo; selettore compatto edizione (solo in anteprima);
//   trama scrollabile; riga unica dati edizione (BookEditionMetaRow) con piccola icona ⓘ fonte.
// - Destra: BookRecommendationsColumn condiviso (senza etichette motivo, Big Book solo su click).
import React from 'react';
import { Loader2, RefreshCw } from 'lucide-react';
import {
  getBookFormatLabel,
  type BookEditionDetailItem,
  type BookSearchResult,
  type BookWorkRecommendationItem,
} from '@/types/books';
import { formatAudioMinutes, getBookLanguageCode3 } from '@/utils/bookDisplayUtils';
import { BookEditionMetaRow, type BookSourceUsedEntry } from './BookEditionMetaRow';
import { BookRecommendationsColumn } from './BookRecommendationsColumn';

export interface BookOverviewEditionMeta {
  format: string | null;
  bindingDetail?: string | null;
  language: string | null;
  publisher: string | null;
  publishedYear: number | null;
  pageCount: number | null;
  audioDurationMinutes: number | null;
  isbn13: string | null;
  source: string | null;
  sourceUrl: string | null;
}

export interface BookOverviewTabProps {
  title: string;
  originalTitle?: string | null;
  subtitle?: string | null;
  authors: ReadonlyArray<string>;
  publishedYear?: number | null;
  effectiveTotalPages?: number | null;
  effectiveTotalMinutes?: number | null;
  overview?: string | null;
  overviewNotice?: string | null;
  isLoadingDetails: boolean;
  isLoadingOverview: boolean;
  isOfflineUnavailable?: boolean;
  hasLoadError?: boolean;
  onRetryLoad?: () => void;
  editionMeta: BookOverviewEditionMeta | null;
  sourcesUsed?: ReadonlyArray<BookSourceUsedEntry>;
  previewEditions?: ReadonlyArray<BookSearchResult>;
  selectedPreviewEditionIdx?: number;
  onSelectPreviewEdition?: (idx: number) => void;
  onAuthorClick?: (author: string) => void;
  isPreviewMode: boolean;
  recommendations: ReadonlyArray<BookWorkRecommendationItem>;
  isLoadingRecommendations: boolean;
  onSelectRecommendation: (rec: BookWorkRecommendationItem) => void;
  canFetchSimilarLive: boolean;
  similarLiveItems: ReadonlyArray<BookWorkRecommendationItem> | null;
  similarLiveMessage: string | null;
  similarLiveAttributionUrl: string | null;
  isFetchingSimilarLive: boolean;
  onFetchSimilarLive: () => void;
}

function formatPreviewEditionOption(ed: BookSearchResult): string {
  return [
    getBookFormatLabel(ed.format) || 'Carta',
    getBookLanguageCode3(ed.language),
    ed.publisher || null,
    ed.published_year ? String(ed.published_year) : null,
    ed.page_count ? `${ed.page_count} pag.` : null,
  ]
    .filter(Boolean)
    .join(' · ');
}

export function buildEditionMetaFromDetail(
  ed: BookEditionDetailItem | null | undefined
): BookOverviewEditionMeta | null {
  if (!ed) return null;
  return {
    format: ed.format,
    bindingDetail: ed.binding_detail,
    language: ed.language,
    publisher: ed.publisher,
    publishedYear: ed.published_year,
    pageCount: ed.page_count,
    audioDurationMinutes: ed.audio_duration_minutes,
    isbn13: ed.isbn_13,
    source: ed.source,
    sourceUrl: ed.source_url,
  };
}

export const BookOverviewTab: React.FC<BookOverviewTabProps> = ({
  title,
  originalTitle,
  subtitle,
  authors,
  publishedYear,
  effectiveTotalPages,
  effectiveTotalMinutes,
  overview,
  overviewNotice,
  isLoadingDetails,
  isLoadingOverview,
  isOfflineUnavailable = false,
  hasLoadError = false,
  onRetryLoad,
  editionMeta,
  sourcesUsed,
  previewEditions,
  selectedPreviewEditionIdx = 0,
  onSelectPreviewEdition,
  onAuthorClick,
  isPreviewMode,
  recommendations,
  isLoadingRecommendations,
  onSelectRecommendation,
  canFetchSimilarLive,
  similarLiveItems,
  similarLiveMessage,
  similarLiveAttributionUrl,
  isFetchingSimilarLive,
  onFetchSimilarLive,
}) => {
  const isAudiobook = editionMeta?.format === 'audiobook';
  const lengthLabel = isAudiobook
    ? effectiveTotalMinutes
      ? formatAudioMinutes(effectiveTotalMinutes)
      : editionMeta?.audioDurationMinutes
      ? formatAudioMinutes(editionMeta.audioDurationMinutes)
      : null
    : effectiveTotalPages
    ? `${effectiveTotalPages} pag.`
    : editionMeta?.pageCount
    ? `${editionMeta.pageCount} pag.`
    : null;

  const showMetaRow = Boolean(publishedYear || lengthLabel || authors.length > 0);

  return (
    <div className="flex h-full animate-fadeIn min-w-0 overflow-hidden text-left">
      <div className="flex-1 flex flex-col pr-6 min-w-0">
        <div className="flex flex-col gap-1 shrink-0">
          {showMetaRow && (
            <div className="flex items-center gap-2 flex-wrap text-xs text-gray-500 font-medium">
              {publishedYear && (
                <span className="font-semibold tracking-wider">{publishedYear}</span>
              )}
              {lengthLabel && (
                <span>
                  {publishedYear ? '• ' : ''}
                  {lengthLabel}
                </span>
              )}
              {authors.length > 0 && (
                <span className="inline-flex items-center gap-1 flex-wrap">
                  {(publishedYear || lengthLabel) && <span>•</span>}
                  <span className="not-italic" aria-hidden="true">
                    ✍️
                  </span>
                  {authors.map((author, idx) => (
                    <React.Fragment key={`${author}-${idx}`}>
                      {idx > 0 && <span>,</span>}
                      {onAuthorClick ? (
                        <button
                          type="button"
                          onClick={() => onAuthorClick(author)}
                          className="font-semibold text-gray-700 hover:text-blue-600 hover:underline transition-colors cursor-pointer"
                          title={`Scheda autore: ${author}`}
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
          )}

          <h2 className="text-2xl font-extrabold text-gray-900 leading-tight break-words">
            {title}
          </h2>

          {subtitle && subtitle !== title && (
            <p className="text-xs text-gray-500 font-medium">{subtitle}</p>
          )}

          {originalTitle && originalTitle !== title && (
            <p className="text-xs text-gray-500 italic font-medium">
              Titolo originale: {originalTitle}
            </p>
          )}

          {previewEditions && previewEditions.length > 1 && onSelectPreviewEdition && (
            <div className="mt-2 flex items-center gap-2 bg-white border border-gray-200 rounded-xl px-3 py-1.5 shadow-2xs">
              <label
                htmlFor="book-detail-preview-edition"
                className="text-[11px] font-bold text-gray-600 shrink-0"
              >
                Edizione ({previewEditions.length})
              </label>
              <select
                id="book-detail-preview-edition"
                value={selectedPreviewEditionIdx}
                onChange={(e) => onSelectPreviewEdition(Number(e.target.value))}
                className="flex-1 min-w-0 bg-transparent text-xs font-medium text-gray-800 focus:outline-none cursor-pointer"
              >
                {previewEditions.map((ed, idx) => (
                  <option key={`${ed.source}-${ed.external_id}-${idx}`} value={idx}>
                    {formatPreviewEditionOption(ed)}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        {/* Trama Scrollabile */}
        <div className="mt-4 mb-4 text-sm text-gray-700 leading-relaxed overflow-y-auto custom-scrollbar flex-1 min-h-0 pr-2">
          {hasLoadError && !overview ? (
            <div className="flex items-center justify-between gap-3 p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
              <span>Impossibile caricare i dettagli del libro in questo momento.</span>
              {onRetryLoad && (
                <button
                  type="button"
                  onClick={onRetryLoad}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-red-200 font-bold text-red-700 hover:bg-red-50 cursor-pointer shrink-0"
                >
                  <RefreshCw className="w-3 h-3" />
                  Riprova
                </button>
              )}
            </div>
          ) : (isLoadingDetails || isLoadingOverview) && !overview ? (
            <div className="flex items-center gap-2 text-xs text-blue-600 py-2">
              <Loader2 className="w-4 h-4 animate-spin shrink-0" />
              <span>Caricamento trama...</span>
            </div>
          ) : overview ? (
            <p className="whitespace-pre-line">{overview}</p>
          ) : overviewNotice ? (
            <p className="italic text-gray-500">{overviewNotice}</p>
          ) : isOfflineUnavailable ? (
            <p className="italic text-gray-500">Trama non disponibile senza connessione.</p>
          ) : (
            <p className="italic text-gray-400">Nessuna trama disponibile.</p>
          )}
        </div>

        {editionMeta && <BookEditionMetaRow editionMeta={editionMeta} sourcesUsed={sourcesUsed} />}
      </div>

      <BookRecommendationsColumn
        recommendations={recommendations}
        isLoading={isLoadingRecommendations}
        isPreviewMode={isPreviewMode}
        onSelectRecommendation={onSelectRecommendation}
        canFetchSimilarLive={canFetchSimilarLive}
        similarLiveItems={similarLiveItems}
        similarLiveMessage={similarLiveMessage}
        similarLiveAttributionUrl={similarLiveAttributionUrl}
        isFetchingSimilarLive={isFetchingSimilarLive}
        onFetchSimilarLive={onFetchSimilarLive}
      />
    </div>
  );
};
