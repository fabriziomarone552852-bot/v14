// src/components/archive/shopping/products/ShoppingCatalogProductDetailModal.tsx
import React, { useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import MobileBaseModal from '@/mobile/components/modals/MobileBaseModal';
import { ShoppingIcon } from '@/components/shared/utils/Icons';
import { useAuth } from '@/context/AuthContext';
import { useConfirm } from '@/context/ConfirmContext';
import { useShoppingData } from '@/hooks/shopping/useShoppingData';
import { useShoppingMutations } from '@/hooks/shopping/useShoppingMutations';
import { ShoppingItemDetailBrandsPanel } from '@/components/shared/shopping/ShoppingItemDetailBrandsPanel';
import ShoppingEditBatchModal from '../price/ShoppingEditBatchModal';
import type { ItemBatchRecord, ShoppingListItem } from '@/types/shopping';
import type { EnrichedCatalogProduct } from './useShoppingArchiveProductsLogic';
import { ProductPriceInsightsPanel } from './ProductPriceInsightsPanel';
import { ShoppingCatalogProductSummaryCard } from './ShoppingCatalogProductSummaryCard';
import { useProductPriceInsights } from './useProductPriceInsights';

interface ShoppingCatalogProductDetailModalProps {
  isOpen: boolean;
  isMobile: boolean;
  product: EnrichedCatalogProduct | null;
  onClose: () => void;
}

const capitalizeFirst = (value: string): string => {
  if (!value) return '';
  return value.charAt(0).toUpperCase() + value.slice(1);
};

export const ShoppingCatalogProductDetailModal: React.FC<
  ShoppingCatalogProductDetailModalProps
> = ({ isOpen, isMobile, product, onClose }) => {
  const { user } = useAuth();
  const { confirm } = useConfirm();
  const { products } = useShoppingData();
  const mutations = useShoppingMutations();
  const isSuperuser = Boolean(user?.is_superuser);

  const [editingBatch, setEditingBatch] = useState<ItemBatchRecord | null>(null);

  const productId = product?.product.id ?? 0;

  // Unica chiamata GET on-demand all'apertura del modale (`<= 6` connessioni APK)
  const priceInsights = useProductPriceInsights({
    isOpen,
    productId,
  });

  useEffect(() => {
    if (!isOpen || !product) {
      setEditingBatch(null);
    }
  }, [isOpen, product?.product.id]);

  const brandsSeedBatches = useMemo<ItemBatchRecord[]>(() => {
    if (!priceInsights.insights) return [];
    return priceInsights.insights.brands
      .filter((b) => !b.isUnbranded)
      .map((b, idx) => ({
        id: idx + 1,
        productId,
        productName: product?.displayName ?? null,
        brandId: b.brandId,
        brandName: b.brandName,
        purchaseDate: b.latestDate ?? '',
        quantityPurchased: 1,
        purchasePrice: b.latestPrice ?? 0,
        unitPrice: b.latestPrice ?? null,
        supplierId: null,
        supplierName: b.latestSupplier,
        unitName: b.latestUnit,
        listName: null,
        isOwn: true,
        isAccessible: true,
        canManage: false,
        isOnSale: false,
      }));
  }, [priceInsights.insights, productId, product?.displayName]);

  const virtualItem = useMemo<ShoppingListItem>(() => {
    return {
      id: 0,
      shoppingListId: 0,
      productId: product?.product.id ?? 0,
      productName: product?.displayName ?? '',
      nameNormalized: product?.product.nameNormalized ?? '',
      brandId: product?.product.brandId ?? null,
      brandName: product?.product.brandName ?? null,
      quantity: 1,
      unitCodeName: product?.lastUnitName ?? null,
      isPurchased: false,
      inventoryBatches: [],
    };
  }, [product]);

  if (!isOpen || !product) return null;

  const formattedTitle = capitalizeFirst(product.displayName);
  const ov = priceInsights.insights?.overallSummary;
  const isWaitingFirstInsights = !priceInsights.hasLoadedInsights && priceInsights.isLoading;

  const handleConfirmDeleteBatch = (batch: ItemBatchRecord) => {
    if (!batch.canManage || batch.id <= 0) return;
    confirm({
      title: 'Elimina Rilevazione Prezzo',
      message: 'Vuoi eliminare questa rilevazione di prezzo dallo storico del prodotto?',
      confirmText: 'Elimina',
      isDestructive: true,
      onConfirm: async () => {
        await mutations.deleteInventoryBatch({ batchId: batch.id, listId: 0 });
      },
    });
  };

  const summaryCard = (
    <ShoppingCatalogProductSummaryCard
      product={product}
      formattedTitle={formattedTitle}
      isMobile={isMobile}
      isSuperuser={isSuperuser}
      scope={priceInsights.scope}
      overallSummary={ov && ov.scope === priceInsights.scope ? ov : undefined}
      isWaitingFirstInsights={isWaitingFirstInsights}
      onClose={onClose}
    />
  );

  const editBatchModal = editingBatch ? (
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
        await mutations.deleteInventoryBatch({ batchId, listId: 0 });
      }}
    />
  ) : null;

  if (isMobile) {
    return (
      <>
        <MobileBaseModal
          isOpen={isOpen}
          onClose={onClose}
          title={
            <div className="flex items-center gap-2 min-w-0">
              <ShoppingIcon className="w-5 h-5 text-lime-700 shrink-0" />
              <span className="truncate">{formattedTitle}</span>
            </div>
          }
        >
          <div className="space-y-3 pb-4">
            {summaryCard}

            <div className="bg-white rounded-2xl border border-gray-200 p-4">
              <ProductPriceInsightsPanel
                productId={productId}
                productName={product.displayName}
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
          </div>
        </MobileBaseModal>
        {editBatchModal}
      </>
    );
  }

  const desktopModal = (
    <div
      className="fixed inset-0 bg-gray-900/40 backdrop-blur-sm flex items-center justify-center z-[9999] p-4 pointer-events-auto animate-fadeIn"
      onClick={onClose}
    >
      <div
        className="flex flex-col lg:flex-row gap-4 items-stretch w-full max-w-6xl max-h-[85vh] justify-center pointer-events-none"
        onClick={(e) => e.stopPropagation()}
      >
        <ShoppingItemDetailBrandsPanel
          item={virtualItem}
          personalBatches={brandsSeedBatches}
          className="w-full lg:w-72 shrink-0"
        />

        <ProductPriceInsightsPanel
          productId={productId}
          productName={product.displayName}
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
          className="w-full lg:w-[460px] shrink-0"
        />

        <div className="pointer-events-auto shrink-0 w-full lg:w-[320px] flex flex-col gap-4">
          {summaryCard}
        </div>
      </div>
      {editBatchModal}
    </div>
  );

  return createPortal(desktopModal, document.body);
};

export default ShoppingCatalogProductDetailModal;
