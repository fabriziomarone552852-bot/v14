import React, { useMemo, useState } from 'react';
import type { Movie } from '@/types/movies';
import { useMultipleMovieExtras } from '@/hooks/queries/useMovieQueries';
import { EmptyState } from '@/components/shared/utils/EmptyState';

export type FranchiseCompletionFilter = 'completed' | 'in_progress';

export interface FranchiseData {
  collectionId: number;
  collectionName: string;
  posterPath: string | null;
  backdropPath: string | null;
  sampleMovieTmdbId: number;
  localWatchedCount: number;
  localTotalCount: number;
  localMovieTmdbIds: number[];
}

interface ResolvedFranchiseData extends FranchiseData {
  watchedCount: number;
  effectiveTotal: number;
  percent: number;
  isCompleted: boolean;
  posterUrl: string | null;
}

interface FranchiseRowProps {
  franchise: ResolvedFranchiseData;
}

const FranchiseRow: React.FC<FranchiseRowProps> = ({ franchise }) => {
  const { watchedCount, effectiveTotal, percent, isCompleted, posterUrl } = franchise;

  return (
    <div className="p-3 bg-slate-50 hover:bg-slate-100/80 rounded-xl border border-slate-100 transition-colors flex gap-3 items-center">
      {/* Poster saga */}
      {posterUrl ? (
        <img
          src={posterUrl}
          alt={franchise.collectionName}
          className="w-10 h-14 object-cover rounded-lg shrink-0 shadow-xs"
        />
      ) : (
        <div className="w-10 h-14 rounded-lg bg-slate-200 flex items-center justify-center text-slate-400 font-black text-base shrink-0">
          🎬
        </div>
      )}

      {/* Dettagli Saga */}
      <div className="flex-1 min-w-0 flex flex-col justify-center">
        <div className="flex items-center justify-between gap-2">
          <h4
            className="font-bold text-xs sm:text-sm text-slate-800 truncate"
            title={franchise.collectionName}
          >
            {franchise.collectionName}
          </h4>

          <div className="flex items-center gap-1.5 shrink-0">
            <span
              className={`text-xs font-black px-2 py-0.5 rounded-md border tabular-nums ${
                isCompleted
                  ? 'text-emerald-700 bg-emerald-50 border-emerald-200'
                  : 'text-blue-600 bg-blue-50 border-blue-100'
              }`}
            >
              {watchedCount}/{effectiveTotal}
            </span>
            {isCompleted && (
              <span className="text-[10px] font-black text-emerald-600 bg-emerald-50 px-1.5 py-0.5 rounded border border-emerald-200">
                ✓
              </span>
            )}
          </div>
        </div>

        {/* Progress Bar */}
        <div className="w-full bg-slate-200/80 rounded-full h-2 overflow-hidden mt-2">
          <div
            className={`h-full rounded-full transition-all duration-500 ${
              isCompleted
                ? 'bg-emerald-500'
                : 'bg-gradient-to-r from-blue-500 to-indigo-600'
            }`}
            style={{ width: `${percent}%` }}
          />
        </div>
      </div>
    </div>
  );
};

export interface FranchiseTrackerListProps {
  movies: Movie[];
  activeMovieTmdbIds?: Set<number>;
  title?: string;
  subtitle?: string;
  emptyMessage?: string;
  className?: string;
}

