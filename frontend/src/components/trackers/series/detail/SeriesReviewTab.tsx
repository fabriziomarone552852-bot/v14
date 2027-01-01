// src/components/trackers/SeriesDetailModal/SeriesReviewTab.tsx
import React, { useEffect } from 'react';
import type { TMDBSeries, UserSeriesTracking, TMDBEpisode, UserSeriesLog } from '@/types/trackers';
export type { UnifiedReviewData, UserSeriesLog } from '@/types/trackers';
export { renderCommentText } from '@/components/trackers/shared/detail/ReviewCommentItem';

import { ReviewDetailCard } from '@/components/trackers/shared/detail/ReviewDetailCard';
import { ReviewCommentInput } from '@/components/trackers/shared/detail/ReviewCommentInput';
import { SeriesReviewForm } from './SeriesReviewForm';
import { useSeriesReviewTabLogic } from './useSeriesReviewTabLogic';
import { FriendsReviewsListView } from '@/components/trackers/shared/detail/FriendsReviewsListView';
import { FriendDetailReviewsView } from '@/components/trackers/shared/detail/FriendDetailReviewsView';
import {
  mapFriendLogEntryToCardItem,
  mapFriendLogEntryToUnifiedReview,
} from '@/components/trackers/shared/detail/friendSectionAdapter';
import { SeriesMyReviewsList } from './SeriesMyReviewsList';
import { SeriesMainOverview } from './SeriesMainOverview';
import { useTrackerModalStack } from '@/context/TrackerModalStackContext';

interface SeriesReviewTabProps {
  tmdbSeries: TMDBSeries;
  userTracking: UserSeriesTracking | null;
  onOpenEpisode?: (episode: TMDBEpisode) => void;
  onOpenSeason?: (seasonNumber: number) => void;
  initialReviewLogId?: number;
  onWritingReviewChange?: (isWriting: boolean) => void;
}

