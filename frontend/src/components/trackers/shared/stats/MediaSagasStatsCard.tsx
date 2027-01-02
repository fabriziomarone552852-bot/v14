// src/components/trackers/shared/stats/MediaSagasStatsCard.tsx
// Riquadro Saghe unico condiviso tra Statistiche Film e Statistiche Libri (Blocco 7C-QUATER):
// - Stessa testata ("Le tue saghe", icona 🪐, sottotitolo "Saghe e collezioni che stai seguendo")
// - Stesso selettore pillola ("Completate N / Da finire N", apertura su "Da finire")
// - Stesse righe (copertina 10x14, titolo troncato, etichetta "3/4" o "2 letti", barra sfumata,
//   scorrimento interno e stato vuoto). Riga "Prossimo: ..." opzionale (usata nei Libri).
import React, { useState } from 'react';
import { EmptyState } from '@/components/shared/utils/EmptyState';

export type MediaSagaCompletionFilter = 'completed' | 'in_progress';

export interface MediaSagaCardItem {
  key: string | number;
  name: string;
  coverUrl: string | null;
  progressBadgeLabel: string;
  progressBadgeTitle?: string;
  percent: number | null;
  isCompleted: boolean;
  nextLine?: string | null;
  onClick?: () => void;
}

export interface MediaSagasStatsCardProps {
  completedItems: ReadonlyArray<MediaSagaCardItem>;
  inProgressItems: ReadonlyArray<MediaSagaCardItem>;
  title?: string;
  subtitle?: string;
  icon?: React.ReactNode;
  fallbackCoverIcon?: React.ReactNode;
  emptyInProgressMessage?: string;
  emptyCompletedMessage?: string;
  emptyInProgressIcon?: React.ReactNode;
  className?: string;
}

interface MediaSagaRowProps {
  item: MediaSagaCardItem;
  isBrokenCover: boolean;
  onMarkBrokenCover: () => void;
  fallbackCoverIcon: React.ReactNode;
}

const MediaSagaRow: React.FC<MediaSagaRowProps> = ({
  item,
  isBrokenCover,
  onMarkBrokenCover,
  fallbackCoverIcon,
}) => {
  const showCover = Boolean(item.coverUrl) && !isBrokenCover;
  const content = (
    <>
      {showCover ? (
        <img
          src={item.coverUrl ?? undefined}
          alt={item.name}
          referrerPolicy="no-referrer"
          onError={onMarkBrokenCover}
          className="w-10 h-14 object-cover rounded-lg shrink-0 shadow-xs bg-white"
        />
      ) : (
        <div className="w-10 h-14 rounded-lg bg-slate-200 flex items-center justify-center text-slate-400 font-black text-base shrink-0">
          {fallbackCoverIcon}
        </div>
      )}

      <div className="flex-1 min-w-0 flex flex-col justify-center">
        <div className="flex items-center justify-between gap-2">
          <h4
            className="font-bold text-xs sm:text-sm text-slate-800 truncate"
            title={item.name}
          >
            {item.name}
          </h4>

          <div className="flex items-center gap-1.5 shrink-0">
            <span
              className={`text-xs font-black px-2 py-0.5 rounded-md border tabular-nums ${
                item.isCompleted
                  ? 'text-emerald-700 bg-emerald-50 border-emerald-200'
                  : 'text-blue-600 bg-blue-50 border-blue-100'
              }`}
              title={item.progressBadgeTitle}
            >
              {item.progressBadgeLabel}
            </span>
            {item.isCompleted && (
              <span className="text-[10px] font-black text-emerald-600 bg-emerald-50 px-1.5 py-0.5 rounded border border-emerald-200">
                ✓
              </span>
            )}
          </div>
        </div>

        {item.percent != null && (
          <div className="w-full bg-slate-200/80 rounded-full h-2 overflow-hidden mt-2">
            <div
              className={`h-full rounded-full transition-all duration-500 ${
                item.isCompleted
                  ? 'bg-emerald-500'
                  : 'bg-gradient-to-r from-blue-500 to-indigo-600'
              }`}
              style={{ width: `${Math.min(100, Math.max(0, item.percent))}%` }}
            />
          </div>
        )}

        {item.nextLine && (
          <p className="text-[11px] text-slate-500 truncate mt-1.5" title={item.nextLine}>
            Prossimo: <span className="font-semibold text-slate-700">{item.nextLine}</span>
          </p>
        )}
      </div>
    </>
  );

  const rowClasses =
    'w-full text-left p-3 bg-slate-50 hover:bg-slate-100/80 rounded-xl border border-slate-100 transition-colors flex gap-3 items-center';

  if (item.onClick) {
    return (
      <button
        type="button"
        onClick={item.onClick}
        className={`${rowClasses} cursor-pointer`}
      >
        {content}
      </button>
    );
  }

  return <div className={rowClasses}>{content}</div>;
};

