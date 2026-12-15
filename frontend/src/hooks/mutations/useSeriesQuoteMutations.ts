// src/hooks/mutations/useSeriesQuoteMutations.ts
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import type { TMDBSeries, SeriesQuote, GenericSuccessResponse } from '@/types/trackers';
import { seriesKeys } from '@/hooks/queries/seriesKeys';

interface QuoteCacheSnapshot {
  previousDetailQueries: [readonly unknown[], TMDBSeries | null | undefined][];
  previousQuotes: SeriesQuote[] | undefined;
}

/**
 * Hook dedicato alle citazioni degli episodi Serie TV (0ms Optimistic UI).
 */
export const useSeriesQuoteMutations = () => {
  const queryClient = useQueryClient();

  const snapshotQuoteCaches = async (): Promise<QuoteCacheSnapshot> => {
    await queryClient.cancelQueries({ queryKey: seriesKeys.detailsRoot });
    await queryClient.cancelQueries({ queryKey: ['trackers', 'quotes'] });

    return {
      previousDetailQueries: queryClient.getQueriesData<TMDBSeries | null>({
        queryKey: seriesKeys.detailsRoot,
      }),
      previousQuotes: queryClient.getQueryData<SeriesQuote[]>(['trackers', 'quotes']),
    };
  };

  const restoreQuoteCaches = (context?: QuoteCacheSnapshot) => {
    if (context?.previousDetailQueries) {
      context.previousDetailQueries.forEach(([key, data]) => queryClient.setQueryData(key, data));
    }
    if (context?.previousQuotes) {
      queryClient.setQueryData(['trackers', 'quotes'], context.previousQuotes);
    }
  };

  const invalidateQuoteCaches = () => {
    void queryClient.invalidateQueries({
      queryKey: seriesKeys.detailsRoot,
      refetchType: 'active',
    });
    void queryClient.invalidateQueries({ queryKey: ['trackers', 'quotes'] });
  };

  const addQuoteMutation = useMutation({
    mutationFn: async (payload: { episode_id: number; quote_text: string }) => {
      return await api.post<SeriesQuote>('/trackers/quotes', payload);
    },
    onMutate: async ({ episode_id, quote_text }) => {
      const snapshot = await snapshotQuoteCaches();
      const optimisticQuote: SeriesQuote = {
        id: Date.now(),
        episode_id,
        quote_text,
        created_at: new Date().toISOString(),
        series_title: '',
        season_number: 0,
        episode_number: 0,
      };

      queryClient.setQueriesData<TMDBSeries | null>({ queryKey: seriesKeys.detailsRoot }, (old) => {
        if (!old || !old.episodes) return old;
        return {
          ...old,
          episodes: old.episodes.map((ep) =>
            ep.id === episode_id ? { ...ep, quotes: [optimisticQuote, ...(ep.quotes || [])] } : ep
          ),
        };
      });

      queryClient.setQueryData<SeriesQuote[]>(['trackers', 'quotes'], (old = []) => [
        optimisticQuote,
        ...old,
      ]);

      return snapshot;
    },
    onError: (_err, _variables, context) => restoreQuoteCaches(context),
    onSettled: invalidateQuoteCaches,
  });

  const updateQuoteMutation = useMutation({
    mutationFn: async ({
      quote_id,
      payload,
    }: {
      quote_id: number;
      payload: { quote_text: string };
    }) => {
      return await api.patch<SeriesQuote>(`/trackers/quotes/${quote_id}`, payload);
    },
    onMutate: async ({ quote_id, payload }) => {
      const snapshot = await snapshotQuoteCaches();

      queryClient.setQueriesData<TMDBSeries | null>({ queryKey: seriesKeys.detailsRoot }, (old) => {
        if (!old || !old.episodes) return old;
        return {
          ...old,
          episodes: old.episodes.map((ep) => {
            if (!ep.quotes || !ep.quotes.some((q) => q.id === quote_id)) return ep;
            return {
              ...ep,
              quotes: ep.quotes.map((q) =>
                q.id === quote_id ? { ...q, quote_text: payload.quote_text } : q
              ),
            };
          }),
        };
      });

      queryClient.setQueryData<SeriesQuote[]>(['trackers', 'quotes'], (old = []) =>
        old.map((q) => (q.id === quote_id ? { ...q, quote_text: payload.quote_text } : q))
      );

      return snapshot;
    },
    onError: (_err, _variables, context) => restoreQuoteCaches(context),
    onSettled: invalidateQuoteCaches,
  });

  const deleteQuoteMutation = useMutation({
    mutationFn: async (quote_id: number) => {
      return await api.delete<GenericSuccessResponse | void>(`/trackers/quotes/${quote_id}`);
    },
    onMutate: async (quote_id) => {
      const snapshot = await snapshotQuoteCaches();

      queryClient.setQueriesData<TMDBSeries | null>({ queryKey: seriesKeys.detailsRoot }, (old) => {
        if (!old || !old.episodes) return old;
        return {
          ...old,
          episodes: old.episodes.map((ep) => {
            if (!ep.quotes || !ep.quotes.some((q) => q.id === quote_id)) return ep;
            return {
              ...ep,
              quotes: ep.quotes.filter((q) => q.id !== quote_id),
            };
          }),
        };
      });

      queryClient.setQueryData<SeriesQuote[]>(['trackers', 'quotes'], (old = []) =>
        old.filter((q) => q.id !== quote_id)
      );

      return snapshot;
    },
    onError: (_err, _variables, context) => restoreQuoteCaches(context),
    onSettled: invalidateQuoteCaches,
  });

  return {
    addQuote: addQuoteMutation.mutate,
    isAddingQuote: addQuoteMutation.isPending,
    updateQuote: updateQuoteMutation.mutate,
    isUpdatingQuote: updateQuoteMutation.isPending,
    deleteQuote: deleteQuoteMutation.mutate,
    isDeletingQuote: deleteQuoteMutation.isPending,
  };
};
