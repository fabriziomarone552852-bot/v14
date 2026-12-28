// src/types/shoppingMutationsAndHooks.ts
import type {
  ItemBatchRecord,
  PinStatus,
  ShoppingConfigBundle,
  ShoppingGroupSummary,
  ShoppingListItem,
  ShoppingListSummary,
  ShoppingProductOption,
  ShoppingSupplierOption,
} from './shopping';
import type {
  ShoppingItemsBulkDeleteResult,
  ShoppingItemsBulkMoveOrCopyResult,
} from './shoppingPagedAndBulk';

/* =========================
 * API write payloads
 * ========================= */

export interface ShoppingPriceCreatePayload {
  productId: number;
  supplierId?: number | null;
  purchaseDate: string;
  price: number;
  currencyId?: number | null;
  offerFlagId?: number | null;
  expirationDate?: string | null;
}

export interface ShoppingGroupCreatePayload {
  name: string;
  description?: string;
  icon?: string;
}

export interface ShoppingGroupUpdatePayload {
  name?: string;
  description?: string;
  icon?: string;
}

export interface ShoppingListCreatePayload {
  name: string;
  description?: string | null;
  groupId?: number | null;
  visibilityId?: number | null;
  statusId?: number | null;
  isCompleted?: boolean;
  pinStatus?: PinStatus;
  isDefault?: boolean;
}

export interface ShoppingListUpdatePayload {
  name?: string;
  description?: string | null;
  groupId?: number | null;
  visibilityId?: number | null;
  statusId?: number | null;
  isCompleted?: boolean;
  pinStatus?: PinStatus;
  isDefault?: boolean;
}

export interface ShoppingListItemCreatePayload {
  shoppingListId: number;
  productName: string;
  brandName?: string | null;
  brandId?: number | null;
  quantity?: number | null;
  unitId?: number | null;
  notes?: string | null;
  brandNotes?: string | null;
  brand_notes?: string | null;
}

export interface ShoppingListItemUpdatePayload {
  shoppingListId?: number | null;
  productName?: string;
  brandName?: string | null;
  brandId?: number | null;
  quantity?: number | null;
  unitId?: number | null;
  notes?: string | null;
  brandNotes?: string | null;
  brand_notes?: string | null;
  isPurchased?: boolean;
}

export interface ToggleShoppingListItemPurchasedPayload {
  isPurchased: boolean;
}

export interface ShoppingSupplierCreatePayload {
  name?: string;
  nameNormalized?: string;
  typeCode?: number;
  statusId?: number | null;
}

export interface ShoppingSupplierUpdatePayload {
  name?: string;
  nameNormalized?: string;
  typeCode?: number;
  statusId?: number | null;
}

export interface ShoppingPriceUpdatePayload {
  supplierId?: number | null;
  purchaseDate?: string;
  price?: number;
  currencyId?: number | null;
  offerFlagId?: number | null;
  expirationDate?: string | null;
}

/* =========================
 * Mutation argument objects
 * ========================= */

export interface UpdateShoppingListArgs {
  id: number;
  data: ShoppingListUpdatePayload;
}

export interface UpdateShoppingListItemArgs {
  id: number;
  listId: number;
  data: ShoppingListItemUpdatePayload;
}

export interface DeleteShoppingListItemArgs {
  id: number;
  listId?: number;
}

export interface ToggleShoppingListItemPurchasedArgs {
  id: number;
  listId: number;
  data: ToggleShoppingListItemPurchasedPayload;
}

export interface UpdateShoppingSupplierArgs {
  id: number;
  data: ShoppingSupplierUpdatePayload;
}

export interface UpdateShoppingPriceArgs {
  priceId: number;
  data: ShoppingPriceUpdatePayload;
  listId?: number;
}

/* =========================
 * Hook contracts
 * ========================= */

export interface UseShoppingDataResult {
  lists: ShoppingListSummary[];
  groups: ShoppingGroupSummary[];
  activeListId: number | null;
  activeList: ShoppingListSummary | null;
  items: ShoppingListItem[];

  suppliers: ShoppingSupplierOption[];
  brands: ShoppingSupplierOption[];
  products: ShoppingProductOption[];
  config: ShoppingConfigBundle | null;

  listsLoading: boolean;
  groupsLoading: boolean;
  itemsLoading: boolean;
  suppliersLoading: boolean;
  brandsLoading: boolean;
  configLoading: boolean;
  productsLoading: boolean;

