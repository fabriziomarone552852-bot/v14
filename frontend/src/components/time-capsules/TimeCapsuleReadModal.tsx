// src/components/time-capsules/TimeCapsuleReadModal.tsx
import React, { useEffect } from 'react';
import { createPortal } from 'react-dom';
import { Trash2, X } from 'lucide-react';
import { useBackHandler } from '@/utils/backButtonManager';
import { formatCapsuleReadMetadata } from '@/utils/timeCapsuleUtils';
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
  zIndexClass = 'z-[9999]',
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

  const { sealedHeaderStr, deliveredStr, displayTitle } = formatCapsuleReadMetadata(capsule);

  return createPortal(
    <div className={`fixed inset-0 ${zIndexClass} flex items-center justify-center p-4`}>
      <div
        className="fixed inset-0 bg-slate-900/60 backdrop-blur-xs animate-fadeIn"
        onClick={onClose}
        aria-hidden="true"
      />

      <div className="relative z-10 w-full max-w-2xl bg-white rounded-3xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col max-h-[85vh] animate-fadeIn">
        {/* Header */}
        <div className="px-6 py-4 bg-slate-50 border-b border-slate-100 flex items-center justify-between gap-4 shrink-0">
          <span className="text-sm font-bold text-slate-700 truncate">
            dal {sealedHeaderStr}
          </span>

          <div className="flex items-center gap-1 shrink-0">
            <button
              type="button"
              onClick={() => onDelete(capsule)}
              title="Elimina"
              aria-label="Elimina lettera"
              className="p-1.5 rounded-lg text-slate-400 hover:text-red-500 hover:bg-red-50 transition-colors cursor-pointer"
            >
              <Trash2 className="w-5 h-5" />
            </button>
            <div className="w-px h-5 bg-slate-300 mx-1" />
            <button
              type="button"
              onClick={onClose}
              aria-label="Chiudi lettera"
              className="p-1.5 rounded-lg text-slate-400 hover:bg-slate-200 hover:text-red-500 transition-colors cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="p-6 overflow-y-auto custom-scrollbar flex-1">
          <h2 className="text-xl font-extrabold text-slate-900 leading-snug break-words">
            {displayTitle}
          </h2>
          <p className="mt-1.5 text-xs font-semibold text-emerald-700">
            Consegnata il {deliveredStr}
          </p>

          <div className="mt-4 pt-4 border-t border-slate-100">
            <p className="text-sm sm:text-base text-slate-800 leading-relaxed whitespace-pre-wrap break-words">
              {capsule.content}
            </p>
          </div>
        </div>
      </div>
    </div>,
    document.body
  );
};
