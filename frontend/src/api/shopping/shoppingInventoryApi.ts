// src/api/shopping/shoppingInventoryApi.ts
import type {
  InventoryBatchCreatePayload,
  ItemBatchRecord,
  CommunityPriceRecord,
  FetchPagedInventoryBatchesParams,
  PagedInventoryBatchesResult,
  ProductPriceSummaryRecord,
} from '@/types/shopping';
export type { ItemBatchRecord, CommunityPriceRecord };
import { apiRequest } from './shoppingClient';

export function serializeInventoryBatchCreatePayload(
  payload: InventoryBatchCreatePayload
) {
  return {
    ...(payload.productId !== undefined ? { product_id: payload.productId } : {}),
    ...(payload.brandId !== undefined ? { brand_id: payload.brandId } : {}),
    ...(payload.brandName !== undefined ? { brand_name: payload.brandName } : {}),
    quantity_purchased: payload.quantity ?? 1,
    purchase_price: payload.purchasePrice,
    purchase_date: payload.purchaseDate,
    ...(payload.supplierId !== undefined
      ? { supplier_id: payload.supplierId }
      : {}),
    ...(payload.expirationDate !== undefined
      ? { expiration_date: payload.expirationDate }
      : {}),
    is_on_sale: payload.offerFlagId !== undefined || payload.isOnSale === true,
  };
}

export function serializeInventoryBatchUpdatePayload(
  payload: Partial<InventoryBatchCreatePayload>
) {
  return {
    ...(payload.productId !== undefined ? { product_id: payload.productId } : {}),
    ...(payload.brandId !== undefined ? { brand_id: payload.brandId } : {}),
    ...(payload.brandName !== undefined ? { brand_name: payload.brandName } : {}),
    ...(payload.quantity !== undefined ? { quantity_purchased: payload.quantity } : {}),
    ...(payload.purchasePrice !== undefined ? { purchase_price: payload.purchasePrice } : {}),
    ...(payload.purchaseDate !== undefined ? { purchase_date: payload.purchaseDate } : {}),
    ...(payload.supplierId !== undefined ? { supplier_id: payload.supplierId } : {}),
    ...(payload.expirationDate !== undefined ? { expiration_date: payload.expirationDate } : {}),
    ...(payload.isOnSale !== undefined ? { is_on_sale: payload.isOnSale } : {}),
    ...(payload.productName !== undefined ? { product_name: payload.productName } : {}),
    ...(payload.notes !== undefined ? { notes: payload.notes } : {}),
    ...(payload.unitId !== undefined ? { unit_id: payload.unitId } : {}),
    ...(payload.shoppingListId !== undefined ? { shopping_list_id: payload.shoppingListId } : {}),
  };
}

export async function addInventoryBatch(
  itemId: number,
  payload: InventoryBatchCreatePayload
): Promise<void> {
  await apiRequest<void>(`/items/${itemId}/inventory-batches`, {
    method: 'POST',
    body: serializeInventoryBatchCreatePayload(payload),
  });
}

export async function updateInventoryBatch(
  batchId: number,
  payload: Partial<InventoryBatchCreatePayload>
): Promise<void> {
  await apiRequest<void>(`/inventory-batches/${batchId}`, {
    method: 'PATCH',
    body: serializeInventoryBatchUpdatePayload(payload),
  });
}

export async function deleteInventoryBatch(batchId: number): Promise<void> {
  await apiRequest<void>(`/inventory-batches/${batchId}`, {
    method: 'DELETE',
  });
}

export async function fetchItemBatches(itemId: number): Promise<ItemBatchRecord[]> {
  const data = await apiRequest<{
    id: number;
    product_id?: number | null;
    product_name?: string | null;
    brand_id?: number | null;
    brand_name?: string | null;
    purchase_date: string;
    quantity_purchased: number;
    purchase_price: number;
    unit_price: number | null;
    supplier_id: number | null;
    supplier_name: string | null;
    unit_id?: number | null;
    unit_name: string | null;
    shopping_list_id?: number | null;
    list_name: string | null;
    notes?: string | null;
    is_on_sale: boolean;
  }[]>(`/items/${itemId}/inventory-batches`, { method: 'GET' });
  return (Array.isArray(data) ? data : []).map((b) => ({
    id: b.id,
    productId: b.product_id ?? null,
    productName: b.product_name ?? null,
    brandId: b.brand_id ?? null,
    brandName: b.brand_name ?? null,
    purchaseDate: b.purchase_date,
    quantityPurchased: Number(b.quantity_purchased),
    purchasePrice: Number(b.purchase_price),
    unitPrice: b.unit_price != null ? Number(b.unit_price) : null,
    supplierId: b.supplier_id,
    supplierName: b.supplier_name,
    unitId: b.unit_id ?? null,
    unitName: b.unit_name,
    shoppingListId: b.shopping_list_id ?? null,
    listName: b.list_name,
    notes: b.notes ?? null,
    isOnSale: b.is_on_sale,
  }));
}

