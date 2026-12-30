// src/components/trackers/books/detail/BookSagaTab.tsx
// Tab "Saga" della scheda Libro allineata 1:1 a MovieSagaTab:
// - Banner gradiente blu/viola con copertina e barra avanzamento.
// - Selettore saga se il libro appartiene a più saghe con > 1 libro.
// - Segnalazioni compatte: prossimo volume, volumi abbandonati, volumi mancanti.
// - Griglia 2/3/4/5 colonne con bordo stato, ring blu sul libro aperto e tasto + / ✓.
import React, { useEffect, useState } from 'react';
import { AlertTriangle, BookOpen, RefreshCw } from 'lucide-react';
import type { BookSagaSummaryItem } from '@/types/bookSocial';
import { getMediaBorderClass } from '@/utils/mediaStatusTheme';

export interface BookSagaTabProps {
  sagas: ReadonlyArray<BookSagaSummaryItem>;
  currentWorkId: number;
  isLoading: boolean;
  hasError?: boolean;
  onRetry?: () => void;
  onSelectWork: (workId: number) => void;
  onQuickAddWork?: (workId: number) => void;
}

export const BookSagaTab: React.FC<BookSagaTabProps> = ({
  sagas,
  currentWorkId,
  isLoading,
  hasError = false,
  onRetry,
  onSelectWork,
  onQuickAddWork,
}) => {
  const [selectedSagaId, setSelectedSagaId] = useState<number | null>(
    sagas[0]?.saga_id ?? null
  );

  useEffect(() => {
    if (sagas.length === 0) {
      setSelectedSagaId(null);
      return;
    }
    if (!sagas.some((s) => s.saga_id === selectedSagaId)) {
      setSelectedSagaId(sagas[0].saga_id);
    }
  }, [sagas, selectedSagaId]);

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

  const activeSaga = sagas.find((s) => s.saga_id === selectedSagaId) ?? sagas[0] ?? null;

  if (!activeSaga || activeSaga.works.length === 0) {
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

  const totalBase =
    activeSaga.total_planned_volumes && activeSaga.total_planned_volumes > activeSaga.works.length
      ? activeSaga.total_planned_volumes
      : activeSaga.works.length;
  const progressPercent =
    totalBase > 0 ? Math.min(100, Math.round((activeSaga.read_count / totalBase) * 100)) : 0;
  const leadCover = activeSaga.works.find((w) => Boolean(w.cover_url))?.cover_url ?? null;

  return (
    <div className="flex flex-col gap-5 animate-fadeIn text-left pb-4">
      {/* Selettore multi-saga (visibile solo se il libro è in più di una saga) */}
      {sagas.length > 1 && (
        <div className="flex flex-wrap items-center gap-2">
          {sagas.map((s) => (
            <button
              key={s.saga_id}
              type="button"
              onClick={() => setSelectedSagaId(s.saga_id)}
              className={`px-3 py-1.5 rounded-full text-xs font-bold border transition-colors cursor-pointer ${
                s.saga_id === activeSaga.saga_id
                  ? 'bg-blue-600 text-white border-blue-600 shadow-xs'
                  : 'bg-white text-gray-700 border-gray-200 hover:border-blue-300'
              }`}
            >
              {s.name} ({s.known_works_count})
            </button>
          ))}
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
            {activeSaga.works.length}
            {activeSaga.total_planned_volumes ? ` su ${activeSaga.total_planned_volumes}` : ''} libri
            {' • '}
            {activeSaga.read_count} letti ({progressPercent}%)
          </p>

          <div className="w-full bg-white/20 rounded-full h-2 mt-1 overflow-hidden">
            <div
              className="bg-blue-400 h-full rounded-full transition-all duration-500"
              style={{ width: `${progressPercent}%` }}
            />
          </div>
        </div>
      </div>

      {/* Informazioni di avanzamento saga: prossimo volume, abbandonati, mancanti */}
      {(activeSaga.next_volume ||
        activeSaga.next_readable_volume ||
        activeSaga.abandoned_volumes.length > 0 ||
        activeSaga.missing_volumes.length > 0) && (
        <div className="flex flex-wrap gap-2 text-xs">
          {activeSaga.next_volume && (
            <button
              type="button"
              onClick={() => onSelectWork(activeSaga.next_volume!.work_id)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border font-semibold cursor-pointer transition-colors ${
                activeSaga.next_volume.is_abandoned
                  ? 'bg-red-50 border-red-200 text-red-800 hover:bg-red-100'
                  : 'bg-blue-50 border-blue-200 text-blue-800 hover:bg-blue-100'
              }`}
            >
              {activeSaga.next_volume.is_abandoned && (
                <AlertTriangle className="w-3.5 h-3.5 text-red-600 shrink-0" />
              )}
              <span>
                {activeSaga.next_volume.is_abandoned
                  ? `Abbandonato: ${activeSaga.next_volume.position ? `#${activeSaga.next_volume.position} ` : ''}${activeSaga.next_volume.canonical_title}`
                  : activeSaga.next_volume.is_reading
                  ? `In lettura: ${activeSaga.next_volume.position ? `#${activeSaga.next_volume.position} ` : ''}${activeSaga.next_volume.canonical_title}`
                  : `Prossimo volume: ${activeSaga.next_volume.position ? `#${activeSaga.next_volume.position} ` : ''}${activeSaga.next_volume.canonical_title}`}
              </span>
            </button>
          )}

          {activeSaga.next_readable_volume &&
            activeSaga.next_readable_volume.work_id !== activeSaga.next_volume?.work_id && (
              <button
                type="button"
                onClick={() => onSelectWork(activeSaga.next_readable_volume!.work_id)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 hover:bg-emerald-100 font-semibold cursor-pointer transition-colors"
              >
                Prossimo possibile:{' '}
                {activeSaga.next_readable_volume.position
                  ? `#${activeSaga.next_readable_volume.position} `
                  : ''}
                {activeSaga.next_readable_volume.canonical_title}
              </button>
            )}

          {activeSaga.missing_volumes.length > 0 && (
            <span className="inline-flex items-center px-3 py-1.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 font-semibold">
              Volumi mancanti: {activeSaga.missing_volumes.map((n) => `#${n}`).join(', ')}
            </span>
          )}
        </div>
      )}

      {/* Griglia Libri della Saga identica a MovieSagaTab */}
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3.5 sm:gap-4 content-start">
        {activeSaga.works.map((item) => {
          const isCurrent = item.work_id === currentWorkId;
          const isInList = item.in_user_library;
          const borderClass = getMediaBorderClass(
            isInList ? item.user_status || 'to_read' : 'untracked',
            'Book'
          );
          const posBadge = item.position_label || (item.position ? `#${item.position}` : null);

          return (
            <div
              key={item.work_id}
              onClick={() => onSelectWork(item.work_id)}
              className="flex flex-col group cursor-pointer w-full relative z-0 hover:z-20 select-none"
            >
              <div
                className={`relative aspect-[2/3] w-full rounded-xl overflow-hidden bg-gray-900 shadow-sm border-[3px] transition-all duration-300 group-hover:scale-105 ${borderClass} ${
                  isCurrent
                    ? 'ring-4 ring-blue-500 ring-offset-2 ring-offset-white shadow-xl shadow-blue-500/40 z-10'
                    : ''
                }`}
              >
                {item.cover_url ? (
                  <img
                    src={item.cover_url}
                    alt={item.canonical_title}
                    className="w-full h-full object-cover"
                    loading="lazy"
                  />
                ) : (
                  <div className="w-full h-full flex flex-col items-center justify-center p-3 bg-gradient-to-br from-slate-800 to-slate-900 text-slate-400">
                    <BookOpen className="w-6 h-6 mb-1 opacity-60" />
                  </div>
                )}

                <div className="absolute inset-0 bg-gradient-to-t from-black/90 via-black/25 to-transparent pointer-events-none" />

                {/* Pulsante rapido + / ✓ identico a MovieSagaTab */}
                <div
                  className={`absolute top-2 right-2 z-10 transition-opacity duration-200 ${
                    isInList ? 'opacity-100' : 'opacity-75 sm:opacity-0 sm:group-hover:opacity-100'
                  }`}
                >
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      if (!isInList) onQuickAddWork?.(item.work_id);
                    }}
                    className={`w-8 h-8 sm:w-9 sm:h-9 flex items-center justify-center rounded-xl transition-all active:scale-95 cursor-pointer ${
                      isInList
                        ? 'bg-blue-500 border-2 border-solid border-blue-500 text-white shadow-md'
                        : 'bg-white/40 backdrop-blur-md border-2 border-dashed border-white/80 text-white hover:border-blue-500 hover:text-blue-500 hover:bg-blue-50/90 shadow-sm'
                    }`}
                    title={isInList ? 'Nella tua libreria' : 'Aggiungi a Da leggere'}
                  >
                    {isInList ? (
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

                {/* Posizione in saga + Titolo in basso */}
                <div className="absolute bottom-0 inset-x-0 p-3 pointer-events-none flex flex-col justify-end text-left">
                  {posBadge && (
                    <span className="text-[11px] font-bold text-gray-300 drop-shadow-sm mb-0.5">
                      {posBadge}
                    </span>
                  )}
                  <h4 className="font-bold text-white line-clamp-2 text-sm leading-tight drop-shadow-md">
                    {item.canonical_title}
                  </h4>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
