// src/api/shopping/shoppingListsApi.ts
import type { InventoryBatchRow } from '@/types';
import type {
  PinStatus,
  ShoppingListCreatePayload,
  ShoppingListItem,
  ShoppingListItemCreatePayload,
  ShoppingListItemUpdatePayload,
  ShoppingListSummary,
  ShoppingListUpdatePayload,
  ShoppingItemsBulkDeletePayload,
  ShoppingItemsBulkDeleteResult,
  ShoppingItemsBulkMoveOrCopyPayload,
  ShoppingItemsBulkMoveOrCopyResult,
  BulkSkipReason,
} from '@/types/shopping';
import { apiRequest, toNumberOrNull } from './shoppingClient';

export type ShoppingListItemApi = {
  id: number;
  shopping_list_id: number;
  product_id: number;
  product_name: string;
  name_normalized: string;
  brand_id?: number | null;
  brand_name?: string | null;
  quantity?: number | string | null;
  unit_id?: number | null;
  unit_name?: string | null;
  unit_code_name?: string | null;
  notes?: string | null;
  brand_notes?: string | null;
  is_purchased: boolean;
  inventory_batches?: InventoryBatchRow[];
  created_at?: string;
  updated_at?: string | null;
};

export type ShoppingListSummaryApi = {
  id: number;
  name: string;
  description?: string | null;
  group_id?: number | null;
  group_name?: string | null;
  visibility_id: number;
  visibility_code_name?: string | null;
  status_id?: number | null;
  status_code_name?: string | null;
  is_completed?: boolean | null;
  pin_status?: string | null;
  is_default?: boolean | null;
  items?: ShoppingListItemApi[];
  open_items_count?: number;
  purchased_items_count?: number;
  total_items_count?: number;
};

export function normalizeShoppingListItem(item: ShoppingListItemApi): ShoppingListItem {
  return {
    id: Number(item.id),
    shoppingListId: Number(item.shopping_list_id),
    productId: Number(item.product_id),
    productName: item.product_name,
    nameNormalized: item.name_normalized,
    brandId: item.brand_id ?? null,
    brandName: item.brand_name ?? null,
    brandNotes: item.brand_notes ?? null,
    quantity: toNumberOrNull(item.quantity),
    unitId: item.unit_id ?? null,
    unitCodeName: item.unit_code_name ?? item.unit_name ?? null,
    isPurchased: Boolean(item.is_purchased),
    notes: item.notes ?? null,
    inventoryBatches: item.inventory_batches ?? [],
    createdAt: item.created_at ?? undefined,
    updatedAt: item.updated_at ?? undefined,
  };
}

export function normalizeShoppingListSummary(
  list: ShoppingListSummaryApi
): ShoppingListSummary {
  const items = list.items ?? [];
  const openItemsCount = list.open_items_count ?? items.filter((item) => !item.is_purchased).length;
  const purchasedItemsCount = list.purchased_items_count ?? items.filter((item) => item.is_purchased).length;
  const totalItemsCount = list.total_items_count ?? items.length;

  return {
    id: Number(list.id),
    name: list.name,
    description: list.description ?? null,
    groupId: list.group_id ?? null,
    groupName: list.group_name ?? null,
    visibilityId: Number(list.visibility_id),
    visibilityCodeName: list.visibility_code_name ?? null,
    statusId: list.status_id ?? null,
    statusCodeName: list.status_code_name ?? null,
    openItemsCount,
    purchasedItemsCount,
    totalItemsCount,
    isCompleted: Boolean(list.is_completed),
    pinStatus: (list.pin_status as PinStatus) ?? null,
    isDefault: Boolean(list.is_default),
    canEdit: true,
    canDelete: !list.is_default,
    canArchive: false,
    items: (list.items ?? []).map(normalizeShoppingListItem),
  };
}

export function serializeShoppingListPayload(
  payload: ShoppingListCreatePayload | ShoppingListUpdatePayload
) {
  return {
    ...(payload.name !== undefined ? { name: payload.name } : {}),
    ...(payload.description !== undefined
      ? { description: payload.description }
      : {}),
    ...(payload.groupId !== undefined ? { group_id: payload.groupId } : {}),
    ...(payload.visibilityId !== undefined
      ? { visibility_id: payload.visibilityId }
      : {}),
    ...(payload.statusId !== undefined ? { status_id: payload.statusId } : {}),
    ...(payload.isCompleted !== undefined ? { is_completed: payload.isCompleted } : {}),
    ...(payload.pinStatus !== undefined ? { pin_status: payload.pinStatus } : {}),
    ...(payload.isDefault !== undefined ? { is_default: payload.isDefault } : {}),
  };
}