  isInitialLoading: boolean;
  isError: boolean;
  isPrimaryPaused?: boolean;
  isPrimaryFetching?: boolean;
  productsError?: boolean;
  productsPaused?: boolean;
  productsFetching?: boolean;

  setActiveListId: (id: number | null) => void;

  refreshLists: () => Promise<void>;
  refreshGroups: () => Promise<void>;
  refreshItems: (listId?: number | null) => Promise<void>;
  refreshSuppliers: () => Promise<void>;
  refreshBrands: () => Promise<void>;
  refreshConfig: () => Promise<void>;
  refreshProducts?: () => Promise<void>;
  refetchArchivePrimary?: () => Promise<void>;
}

export interface UseShoppingMutationsResult {
  createList: (payload: ShoppingListCreatePayload) => Promise<ShoppingListSummary>;
  updateList: (args: UpdateShoppingListArgs) => Promise<ShoppingListSummary>;
  deleteList: (id: number) => Promise<void>;

  createItem: (payload: ShoppingListItemCreatePayload) => Promise<ShoppingListItem>;
  updateItem: (args: UpdateShoppingListItemArgs) => Promise<ShoppingListItem>;
  deleteItem: (args: DeleteShoppingListItemArgs) => Promise<void>;

  bulkDeleteItems: (args: {
    listId: number;
    itemIds: number[];
  }) => Promise<ShoppingItemsBulkDeleteResult>;

  bulkMoveItems: (args: {
    sourceListId: number;
    targetListId: number;
    itemIds: number[];
  }) => Promise<ShoppingItemsBulkMoveOrCopyResult>;

  bulkCopyItems: (args: {
    sourceListId: number;
    targetListId: number;
    itemIds: number[];
  }) => Promise<ShoppingItemsBulkMoveOrCopyResult>;

  togglePurchased: (args: ToggleShoppingListItemPurchasedArgs) => Promise<ShoppingListItem>;

  createSupplier: (payload: ShoppingSupplierCreatePayload) => Promise<ShoppingSupplierOption>;
  updateSupplier: (args: UpdateShoppingSupplierArgs) => Promise<ShoppingSupplierOption>;
  deleteSupplier: (id: number, asType?: number) => Promise<void>;

  addInventoryBatch: (args: AddInventoryBatchArgs) => Promise<void>;
  updateInventoryBatch: (args: UpdateInventoryBatchArgs) => Promise<void>;
  deleteInventoryBatch: (args: DeleteInventoryBatchArgs) => Promise<void>;

  createQuickPriceBatch: (payload: QuickPriceBatchCreatePayload) => Promise<ItemBatchRecord[]>;

  createGroup: (payload: ShoppingGroupCreatePayload) => Promise<ShoppingGroupSummary>;
  updateGroup: (id: number, data: ShoppingGroupUpdatePayload) => Promise<ShoppingGroupSummary>;
  archiveGroup: (groupId: number) => Promise<ShoppingGroupSummary>;
  unarchiveGroup: (groupId: number) => Promise<ShoppingGroupSummary>;
  deleteGroup: (groupId: number) => Promise<void>;
}

export interface InventoryBatchCreatePayload {
  productId?: number;
  productName?: string;
  supplierId?: number | null;
  brandId?: number | null;
  brandName?: string | null;
  quantity?: number | null;
  unitId?: number | null;
  notes?: string | null;
  shoppingListId?: number | null;
  purchasePrice: number;
  currencyId?: number | null;
  offerFlagId?: number | null;
  isOnSale?: boolean;
  purchaseDate: string;
  expirationDate?: string | null;
}

export interface AddInventoryBatchArgs {
  itemId: number;
  listId: number;
  data: InventoryBatchCreatePayload;
}

export interface UpdateInventoryBatchArgs {
  batchId: number;
  listId: number;
  data: Partial<InventoryBatchCreatePayload>;
}

export interface DeleteInventoryBatchArgs {
  batchId: number;
  listId: number;
}

export interface QuickPriceRecordPayload {
  productName: string;
  brandName?: string | null;
  brandId?: number | null;
  supplierId?: number | null;
  supplierName?: string | null;
  unitId?: number | null;
  purchaseDate: string;
  quantityPurchased: number;
  purchasePrice: number;
  isOnSale?: boolean;
}

export interface QuickPriceBatchCreatePayload {
  shoppingListId?: number | null;
  records: QuickPriceRecordPayload[];
}
