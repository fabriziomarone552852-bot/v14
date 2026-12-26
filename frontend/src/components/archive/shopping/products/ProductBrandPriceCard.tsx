// src/components/archive/shopping/products/ProductBrandPriceCard.tsx
import React, { useCallback } from 'react';
import { ChevronDown } from 'lucide-react';
import { EditIcon, StoreIcon, TagIcon } from '@/components/shared/utils/Icons';
import { useLongPress } from '@/mobile/hooks/useLongPress';
import { formatToItalianShortDate } from '@/utils/dateUtils';
import { getBrandJudgmentForDisplay } from '@/utils/shoppingBrandPreference';
import type {
  ItemBatchRecord,
  ProductBrandPriceGroup,
  ProductPriceInsightsScope,
  ShoppingProductOption,
} from '@/types/shopping';
import { ProductPriceBatchRow } from './ProductPriceBatchRow';

export interface ProductBrandPriceCardProps {
  productId: number;
  productName: string;
  productsCatalog: ReadonlyArray<ShoppingProductOption>;
  group: ProductBrandPriceGroup;
  scope: ProductPriceInsightsScope;
  isMobile: boolean;
  isExpanded: boolean;
  onToggleBrand: (brandKey: string) => void;
  visibleBatches: ReadonlyArray<ItemBatchRecord>;
  pagination: {
    hasMore: boolean;
    isLoadingMore: boolean;
    loadMoreError: string | null;
  };
  onLoadMoreForBrand: (group: ProductBrandPriceGroup) => void;
  onRateBrand?: (group: ProductBrandPriceGroup) => void;
  onEditBatch?: (batch: ItemBatchRecord) => void;
  onDeleteBatch?: (batch: ItemBatchRecord) => void;
}

