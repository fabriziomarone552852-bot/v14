import React from 'react';
import type { MovieFullStats } from '@/types/movies';
import { useMyMovies } from '@/hooks/queries/useMovieQueries';
import { useMovieRewatchFallback } from '@/hooks/trackers/useMovieRewatchFallback';
import {
  ComfortZoneCard,
  GuiltyPleasuresCard,
  ExplorationVsNostalgiaCard,
} from '@/components/trackers/shared/stats';

interface MovieRewatchStatsViewProps {
  stats: MovieFullStats;
}

export const MovieRewatchStatsView: React.FC<MovieRewatchStatsViewProps> = ({ stats }) => {
  const { data: myMovies = [] } = useMyMovies();
  const isPeriodFiltered = Boolean(stats.is_period_filtered);
  const {
    rewatchList: comfortZoneItems,
    guiltyPleasures: guiltyPleasureItems,
    explorationHours: firstWatchHours,
    nostalgiaHours: rewatchHours,
  } = useMovieRewatchFallback(myMovies, stats, isPeriodFiltered);

  return (
    <div className="gap-6 animate-in slide-in-from-bottom-4 duration-500 flex flex-col h-full text-left">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 flex-1 min-h-0">
        {/* Comfort Zone (Film più visti) */}
        <ComfortZoneCard
          title="Comfort Zone"
          items={comfortZoneItems}
          emptyMessage="Nessun rewatch di film registrato."
        />

        {/* Il Test del Tempo (Guilty Pleasures) */}
        <GuiltyPleasuresCard
          title="Il Test del Tempo"
          items={guiltyPleasureItems}
          emptyMessage="Nessun guilty pleasure trovato."
        />

        {/* Esplorazione vs Nostalgia */}
        <ExplorationVsNostalgiaCard
          title="Esplorazione vs Nostalgia"
          firstWatchHours={firstWatchHours}
          rewatchHours={rewatchHours}
          emptyMessage="Non hai ancora registrato tempo."
        />
      </div>
    </div>
  );
};

export default MovieRewatchStatsView;
