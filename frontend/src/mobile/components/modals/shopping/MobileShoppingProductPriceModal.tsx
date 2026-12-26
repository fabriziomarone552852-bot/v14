import React, { useMemo, useState } from 'react';
import MobileBaseModal from '../MobileBaseModal';
import { TagIcon, CalendarIcon } from '@/components/shared/utils/Icons';
import type { ProductPriceSummary } from '@/components/archive/shopping/ShoppingPriceTableRow';
import type { ItemBatchRecord } from '@/types/shopping';
import LookbackUnitSelect, { type LookbackUnit } from '@/components/shared/shopping/LookbackUnitSelect';
import { computeCutoffDate, computePriceStatistics } from '@/components/shared/shopping/shoppingPriceUtils';
import { formatUnitForQuantity } from '@/components/shared/shopping/ShoppingUnitSelect';
import { MobileProductPriceSummaryCards } from './price';
import ShoppingEditBatchModal from '@/components/archive/shopping/price/ShoppingEditBatchModal';
import { ProductPriceInsightsPanel } from '@/components/archive/shopping/products/ProductPriceInsightsPanel';
import { useProductPriceInsights } from '@/components/archive/shopping/products/useProductPriceInsights';
import { useConfirm } from '@/context/ConfirmContext';
import { useShoppingData } from '@/hooks/shopping/useShoppingData';
import { useShoppingMutations } from '@/hooks/shopping/useShoppingMutations';
import { sanitizeDecimalString, parseDecimalValue } from '@/utils/decimalUtils';

export type { LookbackUnit };

export interface MobileShoppingProductPriceModalProps {
  isOpen: boolean;
  onClose: () => void;
  productSummary: ProductPriceSummary | null;
  zIndexClass?: string;
}

export const MobileShoppingProductPriceModal: React.FC<MobileShoppingProductPriceModalProps> = ({
  isOpen,
  onClose,
  productSummary,
  zIndexClass = 'z-[10010]',
}) => {
  const { confirm } = useConfirm();
  const { products } = useShoppingData();
  const mutations = useShoppingMutations();
  const [editingBatch, setEditingBatch] = useState<ItemBatchRecord | null>(null);
  const [lookbackInput, setLookbackInput] = useState<string>('1');
  const [lookbackUnit, setLookbackUnit] = useState<LookbackUnit>('years');

  const productId = productSummary?.productId ?? 0;
  const priceInsights = useProductPriceInsights({ isOpen, productId });

  const lookbackValue = Math.max(1, Math.min(999, Math.round(parseDecimalValue(lookbackInput, 1))));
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
        bestPrice: ov.lowestPrice,
        bestSupplier: ov.lowestSupplier,
        avg: ov.avgPrice,
        count: ov.totalBatches,
        latestPrice: ov.latestPrice,
        latestDate: ov.latestDate,
      };
    }
    if (priceInsights.scope === 'personal') {
      return {
        bestPrice: null,
        bestSupplier: null,
        avg: null,
        count: 0,
        latestPrice: null,
        latestDate: null,
      };
    }
    return {
      bestPrice: productSummary?.lowestPrice ?? null,
      bestSupplier: productSummary?.lowestSupplier ?? null,
      avg: productSummary?.avgPrice ?? null,
      count: productSummary?.batchCount ?? 0,
      latestPrice: productSummary?.latestPrice ?? null,
      latestDate: productSummary?.latestDate ?? null,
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

  return (
    <MobileBaseModal
      isOpen={isOpen}
      onClose={onClose}
      zIndexClass={zIndexClass}
      title={
        <div className="flex items-center gap-2">
          <TagIcon className="w-5 h-5 text-blue-600 shrink-0" />
          <span className="truncate">Statistiche Prezzo</span>
        </div>
      }
    >
      <div className="space-y-3.5 text-xs max-w-lg mx-auto pb-6">
        <div className="flex items-center gap-3 p-3 rounded-2xl bg-gray-50 border border-gray-200/90 shadow-2xs">
          <div className="w-10 h-10 rounded-xl flex items-center justify-center border border-emerald-200 bg-emerald-100 text-emerald-700 text-lg font-extrabold shrink-0">
            <TagIcon className="w-5 h-5" />
          </div>
          <div className="min-w-0 flex-1">
            <h3 className="text-sm font-bold text-gray-900 truncate">
              {productSummary.productName}
            </h3>
            {commonUnitDisplay && (
              <p className="text-[11px] text-gray-500 mt-0.5">
                Unità di confronto: <span className="font-bold text-gray-700">{commonUnitDisplay}</span>
              </p>
            )}
          </div>
        </div>

        <div className="p-3 bg-white rounded-2xl border border-gray-200/90 shadow-2xs space-y-2">
          <span className="text-xs font-bold uppercase tracking-wider text-gray-600 flex items-center gap-1.5">
            <CalendarIcon className="w-3.5 h-3.5 text-blue-600" />
            <span>Periodo di Calcolo</span>
          </span>

          <div className="flex items-center gap-2 pt-0.5">
            <span className="text-gray-500 font-medium shrink-0">Ultimi</span>
            <input
              type="text"
              inputMode="decimal"
              value={lookbackInput}
              onChange={(e) => setLookbackInput(sanitizeDecimalString(e.target.value))}
              className="w-14 px-2 py-1.5 text-xs font-bold text-gray-800 bg-gray-50 border border-gray-200 rounded-xl text-center focus:bg-white focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
            <LookbackUnitSelect
              value={lookbackUnit}
              onChange={(newUnit) => setLookbackUnit(newUnit)}
              className="flex-1"
            />
          </div>
        </div>

        <MobileProductPriceSummaryCards
          view={priceInsights.scope}
          stats={periodStats}
          isLoading={!priceInsights.hasLoadedInsights && priceInsights.isLoading}
        />

        <div className="bg-white rounded-2xl border border-gray-200 p-4">
          <ProductPriceInsightsPanel
            productId={productId}
            productName={productSummary.productName}
            productsCatalog={products}
            scope={priceInsights.scope}
            onScopeChange={priceInsights.setScope}
            isMobile={true}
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
            embedded={true}
          />
        </div>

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
    </MobileBaseModal>
  );
};

export default MobileShoppingProductPriceModal;
