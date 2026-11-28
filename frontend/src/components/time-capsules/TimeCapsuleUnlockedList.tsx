// src/components/time-capsules/TimeCapsuleUnlockedList.tsx
import React from 'react';
import { format } from 'date-fns';
import { it } from 'date-fns/locale';
import { Trash2 } from 'lucide-react';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import type { TimeCapsuleResponse } from '@/types/timeCapsule';

interface TimeCapsuleUnlockedListProps {
  sealedCount: number;
  capsules: TimeCapsuleResponse[];
  isLoading: boolean;
  isError: boolean;
  onRetry: () => void;
  onOpenCapsule: (capsule: TimeCapsuleResponse) => void;
  onDeleteCapsule: (capsule: TimeCapsuleResponse) => void;
  panelClass: string;
}

export const TimeCapsuleUnlockedList: React.FC<TimeCapsuleUnlockedListProps> = ({
  sealedCount,
  capsules,
  isLoading,
  isError,
  onRetry,
  onOpenCapsule,
  onDeleteCapsule,
  panelClass,
}) => {
  return (
    <div className={`${panelClass} p-4 flex flex-col gap-3 h-full min-h-0 overflow-hidden`}>
      {/* Contatore anonimo delle capsule ancora sigillate */}
      <div className="border-b border-slate-100 pb-3 shrink-0 flex justify-center">
        <span className="text-xs font-semibold text-indigo-600 text-center">
          {sealedCount === 0
            ? 'Nessuna capsula in viaggio'
            : sealedCount === 1
            ? '1 capsula in viaggio'
            : `${sealedCount} capsule in viaggio`}
        </span>
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto no-scrollbar">
        {isLoading ? (
          <div className="py-12 flex flex-col items-center justify-center gap-3 text-slate-400">
            <div className="w-7 h-7 border-3 border-indigo-500 border-t-transparent rounded-full animate-spin" />
            <span className="text-xs font-medium">Apertura lettere...</span>
          </div>
        ) : isError ? (
          <div className="py-10 text-center space-y-3">
            <p className="text-sm text-rose-600 font-semibold">
              Impossibile caricare le lettere.
            </p>
            <button
              type="button"
              onClick={onRetry}
              className="px-4 py-1.5 text-xs font-bold rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 cursor-pointer"
            >
              Riprova
            </button>
          </div>
        ) : capsules.length === 0 ? (
          <EmptyState
            icon={<span className="text-3xl block not-italic">🕰️</span>}
            message="Nessuna lettera arrivata dal passato."
            className="py-10"
          />
        ) : (
          <div className="flex flex-col gap-2.5">
            {capsules.map((capsule) => {
              const sealedDateStr = format(new Date(capsule.created_at), 'dd/MM/yyyy', {
                locale: it,
              });
              const unlockedDateStr = format(new Date(capsule.unlock_at), 'dd/MM/yyyy', {
                locale: it,
              });
              const displayTitle = capsule.title?.trim() || `Lettera del ${sealedDateStr}`;
              const isUnread = !capsule.read_at;

              return (
                <article
                  key={capsule.id}
                  onClick={() => onOpenCapsule(capsule)}
                  className={`group rounded-2xl border hover:bg-white hover:border-indigo-300 hover:shadow-xs p-3.5 flex flex-col gap-2 transition-all cursor-pointer ${
                    isUnread
                      ? 'border-indigo-200 bg-indigo-50/40'
                      : 'border-slate-200/90 bg-slate-50/50'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-1.5 min-w-0">
                      {isUnread && (
                        <span
                          className="w-2 h-2 rounded-full bg-indigo-600 shrink-0"
                          aria-label="Non letta"
                        />
                      )}
                      <h3 className="text-xs font-bold text-slate-900 group-hover:text-indigo-600 transition-colors line-clamp-1">
                        {displayTitle}
                      </h3>
                    </div>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onDeleteCapsule(capsule);
                      }}
                      title="Elimina lettera"
                      aria-label="Elimina lettera"
                      className="p-1 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors shrink-0 cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>

                  <p className="text-xs text-slate-600 line-clamp-2 leading-relaxed whitespace-pre-line">
                    {capsule.content}
                  </p>

                  <div className="pt-2 border-t border-slate-200/70 flex items-center justify-between text-[10px] text-slate-500">
                    <span>Scritta {sealedDateStr}</span>
                    <span className="font-semibold text-emerald-700">
                      Aperta {unlockedDateStr}
                    </span>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};
