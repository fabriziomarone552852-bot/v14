// src/mobile/components/trackers/books/detail/MobileBookReviewTab.tsx
import React, { useEffect } from 'react';
import { Trash2 } from 'lucide-react';
import { getBookFormatLabel, type Book, type UserBookLog } from '@/types/books';
import { useBookReviewTabLogic } from '@/components/trackers/books/detail/useBookReviewTabLogic';
import { aggregateFriendsReviews } from '@/utils/ratingUtils';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { AddButton } from '@/components/shared/utils/AddButton';
import { useBackHandler } from '@/utils/backButtonManager';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import { FriendsReviewsListView } from '@/components/trackers/shared/detail/FriendsReviewsListView';
import { FriendDetailReviewsView } from '@/components/trackers/shared/detail/FriendDetailReviewsView';
import { MobileReviewDetailView } from '../../shared/detail/MobileReviewDetailView';
import { MobileTrackerRatingsBar } from '../../shared/detail/MobileTrackerRatingsBar';
import { MobileBookReviewForm } from './MobileBookReviewForm';
import { MobileBookMyReviewsList } from './MobileBookMyReviewsList';
import { MobileBookQuoteModal } from './MobileBookQuoteModal';
import { useTrackerModalStack } from '@/context/TrackerModalStackContext';

export interface MobileBookReviewTabProps {
  book: Book;
  initialReviewLogId?: number;
  onWritingReviewChange?: (isWriting: boolean) => void;
}

