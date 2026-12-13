// src/components/trackers/books/detail/BookMyReviewsList.tsx
import React from 'react';
import { getBookFormatLabel, type UserBookLog } from '@/types/books';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { AddButton } from '@/components/shared/utils/AddButton';
import { ReviewVisibilityIcon } from '@/components/trackers/shared/detail/ReviewVisibilityBadge';
import { TrashIcon } from '@/components/shared/utils/Icons';

interface BookMyReviewsListProps {
  logs: UserBookLog[];
  onBack: () => void;
  onOpenNewReview: () => void;
  onOpenEditReview: (log: UserBookLog) => void;
  onConfirmDelete: (logId: number) => void;
  onSelectReview: (log: UserBookLog) => void;
}

export const BookMyReviewsList: React.FC<BookMyReviewsListProps> = ({
  logs,
  onBack,
  onOpenNewReview,
  onOpenEditReview,
  onConfirmDelete,
  onSelectReview,
}) => {
  const sortedLogs = [...logs].sort((a, b) => {
    const timeA = a.finished_at ? new Date(a.finished_at).getTime() : 0;
    const timeB = b.finished_at ? new Date(b.finished_at).getTime() : 0;
    return timeB - timeA;
  });

  return (
    <div className="flex flex-col h-full animate-fadeIn text-left">
      <div className="flex items-center justify-between pb-4 mb-4 border-b border-gray-200 shrink-0">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onBack}
            className="p-2 bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-full transition-colors cursor-pointer"
            title="Torna indietro"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M10 19l-7-7m0 0l7-7m-7 7h18"
              />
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

        <div className="w-44">
          <AddButton compact label="Nuova Recensione" onClick={onOpenNewReview} />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto custom-scrollbar flex flex-col gap-3 pr-2 pb-4">
        {sortedLogs.length === 0 ? (
          <div className="flex-1 flex flex-col items-center justify-center p-8 text-center">
            <EmptyState message="Nessuna recensione registrata per questo libro." />
          </div>
        ) : (
          sortedLogs.map((log) => {
            const formattedDate = log.finished_at
              ? new Date(log.finished_at).toLocaleDateString('it-IT', {
                  day: 'numeric',
                  month: 'short',
                  year: 'numeric',
                })
              : 'Letto nel passato';
            const formatLabel = getBookFormatLabel(log.reading_format);

            return (
              <div
                key={log.id}
                onClick={() => onSelectReview(log)}
                className="group bg-white border border-gray-200 rounded-2xl p-4 shadow-xs hover:border-blue-300 hover:shadow-md transition-all cursor-pointer flex flex-col gap-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-3 flex-wrap">
                    {log.rating ? (
                      <StarRating value={log.rating / 2} hideNumber readonly iconClassName="w-5 h-5" />
                    ) : (
                      <span className="text-xs font-semibold text-gray-400">Nessun voto</span>
                    )}
                    <span className="text-xs font-medium text-gray-500">• {formattedDate}</span>
                    {formatLabel && (
                      <span className="text-[11px] font-bold px-2 py-0.5 rounded-md bg-gray-100 text-gray-600 border border-gray-200/70">
                        {formatLabel}
                      </span>
                    )}
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {log.comments && log.comments.length > 0 && (
                      <span className="flex items-center gap-1 text-xs font-bold text-blue-600 bg-blue-50 px-2 py-0.5 rounded-full">
                        <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                          <path
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            strokeWidth={2}
                            d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z"
                          />
                        </svg>
                        {log.comments.length}
                      </span>
                    )}
                    <ReviewVisibilityIcon
                      visibility={log.review_visibility}
                      className="w-4 h-4 text-gray-400"
                    />
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onOpenEditReview(log);
                      }}
                      className="opacity-0 group-hover:opacity-100 p-1.5 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-all cursor-pointer"
                      title="Modifica recensione"
                    >
                      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          strokeWidth={2}
                          d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z"
                        />
                      </svg>
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onConfirmDelete(log.id);
                      }}
                      className="opacity-0 group-hover:opacity-100 p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-lg transition-all cursor-pointer"
                      title="Elimina recensione"
                    >
                      <TrashIcon className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                {log.notes && log.notes.trim() ? (
                  <p className="text-sm text-gray-700 leading-relaxed line-clamp-3 break-words">
                    {log.notes}
                  </p>
                ) : null}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
