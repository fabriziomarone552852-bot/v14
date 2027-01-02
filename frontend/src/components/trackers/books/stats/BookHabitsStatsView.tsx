// src/components/trackers/books/stats/BookHabitsStatsView.tsx
// Tab "Abitudini" Statistiche Libri allineata 1:1 a Serie TV (Blocco 7C-TER):
// - Riga 1: "Ultimi 7 Giorni" (o "Media per Giorno") Pagine/Ascolto + "Andamento Mensile"
//   con "Obiettivo annuale" nella testata (BookHabitsMonthlyGoalInline).
// - Riga 2: "I Tuoi Generi Preferiti (Top 5)" | "Giorni consecutivi" + "Media pagine per libro" | "Top Formato".
import React, { useMemo, useState } from 'react';
import type { BookFullStatsResponse } from '@/types/bookStats';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import {
  GenreDistributionList,
  PlatformDistributionList,
} from '@/components/trackers/shared/stats';
import { formatCompactCount, formatItalianFullInt } from '@/utils/numberFormatUtils';
import { BookHabitsMonthlyGoalInline } from './BookHabitsMonthlyGoalInline';

export interface BookHabitsStatsViewProps {
  stats: BookFullStatsResponse;
}

const formatAudioMins = (rawVal: number): string => {
  const mins = Math.round(rawVal);
  if (mins <= 0) return '0m';
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return h > 0 ? (m > 0 ? `${h}h ${m}m` : `${h}h`) : `${m}m`;
};

const formatDaysUnit = (n: number): string => (n === 1 ? 'giorno' : 'giorni');

