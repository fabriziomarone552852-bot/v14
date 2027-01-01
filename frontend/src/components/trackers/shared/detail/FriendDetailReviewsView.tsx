// src/components/trackers/shared/detail/FriendDetailReviewsView.tsx
// Vista Livello 2 unificata per il dettaglio attività/recensioni di un singolo amico
// (Film, Serie TV, Puntate e Libri — Blocco 4D / 7B-3, retrocompatibile con Mobile).
import React from 'react';
import { StarRating } from './StarRating';
import { ReviewVisibilityIcon, type ReviewVisibilityType } from './ReviewVisibilityBadge';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { QueryLoadIssueBanner } from '@/components/shared/feedback/QueryLoadIssueBanner';
import type { TrackerReviewTagItem } from '@/types/trackers';

export interface FriendReviewCardItem {
  id: number;
  rating?: number | null;
  roundedHalfStars?: number | null;
  displayStars?: string | null;
  isPrivate?: boolean;
  dateStr?: string | null;
  dateLabel?: string | null;
  notes?: string | null;
  review_visibility?: ReviewVisibilityType;
  commentsCount?: number;
  platformName?: string | null;
  formatLabel?: string | null;
  tags?: ReadonlyArray<TrackerReviewTagItem>;
}

export interface FriendDetailReviewsViewProps<T> {
  friendName: string;
  subtitle?: string | null;
  onBack: () => void;
  logs: ReadonlyArray<T>;
  getCardData: (log: T) => FriendReviewCardItem;
  onSelectReview: (log: T) => void;
  isLoading?: boolean;
  hasError?: boolean;
  errorMessage?: string;
  onRetry?: () => void;
  hasMore?: boolean;
  isFetchingMore?: boolean;
  onLoadMore?: () => void;
  emptyMessage?: string;
  /** Su mobile mantiene l'intestazione fissa in alto facendo scorrere solo le recensioni sottostanti */
  mobileFixedHeader?: boolean;
}

