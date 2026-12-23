import React, { useMemo, useState } from 'react';
import type { TVFullStats } from '@/types/trackers';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { userGoalsApi } from '@/api/userGoalsApi';
import { EditIcon } from '@/components/shared/utils/Icons';
import {
  GenreDistributionList,
  PlatformDistributionList,
} from '@/components/trackers/shared/stats';

interface Props {
  stats: TVFullStats;
}

export const SeriesHabitsStatsView: React.FC<Props> = ({ stats }) => {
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
    mutationFn: (newGoal: number) =>
      userGoalsApi.setYearlyGoal('series', currentYear, newGoal),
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

  const [isEditingGoal, setIsEditingGoal] = useState(false);
  const [goalInputValue, setGoalInputValue] = useState('');

  const handleEditGoal = (e: React.MouseEvent) => {
    e.stopPropagation();
    setGoalInputValue(goal.toString());
    setIsEditingGoal(true);
  };

  const handleSaveGoal = () => {
    const newGoal = parseInt(goalInputValue, 10);
    if (!isNaN(newGoal) && newGoal > 0) {
      setGoalMutation.mutate(newGoal);
    }
    setIsEditingGoal(false);
  };

  const hasRealEpCounts = Boolean(stats.viewing_habits?.by_day_episodes);
  const activeDayMap =
    habitViewMode === 'episodes' && stats.viewing_habits?.by_day_episodes
      ? stats.viewing_habits.by_day_episodes
      : ((stats.viewing_habits?.by_day as Record<string, number>) || {});
  const dayEntries = Object.entries(activeDayMap);
  const maxDayCount = Math.max(1, ...dayEntries.map(([, val]) => Number(val) || 0));

  const effectiveGenreMode = isPeriodFiltered ? 'in_list' : genreViewMode;
  const activeGenres =
    effectiveGenreMode === 'completed'
      ? stats.genres_completed_distribution || []
      : stats.genres_distribution || [];

  return (
    <div className="gap-6 animate-in slide-in-from-bottom-4 duration-500 flex flex-col h-full text-left">
      {/* Top Row: Last 7 Days / Media Giorni & Monthly Trend (solo Generale) */}
      <div
        className={`grid grid-cols-1 ${
          isPeriodFiltered ? '' : 'lg:grid-cols-3'
        } gap-6 shrink-0 h-56`}
      >
        <div
          className={`bg-white rounded-2xl p-4 shadow-sm border border-slate-200 ${
            isPeriodFiltered ? '' : 'lg:col-span-1'
          } flex flex-col h-full overflow-hidden`}
        >
          <div className="flex justify-between items-center mb-2 border-b border-slate-100 pb-1.5 shrink-0 gap-2">
            <h3 className="text-sm font-extrabold text-slate-800 select-none truncate">
              {isPeriodFiltered ? 'Media per Giorno' : 'Ultimi 7 Giorni'}
            </h3>
            <div className="bg-slate-100 rounded-full p-0.5 flex shrink-0">
              <button
                type="button"
                onClick={() => setHabitViewMode('hours')}
                className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold transition-colors cursor-pointer ${
                  habitViewMode === 'hours'
                    ? 'bg-white text-slate-800 shadow-xs'
                    : 'text-slate-500 hover:text-slate-700'
                }`}
              >
                Ore
              </button>
              <button
                type="button"
                onClick={() => setHabitViewMode('episodes')}
                className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold transition-colors cursor-pointer ${
                  habitViewMode === 'episodes'
                    ? 'bg-white text-slate-800 shadow-xs'
                    : 'text-slate-500 hover:text-slate-700'
                }`}
              >
                Episodi
              </button>
            </div>
          </div>

          <div className="flex-1 overflow-hidden flex flex-col justify-around">
            {dayEntries.map(([day, rawVal]) => {
              const val = Number(rawVal) || 0;
              const pct = maxDayCount > 0 ? (val / maxDayCount) * 100 : 0;

              let displayStr = '';
              if (habitViewMode === 'hours') {
                const mins = Math.round(val);
                const h = Math.floor(mins / 60);
                const m = mins % 60;
                displayStr =
                  mins === 0 ? '0m' : h > 0 ? (m > 0 ? `${h}h ${m}m` : `${h}h`) : `${m}m`;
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
                  <span className="w-24 text-xs font-bold text-slate-600 truncate" title={day}>
                    {day}
                  </span>
                  <div className="flex-1 h-2.5 bg-slate-100 rounded-sm overflow-hidden">
                    <div
                      className="h-full bg-indigo-500 rounded-sm transition-all duration-300"
                      style={{
                        width: `${pct}%`,
                        opacity: Math.max(0.2, pct / 100),
                      }}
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

        {!isPeriodFiltered && (
        <div
          className="bg-white rounded-2xl p-4 shadow-sm border border-slate-200 lg:col-span-2 flex flex-col h-full overflow-hidden cursor-pointer hover:border-blue-300 transition-colors"
          onClick={() => setHabitViewMode((m) => (m === 'hours' ? 'episodes' : 'hours'))}
          title="Clicca per alternare Ore/Episodi"
        >
          <div className="flex justify-between items-center mb-2 border-b border-slate-100 pb-1 shrink-0 group/goal">
            <h3 className="text-sm font-extrabold text-slate-800 select-none">
              Andamento Mensile {selectedYear}
            </h3>
            <div
              className="flex-1 flex items-center justify-center gap-2"
              onClick={(e) => e.stopPropagation()}
            >
              <span className="text-xs font-bold text-slate-500 flex items-center gap-1">
                Obiettivo annuale: {currentEpisodes}/
                {isEditingGoal ? (
                  <input
                    autoFocus
                    type="text"
                    inputMode="numeric"
                    className="w-16 px-1 py-0.5 border border-blue-300 rounded text-xs text-center focus:outline-none focus:ring-1 focus:ring-blue-500 bg-white"
                    value={goalInputValue}
                    onChange={(e) => setGoalInputValue(e.target.value.replace(/[^0-9]/g, ''))}
                    onBlur={handleSaveGoal}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        handleSaveGoal();
                      } else if (e.key === 'Escape') {
                        setIsEditingGoal(false);
                      }
                    }}
                  />
                ) : (
                  <span>{goal}</span>
                )}
              </span>
              {!isEditingGoal && (
                <button
                  type="button"
                  onClick={handleEditGoal}
                  className="opacity-0 group-hover/goal:opacity-100 text-blue-500 hover:text-blue-700 transition-opacity cursor-pointer"
                >
                  <EditIcon className="w-3 h-3" />
                </button>
              )}
            </div>
            <div className="flex gap-2" onClick={(e) => e.stopPropagation()}>
              <button
                type="button"
                onClick={() => setSelectedYear((y) => (parseInt(y, 10) - 1).toString())}
                className="p-1 rounded-lg hover:bg-slate-100 text-slate-600 transition-colors border border-slate-200 shadow-sm bg-white flex items-center justify-center cursor-pointer"
                title="Anno precedente"
              >
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M15 19l-7-7 7-7"
                  />
                </svg>
              </button>
              <button
                type="button"
                onClick={() => setSelectedYear((y) => (parseInt(y, 10) + 1).toString())}
                className="p-1 rounded-lg hover:bg-slate-100 text-slate-600 transition-colors border border-slate-200 shadow-sm bg-white flex items-center justify-center cursor-pointer"
                title="Anno successivo"
              >
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M9 5l7 7-7 7"
                  />
                </svg>
              </button>
            </div>
          </div>
          <div className="flex-1 min-h-0 flex items-end justify-between gap-1 pt-2">
            {stats.time_trend?.[selectedYear] ? (
              stats.time_trend[selectedYear].map((t) => {
                const maxVal = Math.max(
                  ...(stats.time_trend[selectedYear] || []).map((x) =>
                    habitViewMode === 'hours' ? x.hours : x.episodes
                  ),
                  1
                );
                const val = habitViewMode === 'hours' ? t.hours : t.episodes;
                const pct = maxVal > 0 ? (val / maxVal) * 100 : 0;
                return (
                  <div
                    key={t.period}
                    className="flex flex-col items-center gap-1 w-full group h-full justify-end relative"
                  >
                    <span className="text-[10px] font-bold text-slate-400 opacity-0 group-hover:opacity-100 transition-opacity absolute -top-4">
                      {val}
                      {habitViewMode === 'hours' ? 'h' : ' ep'}
                    </span>
                    <div
                      className="w-full max-w-[32px] bg-blue-400 rounded-t-sm transition-all duration-300 group-hover:bg-blue-500"
                      style={{ height: `${Math.max(2, pct)}%` }}
                    />
                    <span className="text-xs font-bold text-slate-500 truncate w-full text-center">
                      {t.period}
                    </span>
                  </div>
                );
              })
            ) : (
              <div className="w-full flex justify-center pb-4">
                <EmptyState
                  message="Nessun dato per questo anno."
                  icon={<span className="not-italic text-xl">📅</span>}
                />
              </div>
            )}
          </div>
        </div>
        )}
      </div>

      {/* Bottom Row: Genres & Platforms */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 flex-1 min-h-0">
        <GenreDistributionList
          distribution={activeGenres}
          title="I Tuoi Generi Preferiti (Top 5)"
          limit={5}
          barColorClass={effectiveGenreMode === 'completed' ? 'bg-emerald-500' : 'bg-blue-500'}
          valueColorClass={effectiveGenreMode === 'completed' ? 'text-emerald-600' : 'text-blue-600'}
          emptyMessage={
            effectiveGenreMode === 'completed'
              ? 'Nessuna serie completata al momento.'
              : 'Nessun dato sui generi nel periodo selezionato.'
          }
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
                  onClick={() => setGenreViewMode('completed')}
                  className={`px-3 py-1 rounded-full text-xs font-bold transition-colors cursor-pointer ${
                    effectiveGenreMode === 'completed'
                      ? 'bg-white text-slate-800 shadow-sm'
                      : 'text-slate-500 hover:text-slate-700'
                  }`}
                >
                  Completate
                </button>
              </div>
            ) : undefined
          }
        />

        <PlatformDistributionList
          distribution={stats.platform_distribution || []}
          title="Top Network"
          subtitle="Piattaforme di visione"
          barColorClass="bg-purple-500"
          emptyMessage="Nessuna piattaforma registrata."
        />
      </div>
    </div>
  );
};

export default SeriesHabitsStatsView;
