import React, { useEffect } from 'react';
import type { Movie, MovieDetailTarget, UserMovieLog } from '@/types/movies';
import { useMovieReviewTabLogic } from './useMovieReviewTabLogic';
import { MovieMainOverview } from './MovieMainOverview';
import { MovieMyReviewsList } from './MovieMyReviewsList';
import { MovieReviewForm } from './MovieReviewForm';
import { ReviewDetailCard } from '@/components/trackers/shared/detail/ReviewDetailCard';
import { ReviewCommentInput } from '@/components/trackers/shared/detail/ReviewCommentInput';
import { FriendsReviewsListView } from '@/components/trackers/shared/detail/FriendsReviewsListView';
import { FriendDetailReviewsView } from '@/components/trackers/shared/detail/FriendDetailReviewsView';
import {
  mapFriendLogEntryToCardItem,
  mapFriendLogEntryToUnifiedReview,
} from '@/components/trackers/shared/detail/friendSectionAdapter';
import { useTrackerModalStack } from '@/context/TrackerModalStackContext';

interface MovieReviewTabProps {
  movieTmdbId: number;
  movie: MovieDetailTarget;
  userMovie?: Movie;
  initialReviewLogId?: number;
  onAddTracking?: () => void;
  onWritingReviewChange?: (isWriting: boolean) => void;
}

export const MovieReviewTab: React.FC<MovieReviewTabProps> = ({
  movieTmdbId,
  movie,
  userMovie,
  initialReviewLogId,
  onAddTracking,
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
    platform,
    setPlatform,
    allPlatforms,
    reviewDate,
    setReviewDate,
    isDeleteDialogOpen,
    confirmDeleteLog,
    executeDeleteLog,
    cancelDeleteLog,
    isAddingQuote,
    setIsAddingQuote,
    newQuoteText,
    setNewQuoteText,
    editingQuoteId,
    handleOpenAddQuote,
    handleEditQuote,
    handleCancelQuote,
    handleSaveQuote,
    handleDeleteQuote,
    tmdbValue,
    friendsAverage,
    myAverage,
    logs,
    quotes,
    friendsSection,
    openNewReview,
    openEditReview,
    handleSave,
    commentMentions,
    handleSendComment,
    user,
  } = useMovieReviewTabLogic({
    movieTmdbId,
    movie,
    userMovie,
    initialReviewLogId,
    onAddTracking,
    useUnifiedFriends: true,
  });

  useEffect(() => {
    onWritingReviewChange?.(view === 'form');
    return () => {
      onWritingReviewChange?.(false);
    };
  }, [view, onWritingReviewChange]);

  // 1. Form View (Nuova / Modifica Recensione Film)
  if (view === 'form') {
    return (
      <MovieReviewForm
        editingLogId={editingLogId}
        onBack={() => setView('my_reviews')}
        reviewDate={reviewDate}
        setReviewDate={setReviewDate}
        visibility={visibility}
        setVisibility={setVisibility}
        platform={platform}
        setPlatform={setPlatform}
        allPlatforms={allPlatforms}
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

  // 2. My Reviews View (Diario personale)
  if (view === 'my_reviews') {
    return (
      <MovieMyReviewsList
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
            rating: (log.rating || 0) / 2,
            notes: log.notes || '',
            updated_at: log.watched_at || '',
            comments: log.comments || [],
            tags: log.tags || [],
            is_mine: true,
            review_visibility: log.review_visibility,
            viewing_platform_name: log.viewing_platform_name,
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

  // 3. Friends Reviews Overview (Unificato 4D)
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
        emptyMessage="Nessun amico ha ancora visto o recensito questo film."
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
        getCardData={(entry) => mapFriendLogEntryToCardItem(entry, 'movie')}
        onSelectReview={(entry) => {
          if (entry.is_private) return;
          setSelectedReview(
            mapFriendLogEntryToUnifiedReview({
              entry,
              friendName: friendsSection.friendName || 'Amico',
              friendAvatar: friendsSection.friendAvatar,
              mediaType: 'movie',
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
        emptyMessage="Nessuna visione registrata per questo amico."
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
            ? () => openEditReview(origLog as UserMovieLog)
            : undefined
        }
        onDelete={
          selectedReview.is_mine && isUserLog
            ? () => confirmDeleteLog((origLog as UserMovieLog).id)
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
    <MovieMainOverview
      tmdbValue={tmdbValue}
      friendsAverage={friendsAverage}
      myAverage={myAverage}
      logsCount={logs.filter((l) => typeof l.rating === 'number' && l.rating! > 0).length}
      quotes={quotes}
      editingQuoteId={editingQuoteId}
      onOpenFriendsReviews={() => setView('friends_reviews')}
      onOpenMyReviews={() => setView('my_reviews')}
      onOpenNewReview={openNewReview}
      isAddingQuote={isAddingQuote}
      setIsAddingQuote={setIsAddingQuote}
      newQuoteText={newQuoteText}
      setNewQuoteText={setNewQuoteText}
      onSaveQuote={handleSaveQuote}
      onDeleteQuote={handleDeleteQuote}
      onEditQuote={handleEditQuote}
      onCancelQuote={handleCancelQuote}
      onOpenAddQuote={handleOpenAddQuote}
    />
  );
};
