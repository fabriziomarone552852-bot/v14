// src/components/trackers/books/stats/BookRatingsStatsView.tsx
// Tab "Voti" Statistiche Libri allineata 1:1 a MovieRatingsStatsView (stessi componenti shared).
import React, { useMemo } from 'react';
import type { BookFullStatsResponse } from '@/types/bookStats';
import {
  CriticRatingDistributionChart,
  GenreRatingsGrid,
  StatHighlightCard,
  TopMediaRankingList,
} from '@/components/trackers/shared/stats';

export interface BookRatingsStatsViewProps {
  stats: BookFullStatsResponse;
}

export const BookRatingsStatsView: React.FC<BookRatingsStatsViewProps> = ({ stats }) => {
  const ratings = stats.ratings;
  // Il backend restituisce già `ratings.average` e `by_genre[].average_rating` in stelle 0.5..5.0
  const avgStars =
    typeof ratings?.average === 'number' && ratings.average > 0
      ? Number(ratings.average.toFixed(1))
      : null;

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
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 shrink-0">
        <StatHighlightCard
          label="Voto Medio"
          value={avgStars !== null ? `${avgStars.toFixed(1)} ★` : '—'}
          subtitle={
            ratings?.rated_count
              ? `SU ${ratings.rated_count} ${ratings.rated_count === 1 ? 'LETTURA VOTATA' : 'LETTURE VOTATE'}`
              : 'NESSUN VOTO ASSEGNATO'
          }
          valueColorClass="text-amber-500"
        />
        <StatHighlightCard
          label="Libro Più Votato"
          value={stats.highlights?.highest_rated_book?.title || '—'}
          subtitle={
            stats.highlights?.highest_rated_book?.stars
              ? `${stats.highlights.highest_rated_book.stars.toFixed(1)} ★`
              : 'NESSUN VOTO'
          }
          valueColorClass="text-blue-600"
          valueSizeClass="text-lg"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 flex-1 min-h-0">
        <CriticRatingDistributionChart
          distribution={distribution}
          title="Il Profilo del Lettore"
          subtitle="Distribuzione Voti Libri"
          showStarIcon
        />

        <TopMediaRankingList
          items={topItems}
          title="Hall of Fame (Top 10 Libri)"
          emptyMessage="Nessun libro con voto salvato."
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