export const MobileBookReviewTab: React.FC<MobileBookReviewTabProps> = ({
  book,
  initialReviewLogId,
  onWritingReviewChange,
}) => {
  const { pushMediaTag } = useTrackerModalStack();
  const { handleScroll: handleQuotesScroll, scrollbarClass: quotesScrollbarClass } = useFadeScrollbar();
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
    confirmDeleteLog,
    deleteLogImmediate,
    handleSave,
    commentMentions,
    handleSendComment,
    user,
  } = useBookReviewTabLogic({ book, initialReviewLogId });

  useBackHandler(
    view !== 'main' && (view !== 'review_detail' || Boolean(selectedReview)),
    () => {
      if (view === 'form') {
        setView(logs.length > 0 ? 'my_reviews' : 'main');
        return true;
      }
      if (view === 'review_detail') {
        setView(selectedReview?.is_mine ? 'my_reviews' : 'friend_detail');
        return true;
      }
      if (view === 'friend_detail') {
        setView('friends_reviews');
        return true;
      }
      setView('main');
      return true;
    },
    10
  );

  useEffect(() => {
    onWritingReviewChange?.(view === 'form');
    return () => onWritingReviewChange?.(false);
  }, [view, onWritingReviewChange]);

  if (view === 'form') {
    return (
      <div className="absolute inset-0 z-20 bg-gray-50 flex flex-col justify-between overflow-visible select-none animate-fadeIn">
        <MobileBookReviewForm
          editingLogId={editingLogId}
          onBack={() => setView(logs.length > 0 ? 'my_reviews' : 'main')}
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
      </div>
    );
  }

  if (view === 'my_reviews') {
    return (
      <MobileBookMyReviewsList
        logs={logs}
        onBack={() => setView('main')}
        onOpenNewReview={openNewReview}
        onOpenEditReview={openEditReview}
        onDeleteReview={(id) => deleteLogImmediate(id)}
        onDeleteReviews={(ids) => ids.forEach((id) => deleteLogImmediate(id))}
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

  if (view === 'friends_reviews') {
    const friendsList = aggregateFriendsReviews(friendsLogsData);
    return (
      <div className="flex flex-col flex-1 min-h-0 overflow-hidden -mb-4 animate-fadeIn">
        <FriendsReviewsListView
          friendsList={friendsList}
          onBack={() => setView('main')}
          onSelectFriend={(friendId) => {
            setSelectedFriendId(friendId);
            setView('friend_detail');
          }}
          title="Recensioni Amici"
          emptyMessage="Nessun amico ha ancora recensito questo libro."
          mobileFixedHeader
        />
      </div>
    );
  }

  if (view === 'friend_detail' && selectedFriendId) {
    const friendLogs = friendsLogsData
      .filter((l) => String(l.friend_id) === String(selectedFriendId))
      .sort((a, b) => {
        const timeA = new Date(a.finished_at || '').getTime();
        const timeB = new Date(b.finished_at || '').getTime();
        return timeB - timeA;
      });
    const friendName = friendLogs[0]?.friend_name || '';

    return (
      <div className="flex flex-col flex-1 min-h-0 overflow-hidden -mb-4 animate-fadeIn">
        <FriendDetailReviewsView
          friendName={friendName}
          onBack={() => setView('friends_reviews')}
          logs={friendLogs}
          mobileFixedHeader
          getCardData={(log) => ({
            id: log.id,
            rating: log.rating,
            dateStr: log.finished_at || new Date().toISOString(),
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
              updated_at: log.finished_at || new Date().toISOString(),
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
      </div>
    );
  }

  if (view === 'review_detail') {
    if (!selectedReview) {
      return (
        <div className="flex-1 flex flex-col items-center justify-center p-12 gap-3 text-gray-500 min-h-[300px]">
          <div className="w-8 h-8 border-3 border-blue-500 border-t-transparent rounded-full animate-spin" />
          <span className="text-xs font-bold text-gray-500">Apertura recensione...</span>
        </div>
      );
    }

    const origLog = selectedReview.original_log;
    const isUserLog = origLog && 'user_id' in origLog;

    const handleEditCurrentReview = () => {
      if (isUserLog) {
        openEditReview(origLog as UserBookLog);
      } else {
        const found = logs.find((l) => l.id === selectedReview.id);
        if (found) openEditReview(found);
      }
    };

    const handleDeleteCurrentReview = () => {
      const logId = isUserLog ? (origLog as UserBookLog).id : selectedReview.id;
      confirmDeleteLog(Number(logId));
    };

    return (
      <div className="animate-fadeIn">
        <MobileReviewDetailView
          review={selectedReview}
          onBack={() => setView(selectedReview.is_mine ? 'my_reviews' : 'friend_detail')}
          onEdit={selectedReview.is_mine ? handleEditCurrentReview : undefined}
          onDelete={selectedReview.is_mine ? handleDeleteCurrentReview : undefined}
          onReply={(name) => commentMentions.handleReplyClick(name)}
          commentText={commentMentions.commentText}
          commentTextRef={commentMentions.commentTextRef}
          mentionQuery={commentMentions.mentionQuery}
          mentionSuggestions={commentMentions.mentionSuggestions}
          onChangeComment={commentMentions.handleCommentChange}
          onSelectMention={commentMentions.handleSelectMention}
          onSubmitComment={handleSendComment}
          onSelectTag={(tag) => pushMediaTag(tag, 'mobile')}
        />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-5 animate-fadeIn pb-6">
      <MobileTrackerRatingsBar
        tmdbValue={catalogValue}
        sourceLabel="Catalogo"
        myAverage={myAverage}
        friendsAverage={friendsAverage}
        ratedLogsCount={logs.filter((l) => typeof l.rating === 'number' && l.rating > 0).length}
        onOpenMyReviews={() => setView('my_reviews')}
        onOpenAddOrMyReviews={logs.length > 0 ? () => setView('my_reviews') : openNewReview}
        onOpenFriendsReviews={() => setView('friends_reviews')}
      />

      <div className="w-full bg-white border border-gray-200/80 rounded-2xl p-4 shadow-2xs flex flex-col gap-3">
        <div className="flex items-center justify-between pb-2 border-b border-gray-100 gap-2">
          <h3 className="text-xs font-black uppercase tracking-wider text-gray-700 flex items-center gap-2 shrink-0">
            <span>Citazioni del Libro</span>
            {quotes.length > 0 && (
              <span className="bg-blue-100 text-blue-700 text-[10px] font-black px-2 py-0.5 rounded-full">
                {quotes.length}
              </span>
            )}
          </h3>

          <div className="w-32 shrink-0">
            <AddButton compact label="Aggiungi" onClick={handleOpenAddQuote} />
          </div>
        </div>

        {quotes.length === 0 ? (
          <div className="py-4 flex flex-col items-center justify-center">
            <EmptyState message="Nessuna citazione salvata per questo libro." />
          </div>
        ) : (
          <div
            onScroll={handleQuotesScroll}
            className={`flex flex-col gap-2.5 max-h-72 overflow-y-auto ${quotesScrollbarClass}`}
          >
            {quotes.map((q) => (
              <div
                key={q.id}
                className="p-3 bg-gray-50/70 hover:bg-blue-50/50 rounded-xl border border-gray-200/70 transition-all flex items-start justify-between gap-2"
              >
                <div className="flex-1 cursor-pointer space-y-1" onClick={() => handleEditQuote(q)}>
                  <p className="text-xs text-gray-800 italic leading-relaxed">
                    &ldquo;{q.quote_text}&rdquo;
                  </p>
                  {q.page_number ? (
                    <span className="inline-block text-[10px] font-bold text-gray-500 bg-gray-200/70 px-1.5 py-0.5 rounded">
                      pag. {q.page_number}
                    </span>
                  ) : null}
                </div>
                <button
                  type="button"
                  onClick={() => handleDeleteQuote(q.id)}
                  className="p-1 text-gray-400 hover:text-red-500 transition-colors cursor-pointer shrink-0"
                  title="Elimina citazione"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      <MobileBookQuoteModal
        isOpen={isAddingQuote}
        editingQuoteId={editingQuoteId}
        quoteText={newQuoteText}
        onChangeQuoteText={setNewQuoteText}
        quotePage={newQuotePage}
        onChangeQuotePage={setNewQuotePage}
        onSave={handleSaveQuote}
        onCancel={handleCancelQuote}
      />
    </div>
  );
};

export default MobileBookReviewTab;
