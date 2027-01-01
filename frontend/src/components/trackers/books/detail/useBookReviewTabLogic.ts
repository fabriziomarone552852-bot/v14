// src/components/trackers/books/detail/useBookReviewTabLogic.ts
// Logica completa per la tab "Recensioni & Citazioni" dei Libri (Blocco 7B-3 Parte 3 + Parte 4):
// - Voto fonte (solo se consentito dai termini), AMICI (media delle medie 4D) e IL TUO VOTO.
// - Una recensione per lettura finita; eliminare solo la recensione mantiene la lettura.
// - "Aggiungi recensione" su libro non finito apre "L'ho letto" con il campo recensione.
// - Citazioni CRUD con pagina facoltativa; commenti BOOK_REVIEW_COMMENT + deep-link notifiche.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useAuth } from '@/context/AuthContext';
import { useCreateInteractionMutation } from '@/hooks/useNotifications';
import { useBookMutations } from '@/hooks/mutations/useBookMutations';
import { bookKeys, friendsSectionKeys } from '@/hooks/queries/bookKeys';
import { useCommentMentions } from '@/components/trackers/shared/detail/useCommentMentions';
import { useUnifiedFriendsSection } from '@/components/trackers/shared/detail/useUnifiedFriendsSection';
import {
  formatFriendActivityDate,
  mapFriendLogEntryToUnifiedReview,
} from '@/components/trackers/shared/detail/friendSectionAdapter';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { extractApiErrorMessage } from '@/utils/apiErrorUtils';
import type {
  BookDatePrecision,
  BookFormat,
  BookLogDetailItem,
  BookReviewVisibility,
  BookWorkDetailResponse,
} from '@/types/books';
import type { ReviewComment, UnifiedReviewData } from '@/types/trackers';
import type { ReviewVisibilityType } from '@/components/trackers/shared/detail/ReviewVisibilityBadge';
import { getTodayRomeDateString } from '@/utils/bookDisplayUtils';
import { useBookQuotesState } from './useBookQuotesState';

export type BookReviewViewState =
  | 'main'
  | 'my_reviews'
  | 'form'
  | 'friends_reviews'
  | 'friend_detail'
  | 'review_detail';

export interface UseBookReviewTabLogicParams {
  workId: number;
  detail: BookWorkDetailResponse | null;
  initialView?: BookReviewViewState;
  initialFriendId?: number | null;
  initialReviewLogId?: number | null;
  onRequestMarkAsReadWithReview: (opts: { asReread?: boolean }) => void;
}

