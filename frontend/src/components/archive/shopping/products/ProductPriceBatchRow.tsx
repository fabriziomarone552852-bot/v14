// src/components/archive/shopping/products/ProductPriceBatchRow.tsx
import React from 'react';
import { EditIcon, StoreIcon, TagIcon, TrashIcon } from '@/components/shared/utils/Icons';
import { formatUnitForQuantity } from '@/components/shared/shopping/ShoppingUnitSelect';
import { formatToItalianShortDate } from '@/utils/dateUtils';
import type { ItemBatchRecord, ProductPriceInsightsScope } from '@/types/shopping';

export interface ProductPriceBatchRowProps {
  batch: ItemBatchRecord;
  scope?: ProductPriceInsightsScope;
  showBrandBadge?: boolean;
  onEditBatch?: (batch: ItemBatchRecord) => void;
  onDeleteBatch?: (batch: ItemBatchRecord) => void;
}

export const ProductPriceBatchRow: React.FC<ProductPriceBatchRowProps> = ({
  batch,
  scope = 'community',
  showBrandBadge = false,
  onEditBatch,
  onDeleteBatch,
}) => {
  const isAccessibleRow =
    batch.id > 0 && (batch.isAccessible ?? batch.isOwn ?? false);
  const isOwnRow = batch.id > 0 && batch.isOwn === true;
  const isSharedMemberRow = !isOwnRow && isAccessibleRow;
  const isAnonRow = !isAccessibleRow;
  const canModify = isAccessibleRow && Boolean(batch.canManage && batch.id > 0);
  const isZeroPrice = batch.purchasePrice <= 0;

  const formattedUnit =
    formatUnitForQuantity(batch.unitName, batch.quantityPurchased) ||
    batch.unitName ||
    'unità';
  const singleUnitLabel =
    formatUnitForQuantity(batch.unitName, 1) || batch.unitName || 'unità';

  const dateLabel = batch.purchaseDate
    ? formatToItalianShortDate(batch.purchaseDate)
    : 'N/D';

  const displayUnitPrice =
    !isZeroPrice && batch.unitPrice != null && batch.unitPrice > 0
      ? batch.unitPrice
      : !isZeroPrice && batch.quantityPurchased > 0
      ? batch.purchasePrice / batch.quantityPurchased
      : null;

  const containerStyle = isAnonRow
    ? 'border-slate-200/80 bg-slate-50/70'
    : scope === 'community' && isOwnRow
    ? 'border-blue-200/90 bg-blue-50/35 hover:bg-blue-50/60'
    : 'border-gray-200 bg-white hover:bg-gray-50/80';

  return (
    <div
      data-testid={`product-batch-row-${batch.id}`}
      className={`p-2.5 rounded-xl border text-xs space-y-1.5 transition-colors ${containerStyle}`}
    >
      {/* Riga 1: Negozio + Marca + Badge Tuo/Condivisa (in Community) + Prezzo + Azioni */}
      <div className="flex items-center justify-between gap-2 min-w-0">
        <div className="flex items-center gap-1.5 min-w-0 flex-1 flex-wrap">
          <StoreIcon className="w-3.5 h-3.5 text-orange-500 shrink-0" />
          <span
            className="font-semibold text-slate-800 truncate"
            title={batch.supplierName || 'Negozio non specificato'}
          >
            {batch.supplierName || 'Negozio non specificato'}
          </span>

          {showBrandBadge && batch.brandName && (
            <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-md bg-indigo-50 text-indigo-700 border border-indigo-100 shrink-0 truncate max-w-[120px] capitalize">
              {batch.brandName}
            </span>
          )}

          {scope === 'community' && isOwnRow && (
            <span
              data-testid={`batch-own-badge-${batch.id}`}
              className="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-blue-100 text-blue-800 border border-blue-200 shrink-0"
            >
              Tuo
            </span>
          )}

          {scope === 'community' && isSharedMemberRow && (
            <span
              data-testid={`batch-shared-badge-${batch.id}`}
              className="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-indigo-100 text-indigo-800 border border-indigo-200 shrink-0"
            >
              Lista condivisa
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {batch.isOnSale && (
            <span className="inline-flex items-center gap-0.5 text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 border border-amber-200">
              <TagIcon className="w-2.5 h-2.5 text-amber-600" />
              <span>Offerta</span>
            </span>
          )}

          {isZeroPrice ? (
            <span
              className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 border border-slate-200"
              title="Prezzo a 0 € escluso dal calcolo del miglior prezzo"
            >
              0,00 € (omaggio)
            </span>
          ) : (
            <span className="font-extrabold text-slate-900 text-xs">
              €{batch.purchasePrice.toFixed(2)}
            </span>
          )}

          {canModify && onEditBatch && (
            <button
              type="button"
              data-testid={`edit-batch-btn-${batch.id}`}
              onClick={() => onEditBatch(batch)}
              className="p-1 text-slate-400 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors cursor-pointer"
              title="Modifica rilevazione"
              aria-label="Modifica rilevazione"
            >
              <EditIcon className="w-3.5 h-3.5" />
            </button>
          )}

          {canModify && onDeleteBatch && (
            <button
              type="button"
              data-testid={`delete-batch-btn-${batch.id}`}
              onClick={() => onDeleteBatch(batch)}
              className="p-1 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded-lg transition-colors cursor-pointer"
              title="Elimina rilevazione dallo storico"
              aria-label="Elimina rilevazione dallo storico"
            >
              <TrashIcon className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Riga 2: Quantità / Prezzo unitario + Lista (propri o lista condivisa) + Data */}
      <div className="flex items-center justify-between gap-2 text-[11px] text-slate-500 pt-1 border-t border-slate-100">
        <div className="flex items-center gap-1.5 min-w-0 truncate">
          <span className="font-medium text-slate-600 shrink-0">
            Q.tà: {batch.quantityPurchased} {formattedUnit}
          </span>
          {displayUnitPrice != null && batch.quantityPurchased !== 1 && (
            <span className="text-[10px] text-slate-400 shrink-0">
              (€{displayUnitPrice.toFixed(2)}/{singleUnitLabel})
            </span>
          )}
          <span className="text-slate-300 shrink-0">•</span>
          {isAnonRow ? (
            <span className="text-slate-400 truncate">Prezzo condiviso</span>
          ) : (
            <span className="truncate">
              Lista:{' '}
              <strong className="font-semibold text-slate-700">
                {batch.listName || 'Archivio'}
              </strong>
            </span>
          )}
        </div>

        <span className="shrink-0 font-semibold text-slate-500">{dateLabel}</span>
      </div>

      {/* Riga 3 opzionale: Note (solo per acquisti propri o liste condivise di cui si fa parte) */}
      {!isAnonRow && batch.notes && batch.notes.trim() && (
        <p className="text-[11px] italic text-slate-600 bg-slate-50 rounded-lg px-2 py-1 border border-slate-100 leading-snug">
          Note: «{batch.notes.trim()}»
        </p>
      )}
    </div>
  );
};

export default ProductPriceBatchRow;
