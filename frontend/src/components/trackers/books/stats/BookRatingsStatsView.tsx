// src/components/trackers/books/stats/BookRatingsStatsView.tsx
// Tab "Voti" Statistiche Libri allineata 1:1 a Film e Serie TV (Blocco 7C-BIS: senza Voto Medio / Libro Più Votato).
import React, { useMemo } from 'react';
import type { BookFullStatsResponse } from '@/types/bookStats';
import {
  CriticRatingDistributionChart,
  GenreRatingsGrid,
  TopMediaRankingList,
} from '@/components/trackers/shared/stats';

export interface BookRatingsStatsViewProps {
  stats: BookFullStatsResponse;
}

export const BookRatingsStatsView: React.FC<BookRatingsStatsViewProps> = ({ stats }) => {
  const ratings = stats.ratings;

  const distribution = useMemo(
    () =>
      (ratings?.distribution || []).map((d) => ({
        rating: d.rating,
        count: d.count,
      })),
    [ratings?.distribution]
  );

  const topItems = useMemo(
    () =>
      (ratings?.top_rated_books || []).map((b) => ({
        title: b.title,
        rating: b.stars ?? (b.rating ? Number((b.rating / 2).toFixed(1)) : 0),
      })),
    [ratings?.top_rated_books]
  );

  const byGenre = useMemo(
    () =>
      (ratings?.by_genre || []).map((g) => ({
        genre: g.genre,
        average_rating: Number(g.average_rating.toFixed(1)),
      })),
    [ratings?.by_genre]
  );

  return (
    <div className="gap-6 animate-in slide-in-from-bottom-4 duration-500 flex flex-col h-full text-left">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 flex-1 min-h-0">
        <CriticRatingDistributionChart
          distribution={distribution}
          title="Il Profilo del Critico"
          subtitle="Distribuzione Voti Libri"
          showStarIcon
        />

        <TopMediaRankingList
          items={topItems}
          title="Hall of Fame (Top 10)"
          emptyMessage="Nessun voto assegnato."
        />
      </div>

      <GenreRatingsGrid
        ratingsByGenre={byGenre}
        title="Top 5 Generi (Per Voto Medio)"
        limit={5}
      />
    </div>
  );
};

export default BookRatingsStatsView;
