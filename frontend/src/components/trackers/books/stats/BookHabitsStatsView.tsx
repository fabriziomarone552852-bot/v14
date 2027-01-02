// src/components/trackers/books/stats/BookHabitsStatsView.tsx
// Tab "Abitudini" Statistiche Libri: streak attuale/record, media giornaliera (con ⓘ),
// giorni della settimana, fasce orarie solo con ora nota, libro più lungo.
import React, { useMemo } from 'react';
import type { BookFullStatsResponse } from '@/types/bookStats';
import {
  DayOfWeekHabitsChart,
  HourlyHabitsChart,
  StatHighlightCard,
} from '@/components/trackers/shared/stats';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { BookStatsInfoHint } from './BookStatsInfoHint';

export interface BookHabitsStatsViewProps {
  stats: BookFullStatsResponse;
}

export const BookHabitsStatsView: React.FC<BookHabitsStatsViewProps> = ({ stats }) => {
  const dailyAvg = stats.daily_pages_average;
  const hasDailyAvg = Boolean(dailyAvg?.has_sufficient_data && dailyAvg.avg_pages_per_day != null);

  const dailyAvgInfo = hasDailyAvg
    ? `Calcolata su ${dailyAvg.included_pages.toLocaleString('it-IT')} pagine divise per ${
        dailyAvg.distinct_active_days
      } ${dailyAvg.distinct_active_days === 1 ? 'giorno distinto' : 'giorni distinti'} di lettura (audiolibri esclusi).`
    : 'Servono sessioni di lettura o libri con data di inizio e fine precise (audiolibri esclusi).';

  const byDayPages = useMemo<Record<string, number>>(() => {
    const out: Record<string, number> = {};
    for (const [dayKey, val] of Object.entries(stats.habits?.by_weekday || {})) {
      out[dayKey] = val?.pages ?? 0;
    }
    return out;
  }, [stats.habits?.by_weekday]);

  const knownHourSessions = stats.habits?.sessions_with_known_hour_count ?? 0;
  const unknownHourSessions = stats.habits?.sessions_without_known_hour_count ?? 0;
  const longest = stats.highlights?.longest_book ?? null;

  return (
    <div className="space-y-6 animate-in slide-in-from-bottom-4 duration-500 flex flex-col text-left">
      {/* 1. Highlight Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 shrink-0">
        <StatHighlightCard
          label="Giorni Consecutivi"
          value={
            stats.reading_streak_days > 0 || stats.best_streak_days > 0
              ? `${stats.reading_streak_days} GG`
              : '—'
          }
          subtitle={
            stats.best_streak_days > 0
              ? `RECORD: ${stats.best_streak_days} GG`
              : 'NESSUNA SESSIONE REGISTRATA'
          }
          valueColorClass="text-orange-500"
        />

        <div className="relative">
          <StatHighlightCard
            label="Media Pagine / Giorno"
            value={hasDailyAvg ? `${dailyAvg.avg_pages_per_day!.toFixed(1)}` : '—'}
            subtitle={
              hasDailyAvg
                ? `${dailyAvg.included_pages} PAG / ${dailyAvg.distinct_active_days} GG`
                : 'DATI INSUFFICIENTI'
            }
            valueColorClass="text-blue-600"
          />
          <div className="absolute top-3 right-3">
            <BookStatsInfoHint text={dailyAvgInfo} label="Come si calcola la media giornaliera" />
          </div>
        </div>

        <StatHighlightCard
          label="Libro Più Lungo"
          value={longest ? longest.title : '—'}
          subtitle={longest?.pages ? `${longest.pages} PAGINE` : 'NESSUN DATO'}
          valueColorClass="text-indigo-600"
          valueSizeClass="text-lg"
        />
      </div>

      {/* 2. Giorni della Settimana & Fasce Orarie (solo se esistono ore note) */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="h-64">
          <DayOfWeekHabitsChart
            byDay={byDayPages}
            title="Giorni della Settimana"
            subtitle="Pagine lette per giorno"
            barColorClass="bg-blue-500"
            barHoverColorClass="group-hover:bg-blue-600"
          />
        </div>

        <div className="h-64 relative">
          {knownHourSessions > 0 ? (
            <>
              <HourlyHabitsChart
                byHour={stats.habits?.by_hour || {}}
                title="Fasce Orarie"
                subtitle={`Sessioni con ora nota (${knownHourSessions})`}
                barColorClass="bg-indigo-500"
                barHoverColorClass="group-hover:bg-indigo-600"
              />
              {unknownHourSessions > 0 && (
                <div className="absolute top-4 right-4">
                  <BookStatsInfoHint
                    text={`${unknownHourSessions} sessioni hanno solo la data senza ora e sono escluse dalle fasce orarie.`}
                    label="Sessioni senza ora"
                  />
                </div>
              )}
            </>
          ) : (
            <div className="bg-white rounded-2xl p-5 shadow-sm border border-slate-200 flex flex-col h-full">
              <div className="mb-3 border-b border-slate-100 pb-2">
                <h3 className="text-base font-extrabold text-slate-800">Fasce Orarie</h3>
                <span className="text-xs text-slate-400 font-semibold">
                  Solo sessioni con ora nota
                </span>
              </div>
              <div className="flex-1 flex items-center justify-center">
                <EmptyState
                  message="Nessuna sessione con orario registrato."
                  icon={<span className="text-2xl not-italic">🕒</span>}
                />
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default BookHabitsStatsView;
