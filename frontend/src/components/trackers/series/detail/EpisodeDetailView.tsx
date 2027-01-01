// src/components/trackers/SeriesDetailModal/EpisodeDetailView.tsx
import React from 'react';
import type {
  TMDBEpisode,
  TMDBSeries,
  UserEpisodeLog,
  FriendEpisodeLog,
} from '@/types/trackers';
export type { UnifiedReviewData } from '@/types/trackers';
export type FriendLog = FriendEpisodeLog;

import { ReviewDetailCard } from '@/components/trackers/shared/detail/ReviewDetailCard';
import { ReviewCommentInput } from '@/components/trackers/shared/detail/ReviewCommentInput';
import { EpisodeQuotesSection } from './EpisodeQuotesSection';
import { EpisodeReviewForm } from './EpisodeReviewForm';
import { FriendsReviewsListView } from '@/components/trackers/shared/detail/FriendsReviewsListView';
import { FriendDetailReviewsView } from '@/components/trackers/shared/detail/FriendDetailReviewsView';
import {
  mapFriendLogEntryToCardItem,
  mapFriendLogEntryToUnifiedReview,
} from '@/components/trackers/shared/detail/friendSectionAdapter';
import { EpisodeMyReviewsList } from './EpisodeMyReviewsList';
import { EpisodeMainOverview } from './EpisodeMainOverview';
import {
  useEpisodeDetailLogic,
  type EpisodeViewState,
} from './useEpisodeDetailLogic';

interface EpisodeDetailViewProps {
  episode: TMDBEpisode;
  tmdbSeries?: TMDBSeries;
  logs: UserEpisodeLog[];
  onBack: () => void;
  initialView?: EpisodeViewState;
  initialReviewLogId?: number;
}

export const EpisodeDetailView: React.FC<EpisodeDetailViewProps> = ({
  episode,
  tmdbSeries,
  logs,
  onBack,
  initialView = 'main',
  initialReviewLogId,
}) => {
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
    platform,
    setPlatform,
    allPlatforms,
    reviewDate,
    setReviewDate,
    myAverage,
    friendsAverage,
    tmdbValue,
    imagePlaceholder,
    friendsSection,
    openNewReview,
    openEditReview,
    handleDeleteLog,
    handleSave,
    handleToggleWatched,
    handleSaveQuote,
    handleDeleteQuote,
    isWatched,
    quotes,
    commentMentions,
    handleSendComment,
  } = useEpisodeDetailLogic({
    episode,
    tmdbSeries,
    logs,
    initialView,
    initialReviewLogId,
    useUnifiedFriends: true,
  });

  // 1. Form View (Nuova o Modifica Recensione Episodio)
  if (view === 'form') {
    return (
      <EpisodeReviewForm
        editingLogId={editingLogId}
        onBack={() => setView(logs.length > 0 ? 'reviews' : 'main')}
        reviewDate={reviewDate}
        setReviewDate={setReviewDate}
        visibility={visibility}
        setVisibility={setVisibility}
        review={review}
        setReview={setReview}
        rating={rating}
        setRating={setRating}
        platform={platform}
        setPlatform={setPlatform}
        allPlatforms={allPlatforms}
        onSave={handleSave}
      />
    );
  }

  // 2. Reviews List View (Le mie recensioni dell'episodio)
  if (view === 'reviews') {
    return (
      <EpisodeMyReviewsList
        logs={logs}
        onBack={() => setView('main')}
        onOpenNewReview={openNewReview}
        onOpenEditReview={openEditReview}
        onDeleteReview={handleDeleteLog}
        onSelectReview={(log) => {
          setSelectedReview({
            id: log.id,
            author_id: String(log.user_id),
            author_name: 'Tu',
            rating: (log.rating || 0) / 2,
            notes: log.notes || '',
            updated_at: log.watched_at,
            comments: log.comments || [],
            is_mine: true,
            review_visibility: log.review_visibility,
            viewing_platform_name: log.viewing_platform_name ?? null,
            original_log: log,
          });
          setView('review_detail');
        }}
      />
    );
  }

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
        emptyMessage="Nessun amico ha ancora visto o recensito questo episodio."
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
        getCardData={(entry) => mapFriendLogEntryToCardItem(entry, 'episode')}
        onSelectReview={(entry) => {
          if (entry.is_private) return;
          setSelectedReview(
            mapFriendLogEntryToUnifiedReview({
              entry,
              friendName: friendsSection.friendName || 'Amico',
              friendAvatar: friendsSection.friendAvatar,
              mediaType: 'episode',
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

    return (
      <ReviewDetailCard
        review={selectedReview}
        onBack={() => setView(selectedReview.is_mine ? 'reviews' : 'friend_detail')}
        onEdit={
          selectedReview.is_mine && origLog
            ? () => openEditReview(origLog as UserEpisodeLog)
            : undefined
        }
        onDelete={
          selectedReview.is_mine && origLog
            ? () => handleDeleteLog((origLog as UserEpisodeLog).id)
            : undefined
        }
        onReply={(name) => commentMentions.handleReplyClick(name)}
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

  // 6. Quotes View
  if (view === 'quotes') {
    return (
      <EpisodeQuotesSection
        quotes={quotes}
        onBackToMain={() => setView('main')}
        onSaveQuote={handleSaveQuote}
        onDeleteQuote={handleDeleteQuote}
      />
    );
  }

  // 7. Main Episode Detail View
  return (
    <EpisodeMainOverview
      episode={episode}
      logs={logs}
      isWatched={isWatched}
      onBack={onBack}
      handleToggleWatched={handleToggleWatched}
      imagePlaceholder={imagePlaceholder}
      onOpenQuotes={() => setView('quotes')}
      quotesCount={quotes.length}
      tmdbValue={tmdbValue}
      friendsAverage={friendsAverage}
      myAverage={myAverage}
      onOpenFriendsReviews={() => setView('friends_reviews')}
      onOpenMyReviews={() => setView('reviews')}
    />
  );
};
