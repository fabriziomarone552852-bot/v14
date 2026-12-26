import React, { useMemo, useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { TagIcon, ShoppingIcon } from '@/components/shared/utils/Icons';
import type { ProductPriceSummary } from './ShoppingPriceTableRow';
import type { ItemBatchRecord } from '@/types/shopping';
import LookbackUnitSelect, { type LookbackUnit } from '@/components/shared/shopping/LookbackUnitSelect';
import { computeCutoffDate, computePriceStatistics } from '@/components/shared/shopping/shoppingPriceUtils';
import { formatUnitForQuantity } from '@/components/shared/shopping/ShoppingUnitSelect';
import { ProductPriceSummaryCards } from './price';
import ShoppingEditBatchModal from './price/ShoppingEditBatchModal';
import { ProductPriceInsightsPanel } from './products/ProductPriceInsightsPanel';
import { useProductPriceInsights } from './products/useProductPriceInsights';
import { useConfirm } from '@/context/ConfirmContext';
import { useShoppingData } from '@/hooks/shopping/useShoppingData';
import { useShoppingMutations } from '@/hooks/shopping/useShoppingMutations';
import { sanitizeDecimalString, parseDecimalValue } from '@/utils/decimalUtils';

export type { LookbackUnit };

export interface ShoppingProductPriceModalProps {
  isOpen: boolean;
  onClose: () => void;
  productSummary: ProductPriceSummary | null;
}

export const ShoppingProductPriceModal: React.FC<ShoppingProductPriceModalProps> = ({
  isOpen,
  onClose,
  productSummary,
}) => {
  const { confirm } = useConfirm();
  const { products } = useShoppingData();
  const mutations = useShoppingMutations();
  const [editingBatch, setEditingBatch] = useState<ItemBatchRecord | null>(null);
  const [lookbackInput, setLookbackInput] = useState<string>('1');
  const [lookbackUnit, setLookbackUnit] = useState<LookbackUnit>('years');

  const productId = productSummary?.productId ?? 0;
  const priceInsights = useProductPriceInsights({ isOpen, productId });

  const lookbackValue = Math.max(1, Math.min(99, Math.round(parseDecimalValue(lookbackInput, 1))));
  const cutoffDate = useMemo(
    () => computeCutoffDate(lookbackValue, lookbackUnit),
    [lookbackValue, lookbackUnit]
  );

  const periodStats = useMemo(() => {
    const ov = priceInsights.insights?.overallSummary;
    const isSynced = ov != null && ov.scope === priceInsights.scope;
    if (isSynced && priceInsights.chronologicalItems.length > 0 && lookbackUnit !== 'years') {
      return computePriceStatistics(priceInsights.chronologicalItems, cutoffDate);
    }
    if (isSynced) {
      return {
        avg: ov.avgPrice,
        bestPrice: ov.lowestPrice,
        bestSupplier: ov.lowestSupplier,
        bestDate: ov.lowestDate,
        bestUnit: ov.lowestUnit,
        latestPrice: ov.latestPrice,
        latestSupplier: ov.latestSupplier,
        latestDate: ov.latestDate,
        latestUnit: ov.latestUnit,
        count: ov.totalBatches,
      };
    }
    if (priceInsights.scope === 'personal') {
      return {
        avg: null,
        bestPrice: null,
        bestSupplier: null,
        bestDate: null,
        bestUnit: null,
        latestPrice: null,
        latestSupplier: null,
        latestDate: null,
        latestUnit: null,
        count: 0,
      };
    }
    return {
      avg: productSummary?.avgPrice ?? null,
      bestPrice: productSummary?.lowestPrice ?? null,
      bestSupplier: productSummary?.lowestSupplier ?? null,
      bestDate: productSummary?.lowestDate ?? null,
      bestUnit: productSummary?.unitName ?? null,
      latestPrice: productSummary?.latestPrice ?? null,
      latestSupplier: productSummary?.latestSupplier ?? null,
      latestDate: productSummary?.latestDate ?? null,
      latestUnit: productSummary?.unitName ?? null,
      count: productSummary?.batchCount ?? 0,
    };
  }, [
    priceInsights.insights,
    priceInsights.scope,
    priceInsights.chronologicalItems,
    lookbackUnit,
    cutoffDate,
    productSummary,
  ]);

  if (!isOpen || !productSummary) return null;

  const ov = priceInsights.insights?.overallSummary;
  const brandName = ov?.latestBrandName || productSummary.latestBrandName || null;
  const rawUnit = ov?.primaryUnit || productSummary.unitName || null;
  const commonUnitDisplay = rawUnit ? formatUnitForQuantity(rawUnit, 1) || rawUnit : null;

  const handleConfirmDeleteBatch = (batch: ItemBatchRecord) => {
    if (!batch.canManage || batch.id <= 0) return;
    confirm({
      title: 'Elimina Rilevazione Prezzo',
      message: 'Sei sicuro di voler eliminare questa rilevazione di prezzo dallo storico?',
      confirmText: 'Elimina',
      isDestructive: true,
      onConfirm: async () => {
        await mutations.deleteInventoryBatch({ batchId: batch.id, listId: 0 });
      },
    });
  };

  const sidePanel = (
    <ProductPriceInsightsPanel
      productId={productId}
      productName={productSummary.productName}
      productsCatalog={products}
      scope={priceInsights.scope}
      onScopeChange={priceInsights.setScope}
      isMobile={false}
      viewMode={priceInsights.viewMode}
      onViewModeChange={priceInsights.setViewMode}
      searchInput={priceInsights.searchInput}
      onSearchInputChange={priceInsights.setSearchInput}
      debouncedSearch={priceInsights.debouncedSearch}
      insights={priceInsights.insights}
      isLoading={priceInsights.isLoading}
      hasLoadIssue={priceInsights.hasLoadIssue}
      loadIssueMessage={priceInsights.loadIssueMessage}
      onRetry={priceInsights.retryInsights}
      expandedBrandKeys={priceInsights.expandedBrandKeys}
      onToggleBrand={priceInsights.toggleBrandExpanded}
      chronologicalItems={priceInsights.chronologicalItems}
      hasMoreChronological={priceInsights.hasMoreChronological}
      isLoadingMoreChrono={priceInsights.isLoadingMoreChrono}
      chronoLoadMoreError={priceInsights.chronoLoadMoreError}
      onLoadMoreChronological={priceInsights.loadMoreChronological}
      getBrandBatches={priceInsights.getBrandBatches}
      getBrandPaginationState={priceInsights.getBrandPaginationState}
      onLoadMoreForBrand={priceInsights.loadMoreForBrand}
      onEditBatch={(b) => setEditingBatch(b)}
      onDeleteBatch={handleConfirmDeleteBatch}
      className="max-h-[85vh]"
    />
  );

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title={
        <div className="flex items-center gap-2">
          <TagIcon className="w-5 h-5 text-blue-600" />
          <span className="text-base font-bold text-gray-800">
            Andamento Prezzo
          </span>
        </div>
      }
      sidePanel={sidePanel}
      maxWidthClass="max-w-2xl"
    >
      <div className="space-y-4">
        <div className="p-4 rounded-2xl bg-gray-50 border border-gray-100 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-12 h-12 rounded-2xl bg-blue-100/60 border border-blue-200 text-blue-700 flex items-center justify-center text-xl shrink-0">
              <ShoppingIcon className="w-6 h-6" />
            </div>
            <div className="min-w-0 flex-1">
              <h3 className="text-base font-black text-gray-900 truncate" title={productSummary.productName}>
                {productSummary.productName}
              </h3>
              {brandName && (
                <span className="inline-block mt-0.5 text-xs font-semibold px-2 py-0.5 bg-indigo-50 text-indigo-700 rounded-md border border-indigo-100 capitalize">
                  {brandName}
                </span>
              )}
            </div>
          </div>

          <div className="shrink-0 flex items-center gap-1.5">
            <input
              type="text"
              inputMode="decimal"
              value={lookbackInput}
              onChange={(e) => setLookbackInput(sanitizeDecimalString(e.target.value))}
              className="w-12 px-2 py-1.5 text-xs font-bold text-center bg-white border border-gray-200 rounded-xl focus:ring-2 focus:ring-blue-500 outline-hidden"
            />
            <LookbackUnitSelect
              value={lookbackUnit}
              onChange={(u) => setLookbackUnit(u)}
            />
          </div>
        </div>

        <ProductPriceSummaryCards
          stats={periodStats}
          commonUnitDisplay={commonUnitDisplay}
          currency="€"
          isLoading={!priceInsights.hasLoadedInsights && priceInsights.isLoading}
        />

        {editingBatch && (
          <ShoppingEditBatchModal
            isOpen={Boolean(editingBatch)}
            batch={editingBatch}
            onClose={() => setEditingBatch(null)}
            onSave={async (batchId, data) => {
              await mutations.updateInventoryBatch({
                batchId,
                listId: 0,
                data: {
                  purchasePrice: data.purchasePrice,
                  purchaseDate: data.purchaseDate,
                  quantity: data.quantityPurchased,
                  supplierId: data.supplierId,
                  isOnSale: data.isOnSale,
                  productName: data.productName,
                  brandName: data.brandName,
                  brandId: data.brandId,
                  notes: data.notes,
                  unitId: data.unitId,
                  shoppingListId: data.shoppingListId,
                },
              });
            }}
            onDelete={async (batchId) => {
              await mutations.deleteInventoryBatch({
                batchId,
                listId: 0,
              });
            }}
          />
        )}
      </div>
    </BaseModal>
  );
};

export default ShoppingProductPriceModal;
