// src/components/trackers/books/detail/BookReviewTab.tsx
// Tab "Recensioni & Citazioni" della scheda Libro (allineata 1:1 a MovieReviewTab — Blocco 7B-3-BIS).
import React, { useEffect } from 'react';
import type { BookWorkDetailResponse } from '@/types/books';
import { useTrackerModalStack } from '@/context/TrackerModalStackContext';
import { ReviewDetailCard } from '@/components/trackers/shared/detail/ReviewDetailCard';
import { ReviewCommentInput } from '@/components/trackers/shared/detail/ReviewCommentInput';
import { FriendsReviewsListView } from '@/components/trackers/shared/detail/FriendsReviewsListView';
import { FriendDetailReviewsView } from '@/components/trackers/shared/detail/FriendDetailReviewsView';
import {
  mapFriendLogEntryToCardItem,
  mapFriendLogEntryToUnifiedReview,
} from '@/components/trackers/shared/detail/friendSectionAdapter';
import { BookMainOverview } from './BookMainOverview';
import { BookMyReviewsList } from './BookMyReviewsList';
import { BookReviewForm } from './BookReviewForm';
import {
  useBookReviewTabLogic,
  type BookReviewFormPreset,
  type BookReviewViewState,
} from './useBookReviewTabLogic';

export interface BookReviewTabProps {
  workId: number;
  detail: BookWorkDetailResponse | null;
  initialView?: BookReviewViewState;
  initialFriendId?: number | null;
  initialReviewLogId?: number | null;
  initialFormPreset?: BookReviewFormPreset | null;
  initialEditLogId?: number | null;
  launchNonce?: number;
  onWritingReviewChange?: (isWriting: boolean) => void;
}

