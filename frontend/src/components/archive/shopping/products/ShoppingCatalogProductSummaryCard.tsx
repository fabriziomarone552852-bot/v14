// src/components/archive/shopping/products/ShoppingCatalogProductSummaryCard.tsx
import React, { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import {
  CheckIcon,
  CloseIcon,
  EditIcon,
  ShoppingIcon,
} from '@/components/shared/utils/Icons';
import { shoppingQueryKeys, updateShoppingProduct } from '@/api/shoppingApi';
import type {
  ProductPriceInsightsScope,
  ProductPriceOverallSummary,
} from '@/types/shopping';
import type { EnrichedCatalogProduct } from './useShoppingArchiveProductsLogic';

export interface ShoppingCatalogProductSummaryCardProps {
  product: EnrichedCatalogProduct;
  formattedTitle: string;
  isMobile: boolean;
  isSuperuser: boolean;
  scope: ProductPriceInsightsScope;
  overallSummary: ProductPriceOverallSummary | undefined;
  isWaitingFirstInsights: boolean;
  onClose: () => void;
}

export const ShoppingCatalogProductSummaryCard: React.FC<
  ShoppingCatalogProductSummaryCardProps
> = ({
  product,
  formattedTitle,
  isMobile,
  isSuperuser,
  scope,
  overallSummary,
  isWaitingFirstInsights,
  onClose,
}) => {
  const queryClient = useQueryClient();
  const [isEditingName, setIsEditingName] = useState(false);
  const [draftName, setDraftName] = useState(product.displayName);
  const [isSavingName, setIsSavingName] = useState(false);
  const [nameError, setNameError] = useState<string | null>(null);

  useEffect(() => {
    setDraftName(product.displayName);
    setIsEditingName(false);
    setNameError(null);
  }, [product.product.id, product.displayName]);

  const handleSaveName = async () => {
    const trimmed = draftName.trim();
    if (!trimmed) return;
    setIsSavingName(true);
    setNameError(null);
    try {
      await updateShoppingProduct(product.product.id, { name: trimmed });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: shoppingQueryKeys.products() }),
        queryClient.invalidateQueries({ queryKey: shoppingQueryKeys.productPriceInsightsRoot() }),
      ]);
      setIsEditingName(false);
    } catch (err: unknown) {
      setNameError(
        err instanceof Error && err.message ? err.message : 'Impossibile aggiornare il nome.'
      );
    } finally {
      setIsSavingName(false);
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-gray-200 p-4 space-y-3 shadow-xs">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-3 min-w-0 flex-1">
          <div className="w-10 h-10 rounded-xl bg-lime-50 border border-lime-200 text-lime-700 flex items-center justify-center shrink-0">
            <ShoppingIcon className="w-5 h-5" />
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
              Prodotto Catalogo
            </p>
            {isEditingName ? (
              <div className="flex items-center gap-1.5 mt-1">
                <input
                  type="text"
                  value={draftName}
                  onChange={(e) => setDraftName(e.target.value)}
                  className="flex-1 min-w-0 px-2.5 py-1 text-sm font-bold border border-blue-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/20"
                  autoFocus
                />
                <button
                  type="button"
                  onClick={handleSaveName}
                  disabled={isSavingName || !draftName.trim()}
                  className="p-1.5 rounded-lg bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 cursor-pointer"
                  title="Salva nome"
                >
                  <CheckIcon className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setIsEditingName(false);
                    setDraftName(product.displayName);
                    setNameError(null);
                  }}
                  className="p-1.5 rounded-lg text-slate-400 hover:bg-slate-100 cursor-pointer"
                  title="Annulla"
                >
                  <CloseIcon className="w-4 h-4" />
                </button>
              </div>
            ) : (
              <div className="flex items-center gap-1.5 min-w-0">
                <h2 className="text-lg font-extrabold text-slate-900 truncate">
                  {formattedTitle}
                </h2>
                {isSuperuser && (
                  <button
                    type="button"
                    onClick={() => setIsEditingName(true)}
                    className="p-1 text-slate-400 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors cursor-pointer shrink-0"
                    title="Rinomina prodotto (Admin)"
                  >
                    <EditIcon className="w-4 h-4" />
                  </button>
                )}
              </div>
            )}
          </div>
        </div>

        {!isMobile && (
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-lg transition-colors cursor-pointer shrink-0"
            aria-label="Chiudi"
          >
            <CloseIcon className="w-5 h-5" />
          </button>
        )}
      </div>

      {nameError && (
        <p className="text-xs font-semibold text-rose-600 bg-rose-50 border border-rose-200 rounded-lg px-2.5 py-1.5">
          {nameError}
        </p>
      )}

      <div className="grid grid-cols-3 gap-2 pt-2 border-t border-slate-100 text-center">
        <div className="p-2 rounded-xl bg-slate-50 border border-slate-100">
          <p className="text-[10px] font-bold uppercase text-slate-400">Marche</p>
          <p className="text-sm font-extrabold text-slate-800">
            {overallSummary
              ? overallSummary.brandsCount
              : isWaitingFirstInsights
              ? '—'
              : scope === 'community'
              ? product.brands.length
              : '—'}
          </p>
        </div>
        <div className="p-2 rounded-xl bg-slate-50 border border-slate-100">
          <p className="text-[10px] font-bold uppercase text-slate-400">
            {scope === 'personal' ? 'Tuoi Acq.' : 'Community'}
          </p>
          <p className="text-sm font-extrabold text-slate-800">
            {overallSummary
              ? overallSummary.unfilteredTotalBatches
              : isWaitingFirstInsights
              ? '—'
              : scope === 'personal'
              ? product.purchaseCount
              : '—'}
          </p>
        </div>
        <div className="p-2 rounded-xl bg-slate-50 border border-slate-100">
          <p className="text-[10px] font-bold uppercase text-slate-400">Ultimo</p>
          <p className="text-sm font-extrabold text-emerald-700">
            {overallSummary
              ? overallSummary.latestPrice != null
                ? `€${overallSummary.latestPrice.toFixed(2)}`
                : '—'
              : isWaitingFirstInsights
              ? '—'
              : scope === 'personal' && product.purchaseCount > 0 && product.lastPrice != null
              ? `€${product.lastPrice.toFixed(2)}`
              : '—'}
          </p>
        </div>
      </div>
    </div>
  );
};

export default ShoppingCatalogProductSummaryCard;
