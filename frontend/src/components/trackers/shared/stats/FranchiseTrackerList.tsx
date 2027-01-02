// src/components/trackers/shared/stats/FranchiseTrackerList.tsx
// Adattatore Film per il riquadro Saghe unico `MediaSagasStatsCard` (Blocco 7C-QUATER):
// mantiene identici al 100% calcoli, ordinamento e filtro periodo dei Film.
import React, { useMemo } from 'react';
import type { Movie } from '@/types/movies';
import { useMovieCollectionsSummary } from '@/hooks/queries/useMovieQueries';
import {
  MediaSagasStatsCard,
  type MediaSagaCardItem,
  type MediaSagaCompletionFilter,
} from './MediaSagasStatsCard';

export type FranchiseCompletionFilter = MediaSagaCompletionFilter;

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

export interface FranchiseTrackerListProps {
  movies: Movie[];
  activeMovieTmdbIds?: Set<number>;
  title?: string;
  subtitle?: string;
  emptyMessage?: string;
  className?: string;
}

function toCardItem(f: ResolvedFranchiseData): MediaSagaCardItem {
  return {
    key: f.collectionId,
    name: f.collectionName,
    coverUrl: f.posterUrl,
    progressBadgeLabel: `${f.watchedCount}/${f.effectiveTotal}`,
    percent: f.percent,
    isCompleted: f.isCompleted,
  };
}

export const FranchiseTrackerList: React.FC<FranchiseTrackerListProps> = ({
  movies = [],
  activeMovieTmdbIds,
  title = 'Le tue saghe',
  subtitle = 'Saghe e collezioni che stai seguendo',
  emptyMessage = 'Nessuna saga o franchise attualmente tracciato. Aggiungi film appartenenti a una collezione per monitorarne il completamento!',
  className = '',
}) => {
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

  const { data: collectionsSummary = {} } = useMovieCollectionsSummary(franchises.length > 0);

  const movieStatusMap = useMemo(() => {
    const map = new Map<number, string>();
    movies.forEach((m) => {
      map.set(m.tmdb_id, m.status);
    });
    return map;
  }, [movies]);

  const { completedItems, inProgressItems } = useMemo(() => {
    const completed: ResolvedFranchiseData[] = [];
    const inProgress: ResolvedFranchiseData[] = [];

    franchises.forEach((f) => {
      const remoteSummary = collectionsSummary[String(f.collectionId)];
      const partIds = remoteSummary?.part_ids;

      if (activeMovieTmdbIds !== undefined) {
        const hasMatchInParts = partIds?.some((pid) => activeMovieTmdbIds.has(pid)) ?? false;
        const hasMatchInLocal = f.localMovieTmdbIds.some((id) => activeMovieTmdbIds.has(id));
        if (!hasMatchInParts && !hasMatchInLocal) {
          return;
        }
      }

      const totalCount = partIds && partIds.length > 0 ? partIds.length : f.localTotalCount;
      const watchedCount =
        partIds && partIds.length > 0
          ? partIds.filter((pid) => movieStatusMap.get(pid) === 'watched').length
          : f.localWatchedCount;

      const effectiveTotal = Math.max(totalCount, watchedCount, 1);
      const percent = Math.min(100, Math.round((watchedCount / effectiveTotal) * 100));
      const isCompleted = watchedCount >= effectiveTotal && effectiveTotal > 0;

      const poster = f.posterPath || (remoteSummary?.poster_path ?? null);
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
      completedItems: completed.map(toCardItem),
      inProgressItems: inProgress.map(toCardItem),
    };
  }, [franchises, collectionsSummary, movieStatusMap, activeMovieTmdbIds]);

  const totalMatched = completedItems.length + inProgressItems.length;
  const emptyInProgressMessage =
    franchises.length === 0
      ? emptyMessage
      : activeMovieTmdbIds !== undefined && totalMatched === 0
      ? 'Nessuna saga con film visti nel periodo selezionato.'
      : 'Tutte le tue saghe risultano completate!';

  const emptyCompletedMessage =
    franchises.length === 0
      ? emptyMessage
      : activeMovieTmdbIds !== undefined && totalMatched === 0
      ? 'Nessuna saga con film visti nel periodo selezionato.'
      : 'Nessuna saga completata finora.';

  return (
    <MediaSagasStatsCard
      completedItems={completedItems}
      inProgressItems={inProgressItems}
      title={title}
      subtitle={subtitle}
      fallbackCoverIcon="🎬"
      emptyInProgressMessage={emptyInProgressMessage}
      emptyCompletedMessage={emptyCompletedMessage}
      emptyInProgressIcon={<span className="text-3xl not-italic">🎬</span>}
      className={className}
    />
  );
};

export default FranchiseTrackerList;
