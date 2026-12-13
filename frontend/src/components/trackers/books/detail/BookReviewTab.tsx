// src/components/trackers/books/detail/BookReviewTab.tsx
import React, { useEffect } from 'react';
import { getBookFormatLabel, type Book, type UserBookLog } from '@/types/books';
import { useBookReviewTabLogic } from './useBookReviewTabLogic';
import { BookMainOverview } from './BookMainOverview';
import { BookMyReviewsList } from './BookMyReviewsList';
import { BookReviewForm } from './BookReviewForm';
import { ReviewDetailCard } from '@/components/trackers/shared/detail/ReviewDetailCard';
import { ReviewCommentInput } from '@/components/trackers/shared/detail/ReviewCommentInput';
import { FriendsReviewsListView } from '@/components/trackers/shared/detail/FriendsReviewsListView';
import { FriendDetailReviewsView } from '@/components/trackers/shared/detail/FriendDetailReviewsView';
import { aggregateFriendsReviews } from '@/utils/ratingUtils';
import { useTrackerModalStack } from '@/context/TrackerModalStackContext';

interface BookReviewTabProps {
  book: Book;
  initialReviewLogId?: number;
  onWritingReviewChange?: (isWriting: boolean) => void;
}

export const BookReviewTab: React.FC<BookReviewTabProps> = ({
  book,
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
    readingFormat,
    setReadingFormat,
    reviewDate,
    setReviewDate,
    confirmDeleteLog,
    isAddingQuote,
    newQuoteText,
    setNewQuoteText,
    newQuotePage,
    setNewQuotePage,
    editingQuoteId,
    handleOpenAddQuote,
    handleEditQuote,
    handleCancelQuote,
    handleSaveQuote,
    handleDeleteQuote,
    catalogValue,
    friendsAverage,
    myAverage,
    logs,
    quotes,
    friendsLogsData,
    openNewReview,
    openEditReview,
    handleSave,
    commentMentions,
    handleSendComment,
    user,
  } = useBookReviewTabLogic({ book, initialReviewLogId });

  useEffect(() => {
    onWritingReviewChange?.(view === 'form');
    return () => {
      onWritingReviewChange?.(false);
    };
  }, [view, onWritingReviewChange]);

  // 1. Form Nuova / Modifica Recensione
  if (view === 'form') {
    return (
      <BookReviewForm
        editingLogId={editingLogId}
        onBack={() => setView('my_reviews')}
        reviewDate={reviewDate}
        setReviewDate={setReviewDate}
        visibility={visibility}
        setVisibility={setVisibility}
        readingFormat={readingFormat}
        setReadingFormat={setReadingFormat}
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

  // 2. Diario Personale (Le mie Recensioni)
  if (view === 'my_reviews') {
    return (
      <BookMyReviewsList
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
            updated_at: log.finished_at || '',
            comments: log.comments || [],
            tags: log.tags || [],
            is_mine: true,
            review_visibility: log.review_visibility,
            viewing_platform_name: getBookFormatLabel(log.reading_format) || null,
            original_log: log,
          });
          setView('review_detail');
        }}
      />
    );
  }

  // 3. Recensioni Amici (lista aggregata condivisa)
  if (view === 'friends_reviews') {
    const friendsList = aggregateFriendsReviews(friendsLogsData);
    return (
      <FriendsReviewsListView
        friendsList={friendsList}
        onBack={() => setView('main')}
        onSelectFriend={(friendId) => {
          setSelectedFriendId(friendId);
          setView('friend_detail');
        }}
        title="Recensioni Amici"
        emptyMessage="Nessun amico ha ancora recensito questo libro."
      />
    );
  }

  // 4. Dettaglio recensioni di un singolo amico
  if (view === 'friend_detail' && selectedFriendId) {
    const friendLogs = friendsLogsData
      .filter((l) => String(l.friend_id) === selectedFriendId)
      .sort((a, b) => {
        const timeA = new Date(a.finished_at || '').getTime();
        const timeB = new Date(b.finished_at || '').getTime();
        return timeB - timeA;
      });
    const friendName = friendLogs[0]?.friend_name || '';

    return (
      <FriendDetailReviewsView
        friendName={friendName}
        onBack={() => setView('friends_reviews')}
        logs={friendLogs}
        getCardData={(log) => ({
          id: log.id,
          rating: log.rating,
          dateStr: log.finished_at || undefined,
          notes: log.notes,
          review_visibility: log.review_visibility,
          commentsCount: log.comments?.length,
        })}
        onSelectReview={(log) => {
          setSelectedReview({
            id: log.id,
            author_id: String(log.friend_id),
            author_name: log.friend_name,
            author_avatar: log.friend_avatar || '',
            rating: (log.rating || 0) / 2,
            notes: log.notes || '',
            updated_at: log.finished_at,
            comments: log.comments || [],
            tags: log.tags || [],
            is_mine: false,
            review_visibility: log.review_visibility,
            viewing_platform_name: getBookFormatLabel(log.reading_format) || null,
            original_log: log,
          });
          setView('review_detail');
        }}
      />
    );
  }

  // 5. Dettaglio Recensione + Commenti (Condiviso)
  if (view === 'review_detail' && selectedReview) {
    const origLog = selectedReview.original_log;
    const isUserLog = origLog && 'user_id' in origLog;

    return (
      <ReviewDetailCard
        review={selectedReview}
        onBack={() => setView(selectedReview.is_mine ? 'my_reviews' : 'friend_detail')}
        onEdit={
          selectedReview.is_mine && isUserLog
            ? () => openEditReview(origLog as UserBookLog)
            : undefined
        }
        onDelete={
          selectedReview.is_mine && isUserLog
            ? () => confirmDeleteLog((origLog as UserBookLog).id)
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

  // 6. Dashboard Principale (Voti a confronto + Citazioni)
  return (
    <BookMainOverview
      catalogValue={catalogValue}
      friendsAverage={friendsAverage}
      myAverage={myAverage}
      logsCount={logs.filter((l) => typeof l.rating === 'number' && l.rating > 0).length}
      quotes={quotes}
      editingQuoteId={editingQuoteId}
      onOpenFriendsReviews={() => setView('friends_reviews')}
      onOpenMyReviews={() => setView('my_reviews')}
      isAddingQuote={isAddingQuote}
      newQuoteText={newQuoteText}
      setNewQuoteText={setNewQuoteText}
      newQuotePage={newQuotePage}
      setNewQuotePage={setNewQuotePage}
      onSaveQuote={handleSaveQuote}
      onDeleteQuote={handleDeleteQuote}
      onEditQuote={handleEditQuote}
      onCancelQuote={handleCancelQuote}
      onOpenAddQuote={handleOpenAddQuote}
    />
  );
};
