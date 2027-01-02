// src/components/trackers/books/stats/BookGeneralStatsView.tsx
// Tab "Generale" Statistiche Libri: usa SOLO i numeri del server (Blocco 5) e i componenti shared dei Film.
import React, { useMemo } from 'react';
import type { BookFullStatsResponse } from '@/types/bookStats';
import {
  GenreDistributionList,
  MonthlyTrendChart,
  PlatformDistributionList,
  StatHighlightCard,
  type MonthlyTrendDataPoint,
} from '@/components/trackers/shared/stats';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { BookStatsInfoHint } from './BookStatsInfoHint';

export interface BookGeneralStatsViewProps {
  stats: BookFullStatsResponse;
  onOpenGoalModal: () => void;
}

const MONTH_NAMES_ITA = ['Gen', 'Feb', 'Mar', 'Apr', 'Mag', 'Giu', 'Lug', 'Ago', 'Set', 'Ott', 'Nov', 'Dic'];

function formatAudioSummary(totalMinutes: number): string {
  if (!totalMinutes || totalMinutes <= 0) return '—';
  const days = Math.floor(totalMinutes / 1440);
  const hours = Math.floor((totalMinutes % 1440) / 60);
  const mins = totalMinutes % 60;
  if (days > 0) return `${days}G ${hours}H`;
  if (hours > 0) return mins > 0 ? `${hours}H ${mins}M` : `${hours}H`;
  return `${mins} MIN`;
}

