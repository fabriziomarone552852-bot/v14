// src/hooks/mutations/useBookMutations.ts
// Mutazioni TanStack Query 0-GET per Aggiunta, Progressi (coda per libro), Cambio Edizione,
// "L'ho letto", Stati, Correzioni ed Eliminazioni, e Big Book on-demand (Blocco 6).
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { booksApi } from '@/api/booksApi';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { bookKeys } from '@/hooks/queries/bookKeys';
import {
  clearPendingBookAddAlias,
  clearRemovedBookAliases,
  recordResolvedBookAdd,
} from '@/utils/bookLibraryMembership';
import {
  buildCanonicalSummaryFromIngest,
  buildOptimisticSummaryFromAdd,
  getBookAddDedupeKey,
  inFlightBookAdds,
} from './bookAddOptimisticUtils';
import {
  applyCanonicalBookMutation,
  invalidateBookDerivedAggregates,
  isOfflineQueuedBookResponse,
  removeSessionFromCaches,
  upsertBookSummaryItem,
} from './bookCacheUpdates';
import { enqueueBookProgressUpdate } from './bookProgressQueue';
import { useBookSocialMutations } from './useBookSocialMutations';
import type {
  BookEditionSwitchConfirmRequest,
  BookLogRecalculateRequest,
  BookLogUpdateRequest,
  BookProgressUpdateRequest,
  BookReadCompleteRequest,
  BookRestartOrRereadRequest,
  BookSessionUpdateRequest,
  BookSummaryItem,
  BookTrackingPatchRequest,
  BookWorkAddRequest,
  BookWorkDetailResponse,
  BookWorkEditionCreateRequest,
  BookWorkManualCreateRequest,
} from '@/types/books';

