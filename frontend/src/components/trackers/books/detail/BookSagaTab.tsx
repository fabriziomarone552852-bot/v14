// src/components/trackers/books/detail/BookSagaTab.tsx
// Tab "Saga" completa della scheda Libro allineata 1:1 a MovieSagaTab (Blocco 7B-3-BIS Punto 3):
// - Mostra subito TUTTI i volumi conosciuti (anche con 1 solo libro in libreria e anche in anteprima).
// - Copertina, titolo italiano, numero (omesso se ordine dubbio), spunta verde e bordo stato sincronizzati
//   via `findBookSummaryMatch`, badge "In uscita" per volumi non ancora usciti.
// - Toccando un volume esterno apre la sua anteprima con "+"; "+" aggiunge solo quel volume.
import React, { useEffect, useState } from 'react';
import { BookOpen, RefreshCw } from 'lucide-react';
import type { BookSummaryItem } from '@/types/books';
import type { BookSagaFullItem, BookSagaFullVolumeItem } from '@/types/bookSocial';
import { getMediaBorderClass, getMediaStatusConfig } from '@/utils/mediaStatusTheme';
import {
  findBookSummaryMatch,
  useBookLibraryRegistryVersion,
} from '@/utils/bookLibraryMembership';

export interface BookSagaTabProps {
  sagas: ReadonlyArray<BookSagaFullItem>;
  allUserBooks: ReadonlyArray<BookSummaryItem>;
  currentWorkId: number | null;
  isLoading: boolean;
  hasError?: boolean;
  sourceUnavailable?: boolean;
  onRetry?: () => void;
  onSelectVolume: (volume: BookSagaFullVolumeItem) => void;
  onQuickAddVolume?: (volume: BookSagaFullVolumeItem) => void;
}

