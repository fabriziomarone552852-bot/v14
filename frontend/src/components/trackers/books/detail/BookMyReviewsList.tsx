// src/components/trackers/books/detail/BookMyReviewsList.tsx
// Elenco personale delle recensioni di un libro (1 per lettura finita, allineato 1:1 a MovieMyReviewsList).
import React from 'react';
import { Lock } from 'lucide-react';
import { getBookFormatLabel, type BookLogDetailItem } from '@/types/books';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { AddButton } from '@/components/shared/utils/AddButton';
import ConfirmDialog from '@/components/shared/dialog/ConfirmDialog';
import {
  ReviewVisibilityIcon,
  type ReviewVisibilityType,
} from '@/components/trackers/shared/detail/ReviewVisibilityBadge';
import { EditIcon, TrashIcon } from '@/components/shared/utils/Icons';
import { formatFriendActivityDate } from '@/components/trackers/shared/detail/friendSectionAdapter';

export interface BookMyReviewsListProps {
  logs: ReadonlyArray<BookLogDetailItem>;
  onBack: () => void;
  onOpenNewReview: () => void;
  onOpenEditReview: (log: BookLogDetailItem) => void;
  onConfirmClearReview: (logId: number) => void;
  onSelectReview: (log: BookLogDetailItem) => void;
  isClearDialogOpen: boolean;
  onExecuteClearReview: () => void;
  onCancelClearReview: () => void;
}

export const BookMyReviewsList: React.FC<BookMyReviewsListProps> = ({
  logs,
  onBack,
  onOpenNewReview,
  onOpenEditReview,
  onConfirmClearReview,
  onSelectReview,
  isClearDialogOpen,
  onExecuteClearReview,
  onCancelClearReview,
}) => {
  return (
    <div className="flex flex-col h-full animate-fadeIn text-left">
      <div className="flex items-center justify-between border-b border-gray-200 pb-4 mb-4 shrink-0">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onBack}
            className="p-2 bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-full transition-colors cursor-pointer"
            title="Torna indietro"
            aria-label="Torna indietro"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 19l-7-7m0 0l7-7m-7 7h18" />
            </svg>
          </button>
          <h2 className="text-lg font-bold text-gray-900 flex items-center gap-2">
            Le mie Recensioni
            {logs.length > 0 && (
              <span className="bg-blue-100 text-blue-700 text-xs font-bold px-2 py-0.5 rounded-full">
                {logs.length}
              </span>
            )}
          </h2>
        </div>

        <div className="w-48">
          <AddButton label="Aggiungi Recensione" onClick={onOpenNewReview} />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto custom-scrollbar flex flex-col gap-4 pr-2">
        {logs.length === 0 ? (
          <div className="flex-1 flex flex-col items-center justify-center h-full py-12">
            <EmptyState message="Nessuna recensione registrata per questo libro." />
          </div>
        ) : (
          logs.map((log) => {
            const dateLabel = formatFriendActivityDate(
              {
                is_private: false,
                activity_date: log.finished_rome_date,
                activity_year: log.finished_year,
                activity_date_precision: log.finished_date_precision,
              },
              'book'
            );
            const hasReviewContent = Boolean(
              (typeof log.rating === 'number' && log.rating > 0) ||
                log.notes?.trim() ||
                log.private_notes?.trim() ||
                (log.tags && log.tags.length > 0)
            );
            const vis = (log.review_visibility || 'friends_only') as ReviewVisibilityType;
            const commentsCount = log.comments?.length ?? 0;

            return (
              <div
                key={log.id}
                onClick={() => onSelectReview(log)}
                className="group bg-white border border-gray-200 rounded-2xl p-4 flex flex-col gap-3 transition-shadow hover:shadow-sm cursor-pointer"
              >
                <div className="flex justify-between items-start gap-2">
                  <div className="flex items-center gap-3 flex-wrap">
                    <div className="flex items-center">
                      {typeof log.rating === 'number' && log.rating > 0 ? (
                        <StarRating value={log.rating / 2} hideNumber readonly iconClassName="w-5 h-5" />
                      ) : (
                        <span className="text-gray-400 text-xs font-medium">Nessun voto</span>
                      )}
                    </div>

                    <div className="text-xs text-gray-500 font-medium flex items-center gap-1.5">
                      <span>{dateLabel || 'Letto nel passato'}</span>
                      <div
                        title={
                          vis === 'private'
                            ? 'Personale (Solo io)'
                            : vis === 'friends_only'
                            ? 'Amici'
                            : 'Pubblica'
                        }
                      >
                        <ReviewVisibilityIcon visibility={vis} className="w-3.5 h-3.5" />
                      </div>
                    </div>

                    {log.reading_format && (
                      <span className="px-2 py-0.5 bg-slate-50 text-slate-600 rounded-lg font-bold text-[11px] border border-slate-200">
                        {getBookFormatLabel(log.reading_format)}
                      </span>
                    )}
                  </div>

                  <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity shrink-0">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onOpenEditReview(log);
                      }}
                      className="text-gray-400 hover:text-blue-600 transition-colors p-1 cursor-pointer rounded-lg hover:bg-blue-50"
                      title="Modifica recensione"
                      aria-label="Modifica recensione"
                    >
                      <EditIcon className="w-4 h-4" />
                    </button>
                    {hasReviewContent && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onConfirmClearReview(log.id);
                        }}
                        className="text-gray-400 hover:text-red-600 transition-colors p-1 cursor-pointer rounded-lg hover:bg-red-50"
                        title="Elimina solo la recensione (mantiene la lettura)"
                        aria-label="Elimina recensione"
                      >
                        <TrashIcon className="w-4 h-4" />
                      </button>
                    )}
                  </div>
                </div>

                {log.notes?.trim() && (
                  <p className="text-sm text-gray-700 leading-relaxed line-clamp-3">{log.notes}</p>
                )}

                {log.private_notes?.trim() && (
                  <div className="inline-flex items-center gap-1.5 text-[11px] font-medium text-gray-500 bg-gray-50 border border-gray-200/80 rounded-lg px-2.5 py-1 self-start">
                    <Lock className="w-3 h-3 text-gray-400 shrink-0" />
                    <span>Nota privata (visibile solo a te)</span>
                  </div>
                )}

                {log.tags && log.tags.length > 0 && (
                  <div className="flex items-center gap-1.5 flex-wrap">
                    {log.tags.map((tag) => (
                      <span
                        key={tag.id}
                        className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-bold bg-indigo-50 text-indigo-700 border border-indigo-200/80"
                      >
                        #{tag.category_name}
                      </span>
                    ))}
                  </div>
                )}

                {commentsCount > 0 && (
                  <div className="pt-2 border-t border-gray-100 mt-0.5">
                    <span className="text-xs font-semibold text-gray-500">
                      {commentsCount} {commentsCount === 1 ? 'commento' : 'commenti'}
                    </span>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      <ConfirmDialog
        isOpen={isClearDialogOpen}
        title="Elimina recensione"
        message="Vuoi eliminare voto, testo, note private e tag di questa recensione? La lettura resterà salvata nel tuo storico."
        confirmText="Elimina recensione"
        isDestructive={true}
        onConfirm={onExecuteClearReview}
        onCancel={onCancelClearReview}
      />
    </div>
  );
};
