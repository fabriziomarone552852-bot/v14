// src/components/time-capsules/TimeCapsuleReadModal.tsx
import React, { useEffect } from 'react';
import { format } from 'date-fns';
import { it } from 'date-fns/locale';
import { MailOpen, Trash2, X } from 'lucide-react';
import { useBackHandler } from '@/utils/backButtonManager';
import type { TimeCapsuleResponse } from '@/types/timeCapsule';

interface TimeCapsuleReadModalProps {
  capsule: TimeCapsuleResponse | null;
  onClose: () => void;
  onDelete: (capsule: TimeCapsuleResponse) => void;
  zIndexClass?: string;
}

export const TimeCapsuleReadModal: React.FC<TimeCapsuleReadModalProps> = ({
  capsule,
  onClose,
  onDelete,
  zIndexClass = 'z-120',
}) => {
  useBackHandler(Boolean(capsule), onClose, 30);

  useEffect(() => {
    if (!capsule) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [capsule, onClose]);

  if (!capsule) return null;

  const sealedStr = format(new Date(capsule.created_at), "d MMMM yyyy 'alle' HH:mm", {
    locale: it,
  });
  const unlockedStr = format(new Date(capsule.unlock_at), "d MMMM yyyy 'alle' HH:mm", {
    locale: it,
  });
  const displayTitle =
    capsule.title?.trim() ||
    `Lettera sigillata il ${format(new Date(capsule.created_at), 'dd/MM/yyyy')}`;

  return (
    <div className={`fixed inset-0 ${zIndexClass} flex items-center justify-center p-4`}>
      <div
        className="fixed inset-0 bg-slate-900/60 backdrop-blur-xs animate-fadeIn"
        onClick={onClose}
        aria-hidden="true"
      />

      <div className="relative z-10 w-full max-w-2xl bg-white rounded-3xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col max-h-[85vh] animate-fadeIn">
        {/* Header */}
        <div className="px-6 py-4 bg-gradient-to-r from-indigo-50 via-white to-emerald-50 border-b border-slate-100 flex items-start justify-between gap-4">
          <div className="flex items-start gap-3 min-w-0">
            <div className="w-10 h-10 rounded-2xl bg-indigo-600 text-white flex items-center justify-center shrink-0 shadow-xs">
              <MailOpen className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <h2 className="text-lg font-extrabold text-slate-900 leading-snug break-words">
                {displayTitle}
              </h2>
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mt-1 text-xs text-slate-500">
                <span>✍️ Sigillata il {sealedStr}</span>
                <span>•</span>
                <span className="text-emerald-700 font-semibold">
                  🔓 Sbloccata il {unlockedStr}
                </span>
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Chiudi lettera"
            className="p-2 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer shrink-0"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="p-6 overflow-y-auto custom-scrollbar flex-1 bg-amber-50/20">
          <div className="bg-white rounded-2xl border border-slate-200/80 p-5 sm:p-6 shadow-2xs">
            <p className="text-sm sm:text-base text-slate-800 leading-relaxed whitespace-pre-wrap break-words">
              {capsule.content}
            </p>
          </div>
        </div>

        {/* Footer */}
        <div className="px-6 py-3.5 bg-slate-50 border-t border-slate-100 flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => onDelete(capsule)}
            className="px-3.5 py-2 rounded-xl text-xs font-bold text-rose-600 hover:bg-rose-50 border border-transparent hover:border-rose-200 transition-colors flex items-center gap-1.5 cursor-pointer"
          >
            <Trash2 className="w-4 h-4" />
            <span>Elimina lettera</span>
          </button>

          <button
            type="button"
            onClick={onClose}
            className="px-5 py-2 rounded-xl text-xs font-bold bg-slate-900 hover:bg-slate-800 text-white transition-colors cursor-pointer"
          >
            Chiudi
          </button>
        </div>
      </div>
    </div>
  );
};