export const BookGeneralStatsView: React.FC<BookGeneralStatsViewProps> = ({
  stats,
  onOpenGoalModal,
}) => {
  const isPeriodFiltered = Boolean(stats.is_period_filtered);
  const currentYear = String(stats.goal?.year ?? new Date().getFullYear());

  // Converte stats.monthly_trend ("YYYY-MM") nel formato MonthlyTrendChart senza calcoli client
  const timeTrend = useMemo<Record<string, MonthlyTrendDataPoint[]>>(() => {
    const byYear: Record<string, MonthlyTrendDataPoint[]> = {};
    const ensureYear = (yr: string) => {
      if (!byYear[yr]) {
        byYear[yr] = MONTH_NAMES_ITA.map((m) => ({ period: m, count: 0, hours: 0 }));
      }
      return byYear[yr];
    };
    ensureYear(currentYear);
    for (const row of stats.monthly_trend || []) {
      const [yr, mm] = (row.period || '').split('-');
      const idx = Number(mm) - 1;
      if (!yr || idx < 0 || idx > 11) continue;
      const arr = ensureYear(yr);
      arr[idx] = {
        period: MONTH_NAMES_ITA[idx],
        count: row.books,
        hours: Math.round((row.audio_minutes || 0) / 60),
      };
    }
    return byYear;
  }, [stats.monthly_trend, currentYear]);

  const completionPct =
    typeof stats.completion_rate?.percentage === 'number' ? stats.completion_rate.percentage : 0;
  const readCount = typeof stats.completion_rate?.read === 'number' ? stats.completion_rate.read : 0;
  const toReadCount =
    typeof stats.completion_rate?.to_read === 'number' ? stats.completion_rate.to_read : 0;

  const pagesNoteParts: string[] = [];
  if (stats.books_without_page_total_count > 0) {
    pagesNoteParts.push(
      `${stats.books_without_page_total_count} ${
        stats.books_without_page_total_count === 1 ? 'libro senza' : 'libri senza'
      } totale pagine (contate solo le pagine note).`
    );
  }
  if (stats.books_without_month_count > 0) {
    pagesNoteParts.push(
      `${stats.books_without_month_count} ${
        stats.books_without_month_count === 1 ? 'libro' : 'libri'
      } con solo anno o data sconosciuta non compaiono nei mesi.`
    );
  }

  const formatDist = useMemo(
    () =>
      (stats.format_distribution || []).map((f) => ({
        platform: f.label,
        count: f.count,
        percentage: f.percentage,
      })),
    [stats.format_distribution]
  );

  const langDist = useMemo(
    () =>
      (stats.language_distribution || []).map((l) => ({
        platform: l.label,
        count: l.count,
        percentage: l.percentage,
      })),
    [stats.language_distribution]
  );

  const genreDist = useMemo(
    () =>
      (stats.genres_distribution || []).map((g) => ({
        genre: g.label,
        count: g.count,
        percentage: g.percentage,
      })),
    [stats.genres_distribution]
  );

  const goalSummaryLabel =
    stats.goal?.mode === 'pages'
      ? `${stats.goal.pages_current}/${stats.goal.pages_target ?? '—'} pag.`
      : stats.goal?.mode === 'both'
      ? `${stats.goal.books_current}/${stats.goal.books_target ?? '—'} libri · ${stats.goal.pages_current}/${stats.goal.pages_target ?? '—'} pag.`
      : stats.goal?.books_target
      ? `${stats.goal.books_current}/${stats.goal.books_target} libri`
      : 'Non impostato';

  return (
    <div className="space-y-6 animate-in slide-in-from-bottom-4 duration-500 flex flex-col text-left">
      {/* 1. 4 Highlight Cards in cima (come Statistiche Film) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 shrink-0">
        <StatHighlightCard
          label="Libri Letti"
          value={stats.total_books_read > 0 ? stats.total_books_read : '—'}
          subtitle={
            stats.total_books_read > 0
              ? `${stats.new_reads_count} NUOVI · ${stats.rereads_count} RILETTURE`
              : 'NESSUNA LETTURA FINITA'
          }
          valueColorClass="text-blue-600"
        />

        <div className="relative">
          <StatHighlightCard
            label="Pagine Lette"
            value={stats.total_pages_read > 0 ? stats.total_pages_read.toLocaleString('it-IT') : '—'}
            subtitle={
              stats.avg_pages_per_book
                ? `MEDIA ${Math.round(stats.avg_pages_per_book)} PAG/LIBRO`
                : 'SOLO CARTA ED EBOOK'
            }
            valueColorClass="text-indigo-600"
          />
          {pagesNoteParts.length > 0 && (
            <div className="absolute top-3 right-3">
              <BookStatsInfoHint text={pagesNoteParts.join(' ')} label="Note su pagine e date" />
            </div>
          )}
        </div>

        <StatHighlightCard
          label="Tempo di Ascolto"
          value={formatAudioSummary(stats.total_audio_minutes)}
          subtitle="AUDIOLIBRI (SEPARATO DALLE PAGINE)"
          valueColorClass="text-purple-600"
        />

        {!isPeriodFiltered ? (
          <StatHighlightCard
            label="Completamento"
            value={stats.completion_rate?.total_tracked ? `${completionPct}%` : '—'}
            subtitle={`${readCount} LETTI · ${toReadCount} DA LEGGERE`}
            valueColorClass="text-green-500"
          />
        ) : (
          <StatHighlightCard
            label="Opere Distinte"
            value={stats.distinct_works_read > 0 ? stats.distinct_works_read : '—'}
            subtitle="NEL PERIODO SELEZIONATO"
            valueColorClass="text-green-500"
          />
        )}
      </div>

      {/* 2. Andamento Mensile + Obiettivo */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 h-60 relative">
          <MonthlyTrendChart
            timeTrend={timeTrend}
            currentYear={currentYear}
            goal={stats.goal?.books_target ?? 0}
            currentCount={stats.goal?.books_current ?? 0}
            mediaUnitLabel="libri"
            title="Andamento Mensile"
          />
          {stats.books_without_month_count > 0 && (
            <div className="absolute top-4 right-20">
              <BookStatsInfoHint
                text={`${stats.books_without_month_count} ${
                  stats.books_without_month_count === 1 ? 'libro ha' : 'libri hanno'
                } solo l'anno o data sconosciuta e non compaiono nei mesi.`}
                label="Libri fuori dal grafico mensile"
              />
            </div>
          )}
        </div>

        {/* Scheda Obiettivo Annuale (libri / pagine / entrambi) */}
        <div className="bg-white rounded-2xl p-5 shadow-sm border border-slate-200 flex flex-col justify-between h-60">
          <div className="flex items-center justify-between border-b border-slate-100 pb-2">
            <h3 className="text-sm font-extrabold text-slate-800">Obiettivo {currentYear}</h3>
            <button
              type="button"
              onClick={onOpenGoalModal}
              className="text-xs font-bold text-blue-600 hover:text-blue-800 cursor-pointer"
            >
              Modifica
            </button>
          </div>
          {stats.goal?.is_configured ? (
            <div className="space-y-3 my-auto">
              {(stats.goal.mode === 'books' || stats.goal.mode === 'both') &&
                stats.goal.books_target != null && (
                  <div>
                    <div className="flex justify-between text-xs font-bold text-slate-600 mb-1">
                      <span>Libri</span>
                      <span className="text-blue-600">
                        {stats.goal.books_current}/{stats.goal.books_target}
                      </span>
                    </div>
                    <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                      <div
                        className="h-full bg-blue-500 rounded-full"
                        style={{ width: `${Math.min(100, stats.goal.books_percentage ?? 0)}%` }}
                      />
                    </div>
                  </div>
                )}
              {(stats.goal.mode === 'pages' || stats.goal.mode === 'both') &&
                stats.goal.pages_target != null && (
                  <div>
                    <div className="flex justify-between text-xs font-bold text-slate-600 mb-1">
                      <span>Pagine</span>
                      <span className="text-indigo-600">
                        {stats.goal.pages_current.toLocaleString('it-IT')}/
                        {stats.goal.pages_target.toLocaleString('it-IT')}
                      </span>
                    </div>
                    <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                      <div
                        className="h-full bg-indigo-500 rounded-full"
                        style={{ width: `${Math.min(100, stats.goal.pages_percentage ?? 0)}%` }}
                      />
                    </div>
                  </div>
                )}
              <p className="text-[11px] font-semibold text-slate-400">{goalSummaryLabel}</p>
            </div>
          ) : (
            <div className="my-auto text-center space-y-2">
              <p className="text-xs font-semibold text-slate-500">Nessun obiettivo impostato.</p>
              <button
                type="button"
                onClick={onOpenGoalModal}
                className="px-3.5 py-1.5 rounded-xl bg-blue-600 text-white text-xs font-bold hover:bg-blue-700 cursor-pointer"
              >
                Imposta obiettivo
              </button>
            </div>
          )}
        </div>
      </div>

      {/* 3. Generi & Autori */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <GenreDistributionList
          distribution={genreDist}
          title="Generi Preferiti (Top 5)"
          limit={5}
          barColorClass="bg-blue-500"
          valueColorClass="text-blue-600"
          emptyMessage="Nessun genere registrato."
          headerRight={
            stats.genres_multi_count_note ? (
              <BookStatsInfoHint text={stats.genres_multi_count_note} label="Nota conteggio generi" />
            ) : undefined
          }
        />

        <div className="bg-white rounded-2xl p-5 shadow-sm border border-slate-200 flex flex-col">
          <div className="flex items-center justify-between border-b border-slate-100 pb-2 mb-3">
            <h3 className="text-base font-extrabold text-slate-800">Autori Più Letti</h3>
            {stats.authors_multi_count_note && (
              <BookStatsInfoHint text={stats.authors_multi_count_note} label="Nota conteggio autori" />
            )}
          </div>
          {stats.top_authors && stats.top_authors.length > 0 ? (
            <div className="space-y-2">
              {stats.top_authors.slice(0, 6).map((a, idx) => (
                <div
                  key={`${a.author}-${idx}`}
                  className="flex items-center justify-between px-3 py-2 rounded-xl bg-slate-50"
                >
                  <span className="text-xs font-bold text-slate-800 truncate">{a.author}</span>
                  <span className="text-xs font-extrabold text-blue-600 shrink-0 ml-2">
                    {a.count} {a.count === 1 ? 'libro' : 'libri'}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="py-6">
              <EmptyState message="Nessun autore ancora registrato." />
            </div>
          )}
        </div>
      </div>

      {/* 4. Formati & Lingue */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <PlatformDistributionList
          distribution={formatDist}
          title="Formati di Lettura"
          subtitle="Carta, eBook e Audiolibro"
          barColorClass="bg-indigo-500"
          emptyMessage="Nessun formato registrato."
        />
        <PlatformDistributionList
          distribution={langDist}
          title="Lingue Lette"
          subtitle="Ripartizione per lingua edizione"
          barColorClass="bg-emerald-500"
          emptyMessage="Nessuna lingua registrata."
        />
      </div>
    </div>
  );
};

export default BookGeneralStatsView;
