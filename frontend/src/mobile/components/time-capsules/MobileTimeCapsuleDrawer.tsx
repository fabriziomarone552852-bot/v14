// src/mobile/components/time-capsules/MobileTimeCapsuleDrawer.tsx
import React, { useEffect } from 'react';
import { createPortal } from 'react-dom';
import { format } from 'date-fns';
import { it } from 'date-fns/locale';
import { Mail, Trash2 } from 'lucide-react';
import { CloseIcon } from '@/components/shared/utils/Icons';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { useBackHandler } from '@/utils/backButtonManager';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import type { TimeCapsuleResponse } from '@/types/timeCapsule';

export interface MobileTimeCapsuleDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  sealedCount: number;
  capsules: TimeCapsuleResponse[];
  isLoading: boolean;
  isError: boolean;
  onRetry: () => void;
  onOpenCapsule: (capsule: TimeCapsuleResponse) => void;
  onDeleteCapsule: (capsule: TimeCapsuleResponse) => void;
}

const getSealedCountLabel = (sealedCount: number): string => {
  if (sealedCount === 0) return 'Nessuna capsula in viaggio';
  if (sealedCount === 1) return '1 capsula in viaggio';
  return `${sealedCount} capsule in viaggio`;
};

/**
 * Cassetto dal basso (Bottom Sheet) per la vista Mobile di Futuro Me:
 * mostra in alto il contatore delle capsule sigillate in viaggio e sotto le lettere consegnate.
 */
export const MobileTimeCapsuleDrawer: React.FC<MobileTimeCapsuleDrawerProps> = ({
  isOpen,
  onClose,
  sealedCount,
  capsules,
  isLoading,
  isError,
  onRetry,
  onOpenCapsule,
  onDeleteCapsule,
}) => {
  useBackHandler(isOpen, onClose, 10);
  const { handleScroll, scrollbarClass } = useFadeScrollbar();

  useEffect(() => {
    if (!isOpen) return undefined;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const content = (
    <div className="fixed inset-0 z-[10050] flex flex-col justify-end">
      {/* Backdrop oscurato */}
      <div
        className="fixed inset-0 bg-black/60 backdrop-blur-xs transition-opacity duration-300 animate-fadeIn"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Pannello Bottom Sheet */}
      <div className="relative w-full max-w-lg mx-auto bg-white rounded-t-3xl shadow-2xl border-t border-gray-200 flex flex-col h-[82dvh] safe-sheet-max-h z-10 animate-slideUp overflow-hidden px-safe-x">
        {/* Pull bar touch */}
        <div className="pt-2.5 pb-1 flex justify-center bg-gray-50/95 shrink-0">
          <button
            type="button"
            onClick={onClose}
            aria-label="Chiudi cassetto lettere"
            className="w-12 h-1.5 bg-gray-300 rounded-full cursor-pointer"
          />
        </div>

        {/* Intestazione con stato capsule in viaggio */}
        <div className="px-4 py-3 border-b border-gray-100 flex items-center justify-between gap-3 bg-gray-50/95 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
              <Mail className="w-4 h-4" />
            </div>
            <span className="text-sm font-extrabold text-indigo-700 truncate">
              {getSealedCountLabel(sealedCount)}
            </span>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Chiudi"
            className="w-8 h-8 rounded-full bg-gray-100 hover:bg-gray-200 active:scale-95 text-gray-500 hover:text-gray-800 flex items-center justify-center transition-all cursor-pointer shrink-0"
          >
            <CloseIcon className="w-4 h-4" />
          </button>
        </div>

        {/* Elenco lettere consegnate */}
        <div
          onScroll={handleScroll}
          className={`flex-1 min-h-0 overflow-y-auto pt-4 px-4 pb-[calc(var(--vita-safe-bottom)+16px)] ${scrollbarClass}`}
        >
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-3">
            Lettere consegnate ({capsules.length})
          </p>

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
                    className={`group rounded-2xl border p-3.5 flex flex-col gap-2 transition-all cursor-pointer active:scale-[0.99] ${
                      isUnread
                        ? 'border-indigo-200 bg-indigo-50/40 hover:bg-white'
                        : 'border-slate-200/90 bg-slate-50/60 hover:bg-white'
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
                        <h3 className="text-xs font-bold text-slate-900 line-clamp-1">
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
                        className="p-1.5 -m-1 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors shrink-0 cursor-pointer"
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
    </div>
  );

  return createPortal(content, document.body);
};

export default MobileTimeCapsuleDrawer;
