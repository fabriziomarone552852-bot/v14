// src/components/trackers/books/detail/useBookReviewTabLogic.ts
// Logica completa per la tab "Recensioni & Citazioni" dei Libri (Blocco 7B-3-BIS):
// - Unico form inline dentro la scheda (come Film) per Nuova Recensione, Modifica, "L'ho letto" e "Inserimento Storico".
// - Date semplificate: Data fine + Inizio facoltativo, oppure "Non ricordo il giorno" -> solo Anno facoltativo.
// - Eliminare una recensione elimina anche la lettura (se ci sono sessioni nel ciclo torna "In lettura").
// - Zero note private, zero toast di successo/info.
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
  BookFormat,
  BookLogDetailItem,
  BookWorkDetailResponse,
} from '@/types/books';
import type { ReviewComment, UnifiedReviewData } from '@/types/trackers';
import type { ReviewVisibilityType } from '@/components/trackers/shared/detail/ReviewVisibilityBadge';
import { useBookQuotesState } from './useBookQuotesState';
import { useBookReviewFormState } from './useBookReviewFormState';

export type BookReviewViewState =
  | 'main'
  | 'my_reviews'
  | 'form'
  | 'friends_reviews'
  | 'friend_detail'
  | 'review_detail';

export type BookReviewFormPreset = 'standard' | 'historic' | 'reread';

export interface UseBookReviewTabLogicParams {
  workId: number;
  detail: BookWorkDetailResponse | null;
  initialView?: BookReviewViewState;
  initialFriendId?: number | null;
  initialReviewLogId?: number | null;
  initialFormPreset?: BookReviewFormPreset | null;
  initialEditLogId?: number | null;
  launchNonce?: number;
}

export function useBookReviewTabLogic({
  workId,
  detail,
  initialView = 'main',
  initialFriendId = null,
  initialReviewLogId = null,
  initialFormPreset = null,
  initialEditLogId = null,
  launchNonce = 0,
}: UseBookReviewTabLogicParams) {
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const mutations = useBookMutations();
  const createInteraction = useCreateInteractionMutation();
  const commentMentions = useCommentMentions();
  const quotesState = useBookQuotesState(workId);

  const logs = useMemo(() => detail?.logs ?? [], [detail?.logs]);
  const quotes = useMemo(() => detail?.quotes ?? [], [detail?.quotes]);
  const defaultFormat: BookFormat =
    detail?.tracking?.preferred_format === 'ebook' || detail?.tracking?.preferred_format === 'audiobook'
      ? detail.tracking.preferred_format
      : 'paper';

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
          {
            is_private: false,
            activity_date: log.finished_rome_date,
            activity_year: log.finished_year,
            activity_date_precision: log.finished_date_precision,
          },
          'book'
        ) ||
        '',
      comments: (log.comments || []).map((c) => ({ ...c, author_avatar: c.author_avatar ?? undefined })),
      tags: log.tags || [],
      is_mine: true,
      review_visibility: (log.review_visibility || 'friends_only') as ReviewVisibilityType,
      viewing_platform_name:
        log.reading_format === 'ebook'
          ? 'eBook'
          : log.reading_format === 'audiobook'
          ? 'Audiolibro'
          : log.reading_format
          ? 'Carta'
          : null,
      original_log: undefined,
    }),
    [user?.id]
  );

  const [view, setView] = useState<BookReviewViewState>(() => {
    if (initialReviewLogId) return 'review_detail';
    if (initialFriendId) return 'friend_detail';
    if (initialFormPreset || initialEditLogId) return 'form';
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

  const handleOpenForm = useCallback(() => setView('form'), []);
  const handleFormSaved = useCallback(() => setView('my_reviews'), []);

  // Stato form unificato estratto in `useBookReviewFormState`
  const formState = useBookReviewFormState({
    workId,
    detail,
    logsCount: logs.length,
    defaultFormat,
    onOpenForm: handleOpenForm,
    onSaved: handleFormSaved,
  });
  const { openEditReview, openCreateForm } = formState;

  // Dialog elimina recensione (= elimina lettura)
  const [deleteTargetLogId, setDeleteTargetLogId] = useState<number | null>(null);
  const lastHandledTriggerRef = useRef<string>('');

  // Trigger esterni (menu ⋮ Inserimento Storico, tab Lettura L'ho letto / Modifica, header Amici)
  useEffect(() => {
    const triggerKey = `${workId}:${launchNonce}:${initialEditLogId ?? ''}:${initialFormPreset ?? ''}:${initialFriendId ?? ''}:${initialView}`;
    if (lastHandledTriggerRef.current === triggerKey) return;

    if (initialEditLogId) {
      const targetLog = logs.find((l) => l.id === initialEditLogId);
      if (targetLog) {
        lastHandledTriggerRef.current = triggerKey;
        openEditReview(targetLog);
        return;
      }
      return;
    }
    lastHandledTriggerRef.current = triggerKey;
    if (initialFormPreset) {
      openCreateForm(initialFormPreset);
      return;
    }
    if (initialFriendId) {
      setSelectedFriendId(String(initialFriendId));
      setView('friend_detail');
    } else if (initialView === 'friends_reviews') {
      setView('friends_reviews');
    }
  }, [
    workId,
    launchNonce,
    initialEditLogId,
    initialFormPreset,
    initialFriendId,
    initialView,
    logs,
    openEditReview,
    openCreateForm,
  ]);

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

  const myAverage = useMemo(() => {
    const rated = logs.filter((l) => typeof l.rating === 'number' && l.rating > 0);
    if (rated.length === 0) return null;
    const sum = rated.reduce((acc, l) => acc + (l.rating ?? 0), 0);
    return Number((sum / rated.length / 2).toFixed(1));
  }, [logs]);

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

  const openNewReview = useCallback(() => {
    openCreateForm('standard');
  }, [openCreateForm]);

  // Eliminare una recensione elimina anche la lettura (se ci sono sessioni nel ciclo torna "In lettura")
  const executeDeleteReview = useCallback(async () => {
    if (!deleteTargetLogId) return;
    const targetId = deleteTargetLogId;
    setDeleteTargetLogId(null);
    try {
      await mutations.deleteLogAsync({ logId: targetId, confirm: true });
      if (selectedReview?.id === targetId) {
        setSelectedReview(null);
        setView('my_reviews');
      }
    } catch (err: unknown) {
      showTrackerToast(
        extractApiErrorMessage(err, 'Impossibile eliminare la recensione.'),
        'warning'
      );
    }
  }, [deleteTargetLogId, mutations, selectedReview?.id]);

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
    ...formState,
    openNewReview,
    isDeleteDialogOpen: deleteTargetLogId !== null,
    confirmDeleteReview: (id: number) => setDeleteTargetLogId(id),
    executeDeleteReview,
    cancelDeleteReview: () => setDeleteTargetLogId(null),
    ...quotesState, commentMentions, handleSendComment,
  };
}
