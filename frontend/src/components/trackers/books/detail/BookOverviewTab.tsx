// src/components/trackers/books/detail/BookOverviewTab.tsx
// Tab Panoramica della scheda Libro allineata 1:1 a MovieOverviewTab:
// - Sinistra: riga Anno • Pagine/Durata • ✍️ autore cliccabile; titolo; selettore compatto edizione (solo in anteprima);
//   trama scrollabile (con trama Google on-demand offline-safe); box dati edizione in sola lettura + link fonte.
// - Destra: BookRecommendationsColumn (Motore di Vita + "Altri libri simili" discreto).
// - Nessun pulsante di stato o formato qui.
import React from 'react';
import { ExternalLink, Loader2, RefreshCw } from 'lucide-react';
import {
  BOOK_BINDING_LABELS,
  getBookFormatLabel,
  type BookEditionDetailItem,
  type BookSearchResult,
  type BookWorkRecommendationItem,
} from '@/types/books';
import {
  formatAudioMinutes,
  getBookLanguageLabel,
  getBookSourceAttribution,
  getBookSourceHumanName,
} from '@/utils/bookDisplayUtils';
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
  // Selettore edizione compatto (usato solo in modalità anteprima quando il gruppo ha > 1 edizione)
  previewEditions?: ReadonlyArray<BookSearchResult>;
  selectedPreviewEditionIdx?: number;
  onSelectPreviewEdition?: (idx: number) => void;
  // Autore cliccabile
  onAuthorClick?: (author: string) => void;
  // Consigliati + Big Book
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
    getBookLanguageLabel(ed.language),
    ed.publisher || null,
    ed.published_year ? String(ed.published_year) : null,
    ed.page_count ? `${ed.page_count} pag.` : null,
    getBookSourceHumanName(ed.source),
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

  const attribution = getBookSourceAttribution(editionMeta?.source, editionMeta?.sourceUrl);
  const bindingLabel =
    editionMeta?.bindingDetail === 'hardcover' || editionMeta?.bindingDetail === 'paperback'
      ? BOOK_BINDING_LABELS[editionMeta.bindingDetail]
      : null;

  const showMetaRow = Boolean(publishedYear || lengthLabel || authors.length > 0);

  return (
    <div className="flex h-full animate-fadeIn min-w-0 overflow-hidden text-left">
      {/* Colonna Sinistra (Metadati, Titolo, Trama scrollabile, Dati Edizione in sola lettura) */}
      <div className="flex-1 flex flex-col pr-6 min-w-0">
        {/* Riga metadati rapidi + Titolo */}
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
                          title={`Filtra libreria per ${author}`}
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

          {/* Scelta compatta dell'edizione in modalità anteprima (cambia copertina e dati senza aggiungere) */}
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

        {/* Trama Scrollabile (con gestione errore / offline pulita) */}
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
            <p className="italic text-gray-500">
              Trama non disponibile senza connessione.
            </p>
          ) : (
            <p className="italic text-gray-400">Nessuna trama disponibile.</p>
          )}
        </div>

        {/* Dati dell'edizione in sola lettura + link fonte in basso */}
        {editionMeta && (
          <div className="mt-auto shrink-0 pt-3 border-t border-gray-200 flex flex-col gap-2">
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-1.5 text-xs">
              <div>
                <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400 block">
                  Formato
                </span>
                <span className="font-semibold text-gray-800">
                  {getBookFormatLabel(editionMeta.format) || 'Carta'}
                  {bindingLabel ? ` (${bindingLabel})` : ''}
                </span>
              </div>
              <div>
                <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400 block">
                  Lingua
                </span>
                <span className="font-semibold text-gray-800">
                  {getBookLanguageLabel(editionMeta.language)}
                </span>
              </div>
              <div>
                <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400 block">
                  Editore
                </span>
                <span className="font-semibold text-gray-800 truncate block" title={editionMeta.publisher || undefined}>
                  {editionMeta.publisher || '—'}
                </span>
              </div>
              {editionMeta.isbn13 && (
                <div className="col-span-2">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400 block">
                    ISBN-13
                  </span>
                  <span className="font-mono font-semibold text-gray-700">{editionMeta.isbn13}</span>
                </div>
              )}
              {attribution && (
                <div className={editionMeta.isbn13 ? 'flex items-end justify-end' : 'col-span-2 sm:col-span-3 flex items-center'}>
                  {attribution.url ? (
                    <a
                      href={attribution.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:underline"
                    >
                      <span>{attribution.label}</span>
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  ) : (
                    <span className="text-xs text-gray-400">{attribution.label}</span>
                  )}
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Colonna Destra: Consigliati + "Altri libri simili" */}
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
