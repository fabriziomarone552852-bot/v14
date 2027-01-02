// src/components/trackers/books/stats/BookGeneralStatsView.tsx
// Tab "Generale" Statistiche Libri allineata 1:1 a Serie TV e Film (Blocco 7C-BIS / 7C-TER):
// - 4 riquadri in alto: Velocità di lettura (30g in Generale / media del periodo se filtrato),
//   Completamento (solo Generale), Proiezioni future, Binge record.
// - Sotto a sinistra (solo Generale): due barre Negli ultimi 30 / 365 giorni (X libri | X pagine).
// - Sotto a destra: "Il Cimitero dei Libri" con selettore Abbandonati / In pausa (clic = scheda).
// - Numeri >= 10.000 in formato compatto per difetto ("10,2K") con numero intero nel tooltip.
import React, { useState } from 'react';
import type { BookFullStatsResponse } from '@/types/bookStats';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { StatHighlightCard } from '@/components/trackers/shared/stats';
import { formatCompactCount, formatItalianFullInt } from '@/utils/numberFormatUtils';

export interface BookGeneralStatsViewProps {
  stats: BookFullStatsResponse;
  onOpenBook?: (workId: number) => void;
}

const formatItDate = (iso: string | null | undefined): string => {
  if (!iso) return '—';
  const [y, m, d] = iso.split('-').map(Number);
  if (!y || !m || !d) return '—';
  return new Date(y, m - 1, d).toLocaleDateString('it-IT');
};

