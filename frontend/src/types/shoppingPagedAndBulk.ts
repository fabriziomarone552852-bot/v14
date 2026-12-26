// src/types/shoppingPagedAndBulk.ts
import type { ItemBatchRecord, ShoppingListItem } from './shopping';

export type BatchSortField =
  | 'purchaseDate'
  | 'productName'
  | 'purchasePrice'
  | 'unitPrice'
  | 'quantityPurchased'
  | 'id';

export type BatchSortOrder = 'asc' | 'desc';

export type BulkSkipReason = 'already_open_in_target' | 'duplicate_in_selection';

export interface FetchPagedInventoryBatchesParams {
  cursor?: string | null;
  limit?: number;
  sortBy?: BatchSortField;
  sortOrder?: BatchSortOrder;
  search?: string;
  startDate?: string;
  endDate?: string;
  todayRome?: boolean;
  supplierId?: number | null;
  brandId?: number | null;
  productId?: number | null;
  onlyOffers?: boolean;
  onlyAnomalies?: boolean;
  onlyPersonal?: boolean;
  adminView?: boolean;
}

export interface InventoryBatchesSummary {
  totalCount: number;
  personalCount?: number;
  unfilteredTotalCount: number;
  totalAmount: number;
  anomaliesCount: number;
  offersCount: number;
}

export interface PagedInventoryBatchesResult {
  items: ItemBatchRecord[];
  nextCursor: string | null;
  hasMore: boolean;
  cursorReset?: boolean;
  summary: InventoryBatchesSummary;
}

export interface ProductPriceSummaryRecord {
  productId: number;
  productName: string;
  batchCount: number;
  personalBatchCount?: number;
  lowestPrice: number | null;
  lowestSupplier: string | null;
  lowestDate: string | null;
  avgPrice: number | null;
  latestPrice: number | null;
  latestSupplier: string | null;
  latestDate: string | null;
  latestBrandName: string | null;
  unitName: string | null;
}

export interface ShoppingItemsBulkDeletePayload {
  itemIds: number[];
  shoppingListId?: number | null;
  clientOperationId?: string;
}

export interface ShoppingItemsBulkDeleteResult {
  deletedIds: number[];
  alreadyDeletedIds: number[];
  deletedCount: number;
  _offlineQueued?: boolean;
  _outboxId?: string;
}

export interface ShoppingItemsBulkMoveOrCopyPayload {
  sourceListId?: number | null;
  targetListId: number;
  itemIds: number[];
  clientOperationId?: string;
}

export interface BulkSkippedShoppingItem {
  sourceItemId: number;
  productName: string;
  nameNormalized: string;
  reason: BulkSkipReason;
}

export interface ShoppingItemsBulkMoveOrCopyResult {
  action: 'move' | 'copy';
  targetListId: number;
  processedItems: ShoppingListItem[];
  processedIds: number[];
  skippedItems: BulkSkippedShoppingItem[];
  processedCount: number;
  skippedCount: number;
  _offlineQueued?: boolean;
  _outboxId?: string;
}