export const FranchiseTrackerList: React.FC<FranchiseTrackerListProps> = ({
  movies = [],
  activeMovieTmdbIds,
  title = 'Franchise Tracker',
  subtitle = 'Saghe e collezioni che stai seguendo',
  emptyMessage = 'Nessuna saga o franchise attualmente tracciato. Aggiungi film appartenenti a una collezione per monitorarne il completamento!',
  className = '',
}) => {
  const [activeFilter, setActiveFilter] = useState<FranchiseCompletionFilter>('in_progress');

  const franchises = useMemo(() => {
    const map = new Map<number, FranchiseData>();

    movies.forEach((m) => {
      if (m.collection_id && m.collection_name) {
        const existing = map.get(m.collection_id) || {
          collectionId: m.collection_id,
          collectionName: m.collection_name,
          posterPath: m.collection_poster_path || m.poster_path || null,
          backdropPath: m.collection_backdrop_path || m.backdrop_path || null,
          sampleMovieTmdbId: m.tmdb_id,
          localWatchedCount: 0,
          localTotalCount: 0,
          localMovieTmdbIds: [],
        };

        existing.localTotalCount += 1;
        existing.localMovieTmdbIds.push(m.tmdb_id);
        if (m.status === 'watched') {
          existing.localWatchedCount += 1;
        }

        map.set(m.collection_id, existing);
      }
    });

    return Array.from(map.values());
  }, [movies]);

  const extrasQueries = useMultipleMovieExtras(
    useMemo(() => franchises.map((f) => f.sampleMovieTmdbId), [franchises])
  );

  const movieStatusMap = useMemo(() => {
    const map = new Map<number, string>();
    movies.forEach((m) => {
      map.set(m.tmdb_id, m.status);
    });
    return map;
  }, [movies]);

  const { completedFranchises, inProgressFranchises } = useMemo(() => {
    const completed: ResolvedFranchiseData[] = [];
    const inProgress: ResolvedFranchiseData[] = [];

    franchises.forEach((f, idx) => {
      const extras = extrasQueries[idx]?.data;
      const parts = extras?.collection?.parts;

      if (activeMovieTmdbIds !== undefined) {
        const hasMatchInParts = parts?.some((p) => activeMovieTmdbIds.has(p.id)) ?? false;
        const hasMatchInLocal = f.localMovieTmdbIds.some((id) => activeMovieTmdbIds.has(id));
        if (!hasMatchInParts && !hasMatchInLocal) {
          return;
        }
      }

      const totalCount = parts && parts.length > 0 ? parts.length : f.localTotalCount;
      const watchedCount =
        parts && parts.length > 0
          ? parts.filter((p) => {
              const localStatus = movieStatusMap.get(p.id);
              return localStatus !== undefined ? localStatus === 'watched' : p.is_watched;
            }).length
          : f.localWatchedCount;

      const effectiveTotal = Math.max(totalCount, watchedCount, 1);
      const percent = Math.min(100, Math.round((watchedCount / effectiveTotal) * 100));
      const isCompleted = watchedCount >= effectiveTotal && effectiveTotal > 0;

      const poster = f.posterPath || (extras?.collection?.poster_path ?? null);
      const posterUrl = poster
        ? poster.startsWith('http')
          ? poster
          : `https://image.tmdb.org/t/p/w185${poster}`
        : null;

      const resolved: ResolvedFranchiseData = {
        ...f,
        watchedCount,
        effectiveTotal,
        percent,
        isCompleted,
        posterUrl,
      };

      if (isCompleted) {
        completed.push(resolved);
      } else {
        inProgress.push(resolved);
      }
    });

    completed.sort((a, b) => {
      if (b.effectiveTotal !== a.effectiveTotal) {
        return b.effectiveTotal - a.effectiveTotal;
      }
      return a.collectionName.localeCompare(b.collectionName);
    });

    inProgress.sort((a, b) => {
      if (b.percent !== a.percent) return b.percent - a.percent;
      if (b.watchedCount !== a.watchedCount) return b.watchedCount - a.watchedCount;
      return a.collectionName.localeCompare(b.collectionName);
    });

    return {
      completedFranchises: completed,
      inProgressFranchises: inProgress,
    };
  }, [franchises, extrasQueries, movieStatusMap, activeMovieTmdbIds]);

  const visibleFranchises =
    activeFilter === 'completed' ? completedFranchises : inProgressFranchises;

  const totalMatched = completedFranchises.length + inProgressFranchises.length;
  const filterEmptyMessage =
    franchises.length === 0
      ? emptyMessage
      : activeMovieTmdbIds !== undefined && totalMatched === 0
      ? 'Nessuna saga con film visti nel periodo selezionato.'
      : activeFilter === 'completed'
      ? 'Nessuna saga completata finora.'
      : 'Tutte le tue saghe risultano completate!';

  return (
    <div
      className={`bg-white rounded-2xl p-4 sm:p-5 shadow-sm border border-slate-200 flex flex-col h-full overflow-hidden text-left ${className}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 mb-3 border-b border-slate-100 shrink-0">
        <div className="min-w-0">
          <h3 className="text-base font-extrabold text-slate-800 flex items-center gap-1.5">
            <span>🪐</span>
            <span className="truncate">{title}</span>
          </h3>
          {subtitle && (
            <span className="text-xs text-slate-400 font-semibold block truncate">
              {subtitle}
            </span>
          )}
        </div>

        {/* Slider Completate / Da finire */}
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
              {completedFranchises.length}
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
              {inProgressFranchises.length}
            </span>
          </button>
        </div>
      </div>

      {visibleFranchises.length > 0 ? (
        <div className="flex-1 min-h-0 overflow-y-auto space-y-2.5 custom-scrollbar pr-1">
          {visibleFranchises.map((f) => (
            <FranchiseRow key={f.collectionId} franchise={f} />
          ))}
        </div>
      ) : (
        <div className="flex-1 flex items-center justify-center p-6">
          <EmptyState
            message={filterEmptyMessage}
            icon={
              <span className="text-3xl not-italic">
                {activeFilter === 'completed' ? '🏆' : '🎬'}
              </span>
            }
          />
        </div>
      )}
    </div>
  );
};

export default FranchiseTrackerList;
