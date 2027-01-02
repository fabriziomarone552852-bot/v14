// src/components/trackers/books/stats/BookAuthorsSagasStatsView.tsx
// Tab "Autori e saghe" Statistiche Libri (Blocco 7C-TER Parte 2):
// - Caricata SOLO aprendo questa scheda (`useBookAuthorsSagasStats` con 0 chiamate esterne).
// - Sinistra: "I tuoi autori" (Top 10 libri diversi finiti, foto cache o iniziali, clic -> scheda autore).
// - Destra: "Le tue saghe" con selettore "In corso / Completate" (copertina, "3 / 7 volumi" + barra + prossimo
//   volume; senza totale affidabile solo "3 letti" senza barra/percentuale; clic -> ultimo volume su tab Saga).
import React, { useState } from 'react';
import { BookOpen } from 'lucide-react';
import type { StatsPeriodRange } from '@/types/statsPeriod';
import { bookKeys } from '@/hooks/queries/bookKeys';
import { useBookAuthorsSagasStats } from '@/hooks/queries/useBookQueries';
import { useQueryLoadGuard } from '@/hooks/ui/useQueryLoadGuard';
import { QueryLoadIssueBanner } from '@/components/shared/feedback/QueryLoadIssueBanner';
import { EmptyState } from '@/components/shared/utils/EmptyState';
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