export const FriendDetailReviewsView = <T,>({
  friendName,
  subtitle,
  onBack,
  logs,
  getCardData,
  onSelectReview,
  isLoading = false,
  hasError = false,
  errorMessage = "Impossibile caricare il dettaglio dell'amico.",
  onRetry,
  hasMore = false,
  isFetchingMore = false,
  onLoadMore,
  emptyMessage = 'Nessuna recensione registrata finora.',
  mobileFixedHeader = false,
}: FriendDetailReviewsViewProps<T>): React.ReactElement => {
  return (
    <div
      className={
        mobileFixedHeader
          ? 'flex flex-col flex-1 min-h-0 h-full overflow-hidden animate-fadeIn'
          : 'flex flex-col h-full animate-fadeIn text-left'
      }
    >
      <div
        className={
          mobileFixedHeader
            ? 'flex items-center justify-between pb-3 border-b border-gray-200/80 shrink-0'
            : 'flex items-center justify-between pb-4 border-b border-gray-100 shrink-0'
        }
      >
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={onBack}
            className="p-2 bg-gray-50 hover:bg-gray-100 text-gray-700 rounded-full transition-colors cursor-pointer shrink-0"
            title="Torna alle recensioni amici"
            aria-label="Torna alle recensioni amici"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 19l-7-7m0 0l7-7m-7 7h18" />
            </svg>
          </button>
          <div className="min-w-0">
            <h2 className={`${mobileFixedHeader ? 'text-base' : 'text-xl'} font-bold text-gray-900 truncate`}>
              {friendName ? `I voti di ${friendName}` : 'Dettaglio amico'}
            </h2>
            {subtitle && (
              <p className="text-xs text-gray-500 font-medium truncate mt-0.5">{subtitle}</p>
            )}
          </div>
        </div>
      </div>

      <div
        className={
          mobileFixedHeader
            ? 'flex-1 min-h-0 overflow-y-auto no-scrollbar flex flex-col gap-3 pt-3 pb-6'
            : 'flex-1 overflow-y-auto custom-scrollbar flex flex-col gap-4 pt-4 pr-2'
        }
      >
        {isLoading && logs.length === 0 && (
          <div className="flex-1 flex items-center justify-center py-12">
            <div className="w-7 h-7 border-2 border-blue-200 border-t-blue-600 rounded-full animate-spin" />
          </div>
        )}

        {!isLoading && hasError && logs.length === 0 && (
          <div className="py-4">
            <QueryLoadIssueBanner
              message={errorMessage}
              onRetry={onRetry ?? (() => undefined)}
              isRetrying={isLoading}
            />
          </div>
        )}

        {!isLoading && !hasError && logs.length === 0 && (
          <div className="flex-1 flex flex-col items-center justify-center h-full py-8">
            <EmptyState message={emptyMessage} />
          </div>
        )}

        {logs.map((log) => {
          const card = getCardData(log);
          const isPrivate = Boolean(card.isPrivate || card.review_visibility === 'private');
          const hasRating =
            (typeof card.roundedHalfStars === 'number' && card.roundedHalfStars > 0) ||
            (typeof card.rating === 'number' && card.rating > 0);
          const starVal =
            card.roundedHalfStars ?? (typeof card.rating === 'number' ? card.rating / 2 : 0);

          const formattedDate = isPrivate
            ? null
            : card.dateLabel !== undefined
            ? card.dateLabel
            : card.dateStr
            ? new Date(card.dateStr).toLocaleDateString('it-IT', {
                day: 'numeric',
                month: 'short',
                year: 'numeric',
              })
            : 'Visto nel passato';

          const badgeText = !isPrivate ? card.platformName || card.formatLabel : null;

          return (
            <div
              key={card.id}
              className={`bg-white border border-gray-200 rounded-2xl p-4 flex flex-col gap-3 transition-shadow ${
                isPrivate ? 'opacity-90 cursor-default' : 'hover:shadow-sm hover:border-blue-200 cursor-pointer'
              }`}
              onClick={() => {
                if (!isPrivate) onSelectReview(log);
              }}
            >
              <div className="flex justify-between items-start gap-3 flex-wrap">
                <div className="flex items-center gap-3 flex-wrap">
                  <div className="flex items-center gap-1.5">
                    {hasRating ? (
                      <>
                        <StarRating value={starVal} hideNumber readonly iconClassName="w-5 h-5" />
                        {card.displayStars && (
                          <span className="text-xs font-bold text-gray-600 tabular-nums">
                            {card.displayStars}
                          </span>
                        )}
                      </>
                    ) : (
                      <span className="text-xs font-medium text-gray-400">Nessun voto</span>
                    )}
                  </div>

                  {!isPrivate && formattedDate && (
                    <div className="text-xs text-gray-500 font-medium flex items-center gap-1.5">
                      <span>{formattedDate}</span>
                      <div
                        title={
                          card.review_visibility === 'friends_only' ? 'Amici' : 'Pubblica'
                        }
                      >
                        <ReviewVisibilityIcon
                          visibility={card.review_visibility || 'friends_only'}
                          className="w-3.5 h-3.5"
                        />
                      </div>
                    </div>
                  )}

                  {isPrivate && (
                    <div className="text-xs text-gray-400 font-medium flex items-center gap-1">
                      <ReviewVisibilityIcon visibility="private" className="w-3.5 h-3.5" />
                    </div>
                  )}

                  {badgeText && (
                    <span className="px-2 py-0.5 bg-slate-50 text-slate-600 rounded-lg font-bold text-[11px] border border-slate-200">
                      {badgeText}
                    </span>
                  )}
                </div>
              </div>

              {isPrivate ? (
                <div className="text-sm italic text-gray-400">Recensione privata</div>
              ) : (
                <>
                  {card.notes && (
                    <div className="text-sm text-gray-700 leading-relaxed line-clamp-3">
                      {card.notes}
                    </div>
                  )}

                  {card.tags && card.tags.length > 0 && (
                    <div className="flex items-center gap-1.5 flex-wrap">
                      {card.tags.map((tag) => (
                        <span
                          key={tag.id}
                          className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-bold bg-indigo-50 text-indigo-700 border border-indigo-200/80"
                        >
                          #{tag.category_name}
                        </span>
                      ))}
                    </div>
                  )}

                  {card.commentsCount != null && card.commentsCount > 0 && (
                    <div className="pt-2 border-t border-gray-100 mt-0.5">
                      <span className="text-xs font-semibold text-gray-500 hover:text-blue-600 transition-colors">
                        {card.commentsCount}{' '}
                        {card.commentsCount === 1 ? 'commento' : 'commenti'}
                      </span>
                    </div>
                  )}
                </>
              )}
            </div>
          );
        })}

        {hasMore && onLoadMore && (
          <div className="pt-1 pb-2 flex justify-center">
            <button
              type="button"
              disabled={isFetchingMore}
              onClick={onLoadMore}
              className="px-4 py-2 rounded-xl border border-gray-200 bg-white hover:bg-gray-50 text-xs font-bold text-gray-700 transition-colors cursor-pointer disabled:opacity-50"
            >
              {isFetchingMore ? 'Caricamento...' : 'Carica precedenti'}
            </button>
          </div>
        )}
      </div>
    </div>
  );
};
