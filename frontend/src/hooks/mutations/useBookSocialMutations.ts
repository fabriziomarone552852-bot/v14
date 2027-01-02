// src/hooks/mutations/useBookSocialMutations.ts
// Mutazioni TanStack Query 0-GET per Possesso ("Ce l'ho"), Saghe N:M, Citazioni e Obiettivo Annuale Libri.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { booksApi } from '@/api/booksApi';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { bookKeys } from '@/hooks/queries/bookKeys';
import {
  applyCanonicalOwnershipMutation,
  applyCanonicalQuoteMutation,
  applyCanonicalSagaMutation,
  isOfflineQueuedBookResponse,
} from './bookCacheUpdates';
import type {
  BookOwnershipUpsertRequest,
  BookQuoteCreateRequest,
  BookQuoteUpdateRequest,
  BookSagaCreateRequest,
  BookSagaLinkWorkRequest,
  BookSagaUpdateRequest,
} from '@/types/bookSocial';
import type {
  BookDashboardStatsResponse,
  BookFullStatsResponse,
  BookYearlyGoalResponse,
  BookYearlyGoalUpdateRequest,
} from '@/types/bookStats';

export function useBookSocialMutations() {
  const queryClient = useQueryClient();

  const upsertOwnershipMutation = useMutation({
    mutationFn: ({ workId, payload }: { workId: number; payload: BookOwnershipUpsertRequest }) =>
      booksApi.upsertOwnership(workId, payload),
    onSuccess: (res) => {
      applyCanonicalOwnershipMutation(queryClient, res);
    },
    onError: (err: unknown) => {
      showTrackerToast(
        err instanceof Error ? err.message : 'Errore durante il salvataggio del possesso.',
        'warning'
      );
    },
  });

  const deleteOwnershipMutation = useMutation({
    mutationFn: ({
      workId,
      ownedFormat,
      ownershipId,
      bookEditionId,
    }: {
      workId: number;
      ownedFormat: string;
      ownershipId?: number | null;
      bookEditionId?: number | null;
    }) => booksApi.deleteOwnership(workId, ownedFormat, { ownershipId, bookEditionId }),
    onSuccess: (res) => {
      applyCanonicalOwnershipMutation(queryClient, res);
    },
    onError: (err: unknown) => {
      showTrackerToast(
        err instanceof Error ? err.message : 'Errore durante la rimozione del formato.',
        'warning'
      );
    },
  });

  const createSagaMutation = useMutation({
    mutationFn: (payload: BookSagaCreateRequest) => booksApi.createSaga(payload),
    onSuccess: (res) => {
      applyCanonicalSagaMutation(queryClient, res);
    },
    onError: (err: unknown) => {
      showTrackerToast(
        err instanceof Error ? err.message : 'Errore nella creazione della saga.',
        'warning'
      );
    },
  });

  const linkWorkToSagaMutation = useMutation({
    mutationFn: ({ sagaId, payload }: { sagaId: number; payload: BookSagaLinkWorkRequest }) =>
      booksApi.linkWorkToSaga(sagaId, payload),
    onSuccess: (res) => {
      applyCanonicalSagaMutation(queryClient, res);
    },
    onError: (err: unknown) => {
      showTrackerToast(
        err instanceof Error ? err.message : 'Errore nel collegamento alla saga.',
        'warning'
      );
    },
  });

  const updateSagaAdminMutation = useMutation({
    mutationFn: ({ sagaId, payload }: { sagaId: number; payload: BookSagaUpdateRequest }) =>
      booksApi.updateSagaAdmin(sagaId, payload),
    onSuccess: (res) => {
      applyCanonicalSagaMutation(queryClient, res);
    },
  });

  const unlinkWorkFromSagaAdminMutation = useMutation({
    mutationFn: ({ sagaId, workId }: { sagaId: number; workId: number }) =>
      booksApi.unlinkWorkFromSagaAdmin(sagaId, workId),
    onSuccess: (res) => {
      applyCanonicalSagaMutation(queryClient, res);
    },
  });

  const deleteSagaAdminMutation = useMutation({
    mutationFn: ({ sagaId, confirm }: { sagaId: number; confirm?: boolean }) =>
      booksApi.deleteSagaAdmin(sagaId, confirm),
    onSuccess: (res) => {
      applyCanonicalSagaMutation(queryClient, res);
    },
  });

  const createQuoteMutation = useMutation({
    mutationFn: ({ workId, payload }: { workId: number; payload: BookQuoteCreateRequest }) =>
      booksApi.createQuote(workId, payload),
    onSuccess: (res) => {
      applyCanonicalQuoteMutation(queryClient, res);
    },
  });

  const updateQuoteMutation = useMutation({
    mutationFn: ({ quoteId, payload }: { quoteId: number; payload: BookQuoteUpdateRequest }) =>
      booksApi.updateQuote(quoteId, payload),
    onSuccess: (res) => {
      applyCanonicalQuoteMutation(queryClient, res);
    },
  });

  const deleteQuoteMutation = useMutation({
    mutationFn: (quoteId: number) => booksApi.deleteQuote(quoteId),
    onSuccess: (res) => {
      applyCanonicalQuoteMutation(queryClient, res);
    },
  });

  const updateYearlyGoalMutation = useMutation({
    mutationFn: (payload: BookYearlyGoalUpdateRequest) => booksApi.updateYearlyGoal(payload),
    onSuccess: (goal) => {
      if (!goal || isOfflineQueuedBookResponse(goal)) return;
      queryClient.setQueryData<BookYearlyGoalResponse | undefined>(
        bookKeys.goal(),
        (prev) => (!prev || prev.year === goal.year ? goal : prev)
      );
      queryClient.setQueryData(bookKeys.goal(goal.year), goal);
      queryClient.setQueryData<BookDashboardStatsResponse | undefined>(
        bookKeys.stats(),
        (prev) => (prev && prev.year === goal.year ? { ...prev, goal } : prev)
      );
      queryClient.setQueryData<BookDashboardStatsResponse | undefined>(
        bookKeys.stats(goal.year),
        (prev) => (prev ? { ...prev, goal } : prev)
      );
      queryClient.setQueriesData<BookFullStatsResponse | undefined>(
        { queryKey: bookKeys.fullStatsAll() },
        (prev) => (prev && prev.goal.year === goal.year ? { ...prev, goal } : prev)
      );
    },
    onError: (err: unknown) => {
      showTrackerToast(
        err instanceof Error ? err.message : "Impossibile salvare l'obiettivo libri.",
        'warning'
      );
    },
  });

  return {
    upsertOwnership: upsertOwnershipMutation.mutate,
    upsertOwnershipAsync: upsertOwnershipMutation.mutateAsync,
    deleteOwnership: deleteOwnershipMutation.mutate,
    deleteOwnershipAsync: deleteOwnershipMutation.mutateAsync,
    createSaga: createSagaMutation.mutate,
    createSagaAsync: createSagaMutation.mutateAsync,
    linkWorkToSaga: linkWorkToSagaMutation.mutate,
    linkWorkToSagaAsync: linkWorkToSagaMutation.mutateAsync,
    updateSagaAdminAsync: updateSagaAdminMutation.mutateAsync,
    unlinkWorkFromSagaAdminAsync: unlinkWorkFromSagaAdminMutation.mutateAsync,
    deleteSagaAdminAsync: deleteSagaAdminMutation.mutateAsync,
    createQuote: createQuoteMutation.mutate,
    createQuoteAsync: createQuoteMutation.mutateAsync,
    updateQuote: updateQuoteMutation.mutate,
    updateQuoteAsync: updateQuoteMutation.mutateAsync,
    deleteQuote: deleteQuoteMutation.mutate,
    deleteQuoteAsync: deleteQuoteMutation.mutateAsync,
    updateYearlyGoal: updateYearlyGoalMutation.mutate,
    updateYearlyGoalAsync: updateYearlyGoalMutation.mutateAsync,
    isUpdatingGoal: updateYearlyGoalMutation.isPending,
  };
}