interface RawBatchApiItem {
  id: number;
  product_id?: number | null;
  product_name?: string | null;
  brand_id?: number | null;
  brand_name?: string | null;
  purchase_date: string;
  quantity_purchased: number | string;
  purchase_price: number | string;
  unit_price: number | string | null;
  supplier_id: number | null;
  supplier_name: string | null;
  unit_id?: number | null;
  unit_name: string | null;
  shopping_list_id?: number | null;
  list_name: string | null;
  list_item_id?: number | null;
  created_by_user_id?: number | null;
  purchased_by_user_id?: number | null;
  notes?: string | null;
  is_seed?: boolean;
  is_on_sale: boolean;
}

function normalizeBatchRecord(b: RawBatchApiItem): ItemBatchRecord {
  return {
    id: b.id,
    productId: b.product_id ?? null,
    productName: b.product_name ?? null,
    brandId: b.brand_id ?? null,
    brandName: b.brand_name ?? null,
    purchaseDate: b.purchase_date,
    quantityPurchased: Number(b.quantity_purchased),
    purchasePrice: Number(b.purchase_price),
    unitPrice: b.unit_price != null ? Number(b.unit_price) : null,
    supplierId: b.supplier_id,
    supplierName: b.supplier_name,
    unitId: b.unit_id ?? null,
    unitName: b.unit_name,
    shoppingListId: b.shopping_list_id ?? null,
    listName: b.list_name,
    listItemId: b.list_item_id ?? null,
    createdByUserId: b.created_by_user_id ?? null,
    purchasedByUserId: b.purchased_by_user_id ?? null,
    notes: b.notes ?? null,
    isSeed: b.is_seed ?? (b.id <= 41),
    isOnSale: b.is_on_sale,
  };
}

/** @deprecated Mantenuto solo per retrocompatibilità e test di parità; usare fetchPagedInventoryBatches. */
export async function fetchAllInventoryBatches(signal?: AbortSignal): Promise<ItemBatchRecord[]> {
  const data = await apiRequest<RawBatchApiItem[]>('/inventory-batches', { method: 'GET', signal });
  return (Array.isArray(data) ? data : []).map(normalizeBatchRecord);
}

export async function fetchPagedInventoryBatches(
  params: FetchPagedInventoryBatchesParams = {},
  signal?: AbortSignal
): Promise<PagedInventoryBatchesResult> {
  const queryParams: Record<string, unknown> = {
    limit: params.limit ?? 50,
    sort_by: params.sortBy ?? 'purchaseDate',
    sort_order: params.sortOrder ?? 'desc',
  };
  if (params.cursor) queryParams.cursor = params.cursor;
  if (params.search && params.search.trim()) queryParams.search = params.search.trim();
  if (params.todayRome) {
    queryParams.today_rome = true;
  } else {
    if (params.startDate) queryParams.start_date = params.startDate;
    if (params.endDate) queryParams.end_date = params.endDate;
  }
  if (params.supplierId != null) queryParams.supplier_id = params.supplierId;
  if (params.brandId != null) queryParams.brand_id = params.brandId;
  if (params.productId != null) queryParams.product_id = params.productId;
  if (params.onlyOffers) queryParams.only_offers = true;
  if (params.onlyAnomalies) queryParams.only_anomalies = true;

  const data = await apiRequest<{
    items: RawBatchApiItem[];
    next_cursor: string | null;
    has_more: boolean;
    summary: {
      total_count: number;
      unfiltered_total_count: number;
      total_amount: number | string;
      anomalies_count: number;
      offers_count: number;
    };
  }>('/inventory-batches/paged', { method: 'GET', params: queryParams, signal });

  return {
    items: (Array.isArray(data?.items) ? data.items : []).map(normalizeBatchRecord),
    nextCursor: data?.next_cursor ?? null,
    hasMore: Boolean(data?.has_more),
    summary: {
      totalCount: Number(data?.summary?.total_count ?? 0),
      unfilteredTotalCount: Number(data?.summary?.unfiltered_total_count ?? 0),
      totalAmount: Number(data?.summary?.total_amount ?? 0),
      anomaliesCount: Number(data?.summary?.anomalies_count ?? 0),
      offersCount: Number(data?.summary?.offers_count ?? 0),
    },
  };
}

