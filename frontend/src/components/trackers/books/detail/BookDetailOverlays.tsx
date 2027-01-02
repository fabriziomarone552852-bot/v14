// src/components/trackers/books/detail/BookDetailOverlays.tsx
// Modali secondari sovrapposti alla scheda Libro (tutti a z-[10050] con chiusura Esc prioritaria).
import React from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { bookKeys } from '@/hooks/queries/bookKeys';
import { AdminBookEditModal } from '@/components/admin/books/AdminBookEditModal';
import { PersonDetailModal } from '@/components/trackers/shared/detail/PersonDetailModal';
import { TrackerListManagerModal } from '@/components/trackers/shared/detail/TrackerListManagerModal';
import { TrackerListDetailModal } from '@/components/trackers/shared/detail/TrackerListDetailModal';
import { TrackerImageModal } from '@/components/trackers/shared/detail/TrackerImageModal';
import { BookAddChoiceModal } from '@/components/trackers/books/BookAddChoiceModal';
import { BookProgressModal } from '@/components/trackers/books/BookProgressModal';
import type { BookAuthorWorkItem, BookSummaryItem } from '@/types/books';
import { buildAuthorWorkPreviewGroup } from './bookDetailViewModel';
import { BookEditSessionModal } from './BookReadingHistoryModals';
import { BookOwnershipModal } from './BookOwnershipModal';
import { BookEditionAndSagaModal } from './BookEditionAndSagaModal';
import { BookRemoveConfirmModal } from './BookRemoveConfirmModal';
import type { useBookDetailModalLogic } from './useBookDetailModalLogic';

export interface BookDetailOverlaysProps {
  logic: ReturnType<typeof useBookDetailModalLogic>;
  title: string;
  coverUrl: string | null;
  summaryForModals: BookSummaryItem | null;
  allUserBooks: ReadonlyArray<BookSummaryItem>;
  activeAuthor: { name: string; olKey?: string | null } | null;
  onCloseAuthor: () => void;
  isSuperUser: boolean;
  isAdminEditOpen: boolean;
  onCloseAdminEdit: () => void;
}

