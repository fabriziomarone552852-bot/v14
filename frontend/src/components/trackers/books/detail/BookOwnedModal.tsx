// src/components/trackers/books/detail/BookOwnedModal.tsx
import React, { useEffect, useState } from 'react';
import { PackageCheck, Trash2 } from 'lucide-react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import {
  BOOK_FORMAT_OPTIONS,
  type Book,
  type BookReadingFormat,
  type BookUpdatePayload,
} from '@/types/books';

interface BookOwnedModalProps {
  isOpen: boolean;
  onClose: () => void;
  book: Book;
  onSave: (payload: BookUpdatePayload) => void;
  zIndexClass?: string;
}

export const BookOwnedModal: React.FC<BookOwnedModalProps> = ({
  isOpen,
  onClose,
  book,
  onSave,
  zIndexClass = 'z-[10060]',
}) => {
  const isObtained = Boolean(book.is_obtained || book.obtained_at);
  const [selectedFormat, setSelectedFormat] = useState<BookReadingFormat | ''>('');

  useEffect(() => {
    if (!isOpen) return;
    setSelectedFormat((book.preferred_format as BookReadingFormat) || '');
  }, [isOpen, book.preferred_format]);

  const formattedObtainedDate = book.obtained_at
    ? new Date(book.obtained_at).toLocaleDateString('it-IT', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
      })
    : null;

  const handleConfirmOwned = () => {
    onSave({
      is_obtained: true,
      preferred_format: selectedFormat || null,
    });
    onClose();
  };

  const handleRemoveOwned = () => {
    onSave({
      is_obtained: false,
      preferred_format: null,
    });
    onClose();
  };

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title={isObtained ? 'Libro posseduto' : 'Segna come posseduto'}
      maxWidthClass="max-w-sm"
      zIndexClass={zIndexClass}
    >
      <div className="space-y-4">
        <div className="flex items-start gap-2.5 bg-gray-50 rounded-xl p-3 border border-gray-200/80">
          <PackageCheck
            className={`w-5 h-5 shrink-0 mt-0.5 ${isObtained ? 'text-amber-500' : 'text-blue-600'}`}
          />
          <div className="min-w-0">
            <p className="text-xs font-bold text-gray-900 line-clamp-2">{book.title}</p>
            <p className="text-[11px] text-gray-500 mt-0.5">
              {isObtained && formattedObtainedDate
                ? `In libreria dal ${formattedObtainedDate}`
                : 'Scegli in quale formato possiedi questo libro (opzionale).'}
            </p>
          </div>
        </div>

        <div>
          <label className="block text-xs font-bold text-gray-600 mb-2">
            Formato posseduto
          </label>
          <div className="grid grid-cols-2 gap-2">
            {BOOK_FORMAT_OPTIONS.map((opt) => {
              const active = selectedFormat === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setSelectedFormat(active ? '' : opt.value)}
                  className={`py-2.5 px-3 rounded-xl text-xs font-bold border transition-all cursor-pointer active:scale-[0.98] ${
                    active
                      ? 'bg-blue-600 text-white border-blue-600 shadow-xs'
                      : 'bg-gray-50 text-gray-700 border-gray-200 hover:border-blue-300'
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex items-center justify-between gap-2 pt-2 border-t border-gray-100">
          {isObtained ? (
            <button
              type="button"
              onClick={handleRemoveOwned}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-bold text-red-600 hover:bg-red-50 transition-colors cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span>Rimuovi</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-xs font-bold text-gray-600 hover:bg-gray-100 transition-colors cursor-pointer"
            >
              Annulla
            </button>
          )}

          <button
            type="button"
            onClick={handleConfirmOwned}
            className="px-4 py-2 rounded-xl text-xs font-bold bg-blue-600 hover:bg-blue-700 text-white shadow-xs transition-colors cursor-pointer"
          >
            {isObtained ? 'Aggiorna formato' : 'Segna come posseduto'}
          </button>
        </div>
      </div>
    </BaseModal>
  );
};
