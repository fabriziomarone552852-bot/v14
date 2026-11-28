// frontend/src/hooks/usePersonalQuotes.ts
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { quotesApi } from '@/api/quotesApi';
import type {
  PersonalQuote,
  PersonalQuoteCreatePayload,
  PersonalQuoteUpdatePayload,
  PersonalQuotesOverviewResponse,
} from '@/types/quotes';

export const PERSONAL_QUOTES_QUERY_KEY = ['personalQuotes'];

const resolveDisplayAuthor = (author?: string | null): string => {
  const cleaned = (author ?? '').trim();
  return cleaned || 'Personale';
};

export const usePersonalQuotes = () => {
  return useQuery<PersonalQuotesOverviewResponse>({
    queryKey: PERSONAL_QUOTES_QUERY_KEY,
    queryFn: () => quotesApi.listPersonal(),
  });
};

export const useCreatePersonalQuote = (onErrorFeedback?: (msg: string) => void) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: PersonalQuoteCreatePayload) =>
      quotesApi.createPersonal(payload),
    onMutate: async (payload) => {
      await queryClient.cancelQueries({ queryKey: PERSONAL_QUOTES_QUERY_KEY });
      const previous = queryClient.getQueryData<PersonalQuotesOverviewResponse>(
        PERSONAL_QUOTES_QUERY_KEY
      );

      const optimisticItem: PersonalQuote = {
        id: -Date.now(),
        text: payload.text.trim(),
        author: payload.author?.trim() || null,
        display_author: resolveDisplayAuthor(payload.author),
        created_at: new Date().toISOString(),
        updated_at: null,
      };

      queryClient.setQueryData<PersonalQuotesOverviewResponse>(
        PERSONAL_QUOTES_QUERY_KEY,
        (old) => {
          const baseCount = old?.base_count ?? 0;
          const nextItems = [optimisticItem, ...(old?.items ?? [])];
          return {
            items: nextItems,
            base_items: old?.base_items ?? [],
            base_count: baseCount,
            personal_count: nextItems.length,
          };
        }
      );

      return { previous };
    },
    onError: (_err, _vars, context) => {
      if (context?.previous) {
        queryClient.setQueryData(PERSONAL_QUOTES_QUERY_KEY, context.previous);
      }
      onErrorFeedback?.('Impossibile salvare la citazione personale. Riprova.');
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: PERSONAL_QUOTES_QUERY_KEY });
      queryClient.invalidateQueries({ queryKey: ['dailyQuote'] });
    },
  });
};

export const useUpdatePersonalQuote = (onErrorFeedback?: (msg: string) => void) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: number;
      payload: PersonalQuoteUpdatePayload;
    }) => quotesApi.updatePersonal(id, payload),
    onMutate: async ({ id, payload }) => {
      await queryClient.cancelQueries({ queryKey: PERSONAL_QUOTES_QUERY_KEY });
      const previous = queryClient.getQueryData<PersonalQuotesOverviewResponse>(
        PERSONAL_QUOTES_QUERY_KEY
      );

      queryClient.setQueryData<PersonalQuotesOverviewResponse>(
        PERSONAL_QUOTES_QUERY_KEY,
        (old) => {
          if (!old) return old;
          const nextItems = old.items.map((item) => {
            if (item.id !== id) return item;
            const nextAuthor =
              payload.author !== undefined
                ? payload.author?.trim() || null
                : item.author;
            return {
              ...item,
              text: payload.text !== undefined ? payload.text.trim() : item.text,
              author: nextAuthor,
              display_author: resolveDisplayAuthor(nextAuthor),
              updated_at: new Date().toISOString(),
            };
          });
          return {
            ...old,
            items: nextItems,
            base_items: old.base_items ?? [],
          };
        }
      );

      return { previous };
    },
    onError: (_err, _vars, context) => {
      if (context?.previous) {
        queryClient.setQueryData(PERSONAL_QUOTES_QUERY_KEY, context.previous);
      }
      onErrorFeedback?.('Impossibile aggiornare la citazione personale. Riprova.');
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: PERSONAL_QUOTES_QUERY_KEY });
      queryClient.invalidateQueries({ queryKey: ['dailyQuote'] });
    },
  });
};

export const useDeletePersonalQuote = (onErrorFeedback?: (msg: string) => void) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: number) => quotesApi.deletePersonal(id),
    onMutate: async (id) => {
      await queryClient.cancelQueries({ queryKey: PERSONAL_QUOTES_QUERY_KEY });
      const previous = queryClient.getQueryData<PersonalQuotesOverviewResponse>(
        PERSONAL_QUOTES_QUERY_KEY
      );

      queryClient.setQueryData<PersonalQuotesOverviewResponse>(
        PERSONAL_QUOTES_QUERY_KEY,
        (old) => {
          if (!old) return old;
          const nextItems = old.items.filter((item) => item.id !== id);
          return {
            ...old,
            items: nextItems,
            base_items: old.base_items ?? [],
            personal_count: nextItems.length,
          };
        }
      );

      return { previous };
    },
    onError: (_err, _vars, context) => {
      if (context?.previous) {
        queryClient.setQueryData(PERSONAL_QUOTES_QUERY_KEY, context.previous);
      }
      onErrorFeedback?.('Impossibile eliminare la citazione personale. Riprova.');
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: PERSONAL_QUOTES_QUERY_KEY });
      queryClient.invalidateQueries({ queryKey: ['dailyQuote'] });
    },
  });
};
