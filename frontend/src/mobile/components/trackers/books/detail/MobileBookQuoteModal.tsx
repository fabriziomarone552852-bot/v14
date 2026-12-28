// src/mobile/components/trackers/books/detail/MobileBookQuoteModal.tsx
import React from 'react';
import { createPortal } from 'react-dom';
import { CloseIcon } from '@/components/shared/utils/Icons';
import { useBackHandler } from '@/utils/backButtonManager';

export interface MobileBookQuoteModalProps {
  isOpen: boolean;
  editingQuoteId: number | null;
  quoteText: string;
  onChangeQuoteText: (val: string) => void;
  quotePage: string;
  onChangeQuotePage: (val: string) => void;
  onSave: () => void;
  onCancel: () => void;
}

export const MobileBookQuoteModal: React.FC<MobileBookQuoteModalProps> = ({
  isOpen,
  editingQuoteId,
  quoteText,
  onChangeQuoteText,
  quotePage,
  onChangeQuotePage,
  onSave,
  onCancel,
}) => {
  useBackHandler(isOpen, onCancel, 10);

  if (!isOpen) return null;

  return createPortal(
    <div
      className="fixed inset-0 z-[10060] bg-gray-900/60 backdrop-blur-xs flex items-center justify-center safe-dialog-viewport pointer-events-auto animate-fadeIn select-none"
      onClick={onCancel}
    >
      <div
        className="bg-white rounded-2xl shadow-2xl w-full max-w-sm p-5 flex flex-col gap-3.5 border border-gray-100 animate-fadeIn"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between pb-1.5 border-b border-gray-100">
          <h3 className="text-sm font-extrabold text-gray-900">
            {editingQuoteId ? 'Modifica Citazione' : 'Nuova Citazione'}
          </h3>
          <button
            type="button"
            onClick={onCancel}
            className="w-7 h-7 rounded-full bg-gray-100 hover:bg-gray-200 text-gray-500 flex items-center justify-center transition-colors cursor-pointer"
            title="Chiudi"
          >
            <CloseIcon className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="flex flex-col gap-2">
          <textarea
            value={quoteText}
            onChange={(e) => onChangeQuoteText(e.target.value)}
            rows={3}
            placeholder="Scrivi una frase o un passaggio memorabile del libro..."
            className="w-full px-3.5 py-2.5 text-xs text-gray-800 bg-gray-50 border border-gray-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 resize-none font-medium leading-relaxed"
            autoFocus
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                e.preventDefault();
                onSave();
              } else if (e.key === 'Escape') {
                e.preventDefault();
                onCancel();
              }
            }}
          />
          <div className="flex items-center gap-2">
            <label className="text-[11px] font-bold text-gray-500 shrink-0">Pagina (opzionale):</label>
            <input
              type="text"
              inputMode="numeric"
              value={quotePage}
              onChange={(e) => onChangeQuotePage(e.target.value.replace(/[^0-9]/g, ''))}
              placeholder="Es. 142"
              className="w-24 px-2.5 py-1.5 text-xs text-gray-800 bg-gray-50 border border-gray-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 font-semibold"
            />
          </div>
        </div>

        <div className="flex items-center justify-end gap-2.5 pt-1">
          <button
            type="button"
            onClick={onCancel}
            className="px-4 py-2 text-xs font-bold text-white bg-red-600 hover:bg-red-700 active:bg-red-800 rounded-xl cursor-pointer shadow-xs transition-all active:scale-95"
          >
            Annulla
          </button>
          <button
            type="button"
            disabled={!quoteText.trim()}
            onClick={onSave}
            className="px-4 py-2 text-xs font-bold text-white bg-blue-600 hover:bg-blue-700 active:bg-blue-800 disabled:bg-gray-300 disabled:opacity-60 rounded-xl cursor-pointer shadow-xs transition-all active:scale-95"
          >
            Salva
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
};

export default MobileBookQuoteModal;
