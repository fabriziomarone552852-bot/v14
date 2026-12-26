// src/api/shopping/shoppingConfigApi.ts
import type {
  BrandJudgmentSentiment,
  ShoppingConfigBundle,
  ShoppingProductOption,
  ShoppingProductBrandLink,
} from '@/types/shopping';
import { apiRequest, toNumberOrNull } from './shoppingClient';

export type ConfigOptionApi = {
  id: number;
  value?: string | null;
  label?: string | null;
  code_value?: string | null;
  code_name?: string | null;
  display_name?: string | null;
  description?: string | null;
  sort_order?: number | null;
  is_active?: boolean;
};

export type ShoppingConfigBundleApi = {
  unitOptions?: ConfigOptionApi[];
  currencyOptions?: ConfigOptionApi[];
  offerFlagOptions?: ConfigOptionApi[];
  visibilityOptions?: ConfigOptionApi[];
  listStatusOptions?: ConfigOptionApi[];
  itemStatusOptions?: ConfigOptionApi[];
  groupRoleOptions?: ConfigOptionApi[];
  groupStatusOptions?: ConfigOptionApi[];
  supplierStatusOptions?: ConfigOptionApi[];
};

export type ShoppingProductBrandApi = {
  id: number;
  product_id: number;
  brand_id: number;
  notes?: string | null;
  sentiment?: BrandJudgmentSentiment | null;
  comment?: string | null;
  brand?: { id: number; name_normalized: string; type_code: number } | null;
  last_price?: number | string | null;
  last_supplier_name?: string | null;
  last_purchase_date?: string | null;
};

export type ShoppingProductOptionApi = {
  id: number;
  name_normalized?: string | null;
  display_name?: string | null;
  brand_id?: number | null;
  brand?: { id: number; name?: string; name_normalized?: string; type_code?: number } | null;
  brand_name?: string | null;
  product_brands?: ShoppingProductBrandApi[];
  default_unit_id?: number | null;
  default_unit_name?: string | null;
  default_unit_code_name?: string | null;
  last_purchase_price?: number | string | null;
  last_purchase_currency_id?: number | null;
  last_purchase_currency_code_name?: string | null;
  last_supplier_id?: number | null;
  last_supplier_name?: string | null;
  last_purchase_date?: string | null;
  user_purchase_count?: number;
  user_last_unit_price?: number | string | null;
  user_last_supplier_name?: string | null;
  user_last_purchase_date?: string | null;
  user_last_unit_name?: string | null;
  global_batch_count?: number;
};

export function normalizeShoppingConfigBundle(
  config: ShoppingConfigBundleApi
): ShoppingConfigBundle {
  const normalize = (option: ConfigOptionApi) => {
    const codeName = option.code_name ?? option.label ?? option.value ?? '';
    const displayName = option.display_name ?? option.label ?? codeName;

    return {
      id: Number(option.id),
      codeName: codeName,
      codeValue: option.code_value ?? null,
      displayName: displayName,
      description: option.description ?? null,
      sortOrder: option.sort_order ?? null,
      isActive: option.is_active ?? true,
    };
  };

  return {
    unitOptions: (config.unitOptions ?? []).map(normalize),
    currencyOptions: (config.currencyOptions ?? []).map(normalize),
    offerFlagOptions: (config.offerFlagOptions ?? []).map(normalize),
    visibilityOptions: (config.visibilityOptions ?? []).map(normalize),
    listStatusOptions: (config.listStatusOptions ?? []).map(normalize),
    itemStatusOptions: (config.itemStatusOptions ?? []).map(normalize),
    groupRoleOptions: (config.groupRoleOptions ?? []).map(normalize),
    supplierStatusOptions: (config.supplierStatusOptions ?? []).map(normalize),
  };
}

