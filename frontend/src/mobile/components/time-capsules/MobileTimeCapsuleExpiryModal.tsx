// src/mobile/components/time-capsules/MobileTimeCapsuleExpiryModal.tsx
import React from 'react';
import { Calendar } from 'lucide-react';
import { SelectModalDialog } from '@/components/shared/form/SelectModalDialog';
import { CheckCircleIcon } from '@/components/shared/utils/Icons';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import { useBackHandler } from '@/utils/backButtonManager';
import {
  TIME_CAPSULE_PRESETS,
  type TimeCapsulePresetId,
} from '@/components/time-capsules/useTimeCapsulePageLogic';

export interface MobileTimeCapsuleExpiryModalProps {
  isOpen: boolean;
  onClose: () => void;
  selectedPreset: TimeCapsulePresetId;
  onSelectPreset: (preset: Exclude<TimeCapsulePresetId, 'custom'>) => void;
  unlockDate: string;
  isDatePickerOpen: boolean;
  onOpenDatePicker: () => void;
  onCloseDatePicker: () => void;
  onSelectCustomDate: (dateStr: string) => void;
  customDateShortLabel: string | null;
}

/**
 * Finestra modale centrata per la scelta della scadenza su mobile:
 * mostra tutti i preset rapidi più l'opzione "Personalizzato" collegata al DatePicker overlay.
 */
export const MobileTimeCapsuleExpiryModal: React.FC<MobileTimeCapsuleExpiryModalProps> = ({
  isOpen,
  onClose,
  selectedPreset,
  onSelectPreset,
  unlockDate,
  isDatePickerOpen,
  onOpenDatePicker,
  onCloseDatePicker,
  onSelectCustomDate,
  customDateShortLabel,
}) => {
  useBackHandler(isOpen, onClose, 20);
  useBackHandler(isDatePickerOpen, onCloseDatePicker, 25);

  const handlePresetClick = (preset: Exclude<TimeCapsulePresetId, 'custom'>) => {
    onSelectPreset(preset);
    onClose();
  };

  const handleCustomClick = () => {
    onClose();
    onOpenDatePicker();
  };

  return (
    <>
      <SelectModalDialog
        isOpen={isOpen}
        onClose={onClose}
        title="Quando vuoi sbloccarla?"
        maxWidthClass="max-w-sm"
        zIndex={10040}
      >
        <div className="space-y-1.5 py-1">
          {TIME_CAPSULE_PRESETS.map((preset) => {
            const isSelected = selectedPreset === preset.id;
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() =>
                  handlePresetClick(preset.id as Exclude<TimeCapsulePresetId, 'custom'>)
                }
                className={`w-full py-3 px-3.5 rounded-2xl flex items-center justify-between text-xs font-bold transition-all cursor-pointer ${
                  isSelected
                    ? 'bg-indigo-600 text-white shadow-xs'
                    : 'bg-gray-50 hover:bg-gray-100 text-gray-700 active:scale-[0.99]'
                }`}
              >
                <span className="truncate mr-2">{preset.label}</span>
                {isSelected && <CheckCircleIcon className="w-4 h-4 text-white shrink-0" />}
              </button>
            );
          })}

          <button
            type="button"
            onClick={handleCustomClick}
            className={`w-full py-3 px-3.5 rounded-2xl flex items-center justify-between text-xs font-bold transition-all cursor-pointer ${
              selectedPreset === 'custom'
                ? 'bg-indigo-600 text-white shadow-xs'
                : 'bg-gray-50 hover:bg-gray-100 text-gray-700 active:scale-[0.99]'
            }`}
          >
            <span className="flex items-center gap-2 truncate mr-2">
              <Calendar className="w-4 h-4 shrink-0" />
              <span>
                {customDateShortLabel
                  ? `Personalizzato (${customDateShortLabel})`
                  : 'Personalizzato'}
              </span>
            </span>
            {selectedPreset === 'custom' && (
              <CheckCircleIcon className="w-4 h-4 text-white shrink-0" />
            )}
          </button>
        </div>
      </SelectModalDialog>

      {/* DatePicker montato fuori dal SelectModalDialog per non smontarsi alla chiusura della finestra opzioni */}
      <div className="h-0 overflow-hidden" aria-hidden="true">
        <DatePicker
          value={unlockDate}
          onChange={onSelectCustomDate}
          isOpen={isDatePickerOpen}
          onToggle={onOpenDatePicker}
          onClose={onCloseDatePicker}
          overlay
          customTrigger={<span className="sr-only" />}
        />
      </div>
    </>
  );
};

export default MobileTimeCapsuleExpiryModal;
