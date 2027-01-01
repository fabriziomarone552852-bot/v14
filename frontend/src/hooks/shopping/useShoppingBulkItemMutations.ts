// src/hooks/shopping/useShoppingBulkItemMutations.ts
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  bulkCopyShoppingItems,
  bulkDeleteShoppingItems,
  bulkMoveShoppingItems,
  shoppingQueryKeys,
} from '@/api/shoppingApi';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import type {
  ShoppingItemsBulkDeleteResult,
  ShoppingItemsBulkMoveOrCopyResult,
  ShoppingListItem,
  ShoppingListSummary,
} from '@/types/shopping';
import {
  applyOptimisticBulkDelete,
  applyOptimisticBulkMoveOrCopy,
  formatBulkMoveOrCopyToastMessage,
  generateClientOperationId,
  predictBulkMoveOrCopyDiff,
} from './shoppingBulkUtils';

export interface BulkDeleteShoppingItemsArgs {
  listId: number;
  itemIds: number[];
}

export interface BulkMoveOrCopyShoppingItemsArgs {
  sourceListId: number;
  targetListId: number;
  itemIds: number[];
}

export const useShoppingBulkItemMutations = () => {
  const queryClient = useQueryClient();

  const bulkDeleteMutation = useMutation({
    mutationFn: ({ listId, itemIds }: BulkDeleteShoppingItemsArgs) =>
      bulkDeleteShoppingItems({
        shoppingListId: listId,
        itemIds,
        clientOperationId: generateClientOperationId(),
      }),
    onMutate: async ({ listId, itemIds }) => {
      await Promise.all([
        queryClient.cancelQueries({ queryKey: shoppingQueryKeys.items(listId) }),
        queryClient.cancelQueries({ queryKey: shoppingQueryKeys.lists() }),
      ]);
      const prevItems = queryClient.getQueriesData<ShoppingListItem[]>({
        queryKey: shoppingQueryKeys.items(listId),
      });
      const prevLists = queryClient.getQueriesData<ShoppingListSummary[]>({
        queryKey: shoppingQueryKeys.lists(),
      });
      applyOptimisticBulkDelete(queryClient, listId, itemIds);
      return { prevItems, prevLists, listId };
    },
    onError: (err, _vars, context) => {
      context?.prevItems?.forEach(([k, v]) => queryClient.setQueryData(k, v));
      context?.prevLists?.forEach(([k, v]) => queryClient.setQueryData(k, v));
      showTrackerToast(
        err instanceof Error ? err.message : 'Impossibile eliminare gli articoli selezionati.',
        'warning'
      );
    },
    onSuccess: (res: ShoppingItemsBulkDeleteResult, vars) => {
      if (!res._offlineQueued) {
        void Promise.all([
          queryClient.invalidateQueries({ queryKey: shoppingQueryKeys.lists() }),
          queryClient.invalidateQueries({ queryKey: shoppingQueryKeys.items(vars.listId) }),
          queryClient.invalidateQueries({ queryKey: shoppingQueryKeys.products() }),
        ]);
      }
    },
  });

  const buildMoveOrCopyMutation = (action: 'move' | 'copy') =>
    useMutation({
      mutationFn: ({ sourceListId, targetListId, itemIds }: BulkMoveOrCopyShoppingItemsArgs) => {
        const fn = action === 'move' ? bulkMoveShoppingItems : bulkCopyShoppingItems;
        return fn({
          sourceListId,
          targetListId,
          itemIds,
          clientOperationId: generateClientOperationId(),
        });
      },
      onMutate: async ({ sourceListId, targetListId, itemIds }) => {
        await Promise.all([
          queryClient.cancelQueries({ queryKey: shoppingQueryKeys.items(sourceListId) }),
          queryClient.cancelQueries({ queryKey: shoppingQueryKeys.items(targetListId) }),
          queryClient.cancelQueries({ queryKey: shoppingQueryKeys.lists() }),
        ]);
        const prevSourceItems = queryClient.getQueriesData<ShoppingListItem[]>({
          queryKey: shoppingQueryKeys.items(sourceListId),
        });
        const prevTargetItems = queryClient.getQueriesData<ShoppingListItem[]>({
          queryKey: shoppingQueryKeys.items(targetListId),
        });
        const prevLists = queryClient.getQueriesData<ShoppingListSummary[]>({
          queryKey: shoppingQueryKeys.lists(),
        });

        const prediction = predictBulkMoveOrCopyDiff(queryClient, {
          action,
          sourceListId,
          targetListId,
          itemIds,
        });
        applyOptimisticBulkMoveOrCopy(queryClient, sourceListId, prediction);
        return { prevSourceItems, prevTargetItems, prevLists, prediction };
      },
      onError: (err, _vars, context) => {
        context?.prevSourceItems?.forEach(([k, v]) => queryClient.setQueryData(k, v));
        context?.prevTargetItems?.forEach(([k, v]) => queryClient.setQueryData(k, v));
        context?.prevLists?.forEach(([k, v]) => queryClient.setQueryData(k, v));
        showTrackerToast(
          err instanceof Error
            ? err.message
            : action === 'move'
            ? 'Impossibile spostare gli articoli selezionati.'
            : 'Impossibile copiare gli articoli selezionati.',
          'warning'
        );
      },
      onSuccess: (res: ShoppingItemsBulkMoveOrCopyResult, vars, context) => {
        const effectiveResult = res._offlineQueued && context?.prediction ? context.prediction : res;
        const toast = formatBulkMoveOrCopyToastMessage(effectiveResult);
        if (toast) {
          showTrackerToast(toast.message, toast.type, toast.duration);
        }

        if (!res._offlineQueued) {
          if (context) {
            context.prevSourceItems.forEach(([k, v]) => queryClient.setQueryData(k, v));
            context.prevTargetItems.forEach(([k, v]) => queryClient.setQueryData(k, v));
            context.prevLists.forEach(([k, v]) => queryClient.setQueryData(k, v));
            applyOptimisticBulkMoveOrCopy(queryClient, vars.sourceListId, res);
          }
          void Promise.all([
            queryClient.invalidateQueries({ queryKey: shoppingQueryKeys.lists() }),
            queryClient.invalidateQueries({ queryKey: shoppingQueryKeys.items(vars.sourceListId) }),
            queryClient.invalidateQueries({ queryKey: shoppingQueryKeys.items(vars.targetListId) }),
          ]);
        }
      },
    });

  const bulkMoveMutation = buildMoveOrCopyMutation('move');
  const bulkCopyMutation = buildMoveOrCopyMutation('copy');

  return {
    bulkDeleteItems: bulkDeleteMutation.mutateAsync,
    bulkMoveItems: bulkMoveMutation.mutateAsync,
    bulkCopyItems: bulkCopyMutation.mutateAsync,
  };
};