export const MediaSagasStatsCard: React.FC<MediaSagasStatsCardProps> = ({
  completedItems,
  inProgressItems,
  title = 'Le tue saghe',
  subtitle = 'Saghe e collezioni che stai seguendo',
  icon = <span className="not-italic">🪐</span>,
  fallbackCoverIcon = '🎬',
  emptyInProgressMessage = 'Tutte le tue saghe risultano completate!',
  emptyCompletedMessage = 'Nessuna saga completata finora.',
  emptyInProgressIcon = <span className="text-3xl not-italic">🎬</span>,
  className = '',
}) => {
  const [activeFilter, setActiveFilter] = useState<MediaSagaCompletionFilter>('in_progress');
  const [brokenCovers, setBrokenCovers] = useState<Record<string, boolean>>({});

  const visibleItems = activeFilter === 'completed' ? completedItems : inProgressItems;
  const emptyMessage =
    activeFilter === 'completed' ? emptyCompletedMessage : emptyInProgressMessage;

  const markBroken = (key: string) =>
    setBrokenCovers((prev) => (prev[key] ? prev : { ...prev, [key]: true }));

  return (
    <div
      className={`bg-white rounded-2xl p-4 sm:p-5 shadow-sm border border-slate-200 flex flex-col h-full overflow-hidden text-left ${className}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 mb-3 border-b border-slate-100 shrink-0">
        <div className="min-w-0">
          <h3 className="text-base font-extrabold text-slate-800 flex items-center gap-1.5">
            {icon}
            <span className="truncate">{title}</span>
          </h3>
          {subtitle && (
            <span className="text-xs text-slate-400 font-semibold block truncate">
              {subtitle}
            </span>
          )}
        </div>

        {/* Selettore Completate / Da finire */}
        <div
          role="tablist"
          aria-label="Filtra saghe per stato di completamento"
          className="relative grid grid-cols-2 items-center bg-slate-100 border border-slate-200/80 rounded-full p-0.5 shrink-0 select-none"
        >
          <span
            aria-hidden="true"
            className={`absolute top-0.5 bottom-0.5 left-0.5 w-[calc(50%-2px)] rounded-full bg-white shadow-xs transition-transform duration-200 ease-out ${
              activeFilter === 'in_progress' ? 'translate-x-full' : 'translate-x-0'
            }`}
          />
          <button
            type="button"
            role="tab"
            aria-selected={activeFilter === 'completed'}
            onClick={() => setActiveFilter('completed')}
            className={`relative z-10 flex items-center justify-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-extrabold transition-colors cursor-pointer whitespace-nowrap ${
              activeFilter === 'completed'
                ? 'text-emerald-700'
                : 'text-slate-500 hover:text-slate-700'
            }`}
          >
            <span>Completate</span>
            <span
              className={`text-[10px] font-black px-1.5 py-0.2 rounded-full tabular-nums ${
                activeFilter === 'completed'
                  ? 'bg-emerald-50 text-emerald-700'
                  : 'bg-slate-200/70 text-slate-500'
              }`}
            >
              {completedItems.length}
            </span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeFilter === 'in_progress'}
            onClick={() => setActiveFilter('in_progress')}
            className={`relative z-10 flex items-center justify-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-extrabold transition-colors cursor-pointer whitespace-nowrap ${
              activeFilter === 'in_progress'
                ? 'text-blue-700'
                : 'text-slate-500 hover:text-slate-700'
            }`}
          >
            <span>Da finire</span>
            <span
              className={`text-[10px] font-black px-1.5 py-0.2 rounded-full tabular-nums ${
                activeFilter === 'in_progress'
                  ? 'bg-blue-50 text-blue-700'
                  : 'bg-slate-200/70 text-slate-500'
              }`}
            >
              {inProgressItems.length}
            </span>
          </button>
        </div>
      </div>

      {visibleItems.length > 0 ? (
        <div className="flex-1 min-h-0 overflow-y-auto space-y-2.5 custom-scrollbar pr-1">
          {visibleItems.map((item) => {
            const keyStr = String(item.key);
            return (
              <MediaSagaRow
                key={keyStr}
                item={item}
                isBrokenCover={Boolean(brokenCovers[keyStr])}
                onMarkBrokenCover={() => markBroken(keyStr)}
                fallbackCoverIcon={fallbackCoverIcon}
              />
            );
          })}
        </div>
      ) : (
        <div className="flex-1 flex items-center justify-center p-6">
          <EmptyState
            message={emptyMessage}
            icon={
              activeFilter === 'completed' ? (
                <span className="text-3xl not-italic">🏆</span>
              ) : (
                emptyInProgressIcon
              )
            }
          />
        </div>
      )}
    </div>
  );
};

export default MediaSagasStatsCard;