export const BookAuthorsSagasStatsView: React.FC<BookAuthorsSagasStatsViewProps> = ({
  periodRange,
  isPeriodFiltered,
  onOpenAuthor,
  onOpenBookSaga,
}) => {
  const [sagaTab, setSagaTab] = useState<'in_progress' | 'completed'>('in_progress');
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

  const authors = query.data?.authors ?? [];
  const inProgressSagas = query.data?.in_progress_sagas ?? [];
  const completedSagas = query.data?.completed_sagas ?? [];
  const activeSagas = sagaTab === 'in_progress' ? inProgressSagas : completedSagas;

  const markBroken = (key: string) =>
    setBrokenImages((prev) => (prev[key] ? prev : { ...prev, [key]: true }));

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 animate-in slide-in-from-bottom-4 duration-500 h-full min-h-0 text-left">
      {/* Sinistra: I tuoi autori (Top 10) */}
      <div className="bg-white rounded-2xl p-6 shadow-sm border border-slate-200 flex flex-col h-full overflow-hidden">
        <div className="flex items-center justify-between gap-2 mb-4 border-b border-slate-100 pb-2 shrink-0">
          <h3 className="text-lg font-extrabold text-slate-800 flex items-center gap-2 min-w-0">
            <span className="not-italic">✍️</span>
            <span className="truncate">I tuoi autori</span>
            <span className="bg-slate-100 text-slate-500 text-xs px-2 py-0.5 rounded-full shrink-0">
              {authors.length}
            </span>
          </h3>
        </div>

        {authors.length > 0 ? (
          <div className="flex-1 min-h-0 overflow-y-auto custom-scrollbar pr-2 space-y-2.5">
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
                  className="w-full text-left bg-slate-50 hover:bg-slate-100 border border-slate-200 rounded-xl p-3 flex items-center gap-3 transition-colors cursor-pointer"
                >
                  {showPhoto ? (
                    <img
                      src={author.photo_url ?? undefined}
                      alt={author.display_name}
                      referrerPolicy="no-referrer"
                      onError={() => markBroken(imgKey)}
                      className="w-10 h-10 rounded-full object-cover shrink-0 border border-slate-200 bg-white"
                    />
                  ) : (
                    <div className="w-10 h-10 rounded-full bg-blue-100 text-blue-700 font-extrabold text-xs flex items-center justify-center shrink-0">
                      {getAuthorInitials(author.display_name)}
                    </div>
                  )}

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span
                        className="font-extrabold text-sm text-slate-800 truncate"
                        title={author.display_name}
                      >
                        {author.display_name}
                      </span>
                      <span
                        className="text-xs font-bold text-slate-500 shrink-0 tabular-nums"
                        title={`${formatItalianFullInt(author.books_count)} ${
                          author.books_count === 1 ? 'libro' : 'libri'
                        } (${pctLabel})`}
                      >
                        {booksLabel} · <span className="text-blue-600">{pctLabel}</span>
                      </span>
                    </div>
                    <div className="h-1.5 bg-slate-200 rounded-full overflow-hidden">
                      <div
                        className="h-full bg-blue-500 rounded-full transition-all duration-300"
                        style={{ width: `${Math.min(100, Math.max(4, author.percentage))}%` }}
                      />
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        ) : (
          <EmptyState
            message={
              isPeriodFiltered
                ? 'Nessun libro finito nel periodo selezionato.'
                : 'Finisci almeno un libro per scoprire i tuoi autori più letti.'
            }
            icon={<span className="text-2xl not-italic">✍️</span>}
          />
        )}
      </div>

      {/* Destra: Le tue saghe (In corso / Completate) */}
      <div className="bg-white rounded-2xl p-6 shadow-sm border border-slate-200 flex flex-col h-full overflow-hidden">
        <div className="flex items-center justify-between gap-2 mb-4 border-b border-slate-100 pb-2 shrink-0">
          <h3 className="text-lg font-extrabold text-slate-800 flex items-center gap-2 min-w-0">
            <span className="not-italic">📚</span>
            <span className="truncate">Le tue saghe</span>
            <span className="bg-slate-100 text-slate-500 text-xs px-2 py-0.5 rounded-full shrink-0">
              {activeSagas.length}
            </span>
          </h3>
          <div className="bg-slate-100 rounded-full p-1 flex shrink-0">
            <button
              type="button"
              onClick={() => setSagaTab('in_progress')}
              className={`px-3 py-1 rounded-full text-xs font-bold transition-colors cursor-pointer ${
                sagaTab === 'in_progress'
                  ? 'bg-white text-slate-800 shadow-sm'
                  : 'text-slate-500 hover:text-slate-700'
              }`}
            >
              In corso
            </button>
            <button
              type="button"
              onClick={() => setSagaTab('completed')}
              className={`px-3 py-1 rounded-full text-xs font-bold transition-colors cursor-pointer ${
                sagaTab === 'completed'
                  ? 'bg-white text-slate-800 shadow-sm'
                  : 'text-slate-500 hover:text-slate-700'
              }`}
            >
              Completate
            </button>
          </div>
        </div>

        {activeSagas.length > 0 ? (
          <div className="flex-1 min-h-0 overflow-y-auto custom-scrollbar pr-2 space-y-2.5">
            {activeSagas.map((saga) => {
              const imgKey = `saga:${saga.saga_id}`;
              const showCover = Boolean(saga.cover_url) && !brokenImages[imgKey];
              const progressBadge =
                saga.total_reliable && saga.total_volumes != null
                  ? `${formatCompactCount(saga.read_volumes)} / ${formatCompactCount(saga.total_volumes)} ${
                      saga.total_volumes === 1 ? 'volume' : 'volumi'
                    }`
                  : `${formatCompactCount(saga.read_volumes)} ${
                      saga.read_volumes === 1 ? 'letto' : 'letti'
                    }`;
              return (
                <button
                  key={saga.saga_id}
                  type="button"
                  onClick={() => onOpenBookSaga?.(saga.last_read_work_id)}
                  className="w-full text-left bg-slate-50 hover:bg-slate-100 border border-slate-200 rounded-xl p-3 flex items-center gap-3 transition-colors cursor-pointer"
                >
                  {showCover ? (
                    <img
                      src={saga.cover_url ?? undefined}
                      alt={saga.name}
                      referrerPolicy="no-referrer"
                      onError={() => markBroken(imgKey)}
                      className="w-10 h-14 rounded-lg object-cover shrink-0 border border-slate-200 bg-white"
                    />
                  ) : (
                    <div className="w-10 h-14 rounded-lg bg-slate-200 text-slate-500 flex items-center justify-center shrink-0">
                      <BookOpen className="w-4 h-4" />
                    </div>
                  )}

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span
                        className="font-extrabold text-sm text-slate-800 truncate"
                        title={saga.name}
                      >
                        {saga.name}
                      </span>
                      <span className="bg-blue-50 text-blue-700 text-xs font-bold px-2 py-0.5 rounded-md shrink-0 tabular-nums">
                        {progressBadge}
                      </span>
                    </div>

                    {saga.total_reliable && saga.percentage != null && (
                      <div className="h-1.5 bg-slate-200 rounded-full overflow-hidden mb-1">
                        <div
                          className={`h-full rounded-full transition-all duration-300 ${
                            saga.is_completed ? 'bg-emerald-500' : 'bg-blue-500'
                          }`}
                          style={{ width: `${Math.min(100, Math.max(4, saga.percentage))}%` }}
                        />
                      </div>
                    )}

                    {saga.next_volume_title && (
                      <p
                        className="text-xs text-slate-500 truncate"
                        title={saga.next_volume_title}
                      >
                        Prossimo:{' '}
                        <span className="font-semibold text-slate-700">
                          {saga.next_volume_position ? `#${saga.next_volume_position} · ` : ''}
                          {saga.next_volume_title}
                        </span>
                      </p>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        ) : (
          <EmptyState
            message={
              sagaTab === 'in_progress'
                ? isPeriodFiltered
                  ? 'Nessuna saga in corso con volumi finiti nel periodo.'
                  : 'Nessuna saga in corso al momento.'
                : isPeriodFiltered
                ? 'Nessuna saga completata con volumi finiti nel periodo.'
                : 'Nessuna saga completata al momento.'
            }
            icon={<span className="text-2xl not-italic">📚</span>}
          />
        )}
      </div>
    </div>
  );
};

export default BookAuthorsSagasStatsView;