export function useBookMutations() {
  const queryClient = useQueryClient();
  const socialMutations = useBookSocialMutations();

  // --- Aggiunta & Creazione manuale (Blocco 2A / 7B-2-BIS: 0ms ottimistico + anti doppio-tocco) ---
  const addBookWorkMutation = useMutation({
    mutationFn: (payload: BookWorkAddRequest) => {
      const dedupeKey = getBookAddDedupeKey(payload);
      const existing = inFlightBookAdds.get(dedupeKey);
      if (existing) {
        return existing as ReturnType<typeof booksApi.addWork>;
      }
      const req = booksApi.addWork(payload).finally(() => {
        inFlightBookAdds.delete(dedupeKey);
      });
      inFlightBookAdds.set(dedupeKey, req);
      return req;
    },
    onMutate: async (payload) => {
      await queryClient.cancelQueries({ queryKey: bookKeys.summary() });
      const prevSummary = queryClient.getQueryData<BookSummaryItem[]>(bookKeys.summary());
      const tempWorkId = payload.existing_work_id ?? -Date.now();
      const optimisticItem = buildOptimisticSummaryFromAdd(payload, tempWorkId);
      const baseList = prevSummary ?? [];
      if (!baseList.some((b) => b.work_id === tempWorkId)) {
        queryClient.setQueryData<BookSummaryItem[]>(bookKeys.summary(), [optimisticItem, ...baseList]);
      }
      return { prevSummary, tempWorkId };
    },
    onSuccess: (created, payload, ctx) => {
      if (!created || isOfflineQueuedBookResponse(created)) return;
      if (ctx?.tempWorkId !== undefined && ctx.tempWorkId < 0 && created.work_id > 0) {
        recordResolvedBookAdd(ctx.tempWorkId, created.work_id);
      }
      const canonicalSummary = buildCanonicalSummaryFromIngest(created, payload);
      upsertBookSummaryItem(queryClient, canonicalSummary, ctx?.tempWorkId);
      void queryClient.invalidateQueries({ queryKey: bookKeys.summary(), refetchType: 'active' });
      void queryClient.invalidateQueries({ queryKey: bookKeys.statsAll(), refetchType: 'active' });
      invalidateBookDerivedAggregates(queryClient);
    },
    onError: (err: unknown, _payload, ctx) => {
      if (ctx?.tempWorkId !== undefined && ctx.tempWorkId < 0) {
        clearPendingBookAddAlias(ctx.tempWorkId);
      }
      if (ctx?.prevSummary) {
        queryClient.setQueryData(bookKeys.summary(), ctx.prevSummary);
      } else {
        queryClient.setQueryData<BookSummaryItem[]>(bookKeys.summary(), (prev) =>
          (prev ?? []).filter((b) => b.work_id !== ctx?.tempWorkId)
        );
      }
      showTrackerToast(
        err instanceof Error ? err.message : "Errore durante l'aggiunta del libro.",
        'warning'
      );
    },
  });

  const createManualBookWorkMutation = useMutation({
    mutationFn: (payload: BookWorkManualCreateRequest) => booksApi.createManualWork(payload),
    onSuccess: (created) => {
      if (!created || isOfflineQueuedBookResponse(created)) return;
      void queryClient.invalidateQueries({ queryKey: bookKeys.summary(), refetchType: 'active' });
      void queryClient.invalidateQueries({ queryKey: bookKeys.statsAll(), refetchType: 'active' });
      invalidateBookDerivedAggregates(queryClient);
    },
    onError: (err: unknown) => {
      showTrackerToast(
        err instanceof Error ? err.message : 'Errore durante la creazione manuale del libro.',
        'warning'
      );
    },
  });

  const addEditionToWorkMutation = useMutation({
    mutationFn: ({ workId, payload }: { workId: number; payload: BookWorkEditionCreateRequest }) =>
      booksApi.addEditionToWork(workId, payload),
    onSuccess: (createdEd, { workId }) => {
      if (!createdEd || isOfflineQueuedBookResponse(createdEd)) return;
      queryClient.setQueryData<BookWorkDetailResponse | undefined>(
        bookKeys.detail(workId),
        (prev) => {
          if (!prev) return prev;
          const exists = prev.editions.some((e) => e.id === createdEd.id);
          return {
            ...prev,
            editions: exists
              ? prev.editions.map((e) => (e.id === createdEd.id ? createdEd : e))
              : [...prev.editions, createdEd],
          };
        }
      );
      if (createdEd.work_id !== workId) {
        void queryClient.invalidateQueries({
          queryKey: bookKeys.detail(createdEd.work_id),
          refetchType: 'active',
        });
      }
    },
    onError: (err: unknown) => {
      showTrackerToast(
        err instanceof Error ? err.message : "Impossibile aggiungere l'edizione.",
        'warning'
      );
    },
  });

  // --- Big Book on-demand (Blocco 3: MAI chiamato in automatico, MAI persistito) ---
  const fetchSimilarLiveBigBookMutation = useMutation({
    mutationFn: ({ workId, limit }: { workId: number; limit?: number }) =>
      booksApi.fetchSimilarLiveBigBook(workId, { limit }),
  });

  // --- Progresso con coda FIFO per singolo libro e data Europe/Rome ---
  const updateProgressMutation = useMutation({
    mutationFn: ({ workId, payload }: { workId: number; payload: BookProgressUpdateRequest }) =>
      enqueueBookProgressUpdate(queryClient, workId, payload),
    onError: (err: unknown) => {
      showTrackerToast(
        err instanceof Error ? err.message : 'Errore nel salvataggio del progresso lettura.',
        'warning'
      );
    },
  });

  // --- Cambio edizione a tratti ---
  const confirmSwitchEditionMutation = useMutation({
    mutationFn: ({ workId, payload }: { workId: number; payload: BookEditionSwitchConfirmRequest }) =>
      booksApi.confirmSwitchEdition(workId, payload),
    onSuccess: (res) => applyCanonicalBookMutation(queryClient, res),
    onError: (err: unknown) => {
      showTrackerToast(err instanceof Error ? err.message : 'Impossibile cambiare edizione.', 'warning');
    },
  });

  // --- "L'ho letto" ---
  const completeReadMutation = useMutation({
    mutationFn: ({ workId, payload }: { workId: number; payload: BookReadCompleteRequest }) =>
      booksApi.completeRead(workId, payload),
    onSuccess: (res) => applyCanonicalBookMutation(queryClient, res),
    onError: (err: unknown) => {
      showTrackerToast(err instanceof Error ? err.message : 'Errore nel completare la lettura.', 'warning');
    },
  });

  // --- Modifica stato / totali / formato (0ms optimistic + risposta canonica 0 GET) ---
  const patchTrackingMutation = useMutation({
    mutationFn: ({ workId, payload }: { workId: number; payload: BookTrackingPatchRequest }) =>
      booksApi.patchTracking(workId, payload),
    onMutate: async ({ workId, payload }) => {
      await queryClient.cancelQueries({ queryKey: bookKeys.summary() });
      const prevSummary = queryClient.getQueryData<BookSummaryItem[]>(bookKeys.summary());
      if (prevSummary) {
        queryClient.setQueryData<BookSummaryItem[]>(
          bookKeys.summary(),
          prevSummary.map((b) =>
            b.work_id === workId
              ? {
                  ...b,
                  status: payload.status ?? b.status,
                  preferred_format: payload.preferred_format ?? b.preferred_format,
                  total_pages_override:
                    payload.total_pages_override !== undefined
                      ? payload.total_pages_override
                      : b.total_pages_override,
                  total_minutes_override:
                    payload.total_minutes_override !== undefined
                      ? payload.total_minutes_override
                      : b.total_minutes_override,
                }
              : b
          )
        );
      }
      return { prevSummary };
    },
    onError: (err: unknown, _vars, ctx) => {
      if (ctx?.prevSummary) {
        queryClient.setQueryData(bookKeys.summary(), ctx.prevSummary);
      }
      showTrackerToast(
        err instanceof Error ? err.message : 'Impossibile aggiornare il libro.',
        'warning'
      );
    },
    onSuccess: (res) => {
      applyCanonicalBookMutation(queryClient, res);
    },
  });

  const resumeReadingMutation = useMutation({
    mutationFn: (workId: number) => booksApi.resumeReading(workId),
    onSuccess: (res) => applyCanonicalBookMutation(queryClient, res),
    onError: (err: unknown) => {
      showTrackerToast(
        err instanceof Error ? err.message : 'Impossibile riprendere la lettura.',
        'warning'
      );
    },
  });

  const restartAfterDropMutation = useMutation({
    mutationFn: ({
      workId,
      payload,
    }: {
      workId: number;
      payload?: BookRestartOrRereadRequest;
    }) => booksApi.restartAfterDrop(workId, payload),
    onSuccess: (res) => applyCanonicalBookMutation(queryClient, res),
    onError: (err: unknown) => {
      showTrackerToast(
        err instanceof Error ? err.message : 'Impossibile ricominciare da capo.',
        'warning'
      );
    },
  });

  const startRereadMutation = useMutation({
    mutationFn: ({
      workId,
      payload,
    }: {
      workId: number;
      payload?: BookRestartOrRereadRequest;
    }) => booksApi.startReread(workId, payload),
    onSuccess: (res) => applyCanonicalBookMutation(queryClient, res),
    onError: (err: unknown) => {
      showTrackerToast(
        err instanceof Error ? err.message : 'Impossibile avviare la rilettura.',
        'warning'
      );
    },
  });

  // --- Correzioni ed eliminazioni sessioni / letture / rimozione libreria ---
  const updateSessionMutation = useMutation({
    mutationFn: ({ sessionId, payload }: { sessionId: number; payload: BookSessionUpdateRequest }) =>
      booksApi.updateSession(sessionId, payload),
    onSuccess: (res) => applyCanonicalBookMutation(queryClient, res),
  });

  const deleteSessionMutation = useMutation({
    mutationFn: (sessionId: number) => booksApi.deleteSession(sessionId),
    onSuccess: (res, sessionId) => {
      applyCanonicalBookMutation(queryClient, res);
      if (res && !isOfflineQueuedBookResponse(res)) {
        removeSessionFromCaches(queryClient, res.work_id, sessionId);
        void queryClient.invalidateQueries({
          queryKey: bookKeys.detail(res.work_id),
          refetchType: 'active',
        });
        void queryClient.invalidateQueries({
          queryKey: bookKeys.sessions(res.work_id),
          refetchType: 'active',
        });
      }
    },
  });

  const updateLogMutation = useMutation({
    mutationFn: ({ logId, payload }: { logId: number; payload: BookLogUpdateRequest }) =>
      booksApi.updateLog(logId, payload),
    onSuccess: (res) => applyCanonicalBookMutation(queryClient, res),
  });

  const recalculateLogResidualMutation = useMutation({
    mutationFn: ({ logId, payload }: { logId: number; payload: BookLogRecalculateRequest }) =>
      booksApi.recalculateLogResidual(logId, payload),
    onSuccess: (res) => applyCanonicalBookMutation(queryClient, res),
  });

  const deleteLogMutation = useMutation({
    mutationFn: ({ logId, confirm }: { logId: number; confirm?: boolean }) =>
      booksApi.deleteLog(logId, confirm),
    onSuccess: (res) => {
      applyCanonicalBookMutation(queryClient, res);
      if (res && !isOfflineQueuedBookResponse(res)) {
        void queryClient.invalidateQueries({
          queryKey: bookKeys.detail(res.work_id),
          refetchType: 'active',
        });
        void queryClient.invalidateQueries({
          queryKey: bookKeys.sessions(res.work_id),
          refetchType: 'active',
        });
      }
    },
  });

  const removeFromLibraryMutation = useMutation({
    mutationFn: ({
      workId,
      confirm,
      purgeHistory,
      confirmPurgeHistory,
    }: {
      workId: number;
      confirm?: boolean;
      purgeHistory?: boolean;
      confirmPurgeHistory?: boolean;
    }) =>
      booksApi.removeFromLibrary(workId, { confirm, purgeHistory, confirmPurgeHistory }),
    onSuccess: (res, vars) => {
      clearRemovedBookAliases(vars.workId);
      applyCanonicalBookMutation(queryClient, res);
    },
    onError: (err: unknown) => {
      showTrackerToast(
        err instanceof Error ? err.message : 'Errore nella rimozione del libro.',
        'warning'
      );
    },
  });

  return {
    addBookWork: addBookWorkMutation.mutate,
    addBookWorkAsync: addBookWorkMutation.mutateAsync,
    isAddingBook: addBookWorkMutation.isPending,
    createManualBookWork: createManualBookWorkMutation.mutate,
    createManualBookWorkAsync: createManualBookWorkMutation.mutateAsync,
    isCreatingManual: createManualBookWorkMutation.isPending,
    addEditionToWorkAsync: addEditionToWorkMutation.mutateAsync,
    isAddingEdition: addEditionToWorkMutation.isPending,
    fetchSimilarLiveBigBookAsync: fetchSimilarLiveBigBookMutation.mutateAsync,
    isFetchingSimilarLive: fetchSimilarLiveBigBookMutation.isPending,
    updateProgress: updateProgressMutation.mutate,
    updateProgressAsync: updateProgressMutation.mutateAsync,
    isUpdatingProgress: updateProgressMutation.isPending,
    confirmSwitchEditionAsync: confirmSwitchEditionMutation.mutateAsync,
    completeRead: completeReadMutation.mutate,
    completeReadAsync: completeReadMutation.mutateAsync,
    patchTracking: patchTrackingMutation.mutate,
    patchTrackingAsync: patchTrackingMutation.mutateAsync,
    resumeReadingAsync: resumeReadingMutation.mutateAsync,
    restartAfterDropAsync: restartAfterDropMutation.mutateAsync,
    startRereadAsync: startRereadMutation.mutateAsync,
    updateSessionAsync: updateSessionMutation.mutateAsync,
    deleteSessionAsync: deleteSessionMutation.mutateAsync,
    updateLogAsync: updateLogMutation.mutateAsync,
    recalculateLogResidualAsync: recalculateLogResidualMutation.mutateAsync,
    deleteLogAsync: deleteLogMutation.mutateAsync,
    removeFromLibraryAsync: removeFromLibraryMutation.mutateAsync,
    ...socialMutations,
  };
}
