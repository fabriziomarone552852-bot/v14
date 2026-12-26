// src/hooks/shopping/shoppingBulkUtils.ts
import type { QueryClient } from '@tanstack/react-query';
import { shoppingQueryKeys } from '@/api/shoppingApi';
import type {
  BulkSkippedShoppingItem,
  ShoppingItemsBulkMoveOrCopyResult,
  ShoppingListItem,
  ShoppingListSummary,
} from '@/types/shopping';
import type { TrackerToastType } from '@/components/trackers/shared/TrackerToast';

export function generateClientOperationId(): string {
  return `op_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
}

function normalizeItemKey(item: Pick<ShoppingListItem, 'nameNormalized' | 'productName' | 'brandName'>): string {
  const direct = (item.nameNormalized || '').trim().toLowerCase().replace(/\s+/g, ' ');
  if (direct) return direct;
  const prod = (item.productName || '').trim().toLowerCase().replace(/\s+/g, ' ');
  const brand = (item.brandName || '').trim().toLowerCase().replace(/\s+/g, ' ');
  return brand ? `${prod} (${brand})` : prod;
}

function readCachedItemsForList(queryClient: QueryClient, listId: number | null): ShoppingListItem[] {
  if (listId == null) return [];
  const itemQueries = queryClient.getQueriesData<ShoppingListItem[]>({
    queryKey: shoppingQueryKeys.items(listId),
  });
  for (const [, arr] of itemQueries) {
    if (Array.isArray(arr) && arr.length > 0) return arr;
  }
  const listQueries = queryClient.getQueriesData<ShoppingListSummary[]>({
    queryKey: shoppingQueryKeys.lists(),
  });
  for (const [, lists] of listQueries) {
    const found = lists?.find((l) => l.id === listId);
    if (found?.items) return found.items;
  }
  for (const [, arr] of itemQueries) {
    if (Array.isArray(arr)) return arr;
  }
  return [];
}

export function predictBulkMoveOrCopyDiff(
  queryClient: QueryClient,
  args: {
    action: 'move' | 'copy';
    sourceListId: number | null;
    targetListId: number;
    itemIds: number[];
  }
): ShoppingItemsBulkMoveOrCopyResult {
  const { action, sourceListId, targetListId, itemIds } = args;
  const sourceItems = readCachedItemsForList(queryClient, sourceListId);
  const sourceById = new Map<number, ShoppingListItem>(sourceItems.map((it) => [it.id, it]));

  const targetItems = readCachedItemsForList(queryClient, targetListId);
  const openNamesInTarget = new Set<string>(
    targetItems.filter((it) => !it.isPurchased).map((it) => normalizeItemKey(it))
  );

  const seenIds = new Set<number>();
  const seenNames = new Set<string>();
  const processedItems: ShoppingListItem[] = [];
  const processedIds: number[] = [];
  const skippedItems: BulkSkippedShoppingItem[] = [];
  const baseTempId = -Date.now();

  itemIds.forEach((rawId, idx) => {
    const src = sourceById.get(rawId);
    if (!src) return;
    const norm = normalizeItemKey(src);
    const label = (src.nameNormalized || src.productName || 'articolo').trim();

    if (seenIds.has(rawId) || seenNames.has(norm)) {
      skippedItems.push({
        sourceItemId: rawId,
        productName: label,
        nameNormalized: norm,
        reason: 'duplicate_in_selection',
      });
      return;
    }

    seenIds.add(rawId);
    if (openNamesInTarget.has(norm)) {
      skippedItems.push({
        sourceItemId: rawId,
        productName: label,
        nameNormalized: norm,
        reason: 'already_open_in_target',
      });
      return;
    }

    seenNames.add(norm);
    processedIds.push(rawId);

    if (action === 'copy') {
      openNamesInTarget.add(norm);
      processedItems.push({
        ...src,
        id: baseTempId - idx,
        shoppingListId: targetListId,
        isPurchased: false,
        inventoryBatches: [],
      });
    } else {
      if (!src.isPurchased) {
        openNamesInTarget.add(norm);
      }
      processedItems.push({
        ...src,
        shoppingListId: targetListId,
      });
    }
  });

  return {
    action,
    targetListId,
    processedItems,
    processedIds,
    skippedItems,
    processedCount: processedIds.length,
    skippedCount: skippedItems.length,
  };
}

export function applyOptimisticBulkDelete(
  queryClient: QueryClient,
  listId: number,
  itemIds: ReadonlyArray<number>
): void {
  const idSet = new Set(itemIds);
  let removedOpen = 0;
  let removedPurchased = 0;

  const existing = readCachedItemsForList(queryClient, listId);
  for (const it of existing) {
    if (idSet.has(it.id)) {
      if (it.isPurchased) removedPurchased += 1;
      else removedOpen += 1;
    }
  }

  queryClient.setQueriesData<ShoppingListItem[]>(
    { queryKey: shoppingQueryKeys.items(listId) },
    (old) => (old ? old.filter((it) => !idSet.has(it.id)) : old)
  );

  queryClient.setQueriesData<ShoppingListSummary[]>(
    { queryKey: shoppingQueryKeys.lists() },
    (old) =>
      old
        ? old.map((list) => {
            if (list.id !== listId) return list;
            return {
              ...list,
              openItemsCount: Math.max(0, (list.openItemsCount ?? 0) - removedOpen),
              purchasedItemsCount: Math.max(0, (list.purchasedItemsCount ?? 0) - removedPurchased),
              totalItemsCount: Math.max(
                0,
                (list.totalItemsCount ?? 0) - (removedOpen + removedPurchased)
              ),
              items: list.items ? list.items.filter((it) => !idSet.has(it.id)) : list.items,
            };
          })
        : old
  );
}

export function applyOptimisticBulkMoveOrCopy(
  queryClient: QueryClient,
  sourceListId: number | null,
  prediction: ShoppingItemsBulkMoveOrCopyResult
): void {
  if (prediction.processedCount === 0) return;

  const movedIdSet = new Set(prediction.processedIds);
  const addedOpen = prediction.processedItems.filter((it) => !it.isPurchased).length;
  const addedPurchased = prediction.processedItems.length - addedOpen;

  if (prediction.action === 'move' && sourceListId != null && sourceListId !== prediction.targetListId) {
    queryClient.setQueriesData<ShoppingListItem[]>(
      { queryKey: shoppingQueryKeys.items(sourceListId) },
      (old) => (old ? old.filter((it) => !movedIdSet.has(it.id)) : old)
    );
  }

  queryClient.setQueriesData<ShoppingListItem[]>(
    { queryKey: shoppingQueryKeys.items(prediction.targetListId) },
    (old) => {
      if (!old) return prediction.processedItems;
      const existingIds = new Set(old.map((it) => it.id));
      const fresh = prediction.processedItems.filter((it) => !existingIds.has(it.id));
      return [...fresh, ...old];
    }
  );

  queryClient.setQueriesData<ShoppingListSummary[]>(
    { queryKey: shoppingQueryKeys.lists() },
    (old) => {
      if (!old) return old;
      return old.map((list) => {
        if (prediction.action === 'move' && sourceListId != null && list.id === sourceListId) {
          return {
            ...list,
            openItemsCount: Math.max(0, (list.openItemsCount ?? 0) - addedOpen),
            purchasedItemsCount: Math.max(0, (list.purchasedItemsCount ?? 0) - addedPurchased),
            totalItemsCount: Math.max(
              0,
              (list.totalItemsCount ?? 0) - prediction.processedItems.length
            ),
            items: list.items ? list.items.filter((it) => !movedIdSet.has(it.id)) : list.items,
          };
        }
        if (list.id === prediction.targetListId) {
          const prevItems = list.items ?? [];
          const existingIds = new Set(prevItems.map((it) => it.id));
          const fresh = prediction.processedItems.filter((it) => !existingIds.has(it.id));
          return {
            ...list,
            openItemsCount: (list.openItemsCount ?? 0) + addedOpen,
            purchasedItemsCount: (list.purchasedItemsCount ?? 0) + addedPurchased,
            totalItemsCount: (list.totalItemsCount ?? 0) + fresh.length,
            items: list.items ? [...fresh, ...prevItems] : list.items,
          };
        }
        return list;
      });
    }
  );
}

export function formatBulkMoveOrCopyToastMessage(
  result: Pick<
    ShoppingItemsBulkMoveOrCopyResult,
    'action' | 'processedCount' | 'skippedCount' | 'skippedItems'
  >
): { message: string; type: TrackerToastType; duration: number } {
  const { action, processedCount, skippedCount, skippedItems } = result;

  if (processedCount === 0 && skippedCount > 0) {
    return {
      message: 'Tutti gli articoli sono già nella lista',
      type: 'info',
      duration: 3200,
    };
  }

  const verbSingular = action === 'copy' ? 'articolo copiato' : 'articolo spostato';
  const verbPlural = action === 'copy' ? 'articoli copiati' : 'articoli spostati';
  const processedLabel =
    processedCount === 1 ? `1 ${verbSingular}` : `${processedCount} ${verbPlural}`;

  if (skippedCount === 0) {
    return {
      message: processedLabel,
      type: 'success',
      duration: 2500,
    };
  }

  const names = skippedItems.map((s) => s.productName.trim()).filter(Boolean);
  const preview = names.slice(0, 3).join(', ');
  const extra = names.length > 3 ? ` + altri ${names.length - 3}` : '';
  const skippedLabel =
    skippedCount === 1
      ? `1 già presente: ${preview}`
      : `${skippedCount} già presenti: ${preview}${extra}`;

  return {
    message: `${processedLabel}, ${skippedLabel}`,
    type: 'info',
    duration: 4200,
  };
}
