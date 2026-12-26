// src/components/archive/shopping/products/ProductBrandJudgmentModal.tsx
import React, { useEffect, useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import MobileBaseModal from '@/mobile/components/modals/MobileBaseModal';
import { TagIcon } from '@/components/shared/utils/Icons';
import BrandPreferenceRatingControl from '@/components/shared/shopping/BrandPreferenceRatingControl';
import { useBrandRatingMutation } from '@/hooks/shopping/useBrandRatingMutation';
import { getBrandJudgmentForDisplay } from '@/utils/shoppingBrandPreference';
import type { ProductBrandPriceGroup, ShoppingProductOption } from '@/types/shopping';

export interface ProductBrandJudgmentModalProps {
  isOpen: boolean;
  isMobile: boolean;
  productId: number;
  productName: string;
  productsCatalog: ReadonlyArray<ShoppingProductOption>;
  brandGroup: ProductBrandPriceGroup | null;
  onClose: () => void;
}

export const ProductBrandJudgmentModal: React.FC<ProductBrandJudgmentModalProps> = ({
  isOpen,
  isMobile,
  productId,
  productName,
  productsCatalog,
  brandGroup,
  onClose,
}) => {
  const { saveBrandRating } = useBrandRatingMutation();
  const [draftNotes, setDraftNotes] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen || !brandGroup) return;
    const current = getBrandJudgmentForDisplay({
      productId,
      productName,
      brandId: brandGroup.brandId,
      brandName: brandGroup.brandName,
      notes: brandGroup.brandNotes ?? undefined,
      products: productsCatalog,
    });
    setDraftNotes(current?.rawNotes ?? null);
  }, [isOpen, brandGroup, productId, productName, productsCatalog]);

  if (!isOpen || !brandGroup || brandGroup.isUnbranded) return null;

  const handleSave = () => {
    saveBrandRating({
      productId,
      productName,
      brandId: brandGroup.brandId,
      brandName: brandGroup.brandName,
      notes: draftNotes && draftNotes.trim() ? draftNotes.trim() : null,
    });
    onClose();
  };

  const titleNode = (
    <div className="flex items-center gap-2 min-w-0">
      <TagIcon className="w-4 h-4 text-blue-600 shrink-0" />
      <span className="truncate text-sm font-bold text-slate-900">
        Giudizio marca
      </span>
    </div>
  );

  const formContent = (
    <div
      className="space-y-4"
      data-testid="brand-judgment-modal"
      onKeyDown={(e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
          e.preventDefault();
          handleSave();
        } else if (e.key === 'Escape') {
          e.preventDefault();
          onClose();
        }
      }}
    >
      <p className="text-xs text-slate-500">
        Esprimi un giudizio per <strong className="text-slate-800 capitalize">{brandGroup.brandName}</strong> sul
        prodotto <strong className="text-slate-800">{productName}</strong>.
      </p>

      <BrandPreferenceRatingControl
        productName={productName}
        brandName={brandGroup.brandName}
        value={draftNotes}
        onChange={setDraftNotes}
        lastPrice={brandGroup.latestPrice}
        lastSupplierName={brandGroup.latestSupplier}
        showPrice={brandGroup.latestPrice != null && brandGroup.latestPrice > 0}
      />

      <div className="flex items-center justify-between gap-2 pt-2 border-t border-slate-100">
        <button
          type="button"
          data-testid="brand-judgment-clear-btn"
          onClick={() => setDraftNotes(null)}
          className="px-3 py-1.5 rounded-xl text-xs font-bold text-slate-500 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
        >
          Azzera giudizio
        </button>

        <div className="flex items-center gap-2">
          <button
            type="button"
            data-testid="brand-judgment-cancel-btn"
            onClick={onClose}
            className="px-3.5 py-2 rounded-xl text-xs font-bold text-slate-600 bg-slate-100 hover:bg-slate-200 transition-colors cursor-pointer"
          >
            Annulla
          </button>
          <button
            type="button"
            data-testid="brand-judgment-save-btn"
            onClick={handleSave}
            className="px-4 py-2 rounded-xl text-xs font-bold text-white bg-blue-600 hover:bg-blue-700 shadow-2xs transition-colors cursor-pointer"
          >
            Salva giudizio
          </button>
        </div>
      </div>
    </div>
  );

  if (isMobile) {
    return (
      <MobileBaseModal
        isOpen={isOpen}
        onClose={onClose}
        title={titleNode}
        zIndexClass="z-[10060]"
      >
        <div className="pb-4">{formContent}</div>
      </MobileBaseModal>
    );
  }

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title={titleNode}
      maxWidthClass="max-w-md"
      zIndexClass="z-[10060]"
    >
      {formContent}
    </BaseModal>
  );
};

export default ProductBrandJudgmentModal;