export function serializeShoppingListItemCreatePayload(
  payload: ShoppingListItemCreatePayload
) {
  const brandNotes = payload.brandNotes !== undefined ? payload.brandNotes : payload.brand_notes;
  return {
    shopping_list_id: payload.shoppingListId,
    product_name: payload.productName,
    ...(payload.brandName !== undefined ? { brand_name: payload.brandName } : {}),
    ...(payload.brandId !== undefined ? { brand_id: payload.brandId } : {}),
    ...(payload.quantity !== undefined ? { quantity: payload.quantity } : {}),
    ...(payload.unitId !== undefined ? { unit_id: payload.unitId } : {}),
    ...(payload.notes !== undefined ? { notes: payload.notes } : {}),
    ...(brandNotes !== undefined ? { brand_notes: brandNotes } : {}),
  };
}

export function serializeShoppingListItemUpdatePayload(
  payload: ShoppingListItemUpdatePayload
) {
  const brandNotes = payload.brandNotes !== undefined ? payload.brandNotes : payload.brand_notes;
  return {
    ...(payload.shoppingListId !== undefined ? { shopping_list_id: payload.shoppingListId } : {}),
    ...(payload.productName !== undefined ? { product_name: payload.productName } : {}),
    ...(payload.brandName !== undefined ? { brand_name: payload.brandName } : {}),
    ...(payload.brandId !== undefined ? { brand_id: payload.brandId } : {}),
    ...(payload.quantity !== undefined ? { quantity: payload.quantity } : {}),
    ...(payload.unitId !== undefined ? { unit_id: payload.unitId } : {}),
    ...(payload.notes !== undefined ? { notes: payload.notes } : {}),
    ...(payload.isPurchased !== undefined ? { is_purchased: payload.isPurchased } : {}),
    ...(brandNotes !== undefined ? { brand_notes: brandNotes } : {}),
  };
}

export async function fetchShoppingLists(
  signal?: AbortSignal
): Promise<ShoppingListSummary[]> {
  const data = await apiRequest<ShoppingListSummaryApi[]>('/lists', {
    method: 'GET',
    signal,
  });

  return (data ?? []).map(normalizeShoppingListSummary);
}

export async function fetchShoppingListItems(
  listId: number,
  signal?: AbortSignal
): Promise<ShoppingListItem[]> {
  const data = await apiRequest<ShoppingListItemApi[]>('/items', {
    method: 'GET',
    params: { shopping_list_id: listId },
    signal,
  });

  return (data ?? []).map(normalizeShoppingListItem);
}

export async function createShoppingList(
  payload: ShoppingListCreatePayload
): Promise<ShoppingListSummary> {
  const data = await apiRequest<ShoppingListSummaryApi>('/lists', {
    method: 'POST',
    body: serializeShoppingListPayload(payload),
  });

  return normalizeShoppingListSummary(data);
}

export async function updateShoppingList(
  id: number,
  payload: ShoppingListUpdatePayload
): Promise<ShoppingListSummary> {
  const data = await apiRequest<ShoppingListSummaryApi>(`/lists/${id}`, {
    method: 'PATCH',
    body: serializeShoppingListPayload(payload),
  });

  return normalizeShoppingListSummary(data);
}

export async function deleteShoppingList(id: number): Promise<void> {
  await apiRequest<void>(`/lists/${id}`, {
    method: 'DELETE',
  });
}

export async function createShoppingListItem(
  payload: ShoppingListItemCreatePayload
): Promise<ShoppingListItem> {
  const data = await apiRequest<ShoppingListItemApi>('/items', {
    method: 'POST',
    body: serializeShoppingListItemCreatePayload(payload),
  });

  return normalizeShoppingListItem(data);
}

export async function updateShoppingListItem(
  id: number,
  _listId: number,
  payload: ShoppingListItemUpdatePayload
): Promise<ShoppingListItem> {
  const data = await apiRequest<ShoppingListItemApi>(`/items/${id}`, {
    method: 'PATCH',
    body: serializeShoppingListItemUpdatePayload(payload),
  });

  return normalizeShoppingListItem(data);
}

