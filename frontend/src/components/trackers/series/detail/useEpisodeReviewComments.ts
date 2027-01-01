// src/components/trackers/series/detail/useEpisodeReviewComments.ts
import React, { useEffect, useCallback, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { seriesKeys } from '@/hooks/queries/seriesKeys';
import { friendsSectionKeys } from '@/hooks/queries/bookKeys';
import type {
  UserEpisodeLog,
  UnifiedReviewData,
  ReviewComment,
} from '@/types/trackers';
import type { FriendMediaLogEntry } from '@/types/friendsSection';
import { useCreateInteractionMutation } from '@/hooks/useNotifications';
import { useAuth } from '@/context/AuthContext';
import { useCommentMentions } from '@/components/trackers/shared/detail/useCommentMentions';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { extractApiErrorMessage } from '@/utils/apiErrorUtils';
import { toMyEpisodeUnifiedReview } from './episodeDetailUtils';

interface UseEpisodeReviewCommentsProps {
  view: string;
  setView: (view: 'review_detail') => void;
  selectedReview: UnifiedReviewData | null;
  setSelectedReview: React.Dispatch<React.SetStateAction<UnifiedReviewData | null>>;
  logs: UserEpisodeLog[];
  friendEntries: ReadonlyArray<FriendMediaLogEntry>;
  initialReviewLogId?: number;
}

/**
 * Gestisce la navigazione diretta alla recensione episodio da notifica,
 * l'allineamento live dei commenti e l'invio ottimistico (0ms) dei nuovi commenti.
 */
export const useEpisodeReviewComments = ({
  view,
  setView,
  selectedReview,
  setSelectedReview,
  logs,
  friendEntries,
  initialReviewLogId,
}: UseEpisodeReviewCommentsProps) => {
  const { user } = useAuth();
  const createInteraction = useCreateInteractionMutation();
  const queryClient = useQueryClient();
  const commentMentions = useCommentMentions();

  // Apertura diretta da notifica Inbox (propria recensione; per amici gestito da locate-log in useEpisodeDetailLogic)
  useEffect(() => {
    if (initialReviewLogId && logs.length > 0 && !selectedReview) {
      const myLog = logs.find((l) => l.id === initialReviewLogId);
      if (myLog) {
        setSelectedReview(toMyEpisodeUnifiedReview(myLog, user?.id));
        setView('review_detail');
      }
    }
  }, [initialReviewLogId, logs, user?.id, selectedReview, setSelectedReview, setView]);

  // Allineamento automatico commenti aggiornati
  useEffect(() => {
    if (selectedReview && view === 'review_detail') {
      if (selectedReview.is_mine) {
        const updatedLog = logs.find((l) => l.id === selectedReview.id);
        if (updatedLog) {
          setSelectedReview((prev) =>
            prev ? { ...prev, comments: updatedLog.comments || [] } : null
          );
        }
      } else {
        const updatedEntry = friendEntries.find((e) => e.log_id === selectedReview.id);
        if (updatedEntry && !updatedEntry.is_private) {
          setSelectedReview((prev) =>
            prev
              ? {
                  ...prev,
                  comments: updatedEntry.comments.map((c) => ({
                    id: c.id,
                    author_id: c.author_id,
                    author_name: c.author_name,
                    author_avatar: c.author_avatar ?? undefined,
                    text: c.text,
                    created_at: c.created_at,
                  })),
                }
              : null
          );
        }
      }
    }
  }, [friendEntries, logs, selectedReview?.id, selectedReview?.is_mine, view, setSelectedReview]);

  // Reset del draft commento all'uscita o al cambio di recensione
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
  }, [view, selectedReview, commentMentions]);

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

    createInteraction.mutate(
      {
        interaction_type: 'EPISODE_REVIEW_COMMENT',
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
          void queryClient.invalidateQueries({
            queryKey: seriesKeys.detailsRoot,
            refetchType: 'active',
          });
          void queryClient.invalidateQueries({ queryKey: friendsSectionKeys.detailsRoot });
        },
        onSettled: () => {
          void queryClient.invalidateQueries({
            queryKey: seriesKeys.detailsRoot,
            refetchType: 'active',
          });
          void queryClient.invalidateQueries({ queryKey: friendsSectionKeys.detailsRoot });
        },
      }
    );
  }, [
    commentMentions,
    createInteraction,
    queryClient,
    selectedReview,
    setSelectedReview,
    user?.id,
    user?.profile_picture_url,
    user?.username,
  ]);

  return {
    commentMentions,
    handleSendComment,
  };
};