export async function fetchProductInventoryBatches(
  productId: number,
  signal?: AbortSignal
): Promise<ItemBatchRecord[]> {
  const data = await apiRequest<RawBatchApiItem[]>(`/products/${productId}/inventory-batches`, {
    method: 'GET',
    signal,
  });
  return (Array.isArray(data) ? data : []).map(normalizeBatchRecord);
}

export async function fetchProductPriceSummaries(
  minDate?: string | null,
  signal?: AbortSignal
): Promise<ProductPriceSummaryRecord[]> {
  const data = await apiRequest<
    {
      product_id: number;
      product_name: string;
      batch_count: number;
      lowest_price: number | string | null;
      lowest_supplier: string | null;
      lowest_date: string | null;
      avg_price: number | string | null;
      latest_price: number | string | null;
      latest_supplier: string | null;
      latest_date: string | null;
      latest_brand_name: string | null;
      unit_name: string | null;
    }[]
  >('/products/price-summaries', {
    method: 'GET',
    params: minDate ? { min_date: minDate } : undefined,
    signal,
  });
  return (Array.isArray(data) ? data : []).map((row) => ({
    productId: Number(row.product_id),
    productName: row.product_name,
    batchCount: Number(row.batch_count ?? 0),
    lowestPrice: row.lowest_price != null ? Number(row.lowest_price) : null,
    lowestSupplier: row.lowest_supplier ?? null,
    lowestDate: row.lowest_date ?? null,
    avgPrice: row.avg_price != null ? Number(row.avg_price) : null,
    latestPrice: row.latest_price != null ? Number(row.latest_price) : null,
    latestSupplier: row.latest_supplier ?? null,
    latestDate: row.latest_date ?? null,
    latestBrandName: row.latest_brand_name ?? null,
    unitName: row.unit_name ?? null,
  }));
}

export async function fetchCommunityPrices(productId: number): Promise<CommunityPriceRecord[]> {
  const data = await apiRequest<{
    purchase_date: string;
    unit_price: number;
    supplier_id: number | null;
    supplier_name: string | null;
    brand_id?: number | null;
    brand_name?: string | null;
    unit_name: string | null;
    is_on_sale: boolean;
  }[]>(`/products/${productId}/community-prices`, { method: 'GET' });
  return (Array.isArray(data) ? data : []).map((p) => ({
    purchaseDate: p.purchase_date,
    unitPrice: Number(p.unit_price),
    supplierId: p.supplier_id,
    supplierName: p.supplier_name,
    brandId: p.brand_id ?? null,
    brandName: p.brand_name ?? null,
    unitName: p.unit_name,
    isOnSale: p.is_on_sale,
  }));
}


export async function createQuickPriceBatch(
  payload: import('@/types/shopping').QuickPriceBatchCreatePayload
): Promise<ItemBatchRecord[]> {
  const data = await apiRequest<{
    id: number;
    product_id?: number | null;
    product_name?: string | null;
    brand_id?: number | null;
    brand_name?: string | null;
    purchase_date: string;
    quantity_purchased: number;
    purchase_price: number;
    unit_price: number | null;
    supplier_id: number | null;
    supplier_name: string | null;
    unit_name: string | null;
    list_name: string | null;
    is_on_sale: boolean;
  }[]>('/inventory-batches/quick-add', {
    method: 'POST',
    params: { only_created: true },
    body: {
      shopping_list_id: payload.shoppingListId ?? undefined,
      records: payload.records.map((r) => ({
        product_name: r.productName,
        brand_name: r.brandName || undefined,
        brand_id: r.brandId != null ? r.brandId : undefined,
        supplier_id: r.supplierId != null ? r.supplierId : undefined,
        supplier_name: r.supplierName || undefined,
        unit_id: r.unitId != null ? r.unitId : undefined,
        purchase_date: r.purchaseDate,
        quantity_purchased: r.quantityPurchased,
        purchase_price: r.purchasePrice,
        is_on_sale: Boolean(r.isOnSale),
      })),
    },
  });

  return (Array.isArray(data) ? data : []).map((b) => ({
    id: b.id,
    productId: b.product_id ?? null,
    productName: b.product_name ?? null,
    brandId: b.brand_id ?? null,
    brandName: b.brand_name ?? null,
    purchaseDate: b.purchase_date,
    quantityPurchased: Number(b.quantity_purchased),
    purchasePrice: Number(b.purchase_price),
    unitPrice: b.unit_price != null ? Number(b.unit_price) : null,
    supplierId: b.supplier_id,
    supplierName: b.supplier_name,
    unitName: b.unit_name,
    listName: b.list_name,
    isOnSale: b.is_on_sale,
  }));
}

