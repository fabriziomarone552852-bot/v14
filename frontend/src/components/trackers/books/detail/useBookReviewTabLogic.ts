// src/components/trackers/books/detail/useBookReviewTabLogic.ts
import { useState, useMemo, useEffect, useCallback, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import {
  getBookFormatLabel,
  type Book,
  type BookReadingFormat,
  type FriendBookLog,
  type UserBookLog,
} from '@/types/books';
import type { ReviewComment, UnifiedReviewData } from '@/types/trackers';
import { useBookMutations } from '@/hooks/mutations/useBookMutations';
import { BOOKS_QUERY_KEY, useBookFriendsReviews } from '@/hooks/queries/useBookQueries';
import { useCreateInteractionMutation } from '@/hooks/useNotifications';
import { useAuth } from '@/context/AuthContext';
import { useConfirm } from '@/context/ConfirmContext';
import { useCommentMentions } from '@/components/trackers/shared/detail/useCommentMentions';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { extractApiErrorMessage } from '@/utils/apiErrorUtils';
import { syncSelectedReviewExtras } from '@/utils/ratingUtils';
import { getTodayIsoDate } from '@/components/trackers/series/detail/seasonDetailUtils';
import { toLocalIsoDate, resolveReviewWatchedAtOnSave } from '@/utils/reviewDateUtils';
import { useBookReviewQuotes } from './useBookReviewQuotes';

export type BookReviewViewState =
  | 'main'
  | 'form'
  | 'friends_reviews'
  | 'friend_detail'
  | 'my_reviews'
  | 'review_detail';

interface UseBookReviewTabLogicProps {
  book: Book;
  initialReviewLogId?: number;
}

export const useBookReviewTabLogic = ({
  book,
  initialReviewLogId,
}: UseBookReviewTabLogicProps) => {
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const { confirm } = useConfirm();
  const { addBookLog, updateBookLog, deleteBookLog } = useBookMutations();

  const bookId = book.book_id;
  const { data: friendsLogsData = [] } = useBookFriendsReviews(bookId, true);
  const createInteraction = useCreateInteractionMutation();
  const commentMentions = useCommentMentions();

  const quoteState = useBookReviewQuotes({
    bookId,
    initialQuotes: book.quotes || [],
    userId: user?.id,
  });

  const logs: UserBookLog[] = useMemo(() => book.logs || [], [book.logs]);

  const resolveReviewByLogId = useCallback(
    (logId: number | undefined): UnifiedReviewData | null => {
      if (!logId) return null;
      const myLog = logs.find((l) => l.id === logId);
      if (myLog) {
        return {
          id: myLog.id,
          author_id: String(user?.id || ''),
          author_name: 'Tu',
          rating: (myLog.rating || 0) / 2,
          notes: myLog.notes || '',
          updated_at: myLog.finished_at || '',
          comments: myLog.comments || [],
          tags: myLog.tags || [],
          is_mine: true,
          review_visibility: myLog.review_visibility,
          viewing_platform_name: getBookFormatLabel(myLog.reading_format) || null,
          original_log: myLog,
        };
      }
      const friendLog = friendsLogsData.find((l) => l.id === logId);
      if (friendLog) {
        return {
          id: friendLog.id,
          author_id: String(friendLog.friend_id),
          author_name: friendLog.friend_name,
          author_avatar: friendLog.friend_avatar || '',
          rating: (friendLog.rating || 0) / 2,
          notes: friendLog.notes || '',
          updated_at: friendLog.finished_at || new Date().toISOString(),
          comments: friendLog.comments || [],
          tags: friendLog.tags || [],
          is_mine: false,
          review_visibility: friendLog.review_visibility,
          viewing_platform_name: getBookFormatLabel(friendLog.reading_format) || null,
          original_log: friendLog,
        };
      }
      return null;
    },
    [logs, friendsLogsData, user?.id]
  );

  const [view, setView] = useState<BookReviewViewState>(
    initialReviewLogId ? 'review_detail' : 'main'
  );
  const [selectedFriendId, setSelectedFriendId] = useState<string | null>(null);
  const [selectedReview, setSelectedReview] = useState<UnifiedReviewData | null>(() =>
    resolveReviewByLogId(initialReviewLogId)
  );

  useEffect(() => {
    if (initialReviewLogId && view === 'review_detail' && !selectedReview) {
      const resolved = resolveReviewByLogId(initialReviewLogId);
      if (resolved) setSelectedReview(resolved);
    }
  }, [initialReviewLogId, view, selectedReview, resolveReviewByLogId]);

  const selectedReviewId = selectedReview?.id;
  const selectedReviewIsMine = selectedReview?.is_mine;

  useEffect(() => {
    if (!selectedReviewId || view !== 'review_detail') return;
    const updated = selectedReviewIsMine
      ? logs.find((l) => l.id === selectedReviewId)
      : friendsLogsData.find((l) => l.id === selectedReviewId);
    if (updated) {
      setSelectedReview((prev) =>
        syncSelectedReviewExtras(prev, updated.comments, updated.tags)
      );
    }
  }, [friendsLogsData, logs, selectedReviewId, selectedReviewIsMine, view]);

  const prevReviewIdRef = useRef<string | number | null>(null);
  useEffect(() => {
    if (view !== 'review_detail') {
      commentMentions.resetComment();
      prevReviewIdRef.current = null;
    } else if (selectedReview) {
      if (prevReviewIdRef.current !== null && prevReviewIdRef.current !== selectedReview.id) {
        commentMentions.resetComment();
      }
      prevReviewIdRef.current = selectedReview.id;
    }
  }, [view, selectedReview?.id, commentMentions]);

  // Stato form recensione
  const [editingLogId, setEditingLogId] = useState<number | null>(null);
  const [rating, setRating] = useState<number>(0);
  const [review, setReview] = useState<string>('');
  const [visibility, setVisibility] = useState<string>('friends_only');
  const [selectedTagIds, setSelectedTagIds] = useState<number[]>([]);
  const [readingFormat, setReadingFormat] = useState<BookReadingFormat | ''>(
    (book.preferred_format as BookReadingFormat) || ''
  );
  const [reviewDate, setReviewDate] = useState<string>(getTodayIsoDate);
  const [initialReviewDate, setInitialReviewDate] = useState<string>(getTodayIsoDate);

  // Medie voti in scala 0..5 stelle
  const catalogValue = useMemo(() => {
    const raw = book.average_rating;
    if (typeof raw !== 'number' || !Number.isFinite(raw) || raw <= 0) return null;
    const normalized = raw > 5 ? raw / 2 : raw;
    return Number(normalized.toFixed(1));
  }, [book.average_rating]);

  const myAverage = useMemo(() => {
    const rated = logs.filter((l) => typeof l.rating === 'number' && l.rating > 0);
    if (rated.length === 0) return null;
    const sum = rated.reduce((acc, curr) => acc + (curr.rating || 0), 0);
    return Number((sum / rated.length / 2).toFixed(1));
  }, [logs]);

  const friendsAverage = useMemo(() => {
    const rated = friendsLogsData.filter((l) => typeof l.rating === 'number' && l.rating > 0);
    if (rated.length === 0) return null;
    const sum = rated.reduce((acc, curr) => acc + (curr.rating || 0), 0);
    return Number((sum / rated.length / 2).toFixed(1));
  }, [friendsLogsData]);

  const openNewReview = useCallback(() => {
    const todayIso = getTodayIsoDate();
    setEditingLogId(null);
    setRating(0);
    setReview('');
    setVisibility('friends_only');
    setSelectedTagIds([]);
    setReadingFormat((book.preferred_format as BookReadingFormat) || '');
    setReviewDate(todayIso);
    setInitialReviewDate(todayIso);
    setView('form');
  }, [book.preferred_format]);

  const openEditReview = useCallback((log: UserBookLog) => {
    const normalizedDate = toLocalIsoDate(log.finished_at);
    setEditingLogId(log.id);
    setRating(log.rating ? log.rating / 2 : 0);
    setReview(log.notes || '');
    setVisibility(log.review_visibility || 'friends_only');
    setSelectedTagIds((log.tags || []).map((t) => t.id));
    setReadingFormat((log.reading_format as BookReadingFormat) || '');
    setReviewDate(normalizedDate);
    setInitialReviewDate(normalizedDate);
    setView('form');
  }, []);

  const handleSave = useCallback(() => {
    const payloadRating = rating > 0 ? Math.round(rating * 2) : null;
    const dateDecision = resolveReviewWatchedAtOnSave({
      isEditing: Boolean(editingLogId),
      reviewDate,
      initialReviewDate,
      todayIsoDate: getTodayIsoDate(),
    });
    const isHistoric = !reviewDate;

    if (editingLogId) {
      updateBookLog({
        logId: editingLogId,
        payload: {
          rating: payloadRating,
          notes: review.trim() || null,
          review_visibility: visibility,
          reading_format: readingFormat || null,
          tag_ids: selectedTagIds,
          ...(dateDecision.includeField ? { finished_at: dateDecision.value } : {}),
        },
      });
    } else {
      addBookLog({
        bookId,
        payload: {
          rating: payloadRating,
          notes: review.trim() || null,
          review_visibility: visibility,
          reading_format: readingFormat || null,
          started_at: isHistoric ? null : book.started_at || null,
          finished_at: isHistoric ? null : dateDecision.includeField ? dateDecision.value : null,
          tag_ids: selectedTagIds,
          is_historic: isHistoric,
        },
      });
    }
    setSelectedReview(null);
    setEditingLogId(null);
    setView('my_reviews');
  }, [
    addBookLog,
    book.started_at,
    bookId,
    editingLogId,
    initialReviewDate,
    rating,
    readingFormat,
    review,
    reviewDate,
    selectedTagIds,
    updateBookLog,
    visibility,
  ]);

  const deleteLogImmediate = useCallback(
    (logId: number) => {
      deleteBookLog(logId);
      if (view === 'review_detail') {
        setSelectedReview(null);
        setView('my_reviews');
      }
    },
    [deleteBookLog, view]
  );

  const confirmDeleteLog = useCallback(
    (logId: number) => {
      confirm({
        title: 'Elimina recensione',
        message:
          "Vuoi davvero eliminare questa recensione? L'operazione non può essere annullata.",
        confirmText: 'Elimina',
        cancelText: 'Annulla',
        isDestructive: true,
        onConfirm: () => deleteLogImmediate(logId),
      });
    },
    [confirm, deleteLogImmediate]
  );

  // Invio Commento Recensione Libro con 0ms Optimistic UI
  const handleSendComment = useCallback(() => {
    const textToSend = commentMentions.commentText.trim();
    if (!textToSend || !selectedReview) return;

    const tempId = `temp-${Date.now()}`;
    const newComment: ReviewComment = {
      id: tempId,
      author_id: String(user?.id || ''),
      author_name: user?.username || 'Tu',
      author_avatar: user?.profile_picture_url || undefined,
      text: textToSend,
      created_at: new Date().toISOString(),
    };

    commentMentions.resetComment();

    setSelectedReview((prev) =>
      prev ? { ...prev, comments: [...(prev.comments || []), newComment] } : null
    );

    const friendsKey = ['trackers', 'books', 'friends-reviews', bookId];
    queryClient.setQueryData<FriendBookLog[]>(friendsKey, (old) =>
      old
        ? old.map((log) =>
            log.id === selectedReview.id
              ? { ...log, comments: [...(log.comments || []), newComment] }
              : log
          )
        : old
    );

    queryClient.setQueryData<Book[]>(BOOKS_QUERY_KEY, (old) =>
      old
        ? old.map((b) =>
            b.book_id === bookId
              ? {
                  ...b,
                  logs: b.logs.map((l) =>
                    l.id === selectedReview.id
                      ? { ...l, comments: [...(l.comments || []), newComment] }
                      : l
                  ),
                }
              : b
          )
        : old
    );

    createInteraction.mutate(
      {
        interaction_type: 'BOOK_REVIEW_COMMENT',
        recipient_id: Number(selectedReview.author_id),
        reference_id: Number(selectedReview.id),
        content: textToSend,
      },
      {
        onSuccess: (created) => {
          setSelectedReview((prev) =>
            prev
              ? {
                  ...prev,
                  comments: (prev.comments || []).map((c) =>
                    c.id === tempId ? { ...c, id: String(created.id) } : c
                  ),
                }
              : null
          );
        },
        onError: (err: unknown) => {
          showTrackerToast(
            extractApiErrorMessage(err, 'Impossibile inviare il commento. Riprova.'),
            'warning'
          );
          setSelectedReview((prev) =>
            prev
              ? { ...prev, comments: (prev.comments || []).filter((c) => c.id !== tempId) }
              : null
          );
          queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
          queryClient.invalidateQueries({ queryKey: friendsKey });
        },
        onSettled: () => {
          queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
          queryClient.invalidateQueries({ queryKey: friendsKey });
        },
      }
    );
  }, [
    bookId,
    commentMentions,
    createInteraction,
    queryClient,
    selectedReview,
    user?.id,
    user?.profile_picture_url,
    user?.username,
  ]);

  return {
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
    deleteLogImmediate,
    catalogValue,
    friendsAverage,
    myAverage,
    logs,
    friendsLogsData,
    openNewReview,
    openEditReview,
    handleSave,
    commentMentions,
    handleSendComment,
    user,
    ...quoteState,
  };
};
