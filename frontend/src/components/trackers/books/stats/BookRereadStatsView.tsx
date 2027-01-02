// src/components/trackers/books/stats/BookRereadStatsView.tsx
// Tab "Rilettura" Statistiche Libri: nuove letture vs riletture e libri più riletti (riuso componenti shared).
import React, { useMemo } from 'react';
import type { BookFullStatsResponse } from '@/types/bookStats';
import { MostRewatchedList, StatHighlightCard } from '@/components/trackers/shared/stats';
import { EmptyState } from '@/components/shared/utils/EmptyState';

export interface BookRereadStatsViewProps {
  stats: BookFullStatsResponse;
}

export const BookRereadStatsView: React.FC<BookRereadStatsViewProps> = ({ stats }) => {
  const newReads = stats.reread?.total_new_reads ?? stats.new_reads_count ?? 0;
  const rereads = stats.reread?.total_rereads ?? stats.rereads_count ?? 0;
  const total = newReads + rereads;
  const newPct = total > 0 ? (newReads / total) * 100 : 0;

  const mostRereadItems = useMemo(
    () =>
      (stats.reread?.most_reread || []).map((item) => ({
        title: item.title,
        rewatch_count: item.reads_count,
        rating: item.average_stars,
      })),
    [stats.reread?.most_reread]
  );

  return (
    <div className="space-y-6 animate-in slide-in-from-bottom-4 duration-500 flex flex-col text-left">
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 shrink-0">
        <StatHighlightCard
          label="Nuove Letture"
          value={total > 0 ? newReads : '—'}
          subtitle="PRIME LETTURE COMPLETATE"
          valueColorClass="text-blue-600"
        />
        <StatHighlightCard
          label="Riletture"
          value={total > 0 ? rereads : '—'}
          subtitle="VOLTE IN CUI HAI RILETTO UN LIBRO"
          valueColorClass="text-purple-600"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 flex-1 min-h-0">
        <div className="lg:col-span-2">
          <MostRewatchedList
            items={mostRereadItems}
            title="Libri Più Riletti"
            subtitle="I libri a cui torni più spesso"
            countUnitSingular="lettura"
            countUnitPlural="letture"
            rankingStyle="medal"
            emptyMessage="Nessuna rilettura registrata."
          />
        </div>

        {/* Stesso stile grafico di ExplorationVsNostalgiaCard adattato a Nuove letture / Riletture */}
        <div className="bg-white rounded-2xl p-6 shadow-sm border border-slate-200 flex flex-col justify-center items-center overflow-hidden">
          <div className="border-b border-slate-100 pb-2 mb-6 w-full text-left shrink-0">
            <h3 className="text-lg font-extrabold text-slate-800">Nuove vs Riletture</h3>
          </div>
          <div className="flex-1 flex flex-col items-center justify-center w-full min-h-[200px]">
            {total > 0 ? (
              <>
                <div
                  className="w-44 h-44 rounded-full relative shadow-inner overflow-hidden mb-5"
                  style={{
                    background: `conic-gradient(#3b82f6 ${newPct}%, #a855f7 0)`,
                  }}
                >
                  <div className="absolute inset-4 bg-white rounded-full shadow-sm flex items-center justify-center">
                    <span className="text-2xl not-italic">📚</span>
                  </div>
                </div>
                <div className="w-full space-y-2.5 shrink-0">
                  <div className="flex justify-between items-center bg-blue-50 p-3 rounded-lg">
                    <div className="flex items-center gap-2">
                      <div className="w-3 h-3 rounded-full bg-blue-500" />
                      <span className="text-sm font-bold text-slate-700">Nuove letture</span>
                    </div>
                    <span className="font-black text-blue-600">{newReads}</span>
                  </div>
                  <div className="flex justify-between items-center bg-purple-50 p-3 rounded-lg">
                    <div className="flex items-center gap-2">
                      <div className="w-3 h-3 rounded-full bg-purple-500" />
                      <span className="text-sm font-bold text-slate-700">Riletture</span>
                    </div>
                    <span className="font-black text-purple-600">{rereads}</span>
                  </div>
                </div>
              </>
            ) : (
              <EmptyState
                message="Nessuna lettura completata."
                icon={<span className="text-3xl not-italic">📚</span>}
              />
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default BookRereadStatsView;
