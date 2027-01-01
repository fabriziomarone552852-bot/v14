// src/components/trackers/shared/detail/FriendsReviewsListView.tsx
// Vista Livello 1 unificata per la Sezione Amici (Film, Serie TV, Puntate e Libri — Blocco 4D / 7B-3).
// Retrocompatibile con `friendsList` (legacy Mobile) ed estesa per `unifiedFriends` (4D).
import React from 'react';
import { StarRating } from './StarRating';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { UserAvatar } from '@/components/shared/utils/UserAvatar';
import { QueryLoadIssueBanner } from '@/components/shared/feedback/QueryLoadIssueBanner';
import type { AggregatedFriendReviewer } from '@/utils/ratingUtils';
import type { FriendMediaSummaryItem } from '@/types/friendsSection';

export interface FriendsReviewsListViewProps {
  /** Elenco legacy aggregato degli amici (usato dalle viste Mobile fino al Blocco 8) */
  friendsList?: AggregatedFriendReviewer[];
  /** Elenco unificato 4D (Livello 1: 1 riga per amico con stato, conteggio e media) */
  unifiedFriends?: ReadonlyArray<FriendMediaSummaryItem>;
  /** Callback per tornare alla vista principale */
  onBack: () => void;
  /** Callback quando l'utente clicca su un amico */
  onSelectFriend: (friendId: string) => void;
  /** Titolo opzionale della schermata */
  title?: string;
  /** Messaggio mostrato quando non ci sono amici su questo titolo */
  emptyMessage?: string;
  /** Stato caricamento in sovraimpressione (senza salti di layout) */
  isLoading?: boolean;
  /** Stato errore con azione Riprova */
  hasError?: boolean;
  errorMessage?: string;
  onRetry?: () => void;
  /** Su mobile mantiene l'intestazione fissa in alto facendo scorrere solo le card sottostanti */
  mobileFixedHeader?: boolean;
}

