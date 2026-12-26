// src/components/archive/shopping/products/ProductPriceInsightsPanel.tsx
import React, { useState } from 'react';
import { User } from 'lucide-react';
import {
  CloseIcon,
  SearchIcon,
  ShoppingIcon,
  UsersIcon,
} from '@/components/shared/utils/Icons';
import { YearSyncLoadOverlay } from '@/components/year/YearSyncLoadOverlay';
import type {
  ItemBatchRecord,
  ProductBrandPriceGroup,
  ProductPriceInsightsResult,
  ProductPriceInsightsScope,
  ProductPriceInsightsViewMode,
  ShoppingProductOption,
} from '@/types/shopping';
import { ProductBrandJudgmentModal } from './ProductBrandJudgmentModal';
import { ProductEmptyPersonalState } from './ProductEmptyPersonalState';
import { ProductPriceBatchRow } from './ProductPriceBatchRow';
import { ProductPriceOverviewStrip } from './ProductPriceOverviewStrip';
import { ProductPricesByBrandView } from './ProductPricesByBrandView';
import { ProductPriceScopeSelect } from './ProductPriceScopeSelect';

export interface ProductPriceInsightsPanelProps {
  productId: number;
  productName: string;
  productsCatalog: ReadonlyArray<ShoppingProductOption>;
  scope: ProductPriceInsightsScope;
  onScopeChange: (scope: ProductPriceInsightsScope) => void;
  isMobile: boolean;
  viewMode: ProductPriceInsightsViewMode;
  onViewModeChange: (mode: ProductPriceInsightsViewMode) => void;
  searchInput: string;
  onSearchInputChange: (value: string) => void;
  debouncedSearch: string;
  insights: ProductPriceInsightsResult | undefined;
  isLoading: boolean;
  hasLoadIssue: boolean;
  loadIssueMessage: string | null;
  onRetry: () => void;
  expandedBrandKeys: Record<string, boolean>;
  onToggleBrand: (brandKey: string) => void;
  chronologicalItems: ReadonlyArray<ItemBatchRecord>;
  hasMoreChronological: boolean;
  isLoadingMoreChrono: boolean;
  chronoLoadMoreError: string | null;
  onLoadMoreChronological: () => void;
  getBrandBatches: (group: ProductBrandPriceGroup) => ItemBatchRecord[];
  getBrandPaginationState: (group: ProductBrandPriceGroup) => {
    hasMore: boolean;
    isLoadingMore: boolean;
    loadMoreError: string | null;
  };
  onLoadMoreForBrand: (group: ProductBrandPriceGroup) => void;
  onEditBatch?: (batch: ItemBatchRecord) => void;
  onDeleteBatch?: (batch: ItemBatchRecord) => void;
  embedded?: boolean;
  className?: string;
}

