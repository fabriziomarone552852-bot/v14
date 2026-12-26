// src/components/archive/shopping/products/ProductPricesByBrandView.tsx
import React from 'react';
import type {
  ItemBatchRecord,
  ProductBrandPriceGroup,
  ProductPriceInsightsScope,
  ShoppingProductOption,
} from '@/types/shopping';
import { ProductBrandPriceCard } from './ProductBrandPriceCard';
import { ProductEmptyPersonalState } from './ProductEmptyPersonalState';

export interface ProductPricesByBrandViewProps {
  productId: number;
  productName: string;
  productsCatalog: ReadonlyArray<ShoppingProductOption>;
  brands: ReadonlyArray<ProductBrandPriceGroup>;
  scope: ProductPriceInsightsScope;
  isMobile: boolean;
  personalUnfilteredBatches: number;
  communityUnfilteredBatches: number;
  onSwitchToCommunity: () => void;
  expandedBrandKeys: Record<string, boolean>;
  onToggleBrand: (brandKey: string) => void;
  getBrandBatches: (group: ProductBrandPriceGroup) => ItemBatchRecord[];
  getBrandPaginationState: (group: ProductBrandPriceGroup) => {
    hasMore: boolean;
    isLoadingMore: boolean;
    loadMoreError: string | null;
  };
  onLoadMoreForBrand: (group: ProductBrandPriceGroup) => void;
  onRateBrand?: (group: ProductBrandPriceGroup) => void;
  onEditBatch?: (batch: ItemBatchRecord) => void;
  onDeleteBatch?: (batch: ItemBatchRecord) => void;
  hasActiveSearch: boolean;
}

export const ProductPricesByBrandView: React.FC<ProductPricesByBrandViewProps> = ({
  productId,
  productName,
  productsCatalog,
  brands,
  scope,
  isMobile,
  personalUnfilteredBatches,
  communityUnfilteredBatches,
  onSwitchToCommunity,
  expandedBrandKeys,
  onToggleBrand,
  getBrandBatches,
  getBrandPaginationState,
  onLoadMoreForBrand,
  onRateBrand,
  onEditBatch,
  onDeleteBatch,
  hasActiveSearch,
}) => {
  const showEmptyPersonal =
    scope === 'personal' && !hasActiveSearch && personalUnfilteredBatches === 0;

  if (brands.length === 0) {
    if (showEmptyPersonal) {
      return (
        <ProductEmptyPersonalState
          communityUnfilteredBatches={communityUnfilteredBatches}
          onSwitchToCommunity={onSwitchToCommunity}
        />
      );
    }

    return (
      <div className="py-10 text-center space-y-1">
        <p className="text-xs font-bold text-slate-600">
          {hasActiveSearch
            ? 'Nessuna marca o rilevazione corrisponde alla ricerca.'
            : 'Nessun prezzo o marchio registrato per questo prodotto.'}
        </p>
        {hasActiveSearch && (
          <p className="text-[11px] text-slate-400">
            La ricerca per lista e note filtra solo i tuoi acquisti personali o condivisi.
          </p>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-2.5" data-testid="product-prices-by-brand-list">
      {showEmptyPersonal && (
        <ProductEmptyPersonalState
          communityUnfilteredBatches={communityUnfilteredBatches}
          onSwitchToCommunity={onSwitchToCommunity}
          compact={true}
        />
      )}

      {brands.map((group) => (
        <ProductBrandPriceCard
          key={group.brandKey}
          productId={productId}
          productName={productName}
          productsCatalog={productsCatalog}
          group={group}
          scope={scope}
          isMobile={isMobile}
          isExpanded={Boolean(expandedBrandKeys[group.brandKey])}
          onToggleBrand={onToggleBrand}
          visibleBatches={getBrandBatches(group)}
          pagination={getBrandPaginationState(group)}
          onLoadMoreForBrand={onLoadMoreForBrand}
          onRateBrand={onRateBrand}
          onEditBatch={onEditBatch}
          onDeleteBatch={onDeleteBatch}
        />
      ))}
    </div>
  );
};

export default ProductPricesByBrandView;
