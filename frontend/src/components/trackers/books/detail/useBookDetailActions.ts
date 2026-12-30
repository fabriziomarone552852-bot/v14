// src/components/trackers/books/detail/useBookDetailActions.ts
// Azioni di eliminazione con conferma (sessioni/letture) e salvataggio copertina personalizzata per BookDetailModal.
import { useCallback } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { booksApi } from '@/api/booksApi';
import { useConfirm } from '@/context/ConfirmContext';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { bookKeys } from '@/hooks/queries/bookKeys';
import type { useBookMutations } from '@/hooks/mutations/useBookMutations';
import type { BookLogDetailItem, BookSessionPageItem } from '@/types/books';

export function useBookDetailActions(params: {
  canonicalWorkId: number | null;
  mutations: ReturnType<typeof useBookMutations>;
  setPositionMismatchNotice: (msg: string | null) => void;
}) {
  const { canonicalWorkId, mutations, setPositionMismatchNotice } = params;
  const { confirm } = useConfirm();
  const queryClient = useQueryClient();

  const handleDeleteSessionWithConfirm = useCallback(
    (session: BookSessionPageItem) => {
      confirm({
        title: 'Elimina sessione',
        message: 'Vuoi eliminare questa sessione di lettura? Le statistiche verranno aggiornate subito.',
        confirmText: 'Elimina',
        cancelText: 'Annulla',
        isDestructive: true,
        onConfirm: async () => {
          const res = await mutations.deleteSessionAsync(session.id);
          if (res.position_mismatch && res.position_mismatch_detail) {
            setPositionMismatchNotice(res.position_mismatch_detail);
          }
          if (canonicalWorkId) {
            void queryClient.invalidateQueries({ queryKey: bookKeys.sessions(canonicalWorkId) });
          }
        },
      });
    },
    [confirm, mutations, canonicalWorkId, queryClient, setPositionMismatchNotice]
  );

  const handleDeleteLogWithPreview = useCallback(
    async (log: BookLogDetailItem) => {
      try {
        const prev = await booksApi.previewDeleteLog(log.id);
        const msg = prev.is_current_cycle
          ? prev.will_reopen_to_reading
            ? 'Eliminando questa lettura il libro tornerà "In lettura" con le sue sessioni.'
            : 'Vuoi eliminare questa lettura completata?'
          : `Questa lettura fa parte di una lettura precedente e rimuoverà anche ${prev.sessions_to_delete_count} sessioni collegate. Vuoi continuare?`;

        confirm({
          title: 'Elimina lettura',
          message: msg,
          confirmText: 'Elimina lettura',
          cancelText: 'Annulla',
          isDestructive: true,
          onConfirm: async () => {
            await mutations.deleteLogAsync({ logId: log.id, confirm: true });
            if (canonicalWorkId) {
              void queryClient.invalidateQueries({
                queryKey: bookKeys.sessions(canonicalWorkId),
              });
            }
          },
        });
      } catch (err: unknown) {
        showTrackerToast(
          err instanceof Error ? err.message : 'Impossibile verificare la lettura da eliminare.',
          'warning'
        );
      }
    },
    [confirm, mutations, canonicalWorkId, queryClient]
  );

  const handleSaveCustomCover = useCallback(
    async (url: string) => {
      if (!canonicalWorkId) return;
      await mutations.patchTrackingAsync({
        workId: canonicalWorkId,
        payload: { custom_poster_path: url.trim() || null },
      });
      void queryClient.invalidateQueries({ queryKey: bookKeys.detail(canonicalWorkId) });
      showTrackerToast(url.trim() ? 'Copertina aggiornata' : 'Copertina ripristinata', 'success');
    },
    [canonicalWorkId, mutations, queryClient]
  );

  return {
    handleDeleteSessionWithConfirm,
    handleDeleteLogWithPreview,
    handleSaveCustomCover,
  };
}