export const BookDetailOverlays: React.FC<BookDetailOverlaysProps> = ({
  logic,
  title,
  coverUrl,
  summaryForModals,
  allUserBooks,
  activeAuthor,
  onCloseAuthor,
  isSuperUser,
  isAdminEditOpen,
  onCloseAdminEdit,
}) => {
  const queryClient = useQueryClient();
  const detail = logic.detail;

  const hasBookHistory = Boolean(
    (detail &&
      (detail.logs.length > 0 ||
        detail.abandoned_attempts.length > 0 ||
        detail.quotes.length > 0 ||
        detail.ownerships.length > 0 ||
        detail.sessions_page.items.length > 0)) ||
      logic.mergedSessions.length > 0 ||
      (summaryForModals && (summaryForModals.read_count > 0 || summaryForModals.is_obtained))
  );

  return (
    <>
      {logic.isListManagerOpen && logic.canonicalWorkId && (
        <TrackerListManagerModal
          isOpen={logic.isListManagerOpen}
          onClose={() => logic.setIsListManagerOpen(false)}
          bookWorkId={logic.canonicalWorkId}
          zIndexClass="z-[10050]"
        />
      )}

      {logic.listDetailId !== null && (
        <TrackerListDetailModal
          isOpen={logic.listDetailId !== null}
          onClose={() => logic.setListDetailId(null)}
          listId={logic.listDetailId}
          zIndexClass="z-[10050]"
        />
      )}

      {logic.isImageModalOpen && logic.isTracked && (
        <TrackerImageModal
          isOpen={logic.isImageModalOpen}
          onClose={() => logic.setIsImageModalOpen(false)}
          currentUrl={detail?.tracking?.custom_poster_path || coverUrl || ''}
          zIndexClass="z-[10050]"
          onSave={(url) => void logic.handleSaveCustomCover(url)}
        />
      )}

      {logic.isOwnershipModalOpen && logic.canonicalWorkId && detail && (
        <BookOwnershipModal
          isOpen={logic.isOwnershipModalOpen}
          onClose={() => logic.setIsOwnershipModalOpen(false)}
          workId={logic.canonicalWorkId}
          bookTitle={title}
          editions={detail.editions}
          activeReadingEditionId={detail.tracking?.edition_id ?? null}
          ownerships={detail.ownerships}
          onUpsertOwnership={(wid, payload) =>
            logic.mutations.upsertOwnershipAsync({ workId: wid, payload })
          }
          onDeleteOwnership={(wid, fmt, opts) =>
            logic.mutations.deleteOwnershipAsync({
              workId: wid,
              ownedFormat: fmt,
              ownershipId: opts?.ownershipId,
              bookEditionId: opts?.bookEditionId,
            })
          }
          onAddEdition={(wid, payload) =>
            logic.mutations.addEditionToWorkAsync({ workId: wid, payload })
          }
        />
      )}

      {logic.isEditionAndSagaOpen && logic.canonicalWorkId && detail?.tracking && (
        <BookEditionAndSagaModal
          isOpen={logic.isEditionAndSagaOpen}
          onClose={() => logic.setIsEditionAndSagaOpen(false)}
          workId={logic.canonicalWorkId}
          workTitle={title}
          workFirstYear={detail.first_published_year}
          editions={detail.editions}
          tracking={detail.tracking}
          currentBookSagas={detail.sagas}
          availableSagas={logic.sagasSummaryQuery.data ?? []}
          isSuperuser={Boolean(logic.user?.is_superuser)}
          onConfirmSwitchEdition={(wid, payload) =>
            logic.mutations.confirmSwitchEditionAsync({ workId: wid, payload })
          }
          onAddEdition={(wid, payload) =>
            logic.mutations.addEditionToWorkAsync({ workId: wid, payload })
          }
          onPatchTracking={(wid, payload) =>
            logic.mutations.patchTrackingAsync({ workId: wid, payload })
          }
          onCreateSaga={(payload) => logic.mutations.createSagaAsync(payload)}
          onLinkWorkToSaga={(sagaId, payload) =>
            logic.mutations.linkWorkToSagaAsync({ sagaId, payload })
          }
          onUnlinkWorkAdmin={(sagaId, wid) =>
            logic.mutations.unlinkWorkFromSagaAdminAsync({ sagaId, workId: wid })
          }
        />
      )}

      {logic.isRemoveConfirmOpen && logic.canonicalWorkId && (
        <BookRemoveConfirmModal
          isOpen={logic.isRemoveConfirmOpen}
          onClose={() => logic.setIsRemoveConfirmOpen(false)}
          hasHistory={hasBookHistory}
          onConfirmRemove={async (opts) => {
            await logic.mutations.removeFromLibraryAsync({
              workId: logic.canonicalWorkId!,
              ...opts,
            });
            logic.setIsRemoveConfirmOpen(false);
          }}
        />
      )}

      {logic.isProgressModalOpen && summaryForModals && (
        <BookProgressModal
          isOpen={logic.isProgressModalOpen}
          onClose={() => logic.setIsProgressModalOpen(false)}
          book={summaryForModals}
          isSubmitting={logic.mutations.isUpdatingProgress}
          zIndexClass="z-[10050]"
          onSubmitProgress={(wid, payload) =>
            logic.mutations.updateProgressAsync({ workId: wid, payload })
          }
          onCorrectSession={(sid, payload) =>
            logic.mutations.updateSessionAsync({ sessionId: sid, payload })
          }
          onOpenMarkAsRead={() => {
            logic.setIsProgressModalOpen(false);
            logic.openInlineReviewForm('standard');
          }}
        />
      )}

      <BookEditSessionModal
        session={logic.editingSession}
        onClose={() => logic.setEditingSession(null)}
        isSaving={false}
        onSave={async (sid, payload) => {
          const res = await logic.mutations.updateSessionAsync({ sessionId: sid, payload });
          if (res.position_mismatch && res.position_mismatch_detail) {
            logic.setPositionMismatchNotice(res.position_mismatch_detail);
          }
        }}
      />

      <BookAddChoiceModal
        isOpen={Boolean(logic.addChoiceState)}
        onClose={() => logic.setAddChoiceState(null)}
        group={logic.addChoiceState?.group ?? null}
        initialItem={logic.addChoiceState?.initialItem ?? null}
        isSubmitting={logic.mutations.isAddingBook}
        onConfirmAdd={logic.executeAddFromPreview}
      />

      <PersonDetailModal
        isOpen={Boolean(activeAuthor)}
        bookAuthor={activeAuthor}
        allUserBooks={allUserBooks}
        zIndexClass="z-[10060]"
        onClose={onCloseAuthor}
        onSelectBookWork={(item: BookAuthorWorkItem) => {
          onCloseAuthor();
          if (item.work_id != null) {
            if (item.work_id !== logic.canonicalWorkId) {
              logic.pushTarget({ mode: 'work', workId: item.work_id });
            }
            return;
          }
          logic.pushTarget({ mode: 'preview', group: buildAuthorWorkPreviewGroup(item) });
        }}
      />

      {isSuperUser && logic.canonicalWorkId && (
        <AdminBookEditModal
          isOpen={isAdminEditOpen}
          workId={logic.canonicalWorkId}
          onClose={onCloseAdminEdit}
          onSaved={() => {
            if (logic.canonicalWorkId) {
              void queryClient.invalidateQueries({
                queryKey: bookKeys.detail(logic.canonicalWorkId),
                refetchType: 'active',
              });
            }
            void queryClient.invalidateQueries({ queryKey: bookKeys.summary(), refetchType: 'active' });
          }}
        />
      )}
    </>
  );
};
