// src/components/archive/shopping/products/ProductPriceScopeSelect.tsx
import React, { useRef, useState } from 'react';
import { User } from 'lucide-react';
import { useOutsideClick } from '@/hooks/useOutsideClick';
import { useDropdownPosition } from '@/hooks/useDropdownPosition';
import { PortalDropdownMenu } from '@/components/shared/form';
import {
  CheckCircleIcon,
  DropdownIcon,
  UsersIcon,
} from '@/components/shared/utils/Icons';
import type { ProductPriceInsightsScope } from '@/types/shopping';

export interface ProductPriceScopeSelectProps {
  scope: ProductPriceInsightsScope;
  onChange: (scope: ProductPriceInsightsScope) => void;
  personalCount: number | null;
  communityCount: number | null;
}

interface ScopeOption {
  id: ProductPriceInsightsScope;
  label: string;
  description: string;
  count: number | null;
  icon: React.ReactNode;
}

export const ProductPriceScopeSelect: React.FC<ProductPriceScopeSelectProps> = ({
  scope,
  onChange,
  personalCount,
  communityCount,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  const containerRef = useOutsideClick<HTMLDivElement>((e: MouseEvent | TouchEvent) => {
    if (dropdownRef.current && dropdownRef.current.contains(e.target as Node)) {
      return;
    }
    setIsOpen(false);
  });

  const { openUpwards, coords } = useDropdownPosition(containerRef, {
    isOpen,
    threshold: 180,
  });

  const options: ScopeOption[] = [
    {
      id: 'personal',
      label: 'Personale',
      description: 'Solo i tuoi acquisti',
      count: personalCount,
      icon: <User className="w-3.5 h-3.5" />,
    },
    {
      id: 'community',
      label: 'Community',
      description: 'Pool comune (inclusi i tuoi)',
      count: communityCount,
      icon: <UsersIcon className="w-3.5 h-3.5" />,
    },
  ];

  const active = options.find((opt) => opt.id === scope) ?? options[0];

  const handleSelect = (nextScope: ProductPriceInsightsScope) => {
    onChange(nextScope);
    setIsOpen(false);
  };

  const menuWidth = Math.max(coords.width, 232);
  const alignedCoords = {
    ...coords,
    width: menuWidth,
    left: Math.max(8, coords.left + coords.width - menuWidth),
  };

  return (
    <div ref={containerRef} className="relative shrink-0">
      <button
        type="button"
        data-testid="price-scope-dropdown-trigger"
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        onClick={() => setIsOpen((prev) => !prev)}
        className="flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-slate-100 hover:bg-slate-200/70 border border-slate-200 text-xs font-bold text-slate-800 transition-colors cursor-pointer select-none"
      >
        <span className="text-slate-600 shrink-0">{active.icon}</span>
        <span>
          {active.label}
          {active.count !== null ? ` (${active.count})` : ''}
        </span>
        <DropdownIcon
          className={`w-3.5 h-3.5 text-slate-400 shrink-0 transition-transform ${
            isOpen ? 'rotate-180' : ''
          }`}
        />
      </button>

      <PortalDropdownMenu
        isOpen={isOpen}
        coords={alignedCoords}
        openUpwards={openUpwards}
        dropdownRef={dropdownRef}
        zIndex={10050}
      >
        <div className="p-1.5 space-y-1" role="listbox">
          {options.map((opt) => {
            const isSelected = opt.id === scope;
            return (
              <button
                key={opt.id}
                type="button"
                role="option"
                aria-selected={isSelected}
                data-testid={`price-scope-option-${opt.id}`}
                onClick={() => handleSelect(opt.id)}
                className={`w-full flex items-center justify-between gap-2 px-2.5 py-2 rounded-lg text-left text-xs transition-colors cursor-pointer ${
                  isSelected
                    ? 'bg-blue-50 text-blue-800 font-extrabold'
                    : 'text-slate-700 hover:bg-slate-50 font-semibold'
                }`}
              >
                <div className="flex items-center gap-2 min-w-0">
                  <span className="shrink-0 text-slate-500">{opt.icon}</span>
                  <div className="min-w-0">
                    <div className="truncate">
                      {opt.label}
                      {opt.count !== null ? ` (${opt.count})` : ''}
                    </div>
                    <div className="text-[10px] font-medium text-slate-400 truncate">
                      {opt.description}
                    </div>
                  </div>
                </div>
                {isSelected && <CheckCircleIcon className="w-3.5 h-3.5 text-blue-600 shrink-0" />}
              </button>
            );
          })}
        </div>
      </PortalDropdownMenu>
    </div>
  );
};

export default ProductPriceScopeSelect;