export const ProductPriceInsightsPanel: React.FC<ProductPriceInsightsPanelProps> = ({
  productId,
  productName,
  productsCatalog,
  scope,
  onScopeChange,
  isMobile,
  viewMode,
  onViewModeChange,
  searchInput,
  onSearchInputChange,
  debouncedSearch,
  insights,
  isLoading,
  hasLoadIssue,
  loadIssueMessage,
  onRetry,
  expandedBrandKeys,
  onToggleBrand,
  chronologicalItems,
  hasMoreChronological,
  isLoadingMoreChrono,
  chronoLoadMoreError,
  onLoadMoreChronological,
  getBrandBatches,
  getBrandPaginationState,
  onLoadMoreForBrand,
  onEditBatch,
  onDeleteBatch,
  embedded = false,
  className = '',
}) => {
  const [ratingBrandGroup, setRatingBrandGroup] = useState<ProductBrandPriceGroup | null>(null);

  const ov = insights?.overallSummary;
  const isScopeSynced = ov != null && ov.scope === scope;
  const hasActiveSearch = Boolean(debouncedSearch.trim());
  const personalCount = ov ? ov.personalUnfilteredBatches : null;
  const communityCount = ov ? ov.communityUnfilteredBatches : null;

  const showEmptyPersonalChrono =
    scope === 'personal' &&
    isScopeSynced &&
    !hasActiveSearch &&
    ov.personalUnfilteredBatches === 0;

  const innerContent = (
    <div className="flex flex-col flex-1 min-h-0 space-y-3">
      {/* 0. Mobile: Tab a sottolineatura Personale / Community (stesso stile di MobileShoppingItemInsightsTabs) */}
      {isMobile && (
        <div
          className="flex items-center border-b border-gray-200 -mx-4 px-4 -mt-1 shrink-0"
          role="tablist"
          aria-label="Origine rilevazioni"
          data-testid="mobile-price-scope-slider"
        >
          <button
            type="button"
            role="tab"
            aria-selected={scope === 'personal'}
            data-testid="price-scope-tab-personal"
            onClick={() => onScopeChange('personal')}
            className={`flex-1 flex items-center justify-center gap-1.5 pb-2.5 pt-1 text-xs font-bold border-b-2 transition-colors cursor-pointer min-w-0 ${
              scope === 'personal'
                ? 'border-blue-600 text-blue-700'
                : 'border-transparent text-gray-500 hover:text-gray-700'
            }`}
          >
            <User className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">Personale</span>
            {personalCount !== null && (
              <span
                className={`text-[10px] font-extrabold px-1.5 py-0.2 rounded-full shrink-0 ${
                  scope === 'personal'
                    ? 'bg-blue-100 text-blue-700'
                    : 'bg-gray-100 text-gray-600'
                }`}
              >
                {personalCount}
              </span>
            )}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={scope === 'community'}
            data-testid="price-scope-tab-community"
            onClick={() => onScopeChange('community')}
            className={`flex-1 flex items-center justify-center gap-1.5 pb-2.5 pt-1 text-xs font-bold border-b-2 transition-colors cursor-pointer min-w-0 ${
              scope === 'community'
                ? 'border-blue-600 text-blue-700'
                : 'border-transparent text-gray-500 hover:text-gray-700'
            }`}
          >
            <UsersIcon className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">Community</span>
            {communityCount !== null && (
              <span
                className={`text-[10px] font-extrabold px-1.5 py-0.2 rounded-full shrink-0 ${
                  scope === 'community'
                    ? 'bg-blue-100 text-blue-700'
                    : 'bg-gray-100 text-gray-600'
                }`}
              >
                {communityCount}
              </span>
            )}
          </button>
        </div>
      )}

      {/* 1. Switcher Vista: Per Brand | Cronologico */}
      <div className="flex rounded-xl bg-gray-100 p-1 shrink-0" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={viewMode === 'by_brand'}
          data-testid="price-insights-tab-by-brand"
          onClick={() => onViewModeChange('by_brand')}
          className={`flex-1 py-1.5 rounded-lg text-xs font-bold transition cursor-pointer ${
            viewMode === 'by_brand'
              ? 'bg-white text-blue-700 shadow-2xs'
              : 'text-gray-500 hover:text-gray-800'
          }`}
        >
          Per Brand{isScopeSynced ? ` (${insights?.brands.length ?? 0})` : ''}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={viewMode === 'chronological'}
          data-testid="price-insights-tab-chronological"
          onClick={() => onViewModeChange('chronological')}
          className={`flex-1 py-1.5 rounded-lg text-xs font-bold transition cursor-pointer ${
            viewMode === 'chronological'
              ? 'bg-white text-blue-700 shadow-2xs'
              : 'text-gray-500 hover:text-gray-800'
          }`}
        >
          Cronologico{isScopeSynced ? ` (${ov.totalBatches})` : ''}
        </button>
      </div>

      {/* 2. Barra di Ricerca su Tutto lo Storico dello Scope Selezionato */}
      <div className="shrink-0 space-y-1">
        <div className="relative">
          <SearchIcon className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={searchInput}
            onChange={(e) => onSearchInputChange(e.target.value)}
            data-testid="product-price-search-input"
            placeholder={
              scope === 'personal'
                ? 'Cerca marca, negozio, lista o note nei tuoi acquisti...'
                : 'Cerca marca, negozio o tue liste/note...'
            }
            className="w-full pl-9 pr-8 py-2 text-xs font-medium bg-slate-50 border border-slate-200 rounded-xl text-slate-800 placeholder-slate-400 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-400 transition"
          />
          {searchInput && (
            <button
              type="button"
              onClick={() => onSearchInputChange('')}
              aria-label="Cancella ricerca"
              className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-slate-400 hover:text-slate-700 rounded-lg hover:bg-slate-100 cursor-pointer"
            >
              <CloseIcon className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* 3. Riepilogo Statistiche Calcolato dal Server sullo Scope Selezionato (mai falsi "0") */}
      {isScopeSynced && <ProductPriceOverviewStrip summary={ov} />}

      {/* 4. Contenitore con Overlay Caricamento 0px shift + "Riprova" */}
      <div
        className={`relative min-h-[220px] ${
          embedded ? '' : 'flex-1 overflow-y-auto modal-scrollbar pr-0.5'
        }`}
      >
        <YearSyncLoadOverlay
          isLoading={isLoading}
          hasLoadIssue={hasLoadIssue}
          loadIssueMessage={loadIssueMessage}
          onRetry={onRetry}
          testIdPrefix="product-price-insights"
          ariaLabel="Caricamento storico prezzi prodotto"
          defaultErrorMessage="Impossibile caricare lo storico prezzi del prodotto."
        />

        {!insights || !isScopeSynced ? (
          <div className="min-h-[220px]" aria-hidden="true" />
        ) : viewMode === 'by_brand' ? (
          <ProductPricesByBrandView
            productId={productId}
            productName={productName}
            productsCatalog={productsCatalog}
            brands={insights.brands}
            scope={scope}
            isMobile={isMobile}
            personalUnfilteredBatches={ov.personalUnfilteredBatches}
            communityUnfilteredBatches={ov.communityUnfilteredBatches}
            onSwitchToCommunity={() => onScopeChange('community')}
            expandedBrandKeys={expandedBrandKeys}
            onToggleBrand={onToggleBrand}
            getBrandBatches={getBrandBatches}
            getBrandPaginationState={getBrandPaginationState}
            onLoadMoreForBrand={onLoadMoreForBrand}
            onRateBrand={(g) => setRatingBrandGroup(g)}
            onEditBatch={onEditBatch}
            onDeleteBatch={onDeleteBatch}
            hasActiveSearch={hasActiveSearch}
          />
        ) : chronologicalItems.length === 0 ? (
          showEmptyPersonalChrono ? (
            <ProductEmptyPersonalState
              communityUnfilteredBatches={ov.communityUnfilteredBatches}
              onSwitchToCommunity={() => onScopeChange('community')}
            />
          ) : (
            <div className="py-10 text-center space-y-1">
              <p className="text-xs font-bold text-slate-600">
                {hasActiveSearch
                  ? 'Nessuna rilevazione corrisponde alla ricerca.'
                  : 'Nessun prezzo registrato per questo prodotto.'}
              </p>
              {hasActiveSearch && (
                <p className="text-[11px] text-slate-400">
                  La ricerca per lista e note filtra solo i tuoi acquisti personali o condivisi.
                </p>
              )}
            </div>
          )
        ) : (
          <div className="space-y-2" data-testid="product-prices-chronological-list">
            {chronologicalItems.map((batch) => (
              <ProductPriceBatchRow
                key={batch.id}
                batch={batch}
                scope={scope}
                showBrandBadge={true}
                onEditBatch={onEditBatch}
                onDeleteBatch={onDeleteBatch}
              />
            ))}

            {chronoLoadMoreError && (
              <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
                <span>{chronoLoadMoreError}</span>
                <button
                  type="button"
                  onClick={onLoadMoreChronological}
                  className="font-extrabold text-blue-700 hover:underline cursor-pointer shrink-0"
                >
                  Riprova
                </button>
              </div>
            )}

            {hasMoreChronological && (
              <button
                type="button"
                disabled={isLoadingMoreChrono}
                onClick={onLoadMoreChronological}
                className="w-full py-2 rounded-xl text-xs font-bold text-blue-700 bg-white hover:bg-blue-50 border border-blue-200 transition-colors cursor-pointer disabled:opacity-60"
              >
                {isLoadingMoreChrono
                  ? 'Caricamento...'
                  : `Mostra altre rilevazioni (${chronologicalItems.length} di ${ov.totalBatches})`}
              </button>
            )}
          </div>
        )}
      </div>

      {/* Modale modifica giudizio marca (da pressione prolungata su Mobile o pulsante Valuta/Giudizio su Desktop) */}
      <ProductBrandJudgmentModal
        isOpen={Boolean(ratingBrandGroup)}
        isMobile={isMobile}
        productId={productId}
        productName={productName}
        productsCatalog={productsCatalog}
        brandGroup={ratingBrandGroup}
        onClose={() => setRatingBrandGroup(null)}
      />
    </div>
  );

  if (embedded) {
    return innerContent;
  }

  return (
    <div
      className={`pointer-events-auto bg-white rounded-2xl shadow-2xl border border-gray-200 p-4 flex flex-col space-y-3 ${className}`}
    >
      <div className="flex items-center justify-between gap-2 pb-2.5 border-b border-gray-100 shrink-0">
        <div className="flex items-center gap-2 min-w-0">
          <ShoppingIcon className="w-4 h-4 text-blue-600 shrink-0" />
          <h3 className="text-xs font-bold text-gray-800 uppercase tracking-wider truncate">
            Ricerca &amp; Prezzi Prodotto
          </h3>
        </div>
        <ProductPriceScopeSelect
          scope={scope}
          onChange={onScopeChange}
          personalCount={personalCount}
          communityCount={communityCount}
        />
      </div>

      {innerContent}
    </div>
  );
};

export default ProductPriceInsightsPanel;