export function normalizeShoppingProductOption(
  product: ShoppingProductOptionApi
): ShoppingProductOption {
  return {
    id: Number(product.id),
    nameNormalized: product.name_normalized ?? '',
    displayName: product.display_name ?? product.name_normalized ?? '',
    brandId: product.brand_id ?? product.brand?.id ?? null,
    brandName: product.brand?.name ?? product.brand?.name_normalized ?? product.brand_name ?? null,
    productBrands: (product.product_brands ?? []).map((pb) => ({
      id: Number(pb.id),
      productId: Number(pb.product_id),
      brandId: Number(pb.brand_id),
      notes: pb.notes ?? null,
      sentiment: pb.sentiment ?? null,
      comment: pb.comment ?? null,
      brand: pb.brand
        ? {
            id: Number(pb.brand.id),
            nameNormalized: pb.brand.name_normalized,
            typeCode: Number(pb.brand.type_code ?? 2),
          }
        : null,
      lastPrice: toNumberOrNull(pb.last_price),
      lastSupplierName: pb.last_supplier_name ?? null,
      lastPurchaseDate: pb.last_purchase_date ?? null,
    })),
    defaultUnitId: product.default_unit_id ?? null,
    defaultUnitCodeName:
      product.default_unit_code_name ?? product.default_unit_name ?? null,
    lastPurchasePrice: toNumberOrNull(product.last_purchase_price),
    lastPurchaseCurrencyId: product.last_purchase_currency_id ?? null,
    lastPurchaseCurrencyCodeName:
      product.last_purchase_currency_code_name ?? null,
    lastSupplierId: product.last_supplier_id ?? null,
    lastSupplierName: product.last_supplier_name ?? null,
    lastPurchaseDate: product.last_purchase_date ?? null,
    userPurchaseCount: Number(product.user_purchase_count ?? 0),
    userLastUnitPrice: toNumberOrNull(product.user_last_unit_price),
    userLastSupplierName: product.user_last_supplier_name ?? null,
    userLastPurchaseDate: product.user_last_purchase_date ?? null,
    userLastUnitName: product.user_last_unit_name ?? null,
    globalBatchCount: Number(product.global_batch_count ?? 0),
  };
}

export async function fetchShoppingConfig(
  signal?: AbortSignal
): Promise<ShoppingConfigBundle> {
  const data = await apiRequest<ShoppingConfigBundleApi>('/config', {
    method: 'GET',
    signal,
  });

  return normalizeShoppingConfigBundle(data ?? {});
}

export async function fetchShoppingProducts(
  signal?: AbortSignal
): Promise<ShoppingProductOption[]> {
  const data = await apiRequest<ShoppingProductOptionApi[]>('/products', {
    method: 'GET',
    signal,
  });

  return (data ?? []).map(normalizeShoppingProductOption);
}

export interface MergeShoppingProductsPayload {
  sourceProductId: number;
  targetProductId: number;
}

export interface MergeShoppingProductsResponse {
  source_product_id: number;
  target_product_id: number;
  target_product_name: string;
  moved_batches_count: number;
  moved_items_count: number;
  message: string;
}

export async function mergeShoppingProducts(
  payload: MergeShoppingProductsPayload
): Promise<MergeShoppingProductsResponse> {
  return await apiRequest<MergeShoppingProductsResponse>('/products/merge', {
    method: 'POST',
    body: {
      source_product_id: payload.sourceProductId,
      target_product_id: payload.targetProductId,
    },
  });
}

export interface SaveProductBrandPayload {
  productId: number;
  brandId: number;
  notes?: string | null;
}

export async function saveProductBrandPreference(
  payload: SaveProductBrandPayload
): Promise<ShoppingProductBrandLink> {
  const data = await apiRequest<ShoppingProductBrandApi>(`/products/${payload.productId}/brands`, {
    method: 'POST',
    body: {
      brand_id: payload.brandId,
      notes: payload.notes ?? null,
    },
  });
  return {
    id: Number(data.id),
    productId: Number(data.product_id),
    brandId: Number(data.brand_id),
    notes: data.notes ?? null,
    sentiment: data.sentiment ?? null,
    comment: data.comment ?? null,
    brand: data.brand
      ? {
          id: Number(data.brand.id),
          nameNormalized: data.brand.name_normalized,
          typeCode: Number(data.brand.type_code ?? 2),
        }
      : null,
  };
}

export async function deleteProductBrandPreference(
  productId: number,
  brandId: number
): Promise<void> {
  await apiRequest<void>(`/products/${productId}/brands/${brandId}`, {
    method: 'DELETE',
  });
}

export interface CreateShoppingProductPayload {
  name: string;
}

export async function createShoppingProduct(
  payload: CreateShoppingProductPayload
): Promise<ShoppingProductOption> {
  const data = await apiRequest<ShoppingProductOptionApi>('/products', {
    method: 'POST',
    body: { name: payload.name },
  });
  return normalizeShoppingProductOption(data);
}

export interface UpdateShoppingProductPayload {
  name: string;
}

export async function updateShoppingProduct(
  productId: number,
  payload: UpdateShoppingProductPayload
): Promise<ShoppingProductOption> {
  const data = await apiRequest<ShoppingProductOptionApi>(`/products/${productId}`, {
    method: 'PATCH',
    body: { name: payload.name },
  });
  return normalizeShoppingProductOption(data);
}



