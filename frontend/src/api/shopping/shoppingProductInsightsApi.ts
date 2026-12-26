// src/api/shopping/shoppingProductInsightsApi.ts
import type {
  BrandJudgmentSentiment,
  FetchProductPriceInsightsParams,
  ProductBrandPriceGroup,
  ProductPriceInsightsResult,
} from '@/types/shopping';
import { apiRequest } from './shoppingClient';
import { normalizeBatchRecord, type RawBatchApiItem } from './shoppingInventoryApi';

interface RawProductPriceOverallSummaryApi {
  product_id: number;
  product_name: string;
  scope?: 'personal' | 'community';
  total_batches: number;
  unfiltered_total_batches: number;
  personal_unfiltered_batches?: number;
  community_unfiltered_batches?: number;
  valid_price_count?: number;
  personal_batches?: number;
  brands_count?: number;
  primary_unit?: string | null;
  has_mixed_units?: boolean;
  distinct_units?: string[];
  lowest_price: number | string | null;
  lowest_supplier: string | null;
  lowest_date: string | null;
  lowest_unit?: string | null;
  avg_price: number | string | null;
  latest_price: number | string | null;
  latest_supplier: string | null;
  latest_date: string | null;
  latest_brand_name?: string | null;
  latest_unit?: string | null;
}

interface RawProductBrandPriceGroupApi {
  brand_key: string;
  brand_id: number | null;
  brand_name: string;
  is_unbranded?: boolean;
  brand_notes?: string | null;
  brand_sentiment?: BrandJudgmentSentiment | null;
  brand_comment?: string | null;
  batch_count: number;
  valid_price_count?: number;
  personal_batch_count?: number;
  primary_unit?: string | null;
  has_mixed_units?: boolean;
  distinct_units?: string[];
  lowest_price: number | string | null;
  lowest_supplier: string | null;
  lowest_date: string | null;
  lowest_unit?: string | null;
  avg_price: number | string | null;
  latest_price: number | string | null;
  latest_supplier: string | null;
  latest_date: string | null;
  latest_unit?: string | null;
  preview_batches?: RawBatchApiItem[];
  has_more_batches?: boolean;
  next_cursor?: string | null;
}

function normalizeBrandGroup(g: RawProductBrandPriceGroupApi): ProductBrandPriceGroup {
  return {
    brandKey: g.brand_key,
    brandId: g.brand_id ?? null,
    brandName: g.brand_name,
    isUnbranded: Boolean(g.is_unbranded),
    brandNotes: g.brand_notes ?? null,
    brandSentiment: g.brand_sentiment ?? null,
    brandComment: g.brand_comment ?? null,
    batchCount: Number(g.batch_count ?? 0),
    validPriceCount: Number(g.valid_price_count ?? 0),
    personalBatchCount: Number(g.personal_batch_count ?? 0),
    primaryUnit: g.primary_unit ?? null,
    hasMixedUnits: Boolean(g.has_mixed_units),
    distinctUnits: Array.isArray(g.distinct_units) ? g.distinct_units : [],
    lowestPrice: g.lowest_price != null ? Number(g.lowest_price) : null,
    lowestSupplier: g.lowest_supplier ?? null,
    lowestDate: g.lowest_date ?? null,
    lowestUnit: g.lowest_unit ?? null,
    avgPrice: g.avg_price != null ? Number(g.avg_price) : null,
    latestPrice: g.latest_price != null ? Number(g.latest_price) : null,
    latestSupplier: g.latest_supplier ?? null,
    latestDate: g.latest_date ?? null,
    latestUnit: g.latest_unit ?? null,
    previewBatches: (Array.isArray(g.preview_batches) ? g.preview_batches : []).map(
      normalizeBatchRecord
    ),
    hasMoreBatches: Boolean(g.has_more_batches),
    nextCursor: g.next_cursor ?? null,
  };
}

export async function fetchProductPriceInsights(
  productId: number,
  params: FetchProductPriceInsightsParams = {},
  signal?: AbortSignal
): Promise<ProductPriceInsightsResult> {
  const queryParams: Record<string, unknown> = {
    scope: params.scope ?? 'personal',
    limit: params.limit ?? 40,
  };
  if (params.search && params.search.trim()) queryParams.search = params.search.trim();
  if (params.brandKey && params.brandKey.trim()) queryParams.brand_key = params.brandKey.trim();
  if (params.cursor) queryParams.cursor = params.cursor;

  const data = await apiRequest<{
    overall_summary: RawProductPriceOverallSummaryApi;
    brands: RawProductBrandPriceGroupApi[];
    chronological_page: {
      items: RawBatchApiItem[];
      next_cursor: string | null;
      has_more: boolean;
      cursor_reset?: boolean;
    };
  }>(`/products/${productId}/price-insights`, {
    method: 'GET',
    params: queryParams,
    signal,
  });

  const ov = data.overall_summary;
  const cp = data.chronological_page;

  const resolvedScope = ov?.scope === 'community' ? 'community' : (params.scope ?? 'personal');

  return {
    overallSummary: {
      productId: Number(ov?.product_id ?? productId),
      productName: ov?.product_name ?? '',
      scope: resolvedScope,
      totalBatches: Number(ov?.total_batches ?? 0),
      unfilteredTotalBatches: Number(ov?.unfiltered_total_batches ?? 0),
      personalUnfilteredBatches: Number(ov?.personal_unfiltered_batches ?? 0),
      communityUnfilteredBatches: Number(ov?.community_unfiltered_batches ?? 0),
      validPriceCount: Number(ov?.valid_price_count ?? 0),
      personalBatches: Number(ov?.personal_batches ?? 0),
      brandsCount: Number(ov?.brands_count ?? 0),
      primaryUnit: ov?.primary_unit ?? null,
      hasMixedUnits: Boolean(ov?.has_mixed_units),
      distinctUnits: Array.isArray(ov?.distinct_units) ? ov.distinct_units : [],
      lowestPrice: ov?.lowest_price != null ? Number(ov.lowest_price) : null,
      lowestSupplier: ov?.lowest_supplier ?? null,
      lowestDate: ov?.lowest_date ?? null,
      lowestUnit: ov?.lowest_unit ?? null,
      avgPrice: ov?.avg_price != null ? Number(ov.avg_price) : null,
      latestPrice: ov?.latest_price != null ? Number(ov.latest_price) : null,
      latestSupplier: ov?.latest_supplier ?? null,
      latestDate: ov?.latest_date ?? null,
      latestBrandName: ov?.latest_brand_name ?? null,
      latestUnit: ov?.latest_unit ?? null,
    },
    brands: (Array.isArray(data?.brands) ? data.brands : []).map(normalizeBrandGroup),
    chronologicalPage: {
      items: (Array.isArray(cp?.items) ? cp.items : []).map(normalizeBatchRecord),
      nextCursor: cp?.next_cursor ?? null,
      hasMore: Boolean(cp?.has_more),
      cursorReset: Boolean(cp?.cursor_reset),
    },
  };
}
