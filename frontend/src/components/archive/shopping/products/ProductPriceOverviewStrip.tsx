// src/components/archive/shopping/products/ProductPriceOverviewStrip.tsx
import React from 'react';
import { StoreIcon } from '@/components/shared/utils/Icons';
import { formatToItalianShortDate } from '@/utils/dateUtils';
import type { ProductPriceOverallSummary } from '@/types/shopping';

export interface ProductPriceOverviewStripProps {
  summary: ProductPriceOverallSummary;
}

export const ProductPriceOverviewStrip: React.FC<ProductPriceOverviewStripProps> = ({
  summary,
}) => {
  if (summary.validPriceCount <= 0) return null;

  return (
    <div className="grid grid-cols-3 gap-2 shrink-0">
      <div className="p-2 rounded-xl bg-emerald-50/90 border border-emerald-200/80">
        <p className="text-[10px] font-bold uppercase text-emerald-700">Miglior Prezzo</p>
        <p className="text-xs font-extrabold text-emerald-900 mt-0.5">
          {summary.lowestPrice != null
            ? `€${summary.lowestPrice.toFixed(2)}/${summary.lowestUnit || 'unità'}`
            : '—'}
        </p>
        <p className="text-[10px] text-emerald-700 truncate mt-0.5 flex items-center gap-0.5">
          <StoreIcon className="w-2.5 h-2.5 shrink-0" />
          <span className="truncate">{summary.lowestSupplier || '—'}</span>
        </p>
      </div>

      <div className="p-2 rounded-xl bg-blue-50/70 border border-blue-200/70">
        <p className="text-[10px] font-bold uppercase text-blue-700">Prezzo Medio</p>
        <p className="text-xs font-extrabold text-blue-950 mt-0.5">
          {summary.avgPrice != null
            ? `€${summary.avgPrice.toFixed(2)}/${summary.primaryUnit || 'unità'}`
            : '—'}
        </p>
        <p className="text-[10px] text-blue-700/80 truncate mt-0.5">
          su {summary.validPriceCount} {summary.validPriceCount === 1 ? 'prezzo' : 'prezzi'}
        </p>
      </div>

      <div className="p-2 rounded-xl bg-slate-50 border border-slate-200">
        <p className="text-[10px] font-bold uppercase text-slate-500">Ultimo Prezzo</p>
        <p className="text-xs font-extrabold text-slate-800 mt-0.5">
          {summary.latestPrice != null
            ? `€${summary.latestPrice.toFixed(2)}/${summary.latestUnit || 'unità'}`
            : '—'}
        </p>
        <p className="text-[10px] text-slate-500 truncate mt-0.5">
          {summary.latestDate ? formatToItalianShortDate(summary.latestDate) : '—'}
        </p>
      </div>
    </div>
  );
};

export default ProductPriceOverviewStrip;