export const ProductBrandPriceCard: React.FC<ProductBrandPriceCardProps> = ({
  productId,
  productName,
  productsCatalog,
  group,
  scope,
  isMobile,
  isExpanded,
  onToggleBrand,
  visibleBatches,
  pagination,
  onLoadMoreForBrand,
  onRateBrand,
  onEditBatch,
  onDeleteBatch,
}) => {
  // Unico punto di accesso centralizzato per il giudizio sulla marca (pronto per PRIV-001 v15.9.18)
  const judgment = group.isUnbranded
    ? null
    : getBrandJudgmentForDisplay({
        productId,
        productName,
        brandId: group.brandId,
        brandName: group.brandName,
        notes: group.brandNotes ?? undefined,
        products: productsCatalog,
      });

  const isPos = judgment?.sentiment === 'positive';
  const isNeg = judgment?.sentiment === 'negative';
  const neutralComment = !isPos && !isNeg && judgment?.comment ? judgment.comment : null;
  const canRateBrand = !group.isUnbranded && Boolean(onRateBrand);
  const enableMobileLongPress = isMobile && canRateBrand;

  const handleLongPress = useCallback(() => {
    if (enableMobileLongPress && onRateBrand) {
      onRateBrand(group);
    }
  }, [enableMobileLongPress, onRateBrand, group]);

  const handleToggle = useCallback(() => {
    onToggleBrand(group.brandKey);
  }, [onToggleBrand, group.brandKey]);

  const longPressHandlers = useLongPress({
    delay: 400,
    onLongPress: handleLongPress,
    onClick: handleToggle,
  });

  const headerBorderClass = isNeg
    ? 'border-rose-200 bg-rose-50/40'
    : isPos
    ? 'border-emerald-200 bg-emerald-50/40'
    : 'border-slate-200 bg-white';

  const headerProps = enableMobileLongPress
    ? {
        ...longPressHandlers,
        onContextMenu: (e: React.MouseEvent) => e.preventDefault(),
      }
    : {
        onClick: handleToggle,
      };

  return (
    <div
      data-testid={`brand-price-group-${group.brandKey}`}
      className={`rounded-2xl border overflow-hidden transition-colors shadow-2xs ${headerBorderClass}`}
    >
      <div
        role="button"
        tabIndex={0}
        aria-expanded={isExpanded}
        data-testid={`brand-price-header-${group.brandKey}`}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            handleToggle();
          }
        }}
        {...headerProps}
        className="w-full text-left p-3 hover:bg-slate-50/60 transition-colors cursor-pointer space-y-2 select-none"
      >
        {/* Intestazione Marca + Giudizio + Conteggio Rilevazioni + Azione Giudizio Desktop + Chevron */}
        <div className="flex items-center justify-between gap-2 min-w-0">
          <div className="flex items-center gap-2 min-w-0 flex-1 flex-wrap">
            <span
              className={`text-sm font-extrabold truncate ${
                group.isUnbranded ? 'italic text-slate-600' : 'capitalize text-slate-900'
              }`}
            >
              {group.brandName}
            </span>

            {isPos && (
              <span
                data-testid={`brand-judgment-pill-${group.brandKey}`}
                className="inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200"
                title={judgment?.comment || 'Marchio consigliato'}
              >
                <span>👍</span>
                <span className="truncate max-w-[150px]">
                  {judgment?.comment || 'Consigliato'}
                </span>
              </span>
            )}

            {isNeg && (
              <span
                data-testid={`brand-judgment-pill-${group.brandKey}`}
                className="inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full bg-rose-100 text-rose-800 border border-rose-200"
                title={judgment?.comment || 'Marchio da evitare'}
              >
                <span>👎</span>
                <span className="truncate max-w-[150px]">
                  {judgment?.comment || 'Da evitare'}
                </span>
              </span>
            )}

            {neutralComment && (
              <span
                data-testid={`brand-judgment-pill-${group.brandKey}`}
                className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200"
                title={neutralComment}
              >
                <span className="truncate max-w-[150px]">«{neutralComment}»</span>
              </span>
            )}

            {group.hasMixedUnits && (
              <span
                className="inline-flex items-center gap-1 text-[10px] font-bold px-1.5 py-0.5 rounded-md bg-amber-50 text-amber-800 border border-amber-200"
                title={`Confronto miglior prezzo calcolato su "${group.primaryUnit || 'unità'}" (rilevate più unità: ${group.distinctUnits.join(', ')})`}
              >
                <TagIcon className="w-2.5 h-2.5 text-amber-600" />
                <span>Confronto su {group.primaryUnit || 'unità'}</span>
              </span>
            )}
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            {!isMobile && canRateBrand && onRateBrand && (
              <button
                type="button"
                data-testid={`rate-brand-btn-${group.brandKey}`}
                onClick={(e) => {
                  e.stopPropagation();
                  onRateBrand(group);
                }}
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-[10px] font-bold text-slate-600 bg-white hover:bg-blue-50 hover:text-blue-700 border border-slate-200 hover:border-blue-200 transition-colors cursor-pointer"
                title={judgment ? 'Modifica giudizio sulla marca' : 'Dai un giudizio alla marca'}
                aria-label={`Modifica giudizio per ${group.brandName}`}
              >
                <EditIcon className="w-3 h-3" />
                <span>{judgment ? 'Giudizio' : 'Valuta'}</span>
              </button>
            )}

            <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
              {group.batchCount} {group.batchCount === 1 ? 'ril.' : 'ril.'}
            </span>
            <ChevronDown
              className={`w-4 h-4 text-slate-500 transition-transform duration-200 ${
                isExpanded ? 'rotate-180' : ''
              }`}
            />
          </div>
        </div>

        {/* Miglior Prezzo & Ultimo Prezzo calcolati dal server su tutto lo storico della marca */}
        {group.validPriceCount > 0 ? (
          <div className="grid grid-cols-2 gap-2 pt-1">
            <div className="p-2 rounded-xl bg-emerald-50/80 border border-emerald-100">
              <p className="text-[10px] font-bold uppercase tracking-wider text-emerald-700">
                Miglior prezzo
              </p>
              <p className="text-xs font-extrabold text-emerald-900 mt-0.5">
                {group.lowestPrice != null
                  ? `€${group.lowestPrice.toFixed(2)} / ${group.lowestUnit || 'unità'}`
                  : '—'}
              </p>
              <div className="flex items-center justify-between gap-1 text-[10px] text-emerald-700/90 mt-0.5">
                <span className="inline-flex items-center gap-1 truncate">
                  <StoreIcon className="w-2.5 h-2.5 shrink-0" />
                  <span className="truncate">{group.lowestSupplier || '—'}</span>
                </span>
                <span className="shrink-0">
                  {group.lowestDate ? formatToItalianShortDate(group.lowestDate) : ''}
                </span>
              </div>
            </div>

            <div className="p-2 rounded-xl bg-slate-50 border border-slate-200/80">
              <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                Ultimo prezzo
              </p>
              <p className="text-xs font-extrabold text-slate-800 mt-0.5">
                {group.latestPrice != null
                  ? `€${group.latestPrice.toFixed(2)} / ${group.latestUnit || 'unità'}`
                  : '—'}
              </p>
              <div className="flex items-center justify-between gap-1 text-[10px] text-slate-500 mt-0.5">
                <span className="inline-flex items-center gap-1 truncate">
                  <StoreIcon className="w-2.5 h-2.5 text-orange-400 shrink-0" />
                  <span className="truncate">{group.latestSupplier || '—'}</span>
                </span>
                <span className="shrink-0">
                  {group.latestDate ? formatToItalianShortDate(group.latestDate) : ''}
                </span>
              </div>
            </div>
          </div>
        ) : (
          <p className="text-[11px] text-slate-400">
            {group.batchCount > 0
              ? 'Solo rilevazioni a 0,00 € (escluse dal calcolo miglior prezzo).'
              : scope === 'personal'
              ? 'Marca giudicata — nessun tuo acquisto registrato.'
              : 'Marchio associato al catalogo — nessun prezzo registrato.'}
          </p>
        )}
      </div>

      {/* Contenuto Accordion Espanso: Elenco Rilevazioni della Marca */}
      {isExpanded && (
        <div className="px-3 pb-3 pt-1.5 border-t border-slate-100 bg-slate-50/40 space-y-2">
          {visibleBatches.length === 0 ? (
            <p className="py-3 text-center text-[11px] text-slate-400">
              {scope === 'personal'
                ? 'Nessun tuo acquisto registrato per questa marca.'
                : 'Nessuna rilevazione di prezzo registrata per questo marchio.'}
            </p>
          ) : (
            visibleBatches.map((batch) => (
              <ProductPriceBatchRow
                key={batch.id}
                batch={batch}
                scope={scope}
                showBrandBadge={false}
                onEditBatch={onEditBatch}
                onDeleteBatch={onDeleteBatch}
              />
            ))
          )}

          {pagination.loadMoreError && (
            <div className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-xl bg-amber-50 border border-amber-200 text-[11px] text-amber-900">
              <span>{pagination.loadMoreError}</span>
              <button
                type="button"
                onClick={() => onLoadMoreForBrand(group)}
                className="font-extrabold text-blue-700 hover:underline cursor-pointer shrink-0"
              >
                Riprova
              </button>
            </div>
          )}

          {pagination.hasMore && (
            <button
              type="button"
              disabled={pagination.isLoadingMore}
              onClick={() => onLoadMoreForBrand(group)}
              className="w-full py-2 rounded-xl text-xs font-bold text-blue-700 bg-white hover:bg-blue-50 border border-blue-200 transition-colors cursor-pointer disabled:opacity-60"
            >
              {pagination.isLoadingMore
                ? 'Caricamento...'
                : `Mostra altre rilevazioni (${visibleBatches.length} di ${group.batchCount})`}
            </button>
          )}
        </div>
      )}
    </div>
  );
};

export default ProductBrandPriceCard;