export const SeriesReviewTab: React.FC<SeriesReviewTabProps> = ({
  tmdbSeries,
  userTracking,
  onOpenEpisode,
  onOpenSeason,
  initialReviewLogId,
  onWritingReviewChange,
}) => {
  const { pushMediaTag } = useTrackerModalStack();
  const {
    view,
    setView,
    selectedFriendId,
    setSelectedFriendId,
    selectedReview,
    setSelectedReview,
    editingLogId,
    rating,
    setRating,
    review,
    setReview,
    visibility,
    setVisibility,
    selectedTagIds,
    setSelectedTagIds,
    reviewDate,
    setReviewDate,
    isDeleteDialogOpen,
    confirmDeleteLog,
    executeDeleteLog,
    cancelDeleteLog,
    SERIES_QUOTES,
    logs,
    friendsSection,
    tmdbValue,
    myAverage,
    friendsAverage,
    openNewReview,
    openEditReview,
    handleSave,
    commentMentions,
    handleSendComment,
    user,
  } = useSeriesReviewTabLogic({
    tmdbSeries,
    userTracking,
    initialReviewLogId,
    useUnifiedFriends: true,
  });

  useEffect(() => {
    onWritingReviewChange?.(view === 'form');
    return () => {
      onWritingReviewChange?.(false);
    };
  }, [view, onWritingReviewChange]);

  // 1. Form View (Nuova o Modifica Recensione Serie)
  if (view === 'form') {
    return (
      <SeriesReviewForm
        editingLogId={editingLogId}
        onBack={() => setView('my_reviews')}
        reviewDate={reviewDate}
        setReviewDate={setReviewDate}
        visibility={visibility}
        setVisibility={setVisibility}
        review={review}
        setReview={setReview}
        rating={rating}
        setRating={setRating}
        selectedTagIds={selectedTagIds}
        onChangeTagIds={setSelectedTagIds}
        onSave={handleSave}
      />
    );
  }

  // 2. My Reviews View
  if (view === 'my_reviews') {
    return (
      <SeriesMyReviewsList
        logs={logs}
        onBack={() => setView('main')}
        onOpenNewReview={openNewReview}
        onOpenEditReview={openEditReview}
        onConfirmDelete={confirmDeleteLog}
        onSelectReview={(log) => {
          setSelectedReview({
            id: log.id,
            author_id: String(user?.id || ''),
            author_name: 'Tu',
            rating: log.rating || 0,
            notes: log.notes || '',
            updated_at: log.updated_at || new Date().toISOString(),
            comments: log.comments || [],
            tags: log.tags || [],
            is_mine: true,
            review_visibility: log.review_visibility,
            original_log: log,
          });
          setView('review_detail');
        }}
        isDeleteDialogOpen={isDeleteDialogOpen}
        onExecuteDelete={executeDeleteLog}
        onCancelDelete={cancelDeleteLog}
      />
    );
  }

  // Messaggio chiaro se aperto da una notifica verso una recensione non più accessibile
  if (friendsSection.inaccessibleNotice && view === 'review_detail' && !selectedReview) {
    return (
      <div className="flex flex-col h-full animate-fadeIn text-left">
        <div className="flex items-center gap-3 pb-4 border-b border-gray-100 shrink-0">
          <button
            type="button"
            onClick={() => setView('main')}
            className="p-2 bg-gray-50 hover:bg-gray-100 text-gray-700 rounded-full transition-colors cursor-pointer"
            title="Torna indietro"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 19l-7-7m0 0l7-7m-7 7h18" />
            </svg>
          </button>
          <h2 className="text-xl font-bold text-gray-900">Recensione non disponibile</h2>
        </div>
        <div className="flex-1 flex items-center justify-center p-6">
          <div className="bg-amber-50 border border-amber-200 text-amber-800 rounded-2xl px-5 py-4 text-sm font-medium max-w-md text-center">
            {friendsSection.inaccessibleNotice}
          </div>
        </div>
      </div>
    );
  }

  // 3. Friends Reviews Overview (Unificato 4D — mostra separatamente "Vista N volte" e "N recensioni")
  if (view === 'friends_reviews') {
    return (
      <FriendsReviewsListView
        unifiedFriends={friendsSection.friends}
        onBack={() => setView('main')}
        onSelectFriend={(friendId) => {
          setSelectedFriendId(friendId);
          setView('friend_detail');
        }}
        title="Recensioni Amici"
        emptyMessage="Nessun amico ha ancora seguito o recensito questa serie."
        isLoading={friendsSection.isLoadingSummary}
        hasError={friendsSection.hasSummaryError}
        onRetry={friendsSection.refetchSummary}
      />
    );
  }

  // 4. Friend Detail View (Unificato 4D paginato a cursore)
  if (view === 'friend_detail' && selectedFriendId) {
    return (
      <FriendDetailReviewsView
        friendName={friendsSection.friendName}
        subtitle={friendsSection.friendSubtitle}
        onBack={() => setView('friends_reviews')}
        logs={friendsSection.friendEntries}
        getCardData={(entry) => mapFriendLogEntryToCardItem(entry, 'series')}
        onSelectReview={(entry) => {
          if (entry.is_private) return;
          setSelectedReview(
            mapFriendLogEntryToUnifiedReview({
              entry,
              friendName: friendsSection.friendName || 'Amico',
              friendAvatar: friendsSection.friendAvatar,
              mediaType: 'series',
            })
          );
          setView('review_detail');
        }}
        isLoading={friendsSection.isLoadingDetail}
        hasError={friendsSection.hasDetailError}
        onRetry={friendsSection.refetchDetail}
        hasMore={friendsSection.hasMoreDetail}
        isFetchingMore={friendsSection.isFetchingMoreDetail}
        onLoadMore={friendsSection.fetchMoreDetail}
        emptyMessage="Nessuna recensione serie registrata per questo amico."
      />
    );
  }

  // 5. Review Detail & Comments View (Condiviso)
  if (view === 'review_detail' && selectedReview) {
    const origLog = selectedReview.original_log;
    const isUserLog = origLog && 'user_id' in origLog;

    return (
      <ReviewDetailCard
        review={selectedReview}
        onBack={() => setView(selectedReview.is_mine ? 'my_reviews' : 'friend_detail')}
        onEdit={
          selectedReview.is_mine && isUserLog
            ? () => openEditReview(origLog as UserSeriesLog)
            : undefined
        }
        onDelete={
          selectedReview.is_mine && isUserLog
            ? () => confirmDeleteLog((origLog as UserSeriesLog).id)
            : undefined
        }
        onReply={(name) => commentMentions.handleReplyClick(name)}
        onSelectTag={(tag) => pushMediaTag(tag, 'desktop')}
        commentInputSlot={
          <ReviewCommentInput
            commentText={commentMentions.commentText}
            commentTextRef={commentMentions.commentTextRef}
            mentionQuery={commentMentions.mentionQuery}
            mentionSuggestions={commentMentions.mentionSuggestions}
            onChange={commentMentions.handleCommentChange}
            onSelectMention={commentMentions.handleSelectMention}
            onSubmit={handleSendComment}
          />
        }
      />
    );
  }

  // 6. Main Dashboard View
  return (
    <SeriesMainOverview
      tmdbSeries={tmdbSeries}
      userTracking={userTracking}
      tmdbValue={tmdbValue}
      friendsAverage={friendsAverage}
      myAverage={myAverage}
      logsCount={logs.filter((l) => typeof l.rating === 'number').length}
      quotes={SERIES_QUOTES}
      onOpenFriendsReviews={() => setView('friends_reviews')}
      onOpenMyReviews={() => setView('my_reviews')}
      onOpenEpisode={onOpenEpisode}
      onOpenSeason={onOpenSeason}
    />
  );
};
