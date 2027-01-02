// src/components/trackers/books/stats/BookAuthorsSagasStatsView.tsx
// Tab "Autori e saghe" Statistiche Libri (Blocco 7C-TER / 7C-QUATER):
// - Caricata SOLO aprendo questa scheda (`useBookAuthorsSagasStats` con 0 chiamate esterne).
// - Sinistra: "I tuoi autori" (Top 10 libri diversi finiti, stesso stile di riga/etichetta/barra del riquadro saghe).
// - Destra: riquadro condiviso `MediaSagasStatsCard` identico a Statistiche Film ("Le tue saghe", 🪐,
//   selettore "Completate N / Da finire N", apertura su "Da finire", etichetta "2/7" o "2 letti", barra sfumata,
//   riga "Prossimo: #2 · titolo" e clic -> ultimo volume su tab Saga).
import React, { useMemo, useState } from 'react';
import { BookOpen } from 'lucide-react';
import type { StatsPeriodRange } from '@/types/statsPeriod';
import type { BookSagaStatItem } from '@/types/bookStats';
import { bookKeys } from '@/hooks/queries/bookKeys';
import { useBookAuthorsSagasStats } from '@/hooks/queries/useBookQueries';
import { useQueryLoadGuard } from '@/hooks/ui/useQueryLoadGuard';
import { QueryLoadIssueBanner } from '@/components/shared/feedback/QueryLoadIssueBanner';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import {
  MediaSagasStatsCard,
  type MediaSagaCardItem,
} from '@/components/trackers/shared/stats/MediaSagasStatsCard';
import { formatCompactCount, formatItalianFullInt } from '@/utils/numberFormatUtils';

export interface BookAuthorsSagasStatsViewProps {
  periodRange: StatsPeriodRange;
  isPeriodFiltered: boolean;
  onOpenAuthor?: (author: { name: string; workId: number | null }) => void;
  onOpenBookSaga?: (workId: number) => void;
}

