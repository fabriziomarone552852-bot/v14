// src/components/trackers/books/BookProvisionalDetailModal.tsx
// Scheda provvisoria del libro per il Blocco 7A: copertina, titolo, autore, trama e dati edizione.
// Nessun pulsante rotto o finto (la scheda completa arriverà nel Blocco 7B).
import React, { useEffect, useState } from 'react';
import { ExternalLink, Loader2, RefreshCw } from 'lucide-react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { useBookGoogleOverview, useBookWorkDetail } from '@/hooks/queries/useBookQueries';
import { BOOK_BINDING_LABELS, getBookFormatLabel } from '@/types/books';
import {
  formatAudioMinutes,
  getBookLanguageLabel,
  getBookSourceAttribution,
} from '@/utils/bookDisplayUtils';
import { getMediaStatusLabel } from '@/utils/mediaStatusTheme';

export interface BookProvisionalDetailModalProps {
  workId: number | null;
  onClose: () => void;
}

export const BookProvisionalDetailModal: React.FC<BookProvisionalDetailModalProps> = ({
  workId,
  onClose,
}) => {
  const isOpen = typeof workId === 'number' && workId > 0;
  const detailQuery = useBookWorkDetail(workId, { enabled: isOpen });
  const detail = detailQuery.data;

  const shouldFetchGoogleOverview = Boolean(
    isOpen && detail && !detail.overview && detail.google_overview_available
  );
  const googleOverviewQuery = useBookGoogleOverview(workId, {
    enabled: shouldFetchGoogleOverview,
  });

  const [imgFailed, setImgFailed] = useState(false);

  useEffect(() => {
    setImgFailed(false);
  }, [detail?.cover_url, workId]);

  if (!isOpen) return null;

  const activeEdition =
    detail?.editions.find((e) => e.id === detail.tracking?.edition_id) ??
    detail?.editions.find((e) => e.is_default_italian) ??
    detail?.editions[0] ??
    null;

  const resolvedOverview = detail?.overview || googleOverviewQuery.data?.overview || null;
  const overviewAttribution = detail?.overview
    ? getBookSourceAttribution(detail.overview_source, activeEdition?.source_url)
    : googleOverviewQuery.data?.available
    ? getBookSourceAttribution('google_books', googleOverviewQuery.data.source_url)
    : getBookSourceAttribution(activeEdition?.source, activeEdition?.source_url);

  const bindingLabel =
    activeEdition?.binding_detail === 'hardcover' || activeEdition?.binding_detail === 'paperback'
      ? BOOK_BINDING_LABELS[activeEdition.binding_detail]
      : null;

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title={detail?.canonical_title || 'Scheda libro'}
      maxWidthClass="max-w-xl"
      footer={
        <div className="flex items-center justify-between gap-3">
          {overviewAttribution?.url ? (
            <a
              href={overviewAttribution.url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline"
            >
              {overviewAttribution.label}
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          ) : (
            <span className="text-xs text-gray-400">Scheda provvisoria</span>
          )}
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-bold text-gray-700 bg-gray-100 hover:bg-gray-200 rounded-xl cursor-pointer"
          >
            Chiudi
          </button>
        </div>
      }
    >
      {detailQuery.isLoading && !detail ? (
        <div className="py-12 flex flex-col items-center justify-center gap-2 text-blue-600">
          <Loader2 className="w-7 h-7 animate-spin" />
          <span className="text-sm font-medium">Caricamento scheda...</span>
        </div>
      ) : detailQuery.isError && !detail ? (
        <div className="py-8 text-center space-y-3">
          <p className="text-sm text-red-600 font-medium">
            Impossibile caricare la scheda del libro.
          </p>
          <button
            type="button"
            onClick={() => void detailQuery.refetch()}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-bold cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Riprova
          </button>
        </div>
      ) : detail ? (
        <div className="space-y-4">
          <div className="flex gap-4">
            <div className="w-24 h-36 shrink-0 rounded-xl overflow-hidden bg-slate-800 border border-gray-200 shadow-sm">
              {detail.cover_url && !imgFailed ? (
                <img
                  src={detail.cover_url}
                  alt={detail.canonical_title}
                  onError={() => setImgFailed(true)}
                  className="w-full h-full object-cover"
                />
              ) : (
                <div className="w-full h-full p-2 flex flex-col justify-center bg-gradient-to-br from-slate-700 to-slate-900 text-white">
                  <p className="text-xs font-bold leading-snug line-clamp-4">
                    {detail.canonical_title}
                  </p>
                  {detail.authors.length > 0 && (
                    <p className="text-[10px] text-slate-300 line-clamp-2 mt-1">
                      {detail.authors.join(', ')}
                    </p>
                  )}
                </div>
              )}
            </div>

            <div className="flex-1 min-w-0 space-y-1.5">
              <h3 className="text-lg font-extrabold text-gray-900 leading-tight">
                {detail.canonical_title}
              </h3>
              {detail.subtitle && <p className="text-xs text-gray-500">{detail.subtitle}</p>}
              {detail.authors.length > 0 && (
                <p className="text-sm font-semibold text-gray-700">{detail.authors.join(', ')}</p>
              )}

              <div className="flex flex-wrap gap-1.5 pt-1 text-xs">
                {detail.tracking?.status && (
                  <span className="px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200 font-bold">
                    {getMediaStatusLabel(detail.tracking.status, null, 'books')}
                  </span>
                )}
                {detail.genres &&
                  detail.genres
                    .split(',')
                    .map((g) => g.trim())
                    .filter(Boolean)
                    .slice(0, 4)
                    .map((g) => (
                      <span key={g} className="px-2 py-0.5 rounded-full bg-gray-100 text-gray-700">
                        {g}
                      </span>
                    ))}
              </div>
            </div>
          </div>

          {/* Trama */}
          <div className="rounded-xl bg-gray-50 border border-gray-200 p-3.5 text-sm text-gray-700 leading-relaxed">
            {googleOverviewQuery.isFetching && !resolvedOverview ? (
              <div className="flex items-center gap-2 text-xs text-blue-600">
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>Caricamento trama...</span>
              </div>
            ) : resolvedOverview ? (
              <p className="whitespace-pre-line">{resolvedOverview}</p>
            ) : googleOverviewQuery.data?.message ? (
              <p className="text-xs text-gray-500 italic">{googleOverviewQuery.data.message}</p>
            ) : (
              <p className="text-xs text-gray-500 italic">Nessuna trama disponibile.</p>
            )}
          </div>

          {/* Dati dell'edizione */}
          {activeEdition && (
            <div className="rounded-xl border border-gray-200 p-3.5 space-y-2">
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-gray-500">
                Dati dell’edizione
              </h4>
              <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs">
                <div>
                  <span className="text-gray-500">Formato:</span>{' '}
                  <strong className="text-gray-800">
                    {getBookFormatLabel(activeEdition.format) || 'Carta'}
                    {bindingLabel ? ` (${bindingLabel})` : ''}
                  </strong>
                </div>
                <div>
                  <span className="text-gray-500">Lingua:</span>{' '}
                  <strong className="text-gray-800">
                    {getBookLanguageLabel(activeEdition.language)}
                  </strong>
                </div>
                {activeEdition.publisher && (
                  <div className="col-span-2">
                    <span className="text-gray-500">Editore:</span>{' '}
                    <strong className="text-gray-800">{activeEdition.publisher}</strong>
                  </div>
                )}
                {activeEdition.published_year && (
                  <div>
                    <span className="text-gray-500">Anno:</span>{' '}
                    <strong className="text-gray-800">{activeEdition.published_year}</strong>
                  </div>
                )}
                {activeEdition.page_count && (
                  <div>
                    <span className="text-gray-500">Pagine:</span>{' '}
                    <strong className="text-gray-800">{activeEdition.page_count}</strong>
                  </div>
                )}
                {activeEdition.audio_duration_minutes && (
                  <div>
                    <span className="text-gray-500">Durata:</span>{' '}
                    <strong className="text-gray-800">
                      {formatAudioMinutes(activeEdition.audio_duration_minutes)}
                    </strong>
                  </div>
                )}
                {activeEdition.isbn_13 && (
                  <div className="col-span-2">
                    <span className="text-gray-500">ISBN-13:</span>{' '}
                    <strong className="font-mono text-gray-800">{activeEdition.isbn_13}</strong>
                  </div>
                )}
              </div>
            </div>
          )}

          <p className="text-[11px] text-gray-400 text-center">
            La scheda completa con recensioni, citazioni, saghe e possesso arriverà nel prossimo aggiornamento.
          </p>
        </div>
      ) : null}
    </BaseModal>
  );
};

export default BookProvisionalDetailModal;
