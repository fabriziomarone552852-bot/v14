// src/components/admin/shopping/AdminShoppingUnitPriceCell.tsx
import React, { useState } from 'react';
import { sanitizeDecimalString, parseDecimalValue } from '@/utils/decimalUtils';

interface AdminShoppingUnitPriceCellProps {
  unitPrice: number;
  qtyValue: number;
  priceValue: number;
  disabled: boolean;
  onApplyMissingPrice: (calcPrice: number) => void;
  onApplyMissingQty: (calcQty: number) => void;
}

export const AdminShoppingUnitPriceCell: React.FC<AdminShoppingUnitPriceCellProps> = ({
  unitPrice,
  qtyValue,
  priceValue,
  disabled,
  onApplyMissingPrice,
  onApplyMissingQty,
}) => {
  const [isEditing, setIsEditing] = useState(false);
  const [unitPriceInput, setUnitPriceInput] = useState('');

  const isSuspiciousPrice = unitPrice > 45 || unitPrice < 0.15;
  const isBothCanonicalPresent = qtyValue > 0 && priceValue > 0;
  const canUnlockUnitPrice = !isBothCanonicalPresent && (qtyValue > 0 || priceValue > 0);

  const handleApply = () => {
    setIsEditing(false);
    const u = parseDecimalValue(unitPriceInput, 0);
    if (u <= 0 || isBothCanonicalPresent) return;
    if (qtyValue > 0 && priceValue <= 0) {
      onApplyMissingPrice(Math.round(qtyValue * u * 100) / 100);
    } else if (priceValue > 0 && qtyValue <= 0) {
      onApplyMissingQty(Math.round((priceValue / u) * 1000) / 1000);
    }
  };

  if (isEditing) {
    return (
      <div className="relative flex items-center justify-end">
        <input
          type="text"
          inputMode="decimal"
          autoFocus
          disabled={disabled}
          placeholder="0.00"
          value={unitPriceInput}
          onChange={(e) => setUnitPriceInput(sanitizeDecimalString(e.target.value))}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault();
              handleApply();
            } else if (e.key === 'Escape') {
              e.preventDefault();
              setIsEditing(false);
            }
          }}
          onBlur={handleApply}
          className="w-24 px-1.5 py-0.5 text-right font-mono font-bold text-xs border-2 border-indigo-500 rounded-lg bg-white outline-none focus:ring-2 focus:ring-indigo-200 text-indigo-900 shadow-sm"
          title="Premi Invio per calcolare il valore mancante o Esc per annullare"
        />
      </div>
    );
  }

  if (canUnlockUnitPrice) {
    return (
      <span
        onDoubleClick={() => {
          if (disabled) return;
          setUnitPriceInput(unitPrice > 0 ? String(Math.round(unitPrice * 100) / 100) : '');
          setIsEditing(true);
        }}
        className="inline-block px-2 py-0.5 rounded-lg bg-amber-50 hover:bg-amber-100/80 text-amber-900 border border-amber-300 font-mono font-bold text-xs cursor-pointer transition select-none shadow-2xs group"
        title="💡 Doppio click per inserire il prezzo unitario e ricavare il dato mancante (quantità o prezzo totale) 🧮"
      >
        <span className="flex items-center gap-1">
          <span>🧮</span>
          <span>{unitPrice > 0 ? `${unitPrice.toFixed(2)} €` : 'Calcola'}</span>
        </span>
      </span>
    );
  }

  return (
    <span
      className={`font-bold text-xs select-none ${
        isSuspiciousPrice ? 'text-rose-600 bg-rose-50 px-1.5 py-0.5 rounded' : 'text-slate-600'
      }`}
      title={
        isBothCanonicalPresent
          ? isSuspiciousPrice
            ? 'Prezzo unitario anomalo (modifica disabilitata: quantità e prezzo già presenti)'
            : 'Prezzo unitario calcolato automaticamente (modifica disabilitata)'
          : 'Inserisci quantità o prezzo per abilitare il calcolo da prezzo unitario'
      }
    >
      {unitPrice > 0 ? `${unitPrice.toFixed(2)} €` : '-'}
    </span>
  );
};
