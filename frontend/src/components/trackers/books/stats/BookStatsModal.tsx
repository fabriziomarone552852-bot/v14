// src/components/trackers/books/stats/BookStatsModal.tsx
import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { userGoalsApi } from '@/api/userGoalsApi';
import { useAuth } from '@/context/AuthContext';
import { useBookFullStats } from '@/hooks/queries/useBookQueries';
import { useStatsPeriodState } from '@/hooks/trackers/useStatsPeriodState';
import {
  MediaStatsModalShell,
  StatHighlightCard,
  GenreDistributionList,
  PlatformDistributionList,
  CriticRatingDistributionChart,
  GenreRatingsGrid,
  TopMediaRankingList,
  MonthlyTrendChart,
  DayOfWeekHabitsChart,
  ExplorationVsNostalgiaCard,
  MostRewatchedList,
} from '@/components/trackers/shared/stats';
import type { MonthlyTrendDataPoint } from '@/components/trackers/shared/stats/MonthlyTrendChart';
import { BookCalendarStatsView } from './BookCalendarStatsView';

interface BookStatsModalProps {
  onClose: () => void;
}

const TABS = [
  { id: 'generale', label: 'Generale' },
  { id: 'voti', label: 'Voti' },
  { id: 'abitudini', label: 'Abitudini' },
  { id: 'riletture', label: 'Riletture' },
  { id: 'calendario', label: 'Calendario' },
] as const;

type BookStatsTab = (typeof TABS)[number]['id'];

const MONTH_SHORT = ['Gen', 'Feb', 'Mar', 'Apr', 'Mag', 'Giu', 'Lug', 'Ago', 'Set', 'Ott', 'Nov', 'Dic'];

