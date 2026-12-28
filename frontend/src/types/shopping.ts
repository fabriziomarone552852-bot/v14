// src/types/shopping.ts

/* =========================
 * Shared primitives
 * ========================= */

export type ShoppingViewMode = 'items' | 'bulk-purchase';

export interface ConfigOption {
  id: number;
  codeName: string;
  codeValue?: string | null;
  displayName?: string | null;
  description?: string | null;
  sortOrder?: number | null;
  isActive?: boolean;
}

export interface ShoppingGroupSummary {
  id: number;
  name: string;
  description?: string | null;
  icon?: string | null;
  ownerId?: number | null;
  statusId?: number | null;
  visibilityId?: number | null;
  canEdit?: boolean;
  canDelete?: boolean;
  userRole?: string | null;
  archivedAt?: string | null;
  isArchived?: boolean;
  members?: ShoppingGroupMember[];
  memberCount?: number;
}



/** @deprecated Usa ShoppingGroupSummary */
export type ShoppingGroup = ShoppingGroupSummary;

export interface ShoppingGroupMember {
  id: number;
  groupId: number;
  userId: number;
  username: string;
  email: string;
  roleId: number;
  roleCode: string;
  roleDisplayName: string;
  createdAt: string;
}

export interface ShoppingGroupMemberInvitePayload {
  username?: string;
  email?: string;
  roleCode: string;
}

export interface PendingGroupInvite {
  type: 'username' | 'email';
  value: string;
  roleCode: string;
}


export interface ShoppingGroupMemberRoleUpdatePayload {
  roleCode: string;
}

export interface SupplierPriceSummary {
  supplierId?: number | null;
  supplierName: string;
  lastPrice?: number | null;
  lastPurchaseDate?: string | null;
  isLastPriceOnSale?: boolean;
  bestPrice?: number | null;
  bestPurchaseDate?: string | null;
  avgNormalPrice?: number | null;
}

export interface ItemPriceHistoryPoint {
  id: number;
  purchaseDate: string;
  purchasePrice: number;
  supplierName?: string | null;
  isOnSale: boolean;
  quantityPurchased?: number | null;
}

export interface ShoppingSupplierOption {
  id: number;
  name: string;
  nameNormalized?: string;
  typeCode?: number;
  statusId?: number | null;
  statusCodeName?: string | null;
  isActive?: boolean;
  purchaseCount?: number;
  lastPurchaseDate?: string | null;
  globalBatchCount?: number;
}


export type BrandJudgmentSentiment = 'positive' | 'negative' | 'neutral';

export interface ShoppingProductBrandLink {
  id: number;
  productId: number;
  brandId: number;
  notes?: string | null;
  sentiment?: BrandJudgmentSentiment | null;
  comment?: string | null;
  brand?: {
    id: number;
    nameNormalized: string;
    typeCode: number;
  } | null;
  lastPrice?: number | null;
  lastSupplierName?: string | null;
  lastPurchaseDate?: string | null;
}


export interface ShoppingProductOption {
  id: number;
  nameNormalized: string;
  displayName: string;
  brandId?: number | null;
  brandName?: string | null;
  productBrands?: ShoppingProductBrandLink[];
  defaultUnitId?: number | null;
  defaultUnitCodeName?: string | null;
  lastPurchasePrice?: number | null;
  lastPurchaseCurrencyId?: number | null;
  lastPurchaseCurrencyCodeName?: string | null;
  lastSupplierId?: number | null;
  lastSupplierName?: string | null;
  lastPurchaseDate?: string | null;
  userPurchaseCount?: number;
  userLastUnitPrice?: number | null;
  userLastSupplierName?: string | null;
  userLastPurchaseDate?: string | null;
  userLastUnitName?: string | null;
  globalBatchCount?: number;
}

export * from './shoppingPagedAndBulk';
export * from './shoppingProductInsights';


/* =========================
 * Read models
 * ========================= */

export type PinStatus = 'PN' | 'FV' | 'PF' | null;

export interface ShoppingListSummary {
  id: number;
  name: string;
  description?: string | null;
  groupId?: number | null;
  groupName?: string | null;
  visibilityId?: number | null;
  visibilityCodeName?: string | null;
  statusId?: number | null;
  statusCodeName?: string | null;
  openItemsCount: number;
  purchasedItemsCount: number;
  totalItemsCount: number;
  isCompleted: boolean;
  pinStatus?: PinStatus;
  isDefault?: boolean;
  canEdit: boolean;
  canDelete: boolean;
  canArchive?: boolean;
  items?: ShoppingListItem[];
}



export interface ShoppingListItem {
  id: number;
  shoppingListId: number;
  productId: number;
  