export function useBookReviewTabLogic({
  workId,
  detail,
  initialView = 'main',
  initialFriendId = null,
  initialReviewLogId = null,
  onRequestMarkAsReadWithReview,
}: UseBookReviewTabLogicParams) {
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const mutations = useBookMutations();
  const createInteraction = useCreateInteractionMutation();
  const commentMentions = useCommentMentions();
  const quotesState = useBookQuotesState(workId);

  const logs = useMemo(() => detail?.logs ?? [], [detail?.logs]);
  const quotes = useMemo(() => detail?.quotes ?? [], [detail?.quotes]);

  const mapOwnLogToUnified = useCallback(
    (log: BookLogDetailItem): UnifiedReviewData => ({
      id: log.id,
      author_id: String(user?.id ?? ''),
      author_name: 'Tu',
      rating: typeof log.rating === 'number' && log.rating > 0 ? log.rating / 2 : 0,
      notes: log.notes || '',
      updated_at:
        log.finished_rome_date ||
        formatFriendActivityDate(
          { is_private: false, activity_date: log.finished_rome_date, activity_year: log.finished_year, activity_date_precision: log.finished_date_precision },
          'book'
        ) || '',
      comments: (log.comments || []).map((c) => ({ ...c, author_avatar: c.author_avatar ?? undefined })),
      tags: log.tags || [],
      is_mine: true,
      review_visibility: (log.review_visibility || 'friends_only') as ReviewVisibilityType,
      viewing_platform_name: log.reading_format === 'ebook' ? 'eBook' : log.reading_format === 'audiobook' ? 'Audiolibro' : log.reading_format ? 'Carta' : null,
      original_log: undefined,
    }),
    [user?.id]
  );

  const [view, setView] = useState<BookReviewViewState>(() => {
    if (initialReviewLogId) return 'review_detail';
    if (initialFriendId) return 'friend_detail';
    return initialView;
  });
  const [selectedFriendId, setSelectedFriendId] = useState<string | null>(
    initialFriendId ? String(initialFriendId) : null
  );
  const [selectedReview, setSelectedReview] = useState<UnifiedReviewData | null>(() => {
    if (!initialReviewLogId) return null;
    const mine = logs.find((l) => l.id === initialReviewLogId);
    return mine ? mapOwnLogToUnified(mine) : null;
  });
  const [selectedOwnLogId, setSelectedOwnLogId] = useState<number | null>(() => {
    if (!initialReviewLogId) return null;
    return logs.some((l) => l.id === initialReviewLogId) ? initialReviewLogId : null;
  });

  // Se l'header cambia amico o apre la lista amici direttamente
  useEffect(() => {
    if (initialFriendId) {
      setSelectedFriendId(String(initialFriendId));
      setView('friend_detail');
    } else if (initialView === 'friends_reviews') {
      setView('friends_reviews');
    }
  }, [initialFriendId, initialView]);

  const ownMatchForNotification = useMemo(
    () => (initialReviewLogId ? logs.find((l) => l.id === initialReviewLogId) ?? null : null),
    [initialReviewLogId, logs]
  );

  const friendsSection = useUnifiedFriendsSection({
    mediaType: 'book',
    targetId: workId,
    selectedFriendId,
    isDetailViewActive: view === 'friend_detail' || view === 'review_detail',
    unresolvedNotificationLogId:
      initialReviewLogId && !ownMatchForNotification ? initialReviewLogId : null,
    enabledSummary: workId > 0,
  });

  // Deep-link da notifica commento su recensione di un amico (o propria arrivata dopo)
  useEffect(() => {
    if (!initialReviewLogId) return;
    if (ownMatchForNotification) {
      setSelectedOwnLogId(ownMatchForNotification.id);
      setSelectedReview(mapOwnLogToUnified(ownMatchForNotification));
      setView('review_detail');
      return;
    }
    const loc = friendsSection.locateResult;
    if (loc && loc.accessible && loc.log && loc.friend_id) {
      setSelectedFriendId(String(loc.friend_id));
      setSelectedOwnLogId(null);
      setSelectedReview(
        mapFriendLogEntryToUnifiedReview({
          entry: loc.log,
          friendName: loc.friend_name || 'Amico',
          friendAvatar: loc.friend_avatar,
          mediaType: 'book',
        })
      );
      setView('review_detail');
    }
  }, [initialReviewLogId, ownMatchForNotification, friendsSection.locateResult, mapOwnLogToUnified]);

  // Reset bozza commento al cambio recensione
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

  // Form modifica recensione
  const [editingLogId, setEditingLogId] = useState<number | null>(null);
  const [editingPrecision, setEditingPrecision] = useState<BookDatePrecision>('day');
  const [reviewDate, setReviewDate] = useState<string>(getTodayRomeDateString);
  const [readingFormat, setReadingFormat] = useState<BookFormat>('paper');
  const [visibility, setVisibility] = useState<BookReviewVisibility>('friends_only');
  const [rating, setRating] = useState<number>(0);
  const [review, setReview] = useState<string>('');
  const [privateNotes, setPrivateNotes] = useState<string>('');
  const [selectedTagIds, setSelectedTagIds] = useState<number[]>([]);
  const [isSavingReview, setIsSavingReview] = useState(false);

  // Dialog elimina solo la recensione (senza cancellare la lettura!)
  const [clearTargetLogId, setClearTargetLogId] = useState<number | null>(null);

  // Media voti personali (solo letture con voto > 0)
  const myAverage = useMemo(() => {
    const rated = logs.filter((l) => typeof l.rating === 'number' && l.rating > 0);
    if (rated.length === 0) return null;
    const sum = rated.reduce((acc, l) => acc + (l.rating ?? 0), 0);
    return Number((sum / rated.length / 2).toFixed(1));
  }, [logs]);

  // Voto fonte consentita (Apple / OL — MAI Google)
  const sourceRatingValue = useMemo(() => {
    if (
      typeof detail?.average_rating === 'number' &&
      detail.average_rating > 0 &&
      detail.average_rating_source
    ) {
      return detail.average_rating <= 5
        ? Number(detail.average_rating.toFixed(1))
        : Number((detail.average_rating / 2).toFixed(1));
    }
    return null;
  }, [detail?.average_rating, detail?.average_rating_source]);

  const openEditReview = useCallback((log: BookLogDetailItem) => {
    setEditingLogId(log.id);
    setEditingPrecision((log.finished_date_precision as BookDatePrecision) || 'day');
    setReviewDate(log.finished_rome_date || getTodayRomeDateString());
    setReadingFormat((log.reading_format as BookFormat) || 'paper');
    setVisibility((log.review_visibility as BookReviewVisibility) || 'friends_only');
    setRating(typeof log.rating === 'number' && log.rating > 0 ? log.rating / 2 : 0);
    setReview(log.notes || '');
    setPrivateNotes(log.private_notes || '');
    setSelectedTagIds((log.tags || []).map((t) => t.id));
    setView('form');
  }, []);

  // "Aggiungi recensione": se non finito apre "L'ho letto" con campo recensione (mai letture di nascosto!)
  const openNewReview = useCallback(() => {
    const isFinished = detail?.tracking?.status === 'read' && logs.length > 0;
    if (!isFinished) {
      onRequestMarkAsReadWithReview({ asReread: false });
      return;
    }
    const emptyReviewLog = logs.find(
      (l) => (l.rating == null || l.rating <= 0) && !l.notes?.trim()
    );
    if (emptyReviewLog) {
      openEditReview(emptyReviewLog);
      return;
    }
    onRequestMarkAsReadWithReview({ asReread: true });
  }, [detail?.tracking?.status, logs, onRequestMarkAsReadWithReview, openEditReview]);

  const handleSaveReview = useCallback(async () => {
    if (!editingLogId) return;
    setIsSavingReview(true);
    try {
      await mutations.updateLogAsync({
        logId: editingLogId,
        payload: {
          reading_format: readingFormat,
          rating: rating > 0 ? Math.round(rating * 2) : null,
          notes: review.trim() || null,
          private_notes: privateNotes.trim() || null,
          review_visibility: visibility,
          tag_ids: selectedTagIds,
          ...(editingPrecision === 'day' && reviewDate
            ? { finished_date_precision: 'day', finished_rome_date: reviewDate }
            : {}),
        },
      });
      showTrackerToast('Recensione salvata.', 'success');
      setView('my_reviews');
    } catch (err: unknown) {
      showTrackerToast(extractApiErrorMessage(err, 'Impossibile salvare la recensione.'), 'warning');
    } finally {
      setIsSavingReview(false);
    }
  }, [editingLogId, mutations, readingFormat, rating, review, privateNotes, visibility, selectedTagIds, editingPrecision, reviewDate]);

  // Eliminare SOLO la recensione (azzera voto/testo/note private/tag SENZA cancellare la lettura!)
  const executeClearReview = useCallback(async () => {
    if (!clearTargetLogId) return;
    const targetId = clearTargetLogId;
    setClearTargetLogId(null);
    try {
      await mutations.updateLogAsync({
        logId: targetId,
        payload: {
          rating: null,
          notes: null,
          private_notes: null,
          tag_ids: [],
        },
      });
      if (selectedReview?.id === targetId) {
        setSelectedReview(null);
        setView('my_reviews');
      }
      showTrackerToast('Recensione rimossa (la lettura è rimasta nello storico).', 'success');
    } catch (err: unknown) {
      showTrackerToast(extractApiErrorMessage(err, 'Impossibile rimuovere la recensione.'), 'warning');
    }
  }, [clearTargetLogId, mutations, selectedReview?.id]);

  // Commenti sulle recensioni Libri (`BOOK_REVIEW_COMMENT`)
  const handleSendComment = useCallback(() => {
    if (!selectedReview || !commentMentions.commentText.trim() || !user) return;
    const text = commentMentions.commentText.trim();
    const tempId = `temp-${Date.now()}`;
    const optimistic: ReviewComment = {
      id: tempId,
      author_id: String(user.id),
      author_name: user.username || 'Tu',
      author_avatar: user.profile_picture_url ?? undefined,
      text,
      created_at: new Date().toISOString(),
    };
    setSelectedReview((prev) =>
      prev ? { ...prev, comments: [...(prev.comments || []), optimistic] } : prev
    );
    commentMentions.resetComment();

    createInteraction.mutate(
      {
        recipient_id: selectedReview.is_mine ? undefined : Number(selectedReview.author_id),
        interaction_type: 'BOOK_REVIEW_COMMENT',
        content: text,
        reference_id: Number(selectedReview.id),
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
              : prev
          );
          void queryClient.invalidateQueries({ queryKey: bookKeys.detail(workId) });
          void queryClient.invalidateQueries({ queryKey: friendsSectionKeys.detailsRoot });
        },
        onError: (err: unknown) => {
          setSelectedReview((prev) =>
            prev
              ? { ...prev, comments: (prev.comments || []).filter((c) => c.id !== tempId) }
              : prev
          );
          showTrackerToast(extractApiErrorMessage(err, 'Impossibile inviare il commento.'), 'warning');
        },
      }
    );
  }, [selectedReview, commentMentions, user, createInteraction, queryClient, workId]);

  const selectedOwnLog = useMemo(
    () => (selectedOwnLogId ? logs.find((l) => l.id === selectedOwnLogId) ?? null : null),
    [selectedOwnLogId, logs]
  );

  return {
    view, setView, selectedFriendId, setSelectedFriendId, selectedReview, setSelectedReview,
    selectedOwnLog, setSelectedOwnLogId, mapOwnLogToUnified, logs, quotes, friendsSection,
    sourceRatingValue, sourceRatingLabel: detail?.average_rating_source ?? null, myAverage,
    editingPrecision, reviewDate, setReviewDate, readingFormat, setReadingFormat,
    visibility, setVisibility, rating, setRating, review, setReview,
    privateNotes, setPrivateNotes, selectedTagIds, setSelectedTagIds, isSavingReview,
    openNewReview, openEditReview, handleSaveReview,
    isClearDialogOpen: clearTargetLogId !== null,
    confirmClearReview: (id: number) => setClearTargetLogId(id),
    executeClearReview,
    cancelClearReview: () => setClearTargetLogId(null),
    ...quotesState, commentMentions, handleSendComment,
  };
}
