// src/components/trackers/books/BookFormatsButton.tsx
// Pulsante centrale "Formati" nella barra di ricerca Libri, identico per aspetto, contatore e modale
// al pulsante "Piattaforme" (UserPlatformsButton) dei Film e Serie TV.
import React, { useState } from 'react';
import { BookOpen, Headphones, RotateCcw, Tablet } from 'lucide-react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { CheckCircleIcon } from '@/components/shared/utils/Icons';
import type { BookFormat } from '@/types/books';

export interface BookFormatsButtonProps {
  selectedFormats: ReadonlyArray<BookFormat>;
  onChangeFormats: (next: BookFormat[]) => void;
}

const FORMAT_CARDS: ReadonlyArray<{
  value: BookFormat;
  label: string;
  description: string;
  icon: React.ReactNode;
}> = [
  {
    value: 'paper',
    label: 'Carta',
    description: 'Edizioni cartacee',
    icon: <BookOpen className="w-6 h-6" />,
  },
  {
    value: 'ebook',
    label: 'eBook',
    description: 'Formato digitale',
    icon: <Tablet className="w-6 h-6" />,
  },
  {
    value: 'audiobook',
    label: 'Audiolibro',
    description: 'Ascolto in ore e minuti',
    icon: <Headphones className="w-6 h-6" />,
  },
];

export const BookFormatsButton: React.FC<BookFormatsButtonProps> = ({
  selectedFormats,
  onChangeFormats,
}) => {
  const [isModalOpen, setIsModalOpen] = useState(false);
  const selectedCount = selectedFormats.length;

  const toggleFormat = (fmt: BookFormat) => {
    if (selectedFormats.includes(fmt)) {
      onChangeFormats(selectedFormats.filter((f) => f !== fmt));
    } else {
      onChangeFormats([...selectedFormats, fmt]);
    }
  };

  const headerActions =
    selectedCount > 0 ? (
      <button
        type="button"
        onClick={() => onChangeFormats([])}
        title="Azzera filtro formati"
        aria-label="Azzera filtro formati"
        className="p-1.5 rounded-lg text-red-500 hover:text-red-700 hover:bg-red-50 transition-all active:scale-90 cursor-pointer"
      >
        <RotateCcw className="w-4 h-4" />
      </button>
    ) : undefined;

  return (
    <>
      <button
        type="button"
        onClick={() => setIsModalOpen(true)}
        className="flex items-center gap-2 px-3.5 py-2 border border-gray-300 hover:border-blue-400 rounded-xl leading-5 bg-white/95 backdrop-blur-md shadow-sm text-gray-700 hover:text-blue-600 text-sm font-bold transition-all cursor-pointer active:scale-95 shrink-0 select-none"
        title="Filtra per formato libro"
      >
        <BookOpen className="w-4 h-4 text-blue-600 shrink-0" />
        <span>Formati</span>
        {selectedCount > 0 && (
          <span className="min-w-[18px] h-[18px] px-1.5 rounded-full bg-blue-600 text-white text-[10px] font-black leading-none flex items-center justify-center shadow-2xs">
            {selectedCount}
          </span>
        )}
      </button>

      <BaseModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        title="Formati"
        maxWidthClass="max-w-md"
        headerActions={headerActions}
        footer={null}
      >
        <div className="grid grid-cols-3 gap-3 select-none py-1">
          {FORMAT_CARDS.map((card) => {
            const isSelected = selectedFormats.includes(card.value);
            return (
              <button
                key={card.value}
                type="button"
                onClick={() => toggleFormat(card.value)}
                className={`relative flex flex-col items-center justify-center p-4 rounded-2xl text-center transition-all cursor-pointer active:scale-95 ${
                  isSelected
                    ? 'border-2 border-blue-600 bg-blue-50/60 text-blue-900 shadow-sm ring-2 ring-blue-500/15'
                    : 'border-2 border-gray-100 bg-gray-50/70 hover:bg-gray-100 hover:border-gray-200 text-gray-700'
                }`}
              >
                {isSelected && (
                  <span className="absolute top-2 right-2 text-blue-600">
                    <CheckCircleIcon className="w-4 h-4" />
                  </span>
                )}
                <div
                  className={`w-12 h-12 rounded-xl flex items-center justify-center mb-2 shadow-xs border ${
                    isSelected
                      ? 'bg-white border-blue-200 text-blue-600'
                      : 'bg-white border-black/10 text-gray-500'
                  }`}
                >
                  {card.icon}
                </div>
                <span className="text-xs font-bold leading-tight">{card.label}</span>
                <span className="text-[10px] text-gray-400 mt-0.5 leading-tight">
                  {card.description}
                </span>
              </button>
            );
          })}
        </div>
      </BaseModal>
    </>
  );
};

export default BookFormatsButton;