export const BookHabitsStatsView: React.FC<BookHabitsStatsViewProps> = ({ stats }) => {
  const isPeriodFiltered = Boolean(stats.is_period_filtered);
  const baseGoalYear = stats.goal?.year ?? new Date().getFullYear();
  const [selectedYear, setSelectedYear] = useState<string>(String(baseGoalYear));
  const [habitViewMode, setHabitViewMode] = useState<'pages' | 'time'>('pages');
  const [genreViewMode, setGenreViewMode] = useState<'in_list' | 'completed'>('in_list');

  const selectedYearNum = parseInt(selectedYear, 10) || baseGoalYear;
  const yearTrend = stats.time_trend?.[selectedYear];
  const fallbackYearBooks = useMemo(
    () => (yearTrend || []).reduce((acc, m) => acc + (m.books || 0), 0),
    [yearTrend]
  );
  const fallbackYearPages = useMemo(
    () => (yearTrend || []).reduce((acc, m) => acc + (m.pages || 0), 0),
    [yearTrend]
  );

  const timeToggleLabel = stats.time_is_audiobook_only ? 'Ascolto' : 'Tempo';
  const dayItems = stats.recent_7_days || [];
  const maxDayVal = Math.max(
    1,
    ...dayItems.map((d) => (habitViewMode === 'time' ? d.audio_minutes : d.pages))
  );

  const maxMonthVal = useMemo(() => {
    if (!yearTrend) return 1;
    return Math.max(
      1,
      ...yearTrend.map((m) => (habitViewMode === 'time' ? m.audio_minutes : m.pages))
    );
  }, [yearTrend, habitViewMode]);

  const effectiveGenreMode = isPeriodFiltered ? 'in_list' : genreViewMode;
  const activeGenres = useMemo(() => {
    const src =
      effectiveGenreMode === 'completed'
        ? stats.genres_completed_distribution || []
        : stats.genres_distribution || [];
    return src.map((g) => ({ genre: g.label, count: g.count, percentage: g.percentage }));
  }, [effectiveGenreMode, stats.genres_completed_distribution, stats.genres_distribution]);

  const formatDist = useMemo(
    () =>
      (stats.format_distribution || []).map((f) => ({
        platform: f.label,
        count: f.count,
        percentage: f.percentage,
      })),
    [stats.format_distribution]
  );

  const bestStreak = stats.best_streak_days ?? 0;
  const curStreak = stats.reading_streak_days ?? 0;
  const showCurrentStreakNote = !isPeriodFiltered && (bestStreak === 0 || curStreak !== bestStreak);
  const streakNoteText =
    curStreak > 0 ? `In corso: ${curStreak} ${formatDaysUnit(curStreak)}` : 'Nessuna serie in corso';

  const avgPagesBook = stats.avg_pages_per_book;
  const avgPagesRounded =
    typeof avgPagesBook === 'number' && avgPagesBook > 0 ? Math.round(avgPagesBook) : null;
  const avgPagesBookLabel =
    avgPagesRounded !== null
      ? `${formatCompactCount(avgPagesRounded)} ${avgPagesRounded === 1 ? 'pagina' : 'pagine'}`
      : '—';

  return (
    <div className="gap-6 animate-in slide-in-from-bottom-4 duration-500 flex flex-col h-full text-left">
      {/* Riga 1: Ultimi 7 Giorni / Media per Giorno + Andamento Mensile (identica a Serie TV) */}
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
                onClick={() => setHabitViewMode('pages')}
                className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold transition-colors cursor-pointer ${
                  habitViewMode === 'pages'
                    ? 'bg-white text-slate-800 shadow-xs'
                    : 'text-slate-500 hover:text-slate-700'
                }`}
              >
                Pagine
              </button>
              <button
                type="button"
                onClick={() => setHabitViewMode('time')}
                className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold transition-colors cursor-pointer ${
                  habitViewMode === 'time'
                    ? 'bg-white text-slate-800 shadow-xs'
                    : 'text-slate-500 hover:text-slate-700'
                }`}
              >
                {timeToggleLabel}
              </button>
            </div>
          </div>

          <div className="flex-1 overflow-hidden flex flex-col justify-around">
            {dayItems.map((d) => {
              const rawVal = habitViewMode === 'time' ? d.audio_minutes : d.pages;
              const pct = maxDayVal > 0 ? (rawVal / maxDayVal) * 100 : 0;
              const displayStr =
                habitViewMode === 'time'
                  ? formatAudioMins(rawVal)
                  : `${
                      rawVal >= 10_000
                        ? formatCompactCount(rawVal)
                        : Number.isInteger(rawVal)
                        ? formatCompactCount(rawVal)
                        : rawVal.toFixed(1).replace('.', ',')
                    } pag`;
              return (
                <div key={d.label} className="flex items-center gap-2">
                  <span className="w-24 text-xs font-bold text-slate-600 truncate" title={d.label}>
                    {d.label}
                  </span>
                  <div className="flex-1 h-2.5 bg-slate-100 rounded-sm overflow-hidden">
                    <div
                      className="h-full bg-indigo-500 rounded-sm transition-all duration-300"
                      style={{ width: `${pct}%`, opacity: Math.max(0.2, pct / 100) }}
                    />
                  </div>
                  <span
                    className="w-16 text-right text-[10px] font-bold text-slate-400 tabular-nums"
                    title={
                      habitViewMode === 'pages' ? `${formatItalianFullInt(rawVal)} pagine` : undefined
                    }
                  >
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
            onClick={() => setHabitViewMode((m) => (m === 'pages' ? 'time' : 'pages'))}
            title={`Clicca per alternare Pagine / ${timeToggleLabel}`}
          >
            <div className="flex justify-between items-center mb-2 border-b border-slate-100 pb-1 shrink-0 gap-2 group/goal">
              <h3 className="text-sm font-extrabold text-slate-800 select-none whitespace-nowrap">
                Andamento Mensile {selectedYear}
              </h3>

              <BookHabitsMonthlyGoalInline
                selectedYear={selectedYearNum}
                baseGoal={stats.goal}
                fallbackYearBooks={fallbackYearBooks}
                fallbackYearPages={fallbackYearPages}
              />

              <div className="flex gap-2 shrink-0" onClick={(e) => e.stopPropagation()}>
                <button
                  type="button"
                  onClick={() => setSelectedYear((y) => String((parseInt(y, 10) || baseGoalYear) - 1))}
                  className="p-1 rounded-lg hover:bg-slate-100 text-slate-600 transition-colors border border-slate-200 shadow-sm bg-white flex items-center justify-center cursor-pointer"
                  title="Anno precedente"
                >
                  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
                  </svg>
                </button>
                <button
                  type="button"
                  onClick={() => setSelectedYear((y) => String((parseInt(y, 10) || baseGoalYear) + 1))}
                  className="p-1 rounded-lg hover:bg-slate-100 text-slate-600 transition-colors border border-slate-200 shadow-sm bg-white flex items-center justify-center cursor-pointer"
                  title="Anno successivo"
                >
                  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                  </svg>
                </button>
              </div>
            </div>

            <div className="flex-1 min-h-0 flex items-end justify-between gap-1 pt-2">
              {yearTrend ? (
                yearTrend.map((t) => {
                  const val = habitViewMode === 'time' ? t.audio_minutes : t.pages;
                  const pct = maxMonthVal > 0 ? (val / maxMonthVal) * 100 : 0;
                  return (
                    <div
                      key={t.period}
                      className="flex flex-col items-center gap-1 w-full group h-full justify-end relative"
                      title={
                        habitViewMode === 'pages'
                          ? `${formatItalianFullInt(val)} pagine`
                          : formatAudioMins(val)
                      }
                    >
                      <span className="text-[10px] font-bold text-slate-400 opacity-0 group-hover:opacity-100 transition-opacity absolute -top-4 whitespace-nowrap">
                        {habitViewMode === 'time'
                          ? formatAudioMins(val)
                          : `${formatCompactCount(val)} pag`}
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

      {/* Riga 2: Generi (Top 5) | Giorni consecutivi + Media pagine per libro | Top Formato */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 flex-1 min-h-0">
        <GenreDistributionList
          distribution={activeGenres}
          title="I Tuoi Generi Preferiti (Top 5)"
          limit={5}
          barColorClass={effectiveGenreMode === 'completed' ? 'bg-emerald-500' : 'bg-blue-500'}
          valueColorClass={effectiveGenreMode === 'completed' ? 'text-emerald-600' : 'text-blue-600'}
          emptyMessage={
            effectiveGenreMode === 'completed'
              ? 'Nessun libro completato al momento.'
              : 'Nessun dato sui generi.'
          }
          headerRight={
            !isPeriodFiltered ? (
              <div className="bg-slate-100 rounded-full p-1 flex shrink-0">
                <button
                  type="button"
                  onClick={() => setGenreViewMode('in_list')}
                  className={`px-2.5 py-0.5 rounded-full text-xs font-bold transition-colors cursor-pointer ${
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
                  className={`px-2.5 py-0.5 rounded-full text-xs font-bold transition-colors cursor-pointer ${
                    effectiveGenreMode === 'completed'
                      ? 'bg-white text-slate-800 shadow-sm'
                      : 'text-slate-500 hover:text-slate-700'
                  }`}
                >
                  Completati
                </button>
              </div>
            ) : undefined
          }
        />

        <div className="flex flex-col gap-4 justify-center">
          <div className="bg-white rounded-2xl p-5 shadow-sm border border-slate-200 flex-1 flex flex-col justify-center items-center text-center">
            <span className="text-xs font-bold text-slate-400 uppercase tracking-wider mb-1">
              Giorni consecutivi
            </span>
            <span
              className="text-2xl font-black text-orange-500"
              title={
                bestStreak > 0
                  ? `${formatItalianFullInt(bestStreak)} ${formatDaysUnit(bestStreak)}`
                  : undefined
              }
            >
              {bestStreak > 0
                ? isPeriodFiltered
                  ? `${formatCompactCount(bestStreak)} ${formatDaysUnit(bestStreak)}`
                  : `Record: ${formatCompactCount(bestStreak)} ${formatDaysUnit(bestStreak)}`
                : '—'}
            </span>
            {isPeriodFiltered ? (
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider mt-1">
                {bestStreak > 0 ? 'MIGLIORE NEL PERIODO' : 'NESSUN DATO'}
              </span>
            ) : (
              showCurrentStreakNote && (
                <span className="text-xs font-bold text-slate-500 mt-1">{streakNoteText}</span>
              )
            )}
          </div>

          <div className="bg-white rounded-2xl p-5 shadow-sm border border-slate-200 flex-1 flex flex-col justify-center items-center text-center">
            <span className="text-xs font-bold text-slate-400 uppercase tracking-wider mb-1">
              Media pagine per libro
            </span>
            <span
              className="text-2xl font-black text-blue-600"
              title={
                avgPagesRounded !== null
                  ? `${formatItalianFullInt(avgPagesRounded)} pagine`
                  : undefined
              }
            >
              {avgPagesBookLabel}
            </span>
            <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider mt-1">
              {avgPagesRounded !== null ? 'SUI LIBRI FINITI CON PAGINE' : 'NESSUN DATO'}
            </span>
          </div>
        </div>

        <PlatformDistributionList
          distribution={formatDist}
          title="Top Formato"
          subtitle="Carta, eBook e Audiolibro"
          barColorClass="bg-purple-500"
          emptyMessage="Nessun formato registrato."
        />
      </div>
    </div>
  );
};

export default BookHabitsStatsView;
