// src/components/trackers/books/stats/BookRereadStatsView.tsx
// Tab "Rilettura" Statistiche Libri identica a SeriesRewatchStatsView (Blocco 7C-BIS):
// - Comfort Zone (senza selettore)
// - Il Test del Tempo (GuiltyPleasuresCard)
// - Esplorazione vs Nostalgia (ExplorationVsNostalgiaCard)
import React, { useMemo } from 'react';
import type { BookFullStatsResponse } from '@/types/bookStats';
import {
  ComfortZoneCard,
  ExplorationVsNostalgiaCard,
  GuiltyPleasuresCard,
} from '@/components/trackers/shared/stats';

export interface BookRereadStatsViewProps {
  stats: BookFullStatsResponse;
}

export const BookRereadStatsView: React.FC<BookRereadStatsViewProps> = ({ stats }) => {
  const newReads = stats.reread?.total_new_reads ?? stats.new_reads_count ?? 0;
  const rereads = stats.reread?.total_rereads ?? stats.rereads_count ?? 0;

  const comfortItems = useMemo(
    () =>
      (stats.reread?.most_reread || []).map((item) => ({
        title: item.title,
        rewatch_count: item.reads_count,
        rating: item.average_stars,
      })),
    [stats.reread?.most_reread]
  );

  const guiltyItems = useMemo(
    () =>
      (stats.reread?.guilty_pleasures || []).map((item) => ({
        title: item.title,
        rewatch_count: item.reads_count,
        rating: item.average_stars,
      })),
    [stats.reread?.guilty_pleasures]
  );

  return (
    <div className="gap-6 animate-in slide-in-from-bottom-4 duration-500 flex flex-col h-full text-left">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 flex-1 min-h-0">
        <ComfortZoneCard title="Comfort Zone" items={comfortItems} emptyMessage="Nessun dato." />

        <GuiltyPleasuresCard
          title="Il Test del Tempo"
          items={guiltyItems}
          emptyMessage="Nessun guilty pleasure trovato."
        />

        <ExplorationVsNostalgiaCard
          title="Esplorazione vs Nostalgia"
          firstWatchHours={newReads}
          rewatchHours={rereads}
          unitSuffix=""
          firstLabel="Nuove letture"
          rewatchLabel="Riletture"
          emptyMessage="Nessuna lettura completata."
        />
      </div>
    </div>
  );
};

export default BookRereadStatsView;
