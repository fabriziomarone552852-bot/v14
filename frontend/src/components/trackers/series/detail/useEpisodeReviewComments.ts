// src/components/trackers/series/detail/useEpisodeReviewComments.ts
import React, { useEffect, useCallback, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { seriesKeys } from '@/hooks/queries/seriesKeys';
import type {
  UserEpisodeLog,
  FriendEpisodeLog,
  UnifiedReviewData,
  ReviewComment,
} from '@/types/trackers';
import { useCreateInteractionMutation } from '@/hooks/useNotifications';
import { useAuth } from '@/context/AuthContext';
import { useCommentMentions } from '@/components/trackers/shared/detail/useCommentMentions';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { extractApiErrorMessage } from '@/utils/apiErrorUtils';
import {
  toMyEpisodeUnifiedReview,
  toFriendEpisodeUnifiedReview,
} from './episodeDetailUtils';

interface UseEpisodeReviewCommentsProps {
  view: string;
  setView: (view: 'review_detail') => void;
  selectedReview: UnifiedReviewData | null;
  setSelectedReview: React.Dispatch<React.SetStateAction<UnifiedReviewData | null>>;
  logs: UserEpisodeLog[];
  friendsLogsData: FriendEpisodeLog[];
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
  friendsLogsData,
  initialReviewLogId,
}: UseEpisodeReviewCommentsProps) => {
  const { user } = useAuth();
  const createInteraction = useCreateInteractionMutation();
  const queryClient = useQueryClient();
  const commentMentions = useCommentMentions();

  //Apertura diretta da notifica Inbox (deep-link)
  useEffect(() => {
    if (
      initialReviewLogId &&
      (logs.length > 0 || friendsLogsData.length > 0) &&
      !selectedReview
    ) {
      const myLog = logs.find((l) => l.id === initialReviewLogId);
      if (myLog) {
        setSelectedReview(toMyEpisodeUnifiedReview(myLog, user?.id));
        setView('review_detail');
        return;
      }

      const friendLog = friendsLogsData.find((l) => l.id === initialReviewLogId);
      if (friendLog) {
        setSelectedReview(toFriendEpisodeUnifiedReview(friendLog));
        setView('review_detail');
      }
    }
  }, [initialReviewLogId, logs, friendsLogsData, user?.id, selectedReview, setSelectedReview, setView]);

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
        const updatedLog = friendsLogsData.find((l) => l.id === selectedReview.id);
        if (updatedLog) {
          setSelectedReview((prev) =>
            prev ? { ...prev, comments: updatedLog.comments || [] } : null
          );
        }
      }
    }
  }, [friendsLogsData, logs, selectedReview, view, setSelectedReview]);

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
          void queryClient.invalidateQueries({ queryKey: ['trackers', 'episodes'] });
        },
        onSettled: () => {
          void queryClient.invalidateQueries({
            queryKey: seriesKeys.detailsRoot,
            refetchType: 'active',
          });
          void queryClient.invalidateQueries({ queryKey: ['trackers', 'episodes'] });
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
