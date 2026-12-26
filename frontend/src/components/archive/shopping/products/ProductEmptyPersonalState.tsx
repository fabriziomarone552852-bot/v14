// src/components/archive/shopping/products/ProductEmptyPersonalState.tsx
import React from 'react';
import { UsersIcon } from '@/components/shared/utils/Icons';

export interface ProductEmptyPersonalStateProps {
  communityUnfilteredBatches: number;
  onSwitchToCommunity: () => void;
  compact?: boolean;
}

export const ProductEmptyPersonalState: React.FC<ProductEmptyPersonalStateProps> = ({
  communityUnfilteredBatches,
  onSwitchToCommunity,
  compact = false,
}) => {
  const communityLabel = `Passa a Community${
    communityUnfilteredBatches > 0 ? ` (${communityUnfilteredBatches})` : ''
  }`;

  if (compact) {
    return (
      <div
        data-testid="empty-personal-purchases-state"
        className="p-3 rounded-2xl border border-blue-100 bg-blue-50/60 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2"
      >
        <p className="text-xs font-semibold text-blue-900">
          Non hai ancora acquisti per questo prodotto
        </p>
        <button
          type="button"
          data-testid="switch-to-community-btn"
          onClick={onSwitchToCommunity}
          className="inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold text-white bg-blue-600 hover:bg-blue-700 shadow-2xs transition-colors cursor-pointer shrink-0"
        >
          <UsersIcon className="w-3.5 h-3.5" />
          <span>{communityLabel}</span>
        </button>
      </div>
    );
  }

  return (
    <div
      data-testid="empty-personal-purchases-state"
      className="py-8 px-4 text-center space-y-3 rounded-2xl border border-slate-200/90 bg-slate-50/70"
    >
      <p className="text-xs font-bold text-slate-700">
        Non hai ancora acquisti per questo prodotto
      </p>
      <p className="text-[11px] text-slate-500">
        {communityUnfilteredBatches === 1
          ? 'Nella Community è presente 1 rilevazione.'
          : communityUnfilteredBatches > 1
          ? `Nella Community sono presenti ${communityUnfilteredBatches} rilevazioni.`
          : 'Puoi consultare il pool comune nella vista Community.'}
      </p>
      <button
        type="button"
        data-testid="switch-to-community-btn"
        onClick={onSwitchToCommunity}
        className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold text-white bg-blue-600 hover:bg-blue-700 shadow-2xs transition-colors cursor-pointer"
      >
        <UsersIcon className="w-3.5 h-3.5" />
        <span>{communityLabel}</span>
      </button>
    </div>
  );
};

export default ProductEmptyPersonalState;
