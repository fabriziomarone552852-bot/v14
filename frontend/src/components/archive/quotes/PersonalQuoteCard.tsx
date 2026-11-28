// frontend/src/components/archive/quotes/PersonalQuoteCard.tsx
import React from 'react';
import { TrashIcon, EditIcon } from '@/components/shared/utils/Icons';
import { formatToItalianShortDate } from '@/utils/dateUtils';
import type { ArchiveQuoteItem, PersonalQuote } from '@/types/quotes';

interface PersonalQuoteCardProps {
  item: ArchiveQuoteItem;
  onEdit: (quote: PersonalQuote) => void;
  onDelete: (quote: PersonalQuote) => void;
  onFilterByAuthor?: (author: string) => void;
}

export const PersonalQuoteCard: React.FC<PersonalQuoteCardProps> = ({
  item,
  onEdit,
  onDelete,
  onFilterByAuthor,
}) => {
  const isPersonal = item.source === 'personal';
  const dateLabel =
    isPersonal && item.createdAt
      ? formatToItalianShortDate(item.createdAt.substring(0, 10))
      : '';

  return (
    <div
      onClick={() => {
        if (isPersonal) {
          onEdit(item.personalQuote);
        }
      }}
      className={`rounded-2xl border p-4.5 shadow-xs transition-all duration-200 flex flex-col justify-between group min-h-[164px] ${
        isPersonal
          ? 'border-indigo-200/80 bg-gradient-to-br from-indigo-50/70 via-white to-slate-50/60 hover:shadow-md hover:border-indigo-300 hover:-translate-y-0.5 cursor-pointer'
          : 'border-slate-200/90 bg-white hover:shadow-sm'
      }`}
    >
      {/* Header card: Autore + Badge/Azioni */}
      <div
        className={`flex items-center justify-between gap-2 pb-2 mb-2.5 border-b ${
          isPersonal ? 'border-indigo-100/90' : 'border-slate-100'
        }`}
      >
        <button
          type="button"
          onClick={(e) => {
            if (!onFilterByAuthor) return;
            e.stopPropagation();
            onFilterByAuthor(item.author);
          }}
          title={`Filtra citazioni di ${item.author}`}
          className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-bold truncate max-w-[68%] transition-colors ${
            isPersonal
              ? 'bg-indigo-100/80 text-indigo-800 hover:bg-indigo-200/70'
              : 'bg-slate-100 text-slate-700 hover:bg-slate-200/80'
          } ${onFilterByAuthor ? 'cursor-pointer' : 'cursor-default'}`}
        >
          — {item.author}
        </button>

        {isPersonal ? (
          <div className="flex items-center gap-1 shrink-0">
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onEdit(item.personalQuote);
              }}
              title="Modifica citazione"
              aria-label="Modifica citazione"
              className="p-1.5 rounded-lg text-slate-400 hover:text-indigo-600 hover:bg-indigo-100/60 transition-colors cursor-pointer"
            >
              <EditIcon className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onDelete(item.personalQuote);
              }}
              title="Elimina citazione"
              aria-label="Elimina citazione"
              className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-100/70 transition-colors cursor-pointer"
            >
              <TrashIcon className="w-3.5 h-3.5" />
            </button>
          </div>
        ) : (
          <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-md bg-slate-100 text-slate-500 border border-slate-200/70 shrink-0">
            Base
          </span>
        )}
      </div>

      {/* Testo citazione */}
      <div className="my-auto py-1">
        <p className="text-sm text-slate-800 italic font-medium leading-relaxed line-clamp-4 break-words">
          "{item.text}"
        </p>
      </div>

      {/* Footer */}
      {isPersonal && (
        <div className="pt-2 mt-2 border-t border-slate-100 flex items-center justify-between">
          <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-500">
            Personale
          </span>
          {dateLabel && (
            <span className="text-[10px] font-semibold text-slate-400">{dateLabel}</span>
          )}
        </div>
      )}
    </div>
  );
};

export default PersonalQuoteCard;
