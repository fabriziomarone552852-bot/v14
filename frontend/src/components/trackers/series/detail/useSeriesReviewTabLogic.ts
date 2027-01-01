import { useState, useMemo, useEffect, useCallback, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { seriesKeys } from '@/hooks/queries/seriesKeys';
import { friendsSectionKeys } from '@/hooks/queries/bookKeys';
import type {
  TMDBSeries,
  UserSeriesTracking,
  TMDBEpisode,
  UserSeriesLog,
  UnifiedReviewData,
  SeriesQuote,
  ReviewComment,
} from '@/types/trackers';
import { useTrackersMutations } from '@/hooks/mutations/useTrackersMutations';
import { useFriendsSeriesReviews } from '@/hooks/queries/useTrackersQueries';
import { useCreateInteractionMutation } from '@/hooks/useNotifications';
import { useAuth } from '@/context/AuthContext';
import { useConfirm } from '@/context/ConfirmContext';
import { useCommentMentions } from '@/components/trackers/shared/detail/useCommentMentions';
import { useUnifiedFriendsSection } from '@/components/trackers/shared/detail/useUnifiedFriendsSection';
import { mapFriendLogEntryToUnifiedReview } from '@/components/trackers/shared/detail/friendSectionAdapter';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { extractApiErrorMessage } from '@/utils/apiErrorUtils';
import { syncSelectedReviewExtras } from '@/utils/ratingUtils';
import { getTodayIsoDate } from './seasonDetailUtils';
import { toLocalIsoDate } from '@/utils/reviewDateUtils';

export type SeriesReviewViewState =
  | 'main'
  | 'form'
  | 'friends_reviews'
  | 'friend_detail'
  | 'my_reviews'
  | 'review_detail';

interface UseSeriesReviewTabLogicProps {
  tmdbSeries: TMDBSeries;
  userTracking: UserSeriesTracking | null;
  initialReviewLogId?: number;
  useUnifiedFriends?: boolean;
}

export const useSeriesReviewTabLogic = ({
  tmdbSeries,
  userTracking,
  initialReviewLogId,
  useUnifiedFriends = false,
}: UseSeriesReviewTabLogicProps) => {
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const { confirm } = useConfirm();
  const { addSeriesLog, updateSeriesLog, deleteSeriesLog } = useTrackersMutations();
  const { data: friendsLogsData = [] } = useFriendsSeriesReviews(
    useUnifiedFriends ? undefined : tmdbSeries.tmdb_id
  );
  const createInteraction = useCreateInteractionMutation();

  const commentMentions = useCommentMentions();

  const SERIES_QUOTES = useMemo(() => {
    if (!tmdbSeries.episodes) return [];

    return tmdbSeries.episodes.reduce((acc, ep) => {
      if (ep.quotes && ep.quotes.length > 0) {
        const epQuotes = ep.quotes.map((q: SeriesQuote) => ({
          id: String(q.id),
          text: q.quote_text,
          episodeStr: `S${ep.season_number}E${ep.episode_number}`,
          episodeData: ep,
        }));
        return [...acc, ...epQuotes];
      }
      return acc;
    }, [] as { id: string; text: string; episodeStr: string; episodeData: TMDBEpisode }[]);
  }, [tmdbSeries.episodes]);

  const logs: UserSeriesLog[] = useMemo(() => {
    if (userTracking && userTracking.logs && userTracking.logs.length > 0) {
      return userTracking.logs.map((log) => ({
        id: log.id,
        user_id: log.user_id,
        series_tmdb_id: log.series_tmdb_id,
        rating: (log.rating || 0) / 2,
        notes: log.notes || '',
        review_visibility: log.review_visibility || 'friends_only',
        watched_at: log.watched_at || new Date().toISOString(),
        updated_at: log.updated_at || new Date().toISOString(),
        comments: log.comments || [],
        tags: log.tags || [],
      }));
    }
    return [];
  }, [userTracking]);

  const ownMatchForNotification = useMemo(
    () => (initialReviewLogId ? logs.find((l) => l.id === initialReviewLogId) ?? null : null),
    [initialReviewLogId, logs]
  );

  const mapMySeriesLog = useCallback(
    (myLog: UserSeriesLog): UnifiedReviewData => ({
      id: myLog.id,
      author_id: String(user?.id || ''),
      author_name: 'Tu',
      rating: myLog.rating || 0,
      notes: myLog.notes || '',
      updated_at: myLog.updated_at || new Date().toISOString(),
      comments: myLog.comments || [],
      tags: myLog.tags || [],
      is_mine: true,
      review_visibility: myLog.review_visibility,
      original_log: myLog,
    }),
    [user?.id]
  );

  const [view, setView] = useState<SeriesReviewViewState>(
    initialReviewLogId ? 'review_detail' : 'main'
  );
  const [selectedFriendId, setSelectedFriendId] = useState<string | null>(null);
  const [selectedReview, setSelectedReview] = useState<UnifiedReviewData | null>(() =>
    ownMatchForNotification ? mapMySeriesLog(ownMatchForNotification) : null
  );

  const friendsSection = useUnifiedFriendsSection({
    mediaType: 'series',
    targetId: tmdbSeries.tmdb_id,
    selectedFriendId,
    isDetailViewActive: view === 'friend_detail' || view === 'review_detail',
    unresolvedNotificationLogId:
      useUnifiedFriends && initialReviewLogId && !ownMatchForNotification
        ? initialReviewLogId
        : null,
    enabledSummary: useUnifiedFriends && tmdbSeries.tmdb_id > 0,
  });

  // Initial review navigation (da notifica commento su propria o su recensione amico)
  useEffect(() => {
    if (!initialReviewLogId) return;
    if (ownMatchForNotification) {
      setSelectedReview(mapMySeriesLog(ownMatchForNotification));
      setView('review_detail');
      return;
    }
    const loc = friendsSection.locateResult;
    if (loc && loc.accessible && loc.log && loc.friend_id) {
      setSelectedFriendId(String(loc.friend_id));
      setSelectedReview(
        mapFriendLogEntryToUnifiedReview({
          entry: loc.log,
          friendName: loc.friend_name || 'Amico',
          friendAvatar: loc.friend_avatar,
          mediaType: 'series',
        })
      );
      setView('review_detail');
    }
  }, [initialReviewLogId, ownMatchForNotification, friendsSection.locateResult, mapMySeriesLog]);

  const selectedReviewId = selectedReview?.id;
  const selectedReviewIsMine = selectedReview?.is_mine;

  // Keep selected review updated with fresh comments & tags senza causare loop
  useEffect(() => {
    if (!selectedReviewId || view !== 'review_detail') return;
    if (selectedReviewIsMine) {
      const updatedLog = logs.find((l) => l.id === selectedReviewId);
      if (updatedLog) {
        setSelectedReview((prev) =>
          syncSelectedReviewExtras(prev, updatedLog.comments, updatedLog.tags)
        );
      }
    } else {
      const updatedEntry = friendsSection.friendEntries.find((e) => e.log_id === selectedReviewId);
      if (updatedEntry && !updatedEntry.is_private) {
        const mappedComments = updatedEntry.comments.map((c) => ({
          id: c.id,
          author_id: c.author_id,
          author_name: c.author_name,
          author_avatar: c.author_avatar ?? undefined,
          text: c.text,
          created_at: c.created_at,
        }));
        setSelectedReview((prev) =>
          syncSelectedReviewExtras(prev, mappedComments, updatedEntry.tags)
        );
      }
    }
  }, [friendsSection.friendEntries, logs, selectedReviewId, selectedReviewIsMine, view]);

  // Resetta il draft del commento quando si esce dalla recensione o si passa a un'altra recensione
  const { resetComment } = commentMentions;
  const prevReviewIdRef = useRef<string | number | null>(null);
  useEffect(() => {
    if (view !== 'review_detail') {
      resetComment();
      prevReviewIdRef.current = null;
    } else if (selectedReview) {
      if (prevReviewIdRef.current !== null && prevReviewIdRef.current !== selectedReview.id) {
        resetComment();
      }
      prevReviewIdRef.current = selectedReview.id;
    }
  }, [view, selectedReview?.id, resetComment]);

  // Form state
  const [editingLogId, setEditingLogId] = useState<number | null>(null);
  const [rating, setRating] = useState<number>(0);
  const [review, setReview] = useState<string>('');
  const [visibility, setVisibility] = useState<string>(
    userTracking?.review_visibility || 'friends_only'
  );
  const [selectedTagIds, setSelectedTagIds] = useState<number[]>([]);
  const [isDropdownOpen, setIsDropdownOpen] = useState<boolean>(false);
  const [isDatePickerOpen, setIsDatePickerOpen] = useState<boolean>(false);
  const [reviewDate, setReviewDate] = useState<string>(() => {
    const d = new Date();
    const yyyy = d.getFullYear();
    const mm = String(d.getMonth() + 1).padStart(2, '0');
    const dd = String(d.getDate()).padStart(2, '0');
    return `${yyyy}-${mm}-${dd}`;
  });

  const tmdbValue =
    typeof tmdbSeries.vote_average === 'number' ? tmdbSeries.vote_average / 2 : null;

  const myAverage = useMemo(() => {
    const ratedLogs = logs.filter((l) => typeof l.rating === 'number');
    if (ratedLogs.length === 0) return null;
    const sum = ratedLogs.reduce((acc, l) => acc + (l.rating || 0), 0);
    return sum / ratedLogs.length;
  }, [logs]);

  const friendsAverage = useMemo(() => {
    if (useUnifiedFriends) return friendsSection.friendsAverageStars;
    const userMap: Record<string, number[]> = {};
    friendsLogsData.forEach((log) => {
      if (typeof log.rating === 'number') {
        if (!userMap[log.friend_id]) userMap[log.friend_id] = [];
        userMap[log.friend_id].push(log.rating / 2);
      }
    });
    const userAverages = Object.values(userMap).map(
      (ratings) => ratings.reduce((a, b) => a + b, 0) / ratings.length
    );
    if (userAverages.length === 0) return null;
    const totalAvg = userAverages.reduce((a, b) => a + b, 0) / userAverages.length;
    const fractional = totalAvg - Math.floor(totalAvg);
    let roundedAvg = Math.floor(totalAvg);
    if (fractional >= 0.25 && fractional <= 0.75) roundedAvg += 0.5;
    else if (fractional > 0.75) roundedAvg += 1.0;
    return roundedAvg;
  }, [useUnifiedFriends, friendsSection.friendsAverageStars, friendsLogsData]);

  const openNewReview = useCallback(() => {
    setEditingLogId(null);
    setRating(0);
    setReview('');
    setVisibility('friends_only');
    setSelectedTagIds([]);
    setReviewDate(getTodayIsoDate());
    setView('form');
  }, []);

  const openEditReview = useCallback((log: UserSeriesLog) => {
    setEditingLogId(log.id);
    setRating(log.rating || 0);
    setReview(log.notes || '');
    setVisibility(log.review_visibility || 'friends_only');
    setSelectedTagIds((log.tags || []).map((t) => t.id));
    setReviewDate(toLocalIsoDate(log.updated_at));
    setView('form');
  }, []);

  const deleteLogImmediate = useCallback(
    (id: number) => {
      deleteSeriesLog(id);
      if (view === 'review_detail') {
        setSelectedReview(null);
        setView('my_reviews');
      }
    },
    [deleteSeriesLog, view]
  );

  const confirmDeleteLog = useCallback(
    (id: number) => {
      confirm({
        title: 'Elimina recensione',
        message:
          "Vuoi davvero eliminare questa recensione? L'operazione non può essere annullata.",
        confirmText: 'Elimina',
        cancelText: 'Annulla',
        isDestructive: true,
        onConfirm: () => deleteLogImmediate(id),
      });
    },
    [confirm, deleteLogImmediate]
  );

  const executeDeleteLog = useCallback(() => {}, []);
  const cancelDeleteLog = useCallback(() => {}, []);

  const handleSave = useCallback(() => {
    if (editingLogId) {
      updateSeriesLog({
        log_id: editingLogId,
        payload: {
          rating: rating > 0 ? Math.round(rating * 2) : null,
          notes: review,
          review_visibility: visibility,
          watched_at: reviewDate || null,
          tag_ids: selectedTagIds,
        },
      });
    } else {
      addSeriesLog({
        tmdb_id: tmdbSeries.tmdb_id,
        payload: {
          rating: rating > 0 ? Math.round(rating * 2) : null,
          notes: review,
          review_visibility: visibility,
          watched_at: reviewDate || null,
          tag_ids: selectedTagIds,
        },
      });
    }
    setView('my_reviews');
  }, [
    editingLogId,
    updateSeriesLog,
    rating,
    review,
    visibility,
    reviewDate,
    selectedTagIds,
    addSeriesLog,
    tmdbSeries.tmdb_id,
  ]);

  // Invio Commento Recensione con Aggiornamento Ottimistico (0ms Latency)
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

    // 1. Resetta immediatamente il campo di input
    commentMentions.resetComment();

    // 2. Aggiornamento ottimistico istantaneo dello stato locale
    setSelectedReview((prev) =>
      prev ? { ...prev, comments: [...(prev.comments || []), newComment] } : null
    );

    // 3. Mutazione asincrona in background con rollback in onError
    createInteraction.mutate(
      {
        interaction_type: 'SERIES_REVIEW_COMMENT',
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
              ? {
                  ...prev,
                  comments: (prev.comments || []).filter((c) => c.id !== tempId),
                }
              : null
          );
          void queryClient.invalidateQueries({
            queryKey: seriesKeys.detail(tmdbSeries.tmdb_id),
          });
          void queryClient.invalidateQueries({
            queryKey: friendsSectionKeys.detailsRoot,
          });
        },
        onSettled: () => {
          void queryClient.invalidateQueries({
            queryKey: seriesKeys.detail(tmdbSeries.tmdb_id),
          });
          void queryClient.invalidateQueries({
            queryKey: friendsSectionKeys.detailsRoot,
          });
        },
      }
    );
  }, [
    commentMentions,
    createInteraction,
    queryClient,
    selectedReview,
    tmdbSeries.tmdb_id,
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
    reviewDate,
    setReviewDate,
    isDropdownOpen,
    setIsDropdownOpen,
    isDatePickerOpen,
    setIsDatePickerOpen,
    isDeleteDialogOpen: false,
    confirmDeleteLog,
    deleteLogImmediate,
    executeDeleteLog,
    cancelDeleteLog,
    SERIES_QUOTES,
    logs,
    friendsLogsData,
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
  };
};
