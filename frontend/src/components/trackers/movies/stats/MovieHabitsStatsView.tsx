import React, { useMemo, useState } from 'react';
import type { MovieFullStats } from '@/types/movies';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { userGoalsApi } from '@/api/userGoalsApi';
import {
  DayOfWeekHabitsChart,
  MonthlyTrendChart,
  GenreDistributionList,
  PlatformDistributionList,
} from '@/components/trackers/shared/stats';

interface MovieHabitsStatsViewProps {
  stats: MovieFullStats;
}

const MONTH_NAMES_ITA = ['Gen', 'Feb', 'Mar', 'Apr', 'Mag', 'Giu', 'Lug', 'Ago', 'Set', 'Ott', 'Nov', 'Dic'];

export const MovieHabitsStatsView: React.FC<MovieHabitsStatsViewProps> = ({ stats }) => {
  const isPeriodFiltered = Boolean(stats.is_period_filtered);
  const currentYear = new Date().getFullYear();
  const [genreViewMode, setGenreViewMode] = useState<'in_list' | 'watched'>('in_list');
  const queryClient = useQueryClient();

  const { data: goalData } = useQuery({
    queryKey: ['yearlyGoal', 'movies', currentYear],
    queryFn: () => userGoalsApi.getYearlyGoal('movies', currentYear),
    staleTime: 1000 * 60 * 15,
    refetchOnWindowFocus: false,
  });

  const setGoalMutation = useMutation({
    mutationFn: (newGoal: number) =>
      userGoalsApi.setYearlyGoal('movies', currentYear, newGoal),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['yearlyGoal', 'movies', currentYear] });
    },
  });

  const goal = goalData?.goal_value || 50;
  const currentMovies = useMemo(
    () =>
      (stats.time_trend?.[String(currentYear)] || []).reduce(
        (acc, entry) => acc + (entry.movies ?? 0),
        0
      ),
    [stats.time_trend, currentYear]
  );

  const timeTrend = useMemo(() => {
    if (stats.time_trend && Object.keys(stats.time_trend).length > 0) {
      return stats.time_trend;
    }
    return {
      [currentYear.toString()]: MONTH_NAMES_ITA.map((mName) => ({
        period: mName,
        movies: 0,
        hours: 0,
      })),
    };
  }, [stats.time_trend, currentYear]);

  const effectiveGenreMode = isPeriodFiltered ? 'watched' : genreViewMode;

  const genresDistribution = useMemo(() => {
    if (isPeriodFiltered) {
      return stats.genres_distribution || [];
    }
    return effectiveGenreMode === 'in_list'
      ? stats.genres_in_list_distribution || []
      : stats.genres_distribution || [];
  }, [stats.genres_distribution, stats.genres_in_list_distribution, isPeriodFiltered, effectiveGenreMode]);

  const byDay = stats.viewing_habits?.by_day || {};

  return (
    <div className="gap-6 animate-in slide-in-from-bottom-4 duration-500 flex flex-col h-full text-left">
      {/* Top Row: Giorni della Settimana & Andamento Mensile con Obiettivo (solo in Generale) */}
      <div
        className={`grid grid-cols-1 ${
          isPeriodFiltered ? '' : 'lg:grid-cols-3'
        } gap-6 shrink-0 h-56`}
      >
        <div className={isPeriodFiltered ? 'h-full' : 'lg:col-span-1 h-full'}>
          <DayOfWeekHabitsChart
            byDay={byDay}
            title={isPeriodFiltered ? 'Media per Giorno della Settimana' : 'Giorni Preferiti'}
            subtitle={
              isPeriodFiltered
                ? 'Media film visti per giorno nel periodo'
                : 'Film per giorno della settimana'
            }
            barColorClass="bg-blue-500"
            barHoverColorClass="group-hover:bg-blue-600"
          />
        </div>

        {!isPeriodFiltered && (
          <div className="lg:col-span-2 h-full">
            <MonthlyTrendChart
              timeTrend={timeTrend}
              currentYear={currentYear.toString()}
              goal={goal}
              currentCount={currentMovies}
              onSaveGoal={(newGoal) => setGoalMutation.mutate(newGoal)}
              mediaUnitLabel="film"
              title="Andamento Mensile"
            />
          </div>
        )}
      </div>

      {/* Bottom Row: Top Generi (Top 5) & Piattaforme di Visione */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 flex-1 min-h-0">
        <GenreDistributionList
          distribution={genresDistribution}
          title="I Tuoi Generi Preferiti (Top 5)"
          limit={5}
          barColorClass={effectiveGenreMode === 'watched' ? 'bg-emerald-500' : 'bg-blue-500'}
          valueColorClass={effectiveGenreMode === 'watched' ? 'text-emerald-600' : 'text-blue-600'}
          emptyMessage="Nessun dato sufficiente sui generi dei film."
          headerRight={
            !isPeriodFiltered ? (
              <div className="bg-slate-100 rounded-full p-1 flex shrink-0">
                <button
                  type="button"
                  onClick={() => setGenreViewMode('in_list')}
                  className={`px-3 py-1 rounded-full text-xs font-bold transition-colors cursor-pointer ${
                    effectiveGenreMode === 'in_list'
                      ? 'bg-white text-slate-800 shadow-sm'
                      : 'text-slate-500 hover:text-slate-700'
                  }`}
                >
                  In lista
                </button>
                <button
                  type="button"
                  onClick={() => setGenreViewMode('watched')}
                  className={`px-3 py-1 rounded-full text-xs font-bold transition-colors cursor-pointer ${
                    effectiveGenreMode === 'watched'
                      ? 'bg-white text-slate-800 shadow-sm'
                      : 'text-slate-500 hover:text-slate-700'
                  }`}
                >
                  Guardati
                </button>
              </div>
            ) : undefined
          }
        />

        <PlatformDistributionList
          distribution={stats.platform_distribution || []}
          title="Dove Guardo i Film"
          subtitle="Piattaforme di visione"
          barColorClass="bg-indigo-500"
          emptyMessage="Registra le piattaforme streaming o il cinema nei log per visualizzare la ripartizione."
        />
      </div>
    </div>
  );
};

export default MovieHabitsStatsView;