export const FriendsReviewsListView: React.FC<FriendsReviewsListViewProps> = ({
  friendsList = [],
  unifiedFriends,
  onBack,
  onSelectFriend,
  title = 'Recensioni Amici',
  emptyMessage = 'Nessun amico ha ancora attività su questo titolo.',
  isLoading = false,
  hasError = false,
  errorMessage = 'Impossibile caricare la sezione amici in questo momento.',
  onRetry,
  mobileFixedHeader = false,
}) => {
  const isUnifiedMode = unifiedFriends !== undefined;
  const totalCount = isUnifiedMode ? unifiedFriends.length : friendsList.length;

  return (
    <div
      className={
        mobileFixedHeader
          ? 'flex flex-col flex-1 min-h-0 h-full overflow-hidden animate-fadeIn'
          : 'flex flex-col h-full animate-fadeIn'
      }
    >
      <div
        className={
          mobileFixedHeader
            ? 'flex items-center justify-between pb-3 border-b border-gray-200/80 shrink-0'
            : 'flex items-center justify-between pb-4 border-b border-gray-100 shrink-0'
        }
      >
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onBack}
            className="p-2 bg-gray-50 hover:bg-gray-100 text-gray-700 rounded-full transition-colors cursor-pointer"
            title="Torna indietro"
            aria-label="Torna indietro"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 19l-7-7m0 0l7-7m-7 7h18" />
            </svg>
          </button>
          <h2
            className={`${
              mobileFixedHeader ? 'text-base' : 'text-xl'
            } font-bold text-gray-900 flex items-center gap-2`}
          >
            {title}
            {totalCount > 0 && (
              <span className="bg-blue-100 text-blue-700 text-xs font-bold px-2 py-0.5 rounded-full">
                {totalCount}
              </span>
            )}
          </h2>
        </div>
      </div>

      <div
        className={
          mobileFixedHeader
            ? 'relative flex-1 min-h-0 overflow-y-auto no-scrollbar flex flex-col gap-3 pt-3 pb-6'
            : 'relative flex-1 overflow-y-auto custom-scrollbar flex flex-col gap-4 pt-4 pr-2'
        }
      >
        {isLoading && totalCount === 0 && (
          <div className="flex-1 flex items-center justify-center py-12">
            <div className="w-7 h-7 border-2 border-blue-200 border-t-blue-600 rounded-full animate-spin" />
          </div>
        )}

        {!isLoading && hasError && totalCount === 0 && (
          <div className="py-4">
            <QueryLoadIssueBanner
              message={errorMessage}
              onRetry={onRetry ?? (() => undefined)}
              isRetrying={isLoading}
            />
          </div>
        )}

        {!isLoading && !hasError && totalCount === 0 && (
          <div className="flex-1 flex flex-col items-center justify-center h-full">
            <EmptyState message={emptyMessage} />
          </div>
        )}

        {isUnifiedMode
          ? unifiedFriends.map((friend) => {
              const showSeriesReviews = Boolean(
                friend.reviews_label && friend.reviews_label !== friend.activity_label
              );
              const showDistinctStatus =
                Boolean(friend.status_label) &&
                friend.status_label.toLowerCase() !== friend.activity_label.toLowerCase() &&
                (friend.status === 'reading' ||
                  friend.status === 'watching' ||
                  friend.status === 'on_hold' ||
                  friend.status === 'dropped');

              return (
                <div
                  key={friend.friend_id}
                  onClick={() => onSelectFriend(String(friend.friend_id))}
                  className="bg-white border border-gray-200 rounded-2xl p-4 flex items-center justify-between gap-4 cursor-pointer transition-shadow hover:shadow-md hover:border-blue-300 group text-left"
                >
                  <div className="flex items-center gap-3.5 min-w-0">
                    <UserAvatar
                      src={friend.friend_avatar}
                      username={friend.friend_name}
                      className="w-10 h-10 rounded-full border border-gray-200 bg-gray-100 text-gray-500 overflow-hidden flex items-center justify-center shrink-0"
                      fallbackClassName="font-bold text-xs uppercase"
                    />
                    <div className="min-w-0 flex flex-col">
                      <span className="font-bold text-gray-900 text-base truncate group-hover:text-blue-700 transition-colors">
                        {friend.friend_name}
                      </span>
                      <div className="flex items-center gap-1.5 flex-wrap text-xs text-gray-500 font-medium">
                        <span>{friend.activity_label}</span>
                        {showSeriesReviews && (
                          <>
                            <span aria-hidden="true">·</span>
                            <span>{friend.reviews_label}</span>
                          </>
                        )}
                        {showDistinctStatus && (
                          <>
                            <span aria-hidden="true">·</span>
                            <span className="text-blue-600 font-semibold">{friend.status_label}</span>
                          </>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {friend.rounded_half_stars !== null && friend.display_stars ? (
                      <>
                        <StarRating
                          value={friend.rounded_half_stars}
                          hideNumber
                          readonly
                          iconClassName="w-5 h-5"
                        />
                        <span className="text-xs font-bold text-gray-600 tabular-nums min-w-[1.8rem] text-right">
                          {friend.display_stars}
                        </span>
                      </>
                    ) : (
                      <span className="text-xs font-medium text-gray-400">Nessun voto</span>
                    )}
                  </div>
                </div>
              );
            })
          : friendsList.map((friend) => (
              <div
                key={friend.id}
                onClick={() => onSelectFriend(String(friend.id))}
                className="bg-white border border-gray-200 rounded-2xl p-4 flex items-center justify-between cursor-pointer transition-shadow hover:shadow-md hover:border-blue-300 group"
              >
                <div className="flex items-center gap-4">
                  <UserAvatar
                    src={friend.avatar}
                    username={friend.name}
                    className="w-10 h-10 rounded-full border border-gray-200 bg-gray-100 text-gray-500 overflow-hidden flex items-center justify-center shrink-0"
                    fallbackClassName="font-bold text-xs uppercase"
                  />
                  <span className="font-bold text-gray-900 text-base">{friend.name}</span>
                </div>
                <div className="flex items-center">
                  {friend.average !== null ? (
                    <StarRating value={friend.average} hideNumber readonly iconClassName="w-5 h-5" />
                  ) : (
                    <span className="text-xs font-medium text-gray-400">Nessun voto</span>
                  )}
                </div>
              </div>
            ))}
      </div>
    </div>
  );
};