export const BookGeneralStatsView: React.FC<BookGeneralStatsViewProps> = ({
  stats,
  onOpenBook,
}) => {
  const isPeriodFiltered = Boolean(stats.is_period_filtered);
  const [graveyardTab, setGraveyardTab] = useState<'abandoned' | 'on_hold'>('abandoned');

  const speedVal = stats.reading_speed_30d?.pages_per_day;
  const speedText =
    typeof speedVal === 'number' && speedVal > 0
      ? `${
          speedVal >= 10_000
            ? formatCompactCount(speedVal)
            : Number.isInteger(speedVal)
            ? formatCompactCount(speedVal)
            : speedVal.toFixed(1).replace('.', ',')
        } pagine / giorno`
      : '—';
  const speedSubtitle = isPeriodFiltered ? 'MEDIA DEL PERIODO' : 'MEDIA DEGLI ULTIMI 30 GIORNI';

  const completionPct =
    typeof stats.completion_rate?.percentage === 'number' ? stats.completion_rate.percentage : 0;
  const readCount = typeof stats.completion_rate?.read === 'number' ? stats.completion_rate.read : 0;
  const droppedCount =
    typeof stats.completion_rate?.dropped === 'number' ? stats.completion_rate.dropped : 0;

  const estimatedDateStr = stats.watchlist_forecast?.estimated_date
    ? formatItDate(stats.watchlist_forecast.estimated_date)
    : '—';

  const bingeMax = stats.binge_record?.max_pages ?? 0;
  const bingeDateStr = stats.binge_record?.best_day ? formatItDate(stats.binge_record.best_day) : null;

  const rw = stats.recent_windows;
  const b30 = rw?.books_last_30_days ?? 0;
  const p30 = rw?.pages_last_30_days ?? 0;
  const b365 = rw?.books_last_365_days ?? 0;
  const p365 = rw?.pages_last_365_days ?? 0;

  const abandonedItems = stats.graveyard?.abandoned ?? [];
  const onHoldItems = stats.graveyard?.on_hold ?? [];
  const graveyardItems = graveyardTab === 'abandoned' ? abandonedItems : onHoldItems;

  return (
    <div className="space-y-6 animate-in slide-in-from-bottom-4 duration-500 flex flex-col h-full text-left">
      {/* 1. Quattro riquadri in alto nello stile di Serie TV */}
      <div
        className={`grid grid-cols-1 sm:grid-cols-2 ${
          isPeriodFiltered ? 'lg:grid-cols-3' : 'lg:grid-cols-4'
        } gap-4 shrink-0`}
      >
        <StatHighlightCard
          label="Velocità di lettura"
          value={speedText}
          subtitle={speedSubtitle}
          valueColorClass="text-blue-600"
          valueSizeClass="text-xl"
        />

        {!isPeriodFiltered && (
          <StatHighlightCard
            label="Completamento"
            value={`${completionPct}%`}
            subtitle={`${formatCompactCount(readCount)} ${readCount === 1 ? 'LETTO' : 'LETTI'}, ${formatCompactCount(droppedCount)} ${
              droppedCount === 1 ? 'ABBANDONATO' : 'ABBANDONATI'
            }`}
            valueColorClass="text-green-500"
          />
        )}

        <StatHighlightCard
          label="Proiezioni Future"
          value={estimatedDateStr}
          subtitle={
            isPeriodFiltered
              ? 'FINE LISTA AL RITMO DEL PERIODO'
              : 'DATA DI COMPLETAMENTO LISTA AL TUO RITMO ATTUALE'
          }
          valueColorClass="text-purple-600"
          valueSizeClass="text-xl"
        />

        <div title={bingeMax > 0 ? `${formatItalianFullInt(bingeMax)} pagine` : undefined}>
          <StatHighlightCard
            label="Binge record"
            value={bingeMax > 0 ? `${formatCompactCount(bingeMax)} PAG.` : '—'}
            subtitle={bingeDateStr ? `SOLO IL ${bingeDateStr}` : 'NESSUN RECORD'}
            valueColorClass="text-orange-500"
          />
        </div>
      </div>

      {/* 2. Finestre temporali (solo Generale) & Il Cimitero dei Libri */}
      <div
        className={`grid grid-cols-1 ${
          isPeriodFiltered ? '' : 'lg:grid-cols-2'
        } gap-6 flex-1 min-h-0`}
      >
        {!isPeriodFiltered && (
          <div className="flex flex-col gap-4 sm:gap-6 justify-center h-full">
            <div className="bg-white rounded-2xl p-6 shadow-sm border border-slate-200 flex flex-col justify-center">
              <h3 className="text-center font-bold text-xs uppercase tracking-wider text-slate-400 mb-3 select-none">
                Negli ultimi 30 giorni
              </h3>
              <div className="flex items-center justify-between gap-4 pt-1">
                <div className="flex items-baseline gap-1.5" title={`${formatItalianFullInt(b30)} ${b30 === 1 ? 'libro' : 'libri'}`}>
                  <span className="text-2xl sm:text-3xl font-black text-blue-600">
                    {formatCompactCount(b30)}
                  </span>
                  <span className="text-sm font-bold text-slate-500 uppercase">
                    {b30 === 1 ? 'libro' : 'libri'}
                  </span>
                </div>
                <div
                  className="flex items-baseline gap-1.5 text-right"
                  title={`${formatItalianFullInt(p30)} ${p30 === 1 ? 'pagina' : 'pagine'}`}
                >
                  <span className="text-lg sm:text-2xl font-black text-indigo-600">
                    {formatCompactCount(p30)}
                  </span>
                  <span className="text-sm font-bold text-slate-500 uppercase">
                    {p30 === 1 ? 'pagina' : 'pagine'}
                  </span>
                </div>
              </div>
            </div>

            <div className="bg-white rounded-2xl p-6 shadow-sm border border-slate-200 flex flex-col justify-center">
              <h3 className="text-center font-bold text-xs uppercase tracking-wider text-slate-400 mb-3 select-none">
                Negli ultimi 365 giorni
              </h3>
              <div className="flex items-center justify-between gap-4 pt-1">
                <div className="flex items-baseline gap-1.5" title={`${formatItalianFullInt(b365)} ${b365 === 1 ? 'libro' : 'libri'}`}>
                  <span className="text-2xl sm:text-3xl font-black text-blue-600">
                    {formatCompactCount(b365)}
                  </span>
                  <span className="text-sm font-bold text-slate-500 uppercase">
                    {b365 === 1 ? 'libro' : 'libri'}
                  </span>
                </div>
                <div
                  className="flex items-baseline gap-1.5 text-right"
                  title={`${formatItalianFullInt(p365)} ${p365 === 1 ? 'pagina' : 'pagine'}`}
                >
                  <span className="text-lg sm:text-2xl font-black text-indigo-600">
                    {formatCompactCount(p365)}
                  </span>
                  <span className="text-sm font-bold text-slate-500 uppercase">
                    {p365 === 1 ? 'pagina' : 'pagine'}
                  </span>
                </div>
              </div>
            </div>
          </div>
        )}

        <div className="bg-white rounded-2xl p-6 shadow-sm border border-slate-200 flex flex-col h-full overflow-hidden">
          <div className="flex items-center justify-between gap-2 mb-4 border-b border-slate-100 pb-2 shrink-0">
            <h3 className="text-lg font-extrabold text-slate-800 flex items-center gap-2 min-w-0">
              <span className="truncate">👻 Il Cimitero dei Libri</span>
              <span className="bg-slate-100 text-slate-500 text-xs px-2 py-0.5 rounded-full shrink-0">
                {graveyardItems.length}
              </span>
            </h3>
            <div className="bg-slate-100 rounded-full p-1 flex shrink-0">
              <button
                type="button"
                onClick={() => setGraveyardTab('abandoned')}
                className={`px-3 py-1 rounded-full text-xs font-bold transition-colors cursor-pointer ${
                  graveyardTab === 'abandoned'
                    ? 'bg-white text-slate-800 shadow-sm'
                    : 'text-slate-500 hover:text-slate-700'
                }`}
              >
                Abbandonati
              </button>
              <button
                type="button"
                onClick={() => setGraveyardTab('on_hold')}
                className={`px-3 py-1 rounded-full text-xs font-bold transition-colors cursor-pointer ${
                  graveyardTab === 'on_hold'
                    ? 'bg-white text-slate-800 shadow-sm'
                    : 'text-slate-500 hover:text-slate-700'
                }`}
              >
                In pausa
              </button>
            </div>
          </div>

          {graveyardItems.length > 0 ? (
            <div className="flex-1 min-h-0 overflow-y-auto custom-scrollbar pr-2 space-y-2">
              {graveyardItems.map((g) => (
                <button
                  key={g.work_id}
                  type="button"
                  onClick={() => onOpenBook?.(g.work_id)}
                  className="w-full text-left bg-slate-50 hover:bg-slate-100 border border-slate-200 rounded-xl p-3 flex justify-between items-center gap-3 transition-colors cursor-pointer"
                >
                  <span className="font-extrabold text-sm text-slate-700 truncate" title={g.title}>
                    {g.title}
                  </span>
                  <span className="text-xs font-bold text-slate-400 shrink-0">
                    {g.date ? formatItDate(g.date) : '—'}
                  </span>
                </button>
              ))}
            </div>
          ) : (
            <EmptyState
              message={
                graveyardTab === 'abandoned'
                  ? isPeriodFiltered
                    ? 'Nessun libro abbandonato nel periodo selezionato.'
                    : 'Nessun libro abbandonato. Sei un vero completista!'
                  : isPeriodFiltered
                  ? 'Nessun libro in pausa nel periodo selezionato.'
                  : 'Nessun libro in pausa al momento.'
              }
              icon={<span className="text-2xl not-italic">🏆</span>}
            />
          )}
        </div>
      </div>
    </div>
  );
};

export default BookGeneralStatsView;
