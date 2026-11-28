// src/components/shared/reminders/ReminderUnitPickerModal.tsx
import React from 'react';
import { createPortal } from 'react-dom';
import { CheckCircleIcon, CloseIcon } from '@/components/shared/utils/Icons';
import type { ReminderUnit } from '@/types/reminders';
import { getUnitSelectorLabel } from '@/utils/reminderUtils';
import { useBackHandler } from '@/utils/backButtonManager';

interface ReminderUnitPickerModalProps {
  isOpen: boolean;
  onClose: () => void;
  allowedUnits: ReminderUnit[];
  selectedUnit: ReminderUnit;
  onSelectUnit: (unit: ReminderUnit) => void;
  displayCount: number;
}

/**
 * Modale centrale per la scelta dell'unità di frequenza del promemoria personalizzato
 * (allineato allo stile di MobileEventFrequencyPickerModal).
 */
export const ReminderUnitPickerModal: React.FC<ReminderUnitPickerModalProps> = ({
  isOpen,
  onClose,
  allowedUnits,
  selectedUnit,
  onSelectUnit,
  displayCount,
}) => {
  useBackHandler(isOpen, onClose, 20);

  if (!isOpen) return null;

  return createPortal(
    <div
      className="fixed inset-0 z-[10001] bg-black/50 backdrop-blur-2xs flex items-center justify-center p-4 animate-fadeIn pointer-events-auto select-none"
      onClick={onClose}
      aria-hidden="true"
    >
      <div
        className="bg-white rounded-2xl shadow-2xl border border-gray-100 p-4 w-72 max-w-[90vw] animate-fadeIn max-h-[75vh] flex flex-col pointer-events-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex justify-between items-center pb-3 border-b border-gray-100 shrink-0">
          <h4 className="text-sm font-extrabold text-gray-900 uppercase tracking-wider">
            Frequenza Promemoria
          </h4>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-lg text-gray-400 hover:text-gray-700 transition-colors cursor-pointer"
          >
            <CloseIcon className="w-5 h-5" />
          </button>
        </div>

        <div className="py-2 space-y-1">
          {allowedUnits.map((u) => {
            const isSelected = selectedUnit === u;
            return (
              <button
                key={u}
                type="button"
                onClick={() => {
                  onSelectUnit(u);
                  onClose();
                }}
                className={`w-full px-3 py-2.5 rounded-xl text-sm font-bold capitalize cursor-pointer flex items-center justify-between transition-all ${
                  isSelected
                    ? 'bg-blue-50 text-blue-900'
                    : 'hover:bg-gray-50 text-gray-700'
                }`}
              >
                <span>{getUnitSelectorLabel(u, displayCount)}</span>
                {isSelected && (
                  <CheckCircleIcon className="w-4 h-4 text-blue-600 shrink-0" />
                )}
              </button>
            );
          })}
        </div>
      </div>
    </div>,
    document.body
  );
};

export default ReminderUnitPickerModal;
