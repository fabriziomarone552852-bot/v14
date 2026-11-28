// src/hooks/useTimeCapsules.ts
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { timeCapsulesApi } from '@/api/timeCapsulesApi';
import type {
  TimeCapsuleCreatePayload,
  TimeCapsuleOverviewResponse,
  TimeCapsuleResponse,
  TimeCapsuleSealReceiptResponse,
} from '@/types/timeCapsule';

interface TimeCapsuleMutationContext {
  previousOverview?: TimeCapsuleOverviewResponse;
}

export const TIME_CAPSULES_QUERY_KEY = ['time-capsules'] as const;

export const useTimeCapsules = () => {
  const queryClient = useQueryClient();

  const overviewQuery = useQuery<TimeCapsuleOverviewResponse>({
    queryKey: TIME_CAPSULES_QUERY_KEY,
    queryFn: async () => {
      const res = await timeCapsulesApi.getOverview();
      return res ?? { sealed_count: 0, unlocked: [] };
    },
  });

  const sealCapsule = useMutation<TimeCapsuleSealReceiptResponse, Error, TimeCapsuleCreatePayload>({
    mutationFn: async (payload) => {
      const res = await timeCapsulesApi.create(payload);
      if (!res) throw new Error('Errore durante la sigillatura della capsula.');
      return res;
    },
    onSuccess: (receipt) => {
      queryClient.setQueryData<TimeCapsuleOverviewResponse>(
        TIME_CAPSULES_QUERY_KEY,
        (prev) => ({
          sealed_count: receipt.sealed_count,
          unlocked: prev?.unlocked ?? [],
        })
      );
      queryClient.invalidateQueries({ queryKey: TIME_CAPSULES_QUERY_KEY });
    },
  });

  const deleteCapsule = useMutation<void, Error, number, TimeCapsuleMutationContext>({
    mutationFn: async (capsuleId) => {
      await timeCapsulesApi.remove(capsuleId);
    },
    onMutate: async (capsuleId) => {
      await queryClient.cancelQueries({ queryKey: TIME_CAPSULES_QUERY_KEY });
      const previousOverview = queryClient.getQueryData<TimeCapsuleOverviewResponse>(
        TIME_CAPSULES_QUERY_KEY
      );

      if (previousOverview) {
        queryClient.setQueryData<TimeCapsuleOverviewResponse>(TIME_CAPSULES_QUERY_KEY, {
          ...previousOverview,
          unlocked: previousOverview.unlocked.filter((item) => item.id !== capsuleId),
        });
      }

      return { previousOverview };
    },
    onError: (_err, _capsuleId, context) => {
      if (context?.previousOverview) {
        queryClient.setQueryData<TimeCapsuleOverviewResponse>(
          TIME_CAPSULES_QUERY_KEY,
          context.previousOverview
        );
      }
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: TIME_CAPSULES_QUERY_KEY });
    },
  });

  const markAsRead = useMutation<TimeCapsuleResponse | null, Error, number, TimeCapsuleMutationContext>({
    mutationFn: async (capsuleId) => {
      return await timeCapsulesApi.markAsRead(capsuleId);
    },
    onMutate: async (capsuleId) => {
      await queryClient.cancelQueries({ queryKey: TIME_CAPSULES_QUERY_KEY });
      const previousOverview = queryClient.getQueryData<TimeCapsuleOverviewResponse>(
        TIME_CAPSULES_QUERY_KEY
      );

      if (previousOverview) {
        const readTimestamp = new Date().toISOString();
        queryClient.setQueryData<TimeCapsuleOverviewResponse>(TIME_CAPSULES_QUERY_KEY, {
          ...previousOverview,
          unlocked: previousOverview.unlocked.map((item) =>
            item.id === capsuleId && !item.read_at ? { ...item, read_at: readTimestamp } : item
          ),
        });
      }

      return { previousOverview };
    },
    onSuccess: (updated) => {
      if (!updated) return;
      queryClient.setQueryData<TimeCapsuleOverviewResponse>(
        TIME_CAPSULES_QUERY_KEY,
        (prev) =>
          prev
            ? {
                ...prev,
                unlocked: prev.unlocked.map((item) =>
                  item.id === updated.id ? updated : item
                ),
              }
            : prev
      );
    },
    onError: (_err, _capsuleId, context) => {
      if (context?.previousOverview) {
        queryClient.setQueryData<TimeCapsuleOverviewResponse>(
          TIME_CAPSULES_QUERY_KEY,
          context.previousOverview
        );
      }
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: TIME_CAPSULES_QUERY_KEY });
    },
  });

  const unlockedCapsules = overviewQuery.data?.unlocked ?? [];
  const unreadUnlockedCount = unlockedCapsules.filter((item) => !item.read_at).length;

  return {
    sealedCount: overviewQuery.data?.sealed_count ?? 0,
    unlockedCapsules,
    unreadUnlockedCount,
    hasUnreadUnlocked: unreadUnlockedCount > 0,
    isLoading: overviewQuery.isLoading,
    isError: overviewQuery.isError,
    refetch: overviewQuery.refetch,
    sealCapsule,
    markAsRead,
    deleteCapsule,
  };
};