function getAuthorInitials(name: string): string {
  const parts = name
    .trim()
    .split(/\s+/)
    .filter((p) => p.length > 0);
  if (parts.length === 0) return '?';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

function mapBookSagaToCardItem(
  saga: BookSagaStatItem,
  onOpenBookSaga?: (workId: number) => void
): MediaSagaCardItem {
  const hasReliableTotal = saga.total_reliable && saga.total_volumes != null;
  const progressBadgeLabel = hasReliableTotal
    ? `${formatCompactCount(saga.read_volumes)}/${formatCompactCount(saga.total_volumes!)}`
    : `${formatCompactCount(saga.read_volumes)} ${saga.read_volumes === 1 ? 'letto' : 'letti'}`;

  const progressBadgeTitle = hasReliableTotal
    ? `${formatItalianFullInt(saga.read_volumes)} / ${formatItalianFullInt(saga.total_volumes!)} volumi`
    : `${formatItalianFullInt(saga.read_volumes)} ${saga.read_volumes === 1 ? 'letto' : 'letti'}`;

  const nextLine = saga.next_volume_title
    ? `${saga.next_volume_position ? `#${saga.next_volume_position} · ` : ''}${saga.next_volume_title}`
    : null;

  return {
    key: saga.saga_id,
    name: saga.name,
    coverUrl: saga.cover_url,
    progressBadgeLabel,
    progressBadgeTitle,
    percent: hasReliableTotal ? saga.percentage : null,
    isCompleted: saga.is_completed,
    nextLine,
    onClick: onOpenBookSaga ? () => onOpenBookSaga(saga.last_read_work_id) : undefined,
  };
}

export const BookAuthorsSagasStatsView: React.FC<BookAuthorsSagasStatsViewProps> = ({
  periodRange,
  isPeriodFiltered,
  onOpenAuthor,
  onOpenBookSaga,
}) => {
  const [brokenImages, setBrokenImages] = useState<Record<string, boolean>>({});

  const startDate = isPeriodFiltered ? (periodRange.startDate ?? null) : null;
  const endDate = isPeriodFiltered ? (periodRange.endDate ?? null) : null;
  const query = useBookAuthorsSagasStats(isPeriodFiltered ? periodRange : undefined, {
    enabled: true,
  });
  const loadGuard = useQueryLoadGuard({
    enabled: true,
    queryKey: bookKeys.authorsSagasStats(startDate, endDate),
    isPending: query.isPending,
    isFetching: query.isFetching,
    isPlaceholderData: query.isPlaceholderData,
    isError: query.isError,
    isPaused: query.fetchStatus === 'paused',
    refetch: query.refetch,
  });

  const authors = query.data?.authors ?? [];
  const inProgressSagas = query.data?.in_progress_sagas ?? [];
  const completedSagas = query.data?.completed_sagas ?? [];

  const completedSagaItems = useMemo(
    () => completedSagas.map((s) => mapBookSagaToCardItem(s, onOpenBookSaga)),
    [completedSagas, onOpenBookSaga]
  );
  const inProgressSagaItems = useMemo(
    () => inProgressSagas.map((s) => mapBookSagaToCardItem(s, onOpenBookSaga)),
    [inProgressSagas, onOpenBookSaga]
  );

  if (loadGuard.hasLoadIssue && !query.data) {
    return (
      <div className="py-8 max-w-xl mx-auto">
        <QueryLoadIssueBanner
          message={loadGuard.loadIssueMessage || 'Impossibile caricare autori e saghe.'}
          onRetry={() => void loadGuard.retry()}
          isRetrying={query.isFetching}
        />
      </div>
    );
  }

  if (loadGuard.isLoading && !query.data) {
    return (
      <div className="h-full flex items-center justify-center">
        <div className="flex flex-col items-center gap-3 text-slate-500">
          <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
          <span className="text-sm font-medium">Caricamento autori e saghe...</span>
        </div>
      </div>
    );
  }

  const markBroken = (key: string) =>
    setBrokenImages((prev) => (prev[key] ? prev : { ...prev, [key]: true }));

  const totalSagas = completedSagaItems.length + inProgressSagaItems.length;
  const emptyInProgressMessage =
    totalSagas === 0
      ? isPeriodFiltered
        ? 'Nessuna saga con libri finiti nel periodo selezionato.'
        : 'Nessuna saga attualmente tracciata. Leggi un libro di una saga per monitorarne il completamento.'
      : 'Tutte le tue saghe risultano completate!';
  const emptyCompletedMessage =
    totalSagas === 0
      ? isPeriodFiltered
        ? 'Nessuna saga con libri finiti nel periodo selezionato.'
        : 'Nessuna saga completata finora.'
      : 'Nessuna saga completata finora.';

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 animate-in slide-in-from-bottom-4 duration-500 h-full min-h-0 text-left">
      {/* Sinistra: I tuoi autori (Top 10 — stesso stile di riga, etichetta e barra del riquadro saghe) */}
      <div className="bg-white rounded-2xl p-4 sm:p-5 shadow-sm border border-slate-200 flex flex-col h-full overflow-hidden text-left">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-3 mb-3 border-b border-slate-100 shrink-0">
          <div className="min-w-0">
            <h3 className="text-base font-extrabold text-slate-800 flex items-center gap-1.5">
              <span className="not-italic">✍️</span>
              <span className="truncate">I tuoi autori</span>
            </h3>
            <span className="text-xs text-slate-400 font-semibold block truncate">
              {isPeriodFiltered
                ? 'Gli autori più letti nel periodo'
                : 'Gli autori che hai letto di più'}
            </span>
          </div>
        </div>

        {authors.length > 0 ? (
          <div className="flex-1 min-h-0 overflow-y-auto space-y-2.5 custom-scrollbar pr-1">
            {authors.map((author) => {
              const imgKey = `author:${author.author_key}`;
              const showPhoto = Boolean(author.photo_url) && !brokenImages[imgKey];
              const pctLabel = `${Number.isInteger(author.percentage) ? author.percentage : author.percentage.toFixed(1).replace('.', ',')}%`;
              const booksLabel = `${formatCompactCount(author.books_count)} ${
                author.books_count === 1 ? 'libro' : 'libri'
              }`;
              return (
                <button
                  key={author.author_key}
                  type="button"
                  onClick={() =>
                    onOpenAuthor?.({ name: author.display_name, workId: author.context_work_id })
                  }
                  className="w-full text-left p-3 bg-slate-50 hover:bg-slate-100/80 rounded-xl border border-slate-100 transition-colors flex gap-3 items-center cursor-pointer"
                >
                  {showPhoto ? (
                    <img
                      src={author.photo_url ?? undefined}
                      alt={author.display_name}
                      referrerPolicy="no-referrer"
                      onError={() => markBroken(imgKey)}
                      className="w-10 h-10 rounded-full object-cover shrink-0 shadow-xs border border-slate-200 bg-white"
                    />
                  ) : (
                    <div className="w-10 h-10 rounded-full bg-blue-100 text-blue-700 font-extrabold text-xs flex items-center justify-center shrink-0">
                      {getAuthorInitials(author.display_name)}
                    </div>
                  )}

                  <div className="flex-1 min-w-0 flex flex-col justify-center">
                    <div className="flex items-center justify-between gap-2">
                      <h4
                        className="font-bold text-xs sm:text-sm text-slate-800 truncate"
                        title={author.display_name}
                      >
                        {author.display_name}
                      </h4>
                      <span
                        className="text-xs font-black px-2 py-0.5 rounded-md border text-blue-600 bg-blue-50 border-blue-100 shrink-0 tabular-nums"
                        title={`${formatItalianFullInt(author.books_count)} ${
                          author.books_count === 1 ? 'libro' : 'libri'
                        } (${pctLabel})`}
                      >
                        {booksLabel} · {pctLabel}
                      </span>
                    </div>
                    <div className="w-full bg-slate-200/80 rounded-full h-2 overflow-hidden mt-2">
                      <div
                        className="h-full rounded-full transition-all duration-500 bg-gradient-to-r from-blue-500 to-indigo-600"
                        style={{ width: `${Math.min(100, Math.max(4, author.percentage))}%` }}
                      />
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        ) : (
          <div className="flex-1 flex items-center justify-center p-6">
            <EmptyState
              message={
                isPeriodFiltered
                  ? 'Nessun libro finito nel periodo selezionato.'
                  : 'Finisci almeno un libro per scoprire i tuoi autori più letti.'
              }
              icon={<span className="text-3xl not-italic">✍️</span>}
            />
          </div>
        )}
      </div>

      {/* Destra: Le tue saghe — stesso componente condiviso dei Film */}
      <MediaSagasStatsCard
        completedItems={completedSagaItems}
        inProgressItems={inProgressSagaItems}
        title="Le tue saghe"
        subtitle={
          isPeriodFiltered
            ? 'Saghe con almeno un libro finito nel periodo'
            : 'Saghe e collezioni che stai seguendo'
        }
        fallbackCoverIcon={<BookOpen className="w-4 h-4" />}
        emptyInProgressMessage={emptyInProgressMessage}
        emptyCompletedMessage={emptyCompletedMessage}
        emptyInProgressIcon={<span className="text-3xl not-italic">📚</span>}
      />
    </div>
  );
};

export default BookAuthorsSagasStatsView;
