// src/components/trackers/books/BookProvisionalDetailModal.tsx
// Scheda provvisoria del libro per il Blocco 7A-BIS:
// copertina, titolo, autore, trama, dati edizione e azione funzionante "Inizia a leggere"
// (con data di oggi modificabile) sui libri "Da leggere". Nessun pulsante rotto (scheda completa nel 7B).
import React, { useEffect, useState } from 'react';
import { BookOpen, ExternalLink, Loader2, RefreshCw } from 'lucide-react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import { useBookGoogleOverview, useBookWorkDetail } from '@/hooks/queries/useBookQueries';
import { BOOK_BINDING_LABELS, getBookFormatLabel } from '@/types/books';
import {
  formatAudioMinutes,
  getBookLanguageLabel,
  getBookSourceAttribution,
  getTodayRomeDateString,
} from '@/utils/bookDisplayUtils';
import { getMediaStatusLabel } from '@/utils/mediaStatusTheme';

export interface BookProvisionalDetailModalProps {
  workId: number | null;
  onClose: () => void;
  isStartingReading?: boolean;
  onStartReading?: (workId: number, startedRomeDate: string) => Promise<void>;
}

export const BookProvisionalDetailModal: React.FC<BookProvisionalDetailModalProps> = ({
  workId,
  onClose,
  isStartingReading = false,
  onStartReading,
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
  const [startDate, setStartDate] = useState(getTodayRomeDateString());
  const [isStartPickerOpen, setIsStartPickerOpen] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);

  useEffect(() => {
    setImgFailed(false);
    setStartDate(getTodayRomeDateString());
    setIsStartPickerOpen(false);
    setStartError(null);
  }, [detail?.cover_url, workId, isOpen]);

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

  const isToRead = detail?.in_user_library && detail.tracking?.status === 'to_read';

  const handleStartReadingClick = async () => {
    if (!detail || !onStartReading) return;
    setStartError(null);
    try {
      await onStartReading(detail.work_id, startDate);
      onClose();
    } catch (err: unknown) {
      setStartError(err instanceof Error ? err.message : 'Impossibile avviare la lettura.');
    }
  };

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
            <div className="w-24 h-36 shrink-0 rounded-xl overflow-hidden bg-gray-100 border border-gray-200 shadow-sm">
              {detail.cover_url && !imgFailed ? (
                <img
                  src={detail.cover_url}
                  alt={detail.canonical_title}
                  onError={() => setImgFailed(true)}
                  className="w-full h-full object-cover"
                />
              ) : (
                <img src="/no-poster.png" alt="No cover" className="w-full h-full object-cover opacity-50" />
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

          {/* Azione "Inizia a leggere" con data di oggi modificabile sui libri Da leggere */}
          {isToRead && onStartReading && (
            <div className="rounded-xl bg-blue-50/60 border border-blue-200 p-3.5 space-y-2.5">
              <div className="flex flex-col sm:flex-row sm:items-center gap-2.5">
                <div className="flex-1 min-w-0">
                  <label className="block text-[11px] font-bold text-blue-900 uppercase mb-1">
                    Data di inizio lettura
                  </label>
                  <DatePicker
                    value={startDate}
                    onChange={(d) => setStartDate(d)}
                    isOpen={isStartPickerOpen}
                    onClose={() => setIsStartPickerOpen(false)}
                    onToggle={() => setIsStartPickerOpen((v) => !v)}
                    usePortal={true}
                  />
                </div>
                <button
                  type="button"
                  disabled={isStartingReading}
                  onClick={handleStartReadingClick}
                  className="sm:self-end inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-sm font-bold shadow-xs transition-colors cursor-pointer shrink-0"
                >
                  <BookOpen className="w-4 h-4" />
                  {isStartingReading ? 'Avvio...' : 'Inizia a leggere'}
                </button>
              </div>
              {startError && (
                <p role="alert" className="text-xs text-red-600 font-medium">
                  {startError}
                </p>
              )}
            </div>
          )}

          {/* Trama */}
          <div className="rounded-xl bg-gray-50 border border-gray-200 p-3.5 text-sm text-gray-700 leading-relaxed max-h-48 overflow-y-auto modal-scrollbar">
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
        </div>
      ) : null}
    </BaseModal>
  );
};

export default BookProvisionalDetailModal;
