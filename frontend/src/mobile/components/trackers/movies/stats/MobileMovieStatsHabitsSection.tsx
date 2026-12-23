// src/mobile/components/trackers/movies/stats/MobileMovieStatsHabitsSection.tsx
import React, { useState, useMemo } from 'react';
import type { MovieFullStats } from '@/types/movies';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { userGoalsApi } from '@/api/userGoalsApi';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { MobileStatsSectionHeader } from '../../shared/stats/MobileStatsSectionHeader';
import {
  MobileStatsMonthlyTrendCard,
  type MonthlyTrendEntry,
} from '../../shared/stats/MobileStatsMonthlyTrendCard';
import { MobileStatsPlatformsCard } from '../../shared/stats/MobileStatsPlatformsCard';

interface MobileMovieStatsHabitsSectionProps {
  stats: MovieFullStats;
}

const MONTH_NAMES_ITA = [
  'Gen',
  'Feb',
  'Mar',
  'Apr',
  'Mag',
  'Giu',
  'Lug',
  'Ago',
  'Set',
  'Ott',
  'Nov',
  'Dic',
];

const WEEKDAYS = [
  { key: 'Lun', label: 'Lunedì', aliases: ['lun', 'lunedì', 'lunedi', 'monday'] },
  { key: 'Mar', label: 'Martedì', aliases: ['mar', 'martedì', 'martedi', 'tuesday'] },
  { key: 'Mer', label: 'Mercoledì', aliases: ['mer', 'mercoledì', 'mercoledi', 'wednesday'] },
  { key: 'Gio', label: 'Giovedì', aliases: ['gio', 'giovedì', 'giovedi', 'thursday'] },
  { key: 'Ven', label: 'Venerdì', aliases: ['ven', 'venerdì', 'venerdi', 'friday'] },
  { key: 'Sab', label: 'Sabato', aliases: ['sab', 'sabato', 'saturday'] },
  { key: 'Dom', label: 'Domenica', aliases: ['dom', 'domenica', 'sunday'] },
];

export const MobileMovieStatsHabitsSection: React.FC<MobileMovieStatsHabitsSectionProps> = ({
  stats,
}) => {
  const isPeriodFiltered = Boolean(stats.is_period_filtered);
  const currentYear = new Date().getFullYear();
  const [selectedYear, setSelectedYear] = useState<string>(currentYear.toString());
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

  // 1. Dati per giorni della settimana (Lunedì - Domenica)
  const byDayRaw = stats.viewing_habits?.by_day || {};
  const dayList = useMemo(() => {
    return WEEKDAYS.map((w) => {
      let count = 0;
      for (const [key, val] of Object.entries(byDayRaw)) {
        const lower = key.trim().toLowerCase();
        if (w.aliases.includes(lower)) {
          count = Number(val) || 0;
          break;
        }
      }
      return {
        label: w.label,
        count,
      };
    });
  }, [byDayRaw]);

  const maxDayCount = Math.max(1, ...dayList.map((d) => d.count));

  // 2. Andamento mensile annuale (calcolato dal backend in Europe/Rome)
  const monthlyTrendEntries: MonthlyTrendEntry[] = useMemo(() => {
    const raw = stats.time_trend?.[selectedYear];
    if (raw && raw.length > 0) {
      return raw.map((t) => ({
        period: t.period,
        value: t.movies ?? 0,
        unitLabel: ' film',
      }));
    }

    return MONTH_NAMES_ITA.map((mName) => ({
      period: mName,
      value: 0,
      unitLabel: ' film',
    }));
  }, [stats.time_trend, selectedYear]);

  const effectiveGenreMode = isPeriodFiltered ? 'watched' : genreViewMode;

  // 3. Generi preferiti (in modalità periodo mostra solo i generi dei film guardati nel periodo)
  const genresDistribution = useMemo(() => {
    if (isPeriodFiltered) {
      return stats.genres_distribution || [];
    }
    return effectiveGenreMode === 'in_list'
      ? stats.genres_in_list_distribution || []
      : stats.genres_distribution || [];
  }, [stats.genres_distribution, stats.genres_in_list_distribution, isPeriodFiltered, effectiveGenreMode]);

  return (
    <div className="space-y-5">
      <MobileStatsSectionHeader title="Abitudini di Visione" icon="⏱️" />

      {/* 1. Giorni Preferiti / Media Settimanale nel periodo */}
      <div className="bg-white rounded-2xl p-4 shadow-sm border border-slate-200">
        <h3 className="text-xs font-black text-slate-800 uppercase tracking-wider mb-3 pb-2 border-b border-slate-100">
          {isPeriodFiltered ? 'Media per Giorno della Settimana' : 'Giorni Preferiti'}
        </h3>

        <div className="space-y-2">
          {dayList.map(({ label, count }) => {
            const pct = maxDayCount > 0 ? (count / maxDayCount) * 100 : 0;
            const formattedCount = isPeriodFiltered
              ? count === 0
                ? '0'
                : Number.isInteger(count)
                ? String(count)
                : count.toFixed(1)
              : String(count);

            return (
              <div key={label} className="flex items-center gap-2">
                <span className="w-24 text-[11px] font-bold text-slate-600 truncate" title={label}>
                  {label}
                </span>
                <div className="flex-1 h-2.5 bg-slate-100 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-blue-500 rounded-full transition-all duration-300"
                    style={{ width: `${pct}%`, opacity: Math.max(0.2, pct / 100) }}
                  />
                </div>
                <span className="w-16 text-right text-[10px] font-bold text-slate-400 tabular-nums">
                  {formattedCount} film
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
          goalCurrent={currentMovies}
          goalTarget={goal}
          onSaveGoal={(newGoal) => setGoalMutation.mutate(newGoal)}
          entries={monthlyTrendEntries}
        />
      )}

      {/* 3. Generi Preferiti & Piattaforme */}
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
                  onClick={() => setGenreViewMode('watched')}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-bold transition-all cursor-pointer ${
                    effectiveGenreMode === 'watched'
                      ? 'bg-white text-slate-800 shadow-sm'
                      : 'text-slate-500'
                  }`}
                >
                  Guardati
                </button>
              </div>
            )}
          </div>

          {genresDistribution.length > 0 ? (
            <div className="space-y-2.5">
              {genresDistribution.slice(0, 5).map((g, i) => (
                <div key={i} className="flex items-center gap-2">
                  <span className="w-24 text-xs font-bold text-slate-600 truncate">{g.genre}</span>
                  <div className="flex-1 h-2 bg-slate-100 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full ${
                        effectiveGenreMode === 'watched' ? 'bg-emerald-500' : 'bg-blue-500'
                      }`}
                      style={{ width: `${g.percentage}%` }}
                    />
                  </div>
                  <span
                    className={`w-10 text-right text-xs font-black tabular-nums ${
                      effectiveGenreMode === 'watched' ? 'text-emerald-600' : 'text-blue-600'
                    }`}
                  >
                    {g.percentage}%
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState
              message="Nessun dato sufficiente sui generi dei film."
              icon={<span className="text-2xl not-italic">🎭</span>}
            />
          )}
        </div>

        <MobileStatsPlatformsCard
          title="Piattaforme di Visione & Cinema"
          emptyMessage="Nessuna piattaforma registrata nei log."
          platforms={stats.platform_distribution}
        />
      </div>
    </div>
  );
};

export default MobileMovieStatsHabitsSection;
