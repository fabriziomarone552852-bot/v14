import { useState, useMemo, useEffect, useCallback, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import type {
  Movie,
  UserMovieLog,
  MovieQuote,
  MovieDetailTarget,
} from '@/types/movies';
import type { UnifiedReviewData, ReviewComment } from '@/types/trackers';
import { useMovieMutations } from '@/hooks/mutations/useMovieMutations';
import { movieKeys } from '@/hooks/queries/movieKeys';
import { friendsSectionKeys } from '@/hooks/queries/bookKeys';
import { useFriendsMovieReviews } from '@/hooks/queries/useMovieQueries';
import { useTVPlatforms } from '@/hooks/queries/useTrackersQueries';
import { useCreateInteractionMutation } from '@/hooks/useNotifications';
import { useAuth } from '@/context/AuthContext';
import { useConfirm } from '@/context/ConfirmContext';
import { useCommentMentions } from '@/components/trackers/shared/detail/useCommentMentions';
import { useUnifiedFriendsSection } from '@/components/trackers/shared/detail/useUnifiedFriendsSection';
import { mapFriendLogEntryToUnifiedReview } from '@/components/trackers/shared/detail/friendSectionAdapter';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { extractApiErrorMessage } from '@/utils/apiErrorUtils';
import { buildUnifiedPlatforms } from '@/components/trackers/shared/platformUtils';
import { syncSelectedReviewExtras } from '@/utils/ratingUtils';
import { getTodayIsoDate } from '@/components/trackers/series/detail/seasonDetailUtils';
import { toLocalIsoDate, resolveReviewWatchedAtOnSave } from '@/utils/reviewDateUtils';

export type MovieReviewViewState =
  | 'main'
  | 'form'
  | 'friends_reviews'
  | 'friend_detail'
  | 'my_reviews'
  | 'review_detail';

interface UseMovieReviewTabLogicProps {
  movieTmdbId: number;
  movie: MovieDetailTarget;
  userMovie?: Movie;
  initialReviewLogId?: number;
  onAddTracking?: () => void;
  useUnifiedFriends?: boolean;
}

export const useMovieReviewTabLogic = ({
  movieTmdbId,
  movie,
  userMovie,
  initialReviewLogId,
  onAddTracking,
  useUnifiedFriends = false,
}: UseMovieReviewTabLogicProps) => {
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const { confirm } = useConfirm();

  const {
    addMovieLogMutation,
    updateMovieLogMutation,
    deleteMovieLogMutation,
    addMovieQuoteMutation,
    updateMovieQuoteMutation,
    deleteMovieQuoteMutation,
  } = useMovieMutations();

  const { data: friendsLogsData = [] } = useFriendsMovieReviews(movieTmdbId, !useUnifiedFriends);
  const createInteraction = useCreateInteractionMutation();

  const commentMentions = useCommentMentions();

  // Log personali dell'utente
  const logs: UserMovieLog[] = useMemo(() => {
    return userMovie?.logs || [];
  }, [userMovie?.logs]);

  const ownMatchForNotification = useMemo(
    () => (initialReviewLogId ? logs.find((l) => l.id === initialReviewLogId) ?? null : null),
    [initialReviewLogId, logs]
  );

  const mapMyMovieLog = useCallback(
    (myLog: UserMovieLog): UnifiedReviewData => ({
      id: myLog.id,
      author_id: String(user?.id || ''),
      author_name: 'Tu',
      rating: (myLog.rating || 0) / 2,
      notes: myLog.notes || '',
      updated_at: myLog.watched_at || '',
      comments: myLog.comments || [],
      tags: myLog.tags || [],
      is_mine: true,
      review_visibility: myLog.review_visibility,
      viewing_platform_name: myLog.viewing_platform_name,
      original_log: myLog,
    }),
    [user?.id]
  );

  const [view, setView] = useState<MovieReviewViewState>(
    initialReviewLogId ? 'review_detail' : 'main'
  );
  const [selectedFriendId, setSelectedFriendId] = useState<string | null>(null);
  const [selectedReview, setSelectedReview] = useState<UnifiedReviewData | null>(() =>
    ownMatchForNotification ? mapMyMovieLog(ownMatchForNotification) : null
  );

  const friendsSection = useUnifiedFriendsSection({
    mediaType: 'movie',
    targetId: movieTmdbId,
    selectedFriendId,
    isDetailViewActive: view === 'friend_detail' || view === 'review_detail',
    unresolvedNotificationLogId:
      useUnifiedFriends && initialReviewLogId && !ownMatchForNotification
        ? initialReviewLogId
        : null,
    enabledSummary: useUnifiedFriends && movieTmdbId > 0,
  });

  // Citazioni del film con gestione ottimistica locale
  const [localQuotes, setLocalQuotes] = useState<MovieQuote[]>(userMovie?.quotes || []);
  useEffect(() => {
    if (userMovie?.quotes) {
      setLocalQuotes(userMovie?.quotes);
    }
  }, [userMovie?.quotes]);

  const [editingQuoteId, setEditingQuoteId] = useState<number | null>(null);

  // Deep-link da notifica commento (propria recensione o recensione di un amico via 4D locate-log)
  useEffect(() => {
    if (!initialReviewLogId) return;
    if (ownMatchForNotification) {
      setSelectedReview(mapMyMovieLog(ownMatchForNotification));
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
          mediaType: 'movie',
        })
      );
      setView('review_detail');
    }
  }, [initialReviewLogId, ownMatchForNotification, friendsSection.locateResult, mapMyMovieLog]);

  const selectedReviewId = selectedReview?.id;
  const selectedReviewIsMine = selectedReview?.is_mine;

  // Sincronizza commenti e tag della recensione selezionata solo quando cambiano davvero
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

  // Form state per Nuova / Modifica recensione
  const [editingLogId, setEditingLogId] = useState<number | null>(null);
  const [rating, setRating] = useState<number>(0);
  const [review, setReview] = useState<string>('');
  const [visibility, setVisibility] = useState<string>('friends_only');
  const [selectedTagIds, setSelectedTagIds] = useState<number[]>([]);
  const [platform, setPlatform] = useState<string>('');
  const [reviewDate, setReviewDate] = useState<string>(getTodayIsoDate);
  const [initialReviewDate, setInitialReviewDate] = useState<string>(getTodayIsoDate);

  const { data: dbPlatforms = [] } = useTVPlatforms();
  const allPlatforms = useMemo(() => buildUnifiedPlatforms(dbPlatforms), [dbPlatforms]);

  // Quote form state
  const [isAddingQuote, setIsAddingQuote] = useState(false);
  const [newQuoteText, setNewQuoteText] = useState('');
  const savingQuoteRef = useRef(false);

  // Medie Voti (in scala 5 stelle per StarRating)
  const tmdbValue = useMemo(() => {
    const vote = ('vote_average' in movie && movie.vote_average) || userMovie?.vote_average;
    return vote ? Number((vote / 2).toFixed(1)) : null;
  }, [movie, userMovie]);

  const myAverage = useMemo(() => {
    const ratedLogs = logs.filter((l) => typeof l.rating === 'number' && l.rating! > 0);
    if (ratedLogs.length === 0) return null;
    const sum = ratedLogs.reduce((acc, curr) => acc + (curr.rating || 0), 0);
    return Number((sum / ratedLogs.length / 2).toFixed(1));
  }, [logs]);

  const friendsAverage = useMemo(() => {
    if (useUnifiedFriends) return friendsSection.friendsAverageStars;
    const rated = friendsLogsData.filter((l) => typeof l.rating === 'number' && l.rating! > 0);
    if (rated.length === 0) return null;
    const sum = rated.reduce((acc, curr) => acc + (curr.rating || 0), 0);
    return Number((sum / rated.length / 2).toFixed(1));
  }, [useUnifiedFriends, friendsSection.friendsAverageStars, friendsLogsData]);

  // Azioni Form
  const openNewReview = () => {
    if (!userMovie && onAddTracking) {
      onAddTracking();
    }
    const todayIso = getTodayIsoDate();
    setEditingLogId(null);
    setRating(0);
    setReview('');
    setVisibility('friends_only');
    setSelectedTagIds([]);
    setPlatform('');
    setReviewDate(todayIso);
    setInitialReviewDate(todayIso);
    setView('form');
  };

  const openEditReview = (log: UserMovieLog) => {
    const normalizedDate = toLocalIsoDate(log.watched_at);
    setEditingLogId(log.id);
    setRating(log.rating ? log.rating / 2 : 0);
    setReview(log.notes || '');
    setVisibility(log.review_visibility || 'friends_only');
    setSelectedTagIds((log.tags || []).map((t) => t.id));
    setPlatform(log.viewing_platform_name || '');
    setReviewDate(normalizedDate);
    setInitialReviewDate(normalizedDate);
    setView('form');
  };

  const handleSave = () => {
    const payloadRating = rating > 0 ? Math.round(rating * 2) : null;
    const watchedAtDecision = resolveReviewWatchedAtOnSave({
      isEditing: Boolean(editingLogId),
      reviewDate,
      initialReviewDate,
      todayIsoDate: getTodayIsoDate(),
    });
    const basePayload = {
      rating: payloadRating,
      notes: review,
      review_visibility: visibility,
      viewing_platform_name: platform.trim() || null,
      tag_ids: selectedTagIds,
      ...(watchedAtDecision.includeField ? { watched_at: watchedAtDecision.value } : {}),
    };

    if (editingLogId) {
      updateMovieLogMutation.mutate({
        log_id: editingLogId,
        payload: basePayload,
      });
    } else {
      addMovieLogMutation.mutate({
        tmdb_id: movieTmdbId,
        payload: basePayload,
      });
    }
    setSelectedReview(null);
    setEditingLogId(null);
    setView('my_reviews');
  };

  const deleteLogImmediate = useCallback(
    (logId: number) => {
      deleteMovieLogMutation.mutate({ log_id: logId });
      if (view === 'review_detail') {
        setSelectedReview(null);
        setView('my_reviews');
      }
    },
    [deleteMovieLogMutation, view]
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

  const executeDeleteLog = useCallback(() => {}, []);
  const cancelDeleteLog = useCallback(() => {}, []);

  // Gestione Citazioni
  const handleOpenAddQuote = useCallback(() => {
    setEditingQuoteId(null);
    setNewQuoteText('');
    setIsAddingQuote(true);
  }, []);

  const handleEditQuote = useCallback((quote: MovieQuote) => {
    setEditingQuoteId(quote.id);
    setNewQuoteText(quote.quote_text);
    setIsAddingQuote(true);
  }, []);

  const handleCancelQuote = useCallback(() => {
    setEditingQuoteId(null);
    setNewQuoteText('');
    setIsAddingQuote(false);
  }, []);

  const handleSaveQuote = useCallback(() => {
    if (savingQuoteRef.current) return;
    if (!newQuoteText.trim()) return;
    const text = newQuoteText.trim();
    const targetEditId = editingQuoteId;
    const previousQuotes = localQuotes;

    savingQuoteRef.current = true;
    setNewQuoteText('');
    setEditingQuoteId(null);
    setIsAddingQuote(false);

    if (targetEditId) {
      setLocalQuotes((prev) =>
        prev.map((q) => (q.id === targetEditId ? { ...q, quote_text: text } : q))
      );
      updateMovieQuoteMutation.mutate(
        {
          quote_id: targetEditId,
          quote_text: text,
        },
        {
          onError: (err: unknown) => {
            setLocalQuotes(previousQuotes);
            showTrackerToast(
              extractApiErrorMessage(err, 'Impossibile modificare la citazione.'),
              'warning'
            );
          },
          onSettled: () => {
            savingQuoteRef.current = false;
          },
        }
      );
    } else {
      const tempId = -Date.now();
      const tempQuote: MovieQuote = {
        id: tempId,
        user_id: user?.id || 0,
        movie_tmdb_id: movieTmdbId,
        quote_text: text,
        created_at: new Date().toISOString(),
      };
      setLocalQuotes((prev) => [tempQuote, ...prev]);
      addMovieQuoteMutation.mutate(
        {
          tmdb_id: movieTmdbId,
          quote_text: text,
        },
        {
          onError: (err: unknown) => {
            setLocalQuotes(previousQuotes);
            showTrackerToast(
              extractApiErrorMessage(err, 'Impossibile salvare la citazione.'),
              'warning'
            );
          },
          onSettled: () => {
            savingQuoteRef.current = false;
          },
        }
      );
    }
  }, [newQuoteText, editingQuoteId, localQuotes, updateMovieQuoteMutation, user?.id, movieTmdbId, addMovieQuoteMutation]);

  const handleDeleteQuote = useCallback((quoteId: number) => {
    const previousQuotes = localQuotes;
    setLocalQuotes((prev) => prev.filter((q) => q.id !== quoteId));
    if (editingQuoteId === quoteId) {
      setEditingQuoteId(null);
      setNewQuoteText('');
      setIsAddingQuote(false);
    }
    deleteMovieQuoteMutation.mutate(quoteId, {
      onError: (err: unknown) => {
        setLocalQuotes(previousQuotes);
        showTrackerToast(
          extractApiErrorMessage(err, 'Impossibile eliminare la citazione.'),
          'warning'
        );
      },
    });
  }, [deleteMovieQuoteMutation, editingQuoteId, localQuotes]);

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

    // 3. Aggiornamento ottimistico cache dettaglio film personale (zero riscrittura del catalogo)
    queryClient.setQueryData<Movie | null>(
      movieKeys.detail(movieTmdbId),
      (old) => {
        if (!old) return old;
        return {
          ...old,
          logs: old.logs?.map((l) => {
            if (l.id === selectedReview.id) {
              return {
                ...l,
                comments: [...(l.comments || []), newComment],
              };
            }
            return l;
          }),
        };
      }
    );

    // 5. Mutazione asincrona in background con rollback in onError
    createInteraction.mutate(
      {
        interaction_type: 'MOVIE_REVIEW_COMMENT',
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
          void queryClient.invalidateQueries({ queryKey: movieKeys.detail(movieTmdbId) });
          void queryClient.invalidateQueries({ queryKey: friendsSectionKeys.detailsRoot });
        },
        onSettled: () => {
          void queryClient.invalidateQueries({ queryKey: movieKeys.detail(movieTmdbId) });
          void queryClient.invalidateQueries({ queryKey: friendsSectionKeys.detailsRoot });
        },
      }
    );
  }, [
    commentMentions,
    createInteraction,
    movieTmdbId,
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
    platform,
    setPlatform,
    allPlatforms,
    reviewDate,
    setReviewDate,
    isDeleteDialogOpen: false,
    confirmDeleteLog,
    deleteLogImmediate,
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
    quotes: localQuotes,
    friendsLogsData,
    friendsSection,
    openNewReview,
    openEditReview,
    handleSave,
    commentMentions,
    handleSendComment,
    user,
  };
};
