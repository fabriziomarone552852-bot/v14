// src/types/shoppingProductInsights.ts
import type { BrandJudgmentSentiment, ItemBatchRecord } from './shopping';

export type ProductPriceInsightsViewMode = 'by_brand' | 'chronological';
export type ProductPriceInsightsScope = 'personal' | 'community';

export interface FetchProductPriceInsightsParams {
  scope?: ProductPriceInsightsScope;
  search?: string;
  brandKey?: string;
  cursor?: string | null;
  limit?: number;
}

export interface ProductPriceOverallSummary {
  productId: number;
  productName: string;
  scope: ProductPriceInsightsScope;
  totalBatches: number;
  unfilteredTotalBatches: number;
  personalUnfilteredBatches: number;
  communityUnfilteredBatches: number;
  validPriceCount: number;
  personalBatches: number;
  brandsCount: number;
  primaryUnit: string | null;
  hasMixedUnits: boolean;
  distinctUnits: string[];
  lowestPrice: number | null;
  lowestSupplier: string | null;
  lowestDate: string | null;
  lowestUnit: string | null;
  avgPrice: number | null;
  latestPrice: number | null;
  latestSupplier: string | null;
  latestDate: string | null;
  latestBrandName: string | null;
  latestUnit: string | null;
}

export interface ProductBrandPriceGroup {
  brandKey: string;
  brandId: number | null;
  brandName: string;
  isUnbranded: boolean;
  brandNotes: string | null;
  brandSentiment?: BrandJudgmentSentiment | null;
  brandComment?: string | null;
  batchCount: number;
  validPriceCount: number;
  personalBatchCount: number;
  primaryUnit: string | null;
  hasMixedUnits: boolean;
  distinctUnits: string[];
  lowestPrice: number | null;
  lowestSupplier: string | null;
  lowestDate: string | null;
  lowestUnit: string | null;
  avgPrice: number | null;
  latestPrice: number | null;
  latestSupplier: string | null;
  latestDate: string | null;
  latestUnit: string | null;
  previewBatches: ItemBatchRecord[];
  hasMoreBatches: boolean;
  nextCursor: string | null;
}

export interface ProductChronologicalPage {
  items: ItemBatchRecord[];
  nextCursor: string | null;
  hasMore: boolean;
  cursorReset: boolean;
}

export interface ProductPriceInsightsResult {
  overallSummary: ProductPriceOverallSummary;
  brands: ProductBrandPriceGroup[];
  chronologicalPage: ProductChronologicalPage;
}