export const BookSagaTab: React.FC<BookSagaTabProps> = ({
  sagas,
  allUserBooks,
  currentWorkId,
  isLoading,
  hasError = false,
  sourceUnavailable = false,
  onRetry,
  onSelectVolume,
  onQuickAddVolume,
}) => {
  const registryVersion = useBookLibraryRegistryVersion();
  void registryVersion;

  const getSagaKey = (s: BookSagaFullItem): string =>
    s.saga_qid || (s.saga_id != null ? `db:${s.saga_id}` : s.name);

  const [selectedSagaKey, setSelectedSagaKey] = useState<string | null>(
    sagas[0] ? getSagaKey(sagas[0]) : null
  );

  useEffect(() => {
    if (sagas.length === 0) {
      setSelectedSagaKey(null);
      return;
    }
    if (!sagas.some((s) => getSagaKey(s) === selectedSagaKey)) {
      setSelectedSagaKey(getSagaKey(sagas[0]));
    }
  }, [sagas, selectedSagaKey]);

  if (hasError && sagas.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-3 text-center p-6">
        <p className="text-sm font-semibold text-red-700">
          Impossibile caricare la saga in questo momento.
        </p>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-bold hover:bg-blue-700 cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Riprova
          </button>
        )}
      </div>
    );
  }

  if (isLoading && sagas.length === 0) {
    return (
      <div className="flex items-center justify-center h-64 text-gray-400 text-sm">
        Caricamento saga...
      </div>
    );
  }

  const activeSaga = sagas.find((s) => getSagaKey(s) === selectedSagaKey) ?? sagas[0] ?? null;

  if (!activeSaga || activeSaga.volumes.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-64 p-8 text-center animate-fadeIn">
        <div className="w-16 h-16 rounded-full bg-blue-50 text-blue-500 flex items-center justify-center mb-3">
          <BookOpen className="w-8 h-8" />
        </div>
        <h4 className="text-base font-bold text-gray-800">Nessuna saga collegata</h4>
        <p className="text-xs text-gray-500 max-w-sm mt-1">
          Puoi collegare questo libro a una saga dal menu in alto a destra.
        </p>
      </div>
    );
  }

  // Ricalcolo live dei volumi letti usando `allUserBooks` come unica fonte di verità:
  // il libro attualmente aperto si riconosce SEMPRE con spunta, stato di lettura e bordo blu `isCurrent`.
  const currentUserBook =
    currentWorkId != null ? allUserBooks.find((b) => b.work_id === currentWorkId) ?? null : null;

  const resolvedVolumes = activeSaga.volumes.map((vol) => {
    const matched = findBookSummaryMatch(allUserBooks, {
      workId: vol.work_id,
      title: vol.title,
      originalTitle: vol.original_title,
      authors: vol.authors,
      isbn13: vol.isbn_13,
      appleTrackId: vol.apple_track_id,
      openLibraryWorkId: vol.openlibrary_work_id,
    });
    const isCurrent = Boolean(
      vol.is_current ||
        (currentWorkId != null &&
          ((vol.work_id != null && vol.work_id === currentWorkId) ||
            (matched && matched.work_id === currentWorkId)))
    );
    const liveMatch = matched ?? (isCurrent ? currentUserBook : null);
    const inLibrary = Boolean(liveMatch || vol.in_user_library);
    const status = liveMatch?.status ?? vol.user_status ?? (inLibrary ? 'to_read' : null);
    const isRead = Boolean((liveMatch && (liveMatch.status === 'read' || liveMatch.read_count > 0)) || vol.is_read);
    return { vol, liveMatch, inLibrary, status, isRead, isCurrent };
  });

  const isSideVolume = (vol: BookSagaFullVolumeItem): boolean => {
    if (vol.is_novella_or_prologue) return true;
    if (vol.position) {
      const parsed = Number(String(vol.position).trim().replace(',', '.'));
      if (Number.isFinite(parsed) && (parsed < 1 || !Number.isInteger(parsed))) return true;
    }
    return false;
  };
  const mainReleased = resolvedVolumes.filter(
    (x) => !isSideVolume(x.vol) && !x.vol.is_unreleased
  );
  const totalReliable = activeSaga.total_reliable ?? Boolean(activeSaga.saga_qid);
  const totalCount = mainReleased.length;
  const readCount = mainReleased.filter((x) => x.isRead).length;
  const progressPercent =
    totalReliable && totalCount > 0 ? Math.min(100, Math.round((readCount / totalCount) * 100)) : 0;
  const leadCover =
    resolvedVolumes.find((x) => Boolean(x.liveMatch?.cover_url || x.vol.cover_url))?.liveMatch?.cover_url ??
    resolvedVolumes.find((x) => Boolean(x.vol.cover_url))?.vol.cover_url ??
    null;

  return (
    <div className="flex flex-col gap-5 animate-fadeIn text-left pb-4">
      {sagas.length > 1 && (
        <div className="flex flex-wrap items-center gap-2">
          {sagas.map((s) => {
            const key = getSagaKey(s);
            return (
              <button
                key={key}
                type="button"
                onClick={() => setSelectedSagaKey(key)}
                className={`px-3 py-1.5 rounded-full text-xs font-bold border transition-colors cursor-pointer ${
                  key === getSagaKey(activeSaga)
                    ? 'bg-blue-600 text-white border-blue-600 shadow-xs'
                    : 'bg-white text-gray-700 border-gray-200 hover:border-blue-300'
                }`}
              >
                {s.name} ({s.volumes.length})
              </button>
            );
          })}
        </div>
      )}

      {/* Banner Saga identico a MovieSagaTab */}
      <div className="relative rounded-2xl overflow-hidden bg-gradient-to-r from-blue-900 via-indigo-900 to-purple-900 text-white p-5 shadow-md flex flex-col md:flex-row items-center gap-4">
        {leadCover && (
          <img
            src={leadCover}
            alt={activeSaga.name}
            className="w-16 h-24 object-cover rounded-lg shadow-md shrink-0 border border-white/20"
          />
        )}
        <div className="flex-1 min-w-0 flex flex-col gap-1.5 text-center md:text-left">
          <span className="text-[10px] font-black uppercase tracking-widest text-blue-300">
            Saga
          </span>
          <h3 className="text-xl font-black text-white leading-tight drop-shadow-sm truncate">
            {activeSaga.name}
          </h3>
          <p className="text-xs text-blue-100/80">
            {totalReliable
              ? `${totalCount} ${totalCount === 1 ? 'libro' : 'libri'} • ${readCount} ${
                  readCount === 1 ? 'letto' : 'letti'
                } (${progressPercent}%)`
              : `${readCount} ${readCount === 1 ? 'letto' : 'letti'}`}
            {activeSaga.order_is_uncertain ? ' • Ordine di pubblicazione' : ''}
          </p>

          {totalReliable && (
            <div className="w-full bg-white/20 rounded-full h-2 mt-1 overflow-hidden">
              <div
                className="bg-blue-400 h-full rounded-full transition-all duration-500"
                style={{ width: `${progressPercent}%` }}
              />
            </div>
          )}
        </div>
      </div>

      {(sourceUnavailable || activeSaga.source_unavailable) && (
        <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-xl px-3 py-2">
          Elenco online temporaneamente non raggiungibile: vengono mostrati i volumi già noti in Vita.
        </p>
      )}

      {/* Griglia Libri della Saga identica a MovieSagaTab */}
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3.5 sm:gap-4 content-start">
        {resolvedVolumes.map(({ vol, liveMatch, inLibrary, status, isCurrent }) => {
          const borderClass = getMediaBorderClass(inLibrary ? status || 'to_read' : 'untracked', 'Book');
          const coverUrl = liveMatch?.cover_url || vol.cover_url;
          const posBadge = !activeSaga.order_is_uncertain && vol.position ? `#${vol.position}` : null;
          const statusLabel = inLibrary && status ? getMediaStatusConfig(status, 'Book').labels.books : null;

          return (
            <div
              key={vol.item_key}
              onClick={() => onSelectVolume(vol)}
              className="flex flex-col group cursor-pointer w-full relative z-0 hover:z-20 select-none"
            >
              <div
                className={`relative aspect-[2/3] w-full rounded-xl overflow-hidden bg-gray-900 shadow-sm border-[3px] transition-all duration-300 group-hover:scale-105 ${borderClass} ${
                  isCurrent
                    ? 'ring-4 ring-blue-500 ring-offset-2 ring-offset-white shadow-xl shadow-blue-500/40 z-10'
                    : ''
                }`}
              >
                {coverUrl ? (
                  <img
                    src={coverUrl}
                    alt={vol.title}
                    className="w-full h-full object-cover"
                    loading="lazy"
                    onError={(e) => {
                      const img = e.currentTarget;
                      if (vol.cover_url && img.src !== vol.cover_url) {
                        img.src = vol.cover_url;
                      } else {
                        img.style.display = 'none';
                      }
                    }}
                  />
                ) : (
                  <div className="w-full h-full flex flex-col items-center justify-center p-3 bg-gradient-to-br from-slate-800 to-slate-900 text-slate-400">
                    <BookOpen className="w-6 h-6 mb-1 opacity-60" />
                  </div>
                )}

                <div className="absolute inset-0 bg-gradient-to-t from-black/95 via-black/35 to-transparent pointer-events-none" />

                {vol.is_unreleased && (
                  <span className="absolute top-2 left-2 z-10 px-2 py-0.5 rounded-md bg-amber-500/90 text-white text-[10px] font-extrabold uppercase tracking-wide shadow-sm">
                    In uscita
                  </span>
                )}

                {/* Pulsante rapido + / ✓ identico a MovieSagaTab */}
                <div
                  className={`absolute top-2 right-2 z-10 transition-opacity duration-200 ${
                    inLibrary ? 'opacity-100' : 'opacity-75 sm:opacity-0 sm:group-hover:opacity-100'
                  }`}
                >
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      if (!inLibrary) onQuickAddVolume?.(vol);
                    }}
                    className={`w-8 h-8 sm:w-9 sm:h-9 flex items-center justify-center rounded-xl transition-all active:scale-95 cursor-pointer ${
                      inLibrary
                        ? 'bg-emerald-500 border-2 border-solid border-emerald-500 text-white shadow-md'
                        : 'bg-white/40 backdrop-blur-md border-2 border-dashed border-white/80 text-white hover:border-blue-500 hover:text-blue-500 hover:bg-blue-50/90 shadow-sm'
                    }`}
                    title={inLibrary ? 'Nella tua libreria' : 'Aggiungi a Da leggere'}
                    aria-label={inLibrary ? 'Nella tua libreria' : `Aggiungi ${vol.title}`}
                  >
                    {inLibrary ? (
                      <svg className="w-4 h-4 sm:w-5 sm:h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
                      </svg>
                    ) : (
                      <svg className="w-4 h-4 sm:w-5 sm:h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M12 4v16m8-8H4" />
                      </svg>
                    )}
                  </button>
                </div>

                {/* Posizione in saga + Titolo + Stato in basso */}
                <div className="absolute bottom-0 inset-x-0 p-3 pointer-events-none flex flex-col justify-end text-left">
                  <div className="flex items-center gap-1.5 mb-0.5 flex-wrap">
                    {posBadge && (
                      <span className="text-[11px] font-bold text-gray-200 drop-shadow-sm">
                        {posBadge}
                      </span>
                    )}
                    {vol.published_year && (
                      <span className="text-[10px] font-semibold text-gray-300/90 drop-shadow-sm">
                        {vol.published_year}
                      </span>
                    )}
                  </div>
                  <h4 className="font-bold text-white line-clamp-2 text-sm leading-tight drop-shadow-md">
                    {vol.title}
                  </h4>
                  {statusLabel && (
                    <span className="text-[10px] font-bold text-emerald-300 mt-0.5 drop-shadow-sm">
                      {statusLabel}
                    </span>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
