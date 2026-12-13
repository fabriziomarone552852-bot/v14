// src/mobile/components/trackers/books/MobileBookStatsModal.tsx
import React from 'react';
import { useBookFullStats } from '@/hooks/queries/useBookQueries';
import { useStatsPeriodState } from '@/hooks/trackers/useStatsPeriodState';
import { MobileTrackerStatsModalShell } from '@/mobile/components/trackers/shared/stats/MobileTrackerStatsModalShell';
import { CriticRatingDistributionChart } from '@/components/trackers/shared/stats/CriticRatingDistributionChart';

interface MobileBookStatsModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const MobileBookStatsModal: React.FC<MobileBookStatsModalProps> = ({ isOpen, onClose }) => {
  const { periodRange, setPeriodRange } = useStatsPeriodState(isOpen);
  const { data: stats, isLoading, isError, refetch } = useBookFullStats(periodRange);

  return (
    <MobileTrackerStatsModalShell
      isOpen={isOpen}
      onClose={onClose}
      title="Statistiche Libri"
      subtitle="Pagine, ritmo, formati e valutazioni"
      isLoading={isLoading}
      isError={isError}
      onRetry={() => void refetch()}
      periodRange={periodRange}
      onPeriodChange={setPeriodRange}
    >
      {stats && (
        <div className="space-y-4 pb-8">
          <div className="grid grid-cols-2 gap-3">
            <div className="bg-white rounded-2xl p-4 border border-gray-200 text-center">
              <p className="text-[10px] font-extrabold uppercase text-gray-400">Libri Letti</p>
              <p className="text-2xl font-black text-emerald-600 mt-0.5">{stats.total_books_read}</p>
              <p className="text-[11px] text-gray-500">{stats.completion_rate.percentage}% catalogo</p>
            </div>
            <div className="bg-white rounded-2xl p-4 border border-gray-200 text-center">
              <p className="text-[10px] font-extrabold uppercase text-gray-400">Pagine Lette</p>
              <p className="text-2xl font-black text-blue-600 mt-0.5">
                {stats.total_pages_read.toLocaleString('it-IT')}
              </p>
              <p className="text-[11px] text-gray-500">{stats.avg_pages_per_day} pag/giorno</p>
            </div>
            <div className="bg-white rounded-2xl p-4 border border-gray-200 text-center">
              <p className="text-[10px] font-extrabold uppercase text-gray-400">Streak Attuale</p>
              <p className="text-2xl font-black text-amber-600 mt-0.5">{stats.reading_streak_days} gg</p>
              <p className="text-[11px] text-gray-500">Record: {stats.best_streak_days} gg</p>
            </div>
            <div className="bg-white rounded-2xl p-4 border border-gray-200 text-center">
              <p className="text-[10px] font-extrabold uppercase text-gray-400">Media Voto</p>
              <p className="text-2xl font-black text-indigo-600 mt-0.5">
                {stats.ratings.average ? `${stats.ratings.average} ★` : '—'}
              </p>
              <p className="text-[11px] text-gray-500">{stats.ratings.total_rated} voti</p>
            </div>
          </div>

          {stats.format_distribution.length > 0 && (
            <div className="bg-white rounded-2xl p-4 border border-gray-200 space-y-2.5">
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-gray-700">
                Formati di Lettura
              </h4>
              {stats.format_distribution.map((f) => (
                <div key={f.platform} className="space-y-1">
                  <div className="flex justify-between text-xs font-bold text-gray-700">
                    <span>{f.platform}</span>
                    <span className="text-indigo-600">{f.percentage}%</span>
                  </div>
                  <div className="w-full h-2 rounded-full bg-gray-100 overflow-hidden">
                    <div
                      className="h-full bg-indigo-500 rounded-full"
                      style={{ width: `${f.percentage}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}

          <CriticRatingDistributionChart
            distribution={stats.ratings.distribution}
            title="Distribuzione Voti"
            showStarIcon
          />

          {stats.genres_distribution.length > 0 && (
            <div className="bg-white rounded-2xl p-4 border border-gray-200 space-y-2">
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-gray-700">
                Generi Preferiti
              </h4>
              <div className="flex flex-wrap gap-1.5">
                {stats.genres_distribution.slice(0, 8).map((g) => (
                  <span
                    key={g.genre}
                    className="px-2.5 py-1 rounded-xl bg-blue-50 text-blue-700 text-xs font-bold"
                  >
                    {g.genre} ({g.percentage}%)
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </MobileTrackerStatsModalShell>
  );
};