export const BookStatsModal: React.FC<BookStatsModalProps> = ({ onClose }) => {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<BookStatsTab>('generale');
  const { periodRange, setPeriodRange, isPeriodFiltered } = useStatsPeriodState(true);
  const { data: stats, isLoading, isError } = useBookFullStats(
    isPeriodFiltered ? periodRange : undefined
  );

  const currentYear = new Date().getFullYear();
  const { data: yearlyGoal } = useQuery({
    queryKey: ['yearly-goal', 'books', currentYear, user?.id],
    queryFn: () => userGoalsApi.getYearlyGoal('books', currentYear),
    enabled: Boolean(user?.id),
  });
  const goalMutation = useMutation({
    mutationFn: (newGoal: number) => userGoalsApi.setYearlyGoal('books', currentYear, newGoal),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['yearly-goal', 'books', currentYear] });
    },
  });

  // Converte monthly_trend nel formato atteso da MonthlyTrendChart (identico a Film/Serie TV)
  const timeTrendByYear = useMemo<Record<string, MonthlyTrendDataPoint[]>>(() => {
    const byYear: Record<string, MonthlyTrendDataPoint[]> = {};
    const ensureYear = (y: string) => {
      if (!byYear[y]) {
        byYear[y] = MONTH_SHORT.map((m) => ({ period: m, hours: 0, count: 0 }));
      }
      return byYear[y];
    };
    ensureYear(String(currentYear));
    for (const item of stats?.monthly_trend || []) {
      const [y, mStr] = item.month.split('-');
      const mIdx = Number(mStr) - 1;
      if (!y || mIdx < 0 || mIdx > 11) continue;
      const arr = ensureYear(y);
      arr[mIdx] = {
        period: MONTH_SHORT[mIdx],
        hours: Math.round((item.pages / 40) * 10) / 10, // stima ~40 pag/ora
        count: item.count,
      };
    }
    return byYear;
  }, [stats?.monthly_trend, currentYear]);

  const booksReadCurrentYear = useMemo(() => {
    return (timeTrendByYear[String(currentYear)] || []).reduce(
      (acc, p) => acc + (p.count || 0),
      0
    );
  }, [timeTrendByYear, currentYear]);

  return (
    <MediaStatsModalShell
      title="Statistiche Libri"
      onClose={onClose}
      isLoading={isLoading}
      isError={isError || !stats}
      loadingMessage="Elaborazione statistiche libri in corso..."
      errorMessage="Errore durante il caricamento delle statistiche libri."
      tabs={TABS}
      activeTab={activeTab}
      onTabChange={(id) => setActiveTab(id as BookStatsTab)}
      periodRange={periodRange}
      onPeriodChange={setPeriodRange}
    >
      {stats && activeTab === 'generale' && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <StatHighlightCard
              label="Libri Letti"
              value={stats.total_books_read}
              subtitle={`${stats.completion_rate.percentage}% del catalogo`}
              valueColorClass="text-emerald-600"
            />
            <StatHighlightCard
              label="Pagine Lette"
              value={stats.total_pages_read.toLocaleString('it-IT')}
              subtitle={`Media ${stats.avg_pages_per_book} pag/libro`}
              valueColorClass="text-blue-600"
            />
            <StatHighlightCard
              label="Ritmo Lettura"
              value={`${stats.avg_pages_per_day}`}
              subtitle="pagine al giorno"
              valueColorClass="text-indigo-600"
            />
            <StatHighlightCard
              label="Streak Lettura"
              value={`${stats.reading_streak_days} gg`}
              subtitle={`Record: ${stats.best_streak_days} giorni`}
              valueColorClass="text-amber-600"
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <GenreDistributionList
              distribution={stats.genres_distribution}
              title="I Tuoi Generi Preferiti (Top 5)"
              emptyMessage="Nessun dato sufficiente sui generi letti."
            />
            <PlatformDistributionList
              distribution={stats.format_distribution}
              title="📚 Formati di Lettura"
              subtitle="Brossura, Rigida, eBook, Audio"
              barColorClass="bg-indigo-500"
              emptyMessage="Imposta il formato sui tuoi libri per visualizzare la ripartizione."
            />
          </div>
        </div>
      )}

      {stats && activeTab === 'voti' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <CriticRatingDistributionChart
              distribution={stats.ratings.distribution}
              title="Il Profilo del Critico"
              subtitle={
                stats.ratings.average
                  ? `Media ${stats.ratings.average} ★ su ${stats.ratings.total_rated} voti`
                  : 'Nessuna valutazione'
              }
              showStarIcon
            />
            <TopMediaRankingList
              items={stats.ratings.top_books.map((b) => ({
                title: b.title,
                rating: b.rating,
              }))}
              title="Hall of Fame (Top 10)"
              emptyMessage="Nessun libro valutato nel periodo."
            />
          </div>

          <GenreRatingsGrid
            ratingsByGenre={stats.ratings.avg_by_genre.map((g) => ({
              genre: g.genre,
              average_rating: g.avg_rating,
            }))}
            title="Voto Medio per Genere"
            emptyMessage="Nessun dato sufficiente per calcolare la media per genere."
          />
        </div>
      )}

      {stats && activeTab === 'abitudini' && (
        <div className="space-y-5">
          <MonthlyTrendChart
            timeTrend={timeTrendByYear}
            currentYear={String(currentYear)}
            goal={yearlyGoal?.goal_value ?? 12}
            currentCount={booksReadCurrentYear}
            onSaveGoal={(newGoal) => goalMutation.mutate(newGoal)}
            mediaUnitLabel="libri"
            title="Andamento Mensile"
          />

          <DayOfWeekHabitsChart
            byDay={stats.habits.by_day_of_week}
            title="Giorni Preferiti di Lettura"
            subtitle="Sessioni registrate per giorno della settimana"
          />
        </div>
      )}

      {stats && activeTab === 'riletture' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <ExplorationVsNostalgiaCard
            title="Esplorazione vs Nostalgia"
            firstWatchHours={Math.max(0, stats.total_books_read - stats.reread.total_rereads)}
            rewatchHours={stats.reread.total_rereads}
            emptyMessage="Completa qualche libro per confrontare nuove letture e riletture."
          />
          <MostRewatchedList
            items={stats.reread.most_reread.map((item) => ({
              title: item.title,
              rewatch_count: item.watch_count,
            }))}
            title="I Più Riletti"
            subtitle="I libri che hai letto più volte"
            countUnitSingular="lettura"
            countUnitPlural="letture"
            emptyMessage="Non hai ancora registrato nessuna rilettura."
          />
        </div>
      )}

      {stats && activeTab === 'calendario' && (
        <BookCalendarStatsView days={stats.calendar.days} />
      )}
    </MediaStatsModalShell>
  );
};

export default BookStatsModal;