  productName: string; 
  nameNormalized: string;
  brandId?: number | null;
  brandName?: string | null;
  brandNotes?: string | null;

  quantity?: number | null;
  unitId?: number | null;
  unitCodeName?: string | null;
  unitCode?: string | null;
  unitName?: string | null;
  groupName?: string | null;
  listName?: string | null;
  notes?: string | null;
  note?: string | null;
  estimatedPrice?: number | null;

  isPurchased: boolean;

  // I dati dell'ultimo acquisto possono restare se calcolati lato backend da InventoryBatch
  lastPrice?: number | null;
  lastCurrencyId?: number | null;
  lastCurrencyCodeName?: string | null;
  lastSupplierId?: number | null;
  lastSupplierName?: string | null;
  lastPurchaseDate?: string | null;

  createdAt?: string;
  updatedAt?: string;
  inventoryBatches?: InventoryBatchRow[];
  canEdit?: boolean;
  canDelete?: boolean;
}



export interface InventoryBatchRow {
  id: number;
  productId?: number | null;
  product_id?: number | null;
  productNameNormalized?: string | null;
  productName?: string | null;
  product_name?: string | null;

  brandId?: number | null;
  brand_id?: number | null;
  brandName?: string | null;
  brand_name?: string | null;

  shoppingListItemId?: number | null;
  shopping_list_item_id?: number | null;
  shoppingListId?: number | null;
  shopping_list_id?: number | null;
  shoppingListName?: string | null;
  shopping_list_name?: string | null;
  listName?: string | null;
  list_name?: string | null;

  supplierId?: number | null;
  supplier_id?: number | null;
  supplierName?: string | null;
  supplier_name?: string | null;

  quantity?: number | null;
  quantityPurchased?: number | null;
  quantity_purchased?: number | null;
  unitId?: number | null;
  unit_id?: number | null;
  unitCodeName?: string | null;
  unitName?: string | null;
  unit_name?: string | null;
  unitPrice?: number | null;
  unit_price?: number | null;

  purchasePrice: number;
  purchase_price?: number;
  currencyId?: number | null;
  currency_id?: number | null;
  currencyCodeName?: string | null;

  offerFlagId?: number | null;
  offer_flag_id?: number | null;
  offerFlagCodeName?: string | null;
  isOnSale?: boolean;
  is_on_sale?: boolean;

  purchaseDate: string;
  purchase_date?: string;
  expirationDate?: string | null;
  expiration_date?: string | null;
}

export interface ItemBatchRecord {
  id: number;
  productId?: number | null;
  productName?: string | null;
  brandId?: number | null;
  brandName?: string | null;
  purchaseDate: string;
  quantityPurchased: number;
  purchasePrice: number;
  unitPrice: number | null;
  unitId?: number | null;
  supplierId: number | null;
  supplierName: string | null;
  unitName: string | null;
  shoppingListId?: number | null;
  listName: string | null;
  listItemId?: number | null;
  createdByUserId?: number | null;
  purchasedByUserId?: number | null;
  isSeed?: boolean;
  isOwn?: boolean;
  isAccessible?: boolean;
  canManage?: boolean;
  notes?: string | null;
  isNotesMasked?: boolean;
  isOnSale: boolean;
}

export interface CommunityPriceRecord {
  purchaseDate: string;
  unitPrice: number;
  supplierId: number | null;
  supplierName: string | null;
  brandId?: number | null;
  brandName?: string | null;
  unitName: string | null;
  isOnSale: boolean;
}

export interface ShoppingProductInsights {
  productId: number;
  lastPrice?: number | null;
  lastCurrencyId?: number | null;
  lastCurrencyCodeName?: string | null;
  lastSupplierId?: number | null;
  lastSupplierName?: string | null;
  lastPurchaseDate?: string | null;

  bestPrice?: number | null;
  bestCurrencyId?: number | null;
  bestCurrencyCodeName?: string | null;
  bestSupplierId?: number | null;
  bestSupplierName?: string | null;

  averagePrice?: number | null;
  totalPurchases?: number;
}

export interface ShoppingConfigBundle {
  unitOptions: ConfigOption[];
  itemStatusOptions: ConfigOption[];
  currencyOptions: ConfigOption[];
  offerFlagOptions: ConfigOption[];
  visibilityOptions: ConfigOption[];
  listStatusOptions: ConfigOption[];
  supplierStatusOptions?: ConfigOption[];
  groupRoleOptions?: ConfigOption[];
}

export interface ShoppingDashboardStats {
  openListsCount: number;
  totalItemsToBuy: number;
  totalPurchasedItems: number;
  activeSuppliersCount: number;
}

export * from './shoppingMutationsAndHooks';