export async function deleteShoppingListItem(
  id: number
): Promise<void> {
  await apiRequest<void>(`/items/${id}`, {
    method: 'DELETE',
  });
}

export async function toggleShoppingListItemPurchased(
  id: number,
  payload: { isPurchased: boolean }
): Promise<ShoppingListItem> {
  const data = await apiRequest<ShoppingListItemApi>(`/items/${id}`, {
    method: 'PATCH',
    body: { is_purchased: payload.isPurchased },
  });
  return normalizeShoppingListItem(data);
}

interface RawBulkDeleteApi {
  deleted_ids?: number[];
  already_deleted_ids?: number[];
  deleted_count?: number;
  _offlineQueued?: boolean;
  _outboxId?: string;
}

interface RawBulkMoveOrCopyApi {
  action?: 'move' | 'copy';
  target_list_id?: number;
  processed_items?: ShoppingListItemApi[];
  processed_ids?: number[];
  skipped_items?: {
    source_item_id: number;
    product_name: string;
    name_normalized: string;
    reason: BulkSkipReason;
  }[];
  processed_count?: number;
  skipped_count?: number;
  _offlineQueued?: boolean;
  _outboxId?: string;
}

export async function bulkDeleteShoppingItems(
  payload: ShoppingItemsBulkDeletePayload
): Promise<ShoppingItemsBulkDeleteResult> {
  const data = await apiRequest<RawBulkDeleteApi>('/items/bulk-delete', {
    method: 'POST',
    body: {
      item_ids: payload.itemIds,
      ...(payload.shoppingListId != null ? { shopping_list_id: payload.shoppingListId } : {}),
      ...(payload.clientOperationId ? { client_operation_id: payload.clientOperationId } : {}),
    },
  });
  return {
    deletedIds: data.deleted_ids ?? [],
    alreadyDeletedIds: data.already_deleted_ids ?? [],
    deletedCount: Number(data.deleted_count ?? 0),
    _offlineQueued: data._offlineQueued,
    _outboxId: data._outboxId,
  };
}

function normalizeBulkMoveOrCopyResponse(
  data: RawBulkMoveOrCopyApi,
  fallbackAction: 'move' | 'copy',
  fallbackTargetListId: number
): ShoppingItemsBulkMoveOrCopyResult {
  const processedItems = (data.processed_items ?? []).map(normalizeShoppingListItem);
  const skippedItems = (data.skipped_items ?? []).map((s) => ({
    sourceItemId: Number(s.source_item_id),
    productName: s.product_name,
    nameNormalized: s.name_normalized,
    reason: s.reason,
  }));
  return {
    action: data.action ?? fallbackAction,
    targetListId: Number(data.target_list_id ?? fallbackTargetListId),
    processedItems,
    processedIds: data.processed_ids ?? processedItems.map((it) => it.id),
    skippedItems,
    processedCount: Number(data.processed_count ?? processedItems.length),
    skippedCount: Number(data.skipped_count ?? skippedItems.length),
    _offlineQueued: data._offlineQueued,
    _outboxId: data._outboxId,
  };
}

export async function bulkMoveShoppingItems(
  payload: ShoppingItemsBulkMoveOrCopyPayload
): Promise<ShoppingItemsBulkMoveOrCopyResult> {
  const data = await apiRequest<RawBulkMoveOrCopyApi>('/items/bulk-move', {
    method: 'POST',
    body: {
      ...(payload.sourceListId != null ? { source_list_id: payload.sourceListId } : {}),
      target_list_id: payload.targetListId,
      item_ids: payload.itemIds,
      ...(payload.clientOperationId ? { client_operation_id: payload.clientOperationId } : {}),
    },
  });
  return normalizeBulkMoveOrCopyResponse(data, 'move', payload.targetListId);
}

export async function bulkCopyShoppingItems(
  payload: ShoppingItemsBulkMoveOrCopyPayload
): Promise<ShoppingItemsBulkMoveOrCopyResult> {
  const data = await apiRequest<RawBulkMoveOrCopyApi>('/items/bulk-copy', {
    method: 'POST',
    body: {
      ...(payload.sourceListId != null ? { source_list_id: payload.sourceListId } : {}),
      target_list_id: payload.targetListId,
      item_ids: payload.itemIds,
      ...(payload.clientOperationId ? { client_operation_id: payload.clientOperationId } : {}),
    },
  });
  return normalizeBulkMoveOrCopyResponse(data, 'copy', payload.targetListId);
}