export const BookReviewTab: React.FC<BookReviewTabProps> = ({
  workId,
  detail,
  initialView = 'main',
  initialFriendId = null,
  initialReviewLogId = null,
  initialFormPreset = null,
  initialEditLogId = null,
  launchNonce = 0,
  onWritingReviewChange,
}) => {
  const { pushMediaTag } = useTrackerModalStack();
  const logic = useBookReviewTabLogic({
    workId,
    detail,
    initialView,
    initialFriendId,
    initialReviewLogId,
    initialFormPreset,
    initialEditLogId,
    launchNonce,
  });

  useEffect(() => {
    onWritingReviewChange?.(logic.view === 'form');
    return () => onWritingReviewChange?.(false);
  }, [logic.view, onWritingReviewChange]);

  // Messaggio chiaro se aperto da una notifica verso una recensione non più accessibile
  if (logic.friendsSection.inaccessibleNotice && logic.view === 'review_detail' && !logic.selectedReview) {
    return (
      <div className="flex flex-col h-full animate-fadeIn text-left">
        <div className="flex items-center gap-3 pb-4 border-b border-gray-100 shrink-0">
          <button
            type="button"
            onClick={() => logic.setView('main')}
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
            {logic.friendsSection.inaccessibleNotice}
          </div>
        </div>
      </div>
    );
  }

  // 1. Nuova / Modifica Recensione inline (identica ai Film)
  if (logic.view === 'form') {
    return (
      <BookReviewForm
        editingLogId={logic.editingLogId}
        onBack={() => logic.setView(logic.logs.length > 0 ? 'my_reviews' : 'main')}
        finishDate={logic.finishDate}
        setFinishDate={logic.setFinishDate}
        preservedYear={logic.preservedYear}
        editions={detail?.editions ?? []}
        ownerships={detail?.ownerships ?? []}
        activeReadingEditionId={detail?.tracking?.edition_id ?? null}
        selectedEditionId={logic.selectedEditionId}
        onSelectEdition={logic.handleSelectEdition}
        readingFormat={logic.readingFormat}
        visibility={logic.visibility}
        setVisibility={logic.setVisibility}
        rating={logic.rating}
        setRating={logic.setRating}
        review={logic.review}
        setReview={logic.setReview}
        selectedTagIds={logic.selectedTagIds}
        onChangeTagIds={logic.setSelectedTagIds}
        formError={logic.formError}
        isSaving={logic.isSavingReview}
        onSave={() => void logic.handleSaveReview()}
      />
    );
  }

  // 2. Le mie recensioni
  if (logic.view === 'my_reviews') {
    return (
      <BookMyReviewsList
        logs={logic.logs}
        onBack={() => logic.setView('main')}
        onOpenNewReview={logic.openNewReview}
        onOpenEditReview={logic.openEditReview}
        onConfirmDeleteReview={logic.confirmDeleteReview}
        onSelectReview={(log) => {
          logic.setSelectedOwnLogId(log.id);
          logic.setSelectedReview(logic.mapOwnLogToUnified(log));
          logic.setView('review_detail');
        }}
        isDeleteDialogOpen={logic.isDeleteDialogOpen}
        onExecuteDeleteReview={() => void logic.executeDeleteReview()}
        onCancelDeleteReview={logic.cancelDeleteReview}
      />
    );
  }

  // 3. Sezione Amici — Livello 1 (unificato 4D)
  if (logic.view === 'friends_reviews') {
    return (
      <FriendsReviewsListView
        unifiedFriends={logic.friendsSection.friends}
        onBack={() => logic.setView('main')}
        onSelectFriend={(friendId) => {
          logic.setSelectedFriendId(friendId);
          logic.setView('friend_detail');
        }}
        title="Recensioni Amici"
        emptyMessage="Nessun amico ha ancora letto o recensito questo libro."
        isLoading={logic.friendsSection.isLoadingSummary}
        hasError={logic.friendsSection.hasSummaryError}
        onRetry={logic.friendsSection.refetchSummary}
      />
    );
  }

  // 4. Sezione Amici — Livello 2 (dettaglio amico paginato a cursore)
  if (logic.view === 'friend_detail' && logic.selectedFriendId) {
    return (
      <FriendDetailReviewsView
        friendName={logic.friendsSection.friendName}
        subtitle={logic.friendsSection.friendSubtitle}
        onBack={() => logic.setView('friends_reviews')}
        logs={logic.friendsSection.friendEntries}
        getCardData={(entry) => mapFriendLogEntryToCardItem(entry, 'book')}
        onSelectReview={(entry) => {
          if (entry.is_private) return;
          logic.setSelectedOwnLogId(null);
          logic.setSelectedReview(
            mapFriendLogEntryToUnifiedReview({
              entry,
              friendName: logic.friendsSection.friendName || 'Amico',
              friendAvatar: logic.friendsSection.friendAvatar,
              mediaType: 'book',
            })
          );
          logic.setView('review_detail');
        }}
        isLoading={logic.friendsSection.isLoadingDetail}
        hasError={logic.friendsSection.hasDetailError}
        onRetry={logic.friendsSection.refetchDetail}
        hasMore={logic.friendsSection.hasMoreDetail}
        isFetchingMore={logic.friendsSection.isFetchingMoreDetail}
        onLoadMore={logic.friendsSection.fetchMoreDetail}
        emptyMessage="Nessuna lettura completata da mostrare per questo amico."
      />
    );
  }

  // 5. Dettaglio recensione & commenti (condiviso ReviewDetailCard + ReviewCommentInput)
  if (logic.view === 'review_detail' && logic.selectedReview) {
    const ownLog = logic.selectedOwnLog;

    return (
      <div className="flex flex-col h-full min-h-0">
        <ReviewDetailCard
          review={logic.selectedReview}
          onBack={() =>
            logic.setView(logic.selectedReview?.is_mine ? 'my_reviews' : 'friend_detail')
          }
          onEdit={
            logic.selectedReview.is_mine && ownLog
              ? () => logic.openEditReview(ownLog)
              : undefined
          }
          onDelete={
            logic.selectedReview.is_mine && ownLog
              ? () => logic.confirmDeleteReview(ownLog.id)
              : undefined
          }
          onReply={(name) => logic.commentMentions.handleReplyClick(name)}
          onSelectTag={(tag) => pushMediaTag(tag, 'desktop')}
          commentInputSlot={
            <ReviewCommentInput
              commentText={logic.commentMentions.commentText}
              commentTextRef={logic.commentMentions.commentTextRef}
              mentionQuery={logic.commentMentions.mentionQuery}
              mentionSuggestions={logic.commentMentions.mentionSuggestions}
              onChange={logic.commentMentions.handleCommentChange}
              onSelectMention={logic.commentMentions.handleSelectMention}
              onSubmit={logic.handleSendComment}
            />
          }
        />
      </div>
    );
  }

  // 6. Vista principale (Riquadro voti + Citazioni)
  return (
    <BookMainOverview
      sourceRatingValue={logic.sourceRatingValue}
      sourceRatingLabel={logic.sourceRatingLabel}
      friendsAverage={logic.friendsSection.friendsAverageStars}
      friendsDisplayStars={logic.friendsSection.friendsDisplayStars}
      friendsCount={logic.friendsSection.friendsCount}
      myAverage={logic.myAverage}
      logsCount={logic.logs.length}
      quotes={logic.quotes}
      editingQuoteId={logic.editingQuoteId}
      onOpenFriendsReviews={() => logic.setView('friends_reviews')}
      onOpenMyReviews={() => logic.setView('my_reviews')}
      isAddingQuote={logic.isAddingQuote}
      newQuoteText={logic.newQuoteText}
      setNewQuoteText={logic.setNewQuoteText}
      newQuotePage={logic.newQuotePage}
      setNewQuotePage={logic.setNewQuotePage}
      isSavingQuote={logic.isSavingQuote}
      onSaveQuote={() => void logic.handleSaveQuote()}
      onDeleteQuote={logic.handleDeleteQuote}
      onEditQuote={logic.handleEditQuote}
      onCancelQuote={logic.handleCancelQuote}
      onOpenAddQuote={logic.handleOpenAddQuote}
    />
  );
};
