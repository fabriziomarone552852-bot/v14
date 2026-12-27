import { useCallback, useEffect, useMemo, useState } from 'react';
import { useAuth } from '@/context/AuthContext';
import { useConfirm } from '@/context/ConfirmContext';
import { useDeleteReviewCommentMutation } from '@/hooks/useNotifications';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { extractApiErrorMessage } from '@/utils/apiErrorUtils';
import type { ReviewComment, UnifiedReviewData } from '@/types/trackers';

export function canDeleteReviewComment(
  comment: ReviewComment,
  review: UnifiedReviewData,
  currentUserId: number | string | null | undefined
): boolean {
  if (currentUserId === null || currentUserId === undefined || currentUserId === '') {
    return false;
  }
  const idStr = String(comment.id);
  if (!idStr || idStr.startsWith('temp-')) {
    return false;
  }
  const viewerIdStr = String(currentUserId);
  if (String(comment.author_id) === viewerIdStr) {
    return true;
  }
  if (review.is_mine || String(review.author_id) === viewerIdStr) {
    return true;
  }
  return false;
}

export const useReviewCommentDelete = (review: UnifiedReviewData) => {
  const { user } = useAuth();
  const { confirm } = useConfirm();
  const deleteCommentMutation = useDeleteReviewCommentMutation();

  const [deletedIds, setDeletedIds] = useState<string[]>([]);
  const [deletingCommentId, setDeletingCommentId] = useState<string | null>(null);

  useEffect(() => {
    setDeletedIds([]);
    setDeletingCommentId(null);
  }, [review.id]);

  const deletedSet = useMemo(() => new Set(deletedIds), [deletedIds]);

  const visibleComments = useMemo(
    () => (review.comments || []).filter((comment) => !deletedSet.has(String(comment.id))),
    [review.comments, deletedSet]
  );

  const canDeleteComment = useCallback(
    (comment: ReviewComment) => canDeleteReviewComment(comment, review, user?.id),
    [review, user?.id]
  );

  const handleRequestDeleteComment = useCallback(
    (comment: ReviewComment) => {
      if (!canDeleteReviewComment(comment, review, user?.id)) {
        return;
      }
      const numericId = Number(comment.id);
      if (!Number.isFinite(numericId) || numericId <= 0) {
        return;
      }

      confirm({
        title: 'Elimina commento',
        message:
          'Vuoi eliminare definitivamente questo commento? Sparirà dalla recensione e dalle relative notifiche.',
        confirmText: 'Elimina',
        cancelText: 'Annulla',
        isDestructive: true,
        onConfirm: async () => {
          const commentIdStr = String(comment.id);
          setDeletingCommentId(commentIdStr);
          try {
            await deleteCommentMutation.mutateAsync(numericId);
            setDeletedIds((prev) => (prev.includes(commentIdStr) ? prev : [...prev, commentIdStr]));
            showTrackerToast('Commento eliminato.', 'success');
          } catch (err: unknown) {
            showTrackerToast(
              extractApiErrorMessage(err, 'Impossibile eliminare il commento.'),
              'warning'
            );
          } finally {
            setDeletingCommentId((prev) => (prev === commentIdStr ? null : prev));
          }
        },
      });
    },
    [confirm, deleteCommentMutation, review, user?.id]
  );

  return {
    visibleComments,
    deletingCommentId,
    canDeleteComment,
    handleRequestDeleteComment,
  };
};
