// src/mobile/components/trackers/series/stats/MobileSeriesStatsHabitsSection.tsx
import React, { useMemo, useState } from 'react';
import type { TVFullStats } from '@/types/trackers';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { userGoalsApi } from '@/api/userGoalsApi';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { MobileStatsSectionHeader } from '../../shared/stats/MobileStatsSectionHeader';
import {
  MobileStatsMonthlyTrendCard,
  type MonthlyTrendEntry,
} from '../../shared/stats/MobileStatsMonthlyTrendCard';
import { MobileStatsPlatformsCard } from '../../shared/stats/MobileStatsPlatformsCard';

interface MobileSeriesStatsHabitsSectionProps {
  stats: TVFullStats;
}

export const MobileSeriesStatsHabitsSection: React.FC<MobileSeriesStatsHabitsSectionProps> = ({
  stats,
}) => {
  const isPeriodFiltered = Boolean(stats.is_period_filtered);
  const currentYear = new Date().getFullYear();
  const [selectedYear, setSelectedYear] = useState<string>(currentYear.toString());
  const [habitViewMode, setHabitViewMode] = useState<'hours' | 'episodes'>('hours');
  const [genreViewMode, setGenreViewMode] = useState<'in_list' | 'completed'>('in_list');

  const queryClient = useQueryClient();
  const { data: goalData } = useQuery({
    queryKey: ['yearlyGoal', 'series', currentYear],
    queryFn: () => userGoalsApi.getYearlyGoal('series', currentYear),
    staleTime: 1000 * 60 * 15,
    refetchOnWindowFocus: false,
  });

  const setGoalMutation = useMutation({
    mutationFn: (newGoal: number) => userGoalsApi.setYearlyGoal('series', currentYear, newGoal),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['yearlyGoal', 'series', currentYear] });
    },
  });

  const goal = goalData?.goal_value || 300;
  const currentEpisodes = useMemo(
    () =>
      (stats.time_trend?.[String(currentYear)] || []).reduce(
        (acc, entry) => acc + (entry.episodes || 0),
        0
      ),
    [stats.time_trend, currentYear]
  );

  // Dati ultimi 7 giorni o media settimanale nel periodo
  const hasRealEpCounts = Boolean(stats.viewing_habits?.by_day_episodes);
  const activeDayMap =
    habitViewMode === 'episodes' && stats.viewing_habits?.by_day_episodes
      ? stats.viewing_habits.by_day_episodes
      : ((stats.viewing_habits?.by_day as Record<string, number>) || {});
  const dayEntries = Object.entries(activeDayMap);
  const maxDayCount = Math.max(1, ...dayEntries.map(([, val]) => Number(val) || 0));

  // Dati mensili
  const monthlyTrendEntries: MonthlyTrendEntry[] = useMemo(() => {
    const raw = stats.time_trend?.[selectedYear] || [];
    return raw.map((t) => ({
      period: t.period,
      value: habitViewMode === 'hours' ? t.hours : t.episodes,
      unitLabel: habitViewMode === 'hours' ? 'h' : ' ep',
    }));
  }, [stats.time_trend, selectedYear, habitViewMode]);

  const effectiveGenreMode = isPeriodFiltered ? 'in_list' : genreViewMode;
  const activeGenres =
    effectiveGenreMode === 'completed'
      ? stats.genres_completed_distribution || []
      : stats.genres_distribution || [];

  return (
    <div className="space-y-5">
      <MobileStatsSectionHeader title="Abitudini di Visione" icon="⏱️" />

      {/* 1. Ultimi 7 Giorni / Media per Giorno nel periodo */}
      <div className="bg-white rounded-2xl p-4 shadow-sm border border-slate-200">
        <div className="flex justify-between items-center mb-3 pb-2 border-b border-slate-100">
          <h3 className="text-xs font-black text-slate-800 uppercase tracking-wider">
            {isPeriodFiltered ? 'Media per Giorno' : 'Ultimi 7 Giorni'}
          </h3>
          <div className="bg-slate-100 rounded-full p-0.5 flex">
            <button
              type="button"
              onClick={() => setHabitViewMode('hours')}
              className={`px-2.5 py-1 rounded-full text-[11px] font-bold transition-all cursor-pointer ${
                habitViewMode === 'hours'
                  ? 'bg-white text-slate-800 shadow-sm'
                  : 'text-slate-500'
              }`}
            >
              Ore
            </button>
            <button
              type="button"
              onClick={() => setHabitViewMode('episodes')}
              className={`px-2.5 py-1 rounded-full text-[11px] font-bold transition-all cursor-pointer ${
                habitViewMode === 'episodes'
                  ? 'bg-white text-slate-800 shadow-sm'
                  : 'text-slate-500'
              }`}
            >
              Episodi
            </button>
          </div>
        </div>

        <div className="space-y-2">
          {dayEntries.map(([day, rawVal]) => {
            const val = Number(rawVal) || 0;
            const pct = maxDayCount > 0 ? (val / maxDayCount) * 100 : 0;
            let displayStr = '';
            if (habitViewMode === 'hours') {
              const mins = Math.round(val);
              const h = Math.floor(mins / 60);
              const m = mins % 60;
              displayStr = mins === 0 ? '0m' : h > 0 ? (m > 0 ? `${h}h ${m}m` : `${h}h`) : `${m}m`;
            } else if (hasRealEpCounts) {
              const epFormatted = isPeriodFiltered
                ? val === 0
                  ? '0'
                  : Number.isInteger(val)
                  ? String(val)
                  : val.toFixed(1)
                : String(Math.round(val));
              displayStr = `${epFormatted} ep`;
            } else {
              displayStr = `${Math.round(val / 45)} ep`;
            }

            return (
              <div key={day} className="flex items-center gap-2">
                <span className="w-20 text-[11px] font-bold text-slate-600 truncate" title={day}>
                  {day}
                </span>
                <div className="flex-1 h-2.5 bg-slate-100 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-indigo-500 rounded-full transition-all duration-300"
                    style={{ width: `${pct}%`, opacity: Math.max(0.3, pct / 100) }}
                  />
                </div>
                <span className="w-14 text-right text-[10px] font-bold text-slate-400 tabular-nums">
                  {displayStr}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* 2. Andamento Mensile & Obiettivo (solo in Generale) */}
      {!isPeriodFiltered && (
        <MobileStatsMonthlyTrendCard
          selectedYear={selectedYear}
          onYearChange={setSelectedYear}
          goalCurrent={currentEpisodes}
          goalTarget={goal}
          onSaveGoal={(newGoal) => setGoalMutation.mutate(newGoal)}
          entries={monthlyTrendEntries}
        />
      )}

      {/* 3. Generi Preferiti & Top Network */}
      <div className="space-y-4">
        <div className="bg-white rounded-2xl p-4 shadow-sm border border-slate-200">
          <div className="flex justify-between items-center mb-3 pb-2 border-b border-slate-100 gap-2">
            <h3 className="text-xs font-black text-slate-800 uppercase tracking-wider flex items-center gap-1.5 min-w-0">
              <span>🎭</span>
              <span className="truncate">Generi Preferiti</span>
            </h3>
            {!isPeriodFiltered && (
              <div className="bg-slate-100 rounded-full p-0.5 flex shrink-0">
                <button
                  type="button"
                  onClick={() => setGenreViewMode('in_list')}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-bold transition-all cursor-pointer ${
                    effectiveGenreMode === 'in_list'
                      ? 'bg-white text-slate-800 shadow-sm'
                      : 'text-slate-500'
                  }`}
                >
                  In lista
                </button>
                <button
                  type="button"
                  onClick={() => setGenreViewMode('completed')}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-bold transition-all cursor-pointer ${
                    effectiveGenreMode === 'completed'
                      ? 'bg-white text-slate-800 shadow-sm'
                      : 'text-slate-500'
                  }`}
                >
                  Completate
                </button>
              </div>
            )}
          </div>

          {activeGenres.length > 0 ? (
            <div className="space-y-2.5">
              {activeGenres.slice(0, 5).map((g, i) => (
                <div key={i} className="flex items-center gap-2">
                  <span className="w-24 text-xs font-bold text-slate-600 truncate">{g.genre}</span>
                  <div className="flex-1 h-2 bg-slate-100 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full ${
                        effectiveGenreMode === 'completed' ? 'bg-emerald-500' : 'bg-blue-500'
                      }`}
                      style={{ width: `${g.percentage}%` }}
                    />
                  </div>
                  <span
                    className={`w-10 text-right text-xs font-black tabular-nums ${
                      effectiveGenreMode === 'completed' ? 'text-emerald-600' : 'text-blue-600'
                    }`}
                  >
                    {g.percentage}%
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState
              message={
                effectiveGenreMode === 'completed'
                  ? 'Nessuna serie completata al momento.'
                  : 'Nessun dato sui generi nel periodo selezionato.'
              }
              icon={<span className="text-2xl not-italic">🎭</span>}
            />
          )}
        </div>

        <MobileStatsPlatformsCard
          title="Top Network & Piattaforme"
          emptyMessage="Nessuna piattaforma registrata."
          platforms={stats.platform_distribution}
        />
      </div>
    </div>
  );
};

export default MobileSeriesStatsHabitsSection;
