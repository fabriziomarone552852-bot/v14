// src/components/shared/reminders/ReminderPickerModal.tsx
import React, { useMemo, useState } from 'react';
import { ChevronDown, ChevronUp, Plus, X } from 'lucide-react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { CheckCircleIcon, DropdownIcon } from '@/components/shared/utils/Icons';
import type { ReminderContextMode, ReminderRule, ReminderUnit } from '@/types/reminders';
import {
  formatReminderLabel,
  getAllowedCustomUnitsForMode,
  getPresetRemindersForMode,
  getReminderKey,
  getUnitSelectorLabel,
  isSameReminderRule,
  MAX_REMINDERS_PER_ITEM,
  normalizeReminderList,
} from '@/utils/reminderUtils';
import { ReminderUnitPickerModal } from './ReminderUnitPickerModal';

interface ReminderPickerModalProps {
  isOpen: boolean;
  onClose: () => void;
  value: ReminderRule[];
  onChange: (next: ReminderRule[]) => void;
  mode: ReminderContextMode;
}

interface ReminderPickerModalContentProps {
  onClose: () => void;
  value: ReminderRule[];
  onChange: (next: ReminderRule[]) => void;
  mode: ReminderContextMode;
}

const ReminderPickerModalContent: React.FC<ReminderPickerModalContentProps> = ({
  onClose,
  value,
  onChange,
  mode,
}) => {
  const presets = useMemo(() => getPresetRemindersForMode(mode), [mode]);
  const allowedUnits = useMemo(() => getAllowedCustomUnitsForMode(mode), [mode]);

  const [draft, setDraft] = useState<ReminderRule[]>(() => normalizeReminderList(value, mode));
  const [isCustomOpen, setIsCustomOpen] = useState(false);
  const [isUnitPickerOpen, setIsUnitPickerOpen] = useState(false);
  const [customValue, setCustomValue] = useState('2');
  const [customUnit, setCustomUnit] = useState<ReminderUnit>(() =>
    allowedUnits.includes('days') ? 'days' : allowedUnits[0]
  );

  const customSelectedItems = useMemo(
    () => draft.filter((item) => !presets.some((preset) => isSameReminderRule(preset, item))),
    [draft, presets]
  );

  const toggleRule = (rule: ReminderRule) => {
    setDraft((prev) => {
      const exists = prev.some((r) => isSameReminderRule(r, rule));
      if (exists) {
        return prev.filter((r) => !isSameReminderRule(r, rule));
      }
      return normalizeReminderList([...prev, rule], mode);
    });
  };

  const handleAddCustom = () => {
    const parsedNum = parseInt(customValue, 10);
    if (isNaN(parsedNum) || parsedNum < 1) return;
    const clamped = Math.min(999, parsedNum);
    const newRule: ReminderRule = { value: clamped, unit: customUnit };

    setDraft((prev) => normalizeReminderList([...prev, newRule], mode));
    setIsCustomOpen(false);
    setCustomValue('2');
  };

  const handleConfirm = () => {
    onChange(normalizeReminderList(draft, mode));
    onClose();
  };

  const parsedCustomNum = parseInt(customValue, 10);
  const displayNum = isNaN(parsedCustomNum) ? 2 : parsedCustomNum;
  const isAddDisabled =
    isNaN(parsedCustomNum) || parsedCustomNum < 1 || draft.length >= MAX_REMINDERS_PER_ITEM;

  const headerActions =
    draft.length > 0 ? (
      <button
        type="button"
        onClick={() => setDraft([])}
        className="px-2.5 py-1 rounded-lg text-xs font-bold text-red-600 hover:bg-red-50 transition-colors cursor-pointer"
      >
        Azzera
      </button>
    ) : undefined;

  const modalFooter = (
    <div className="flex items-center justify-end gap-3 w-full">
      <button
        type="button"
        onClick={onClose}
        className="py-2.5 px-4 rounded-xl font-bold text-sm text-gray-600 hover:bg-gray-100 transition-colors cursor-pointer"
      >
        Annulla
      </button>
      <button
        type="button"
        onClick={handleConfirm}
        className="py-2.5 px-6 rounded-xl font-bold text-sm text-white bg-blue-600 hover:bg-blue-700 transition-colors shadow-sm cursor-pointer"
      >
        Conferma{draft.length > 0 ? ` (${draft.length})` : ''}
      </button>
    </div>
  );

  return (
    <>
      <BaseModal
        isOpen={true}
        onClose={onClose}
        title="Promemoria"
        maxWidthClass="max-w-sm"
        zIndexClass="z-[10000]"
        headerActions={headerActions}
        footer={modalFooter}
      >
        <div className="space-y-1.5 select-none">
          {/* Opzioni Preimpostate */}
          {presets.map((preset) => {
            const isSelected = draft.some((r) => isSameReminderRule(r, preset));
            return (
              <button
                key={getReminderKey(preset)}
                type="button"
                onClick={() => toggleRule(preset)}
                className={`w-full px-3.5 py-2.5 rounded-xl text-sm font-bold cursor-pointer flex items-center justify-between transition-all text-left ${
                  isSelected
                    ? 'bg-blue-50 text-blue-900 border border-blue-200'
                    : 'hover:bg-gray-50 text-gray-700 border border-gray-100'
                }`}
              >
                <span>{formatReminderLabel(preset, mode)}</span>
                {isSelected && <CheckCircleIcon className="w-4 h-4 text-blue-600 shrink-0" />}
              </button>
            );
          })}

          {/* Promemoria Personalizzati Attivi */}
          {customSelectedItems.length > 0 && (
            <div className="pt-2 mt-2 border-t border-gray-100 space-y-1.5">
              <p className="px-1 text-[10px] font-extrabold text-gray-400 uppercase tracking-wider">
                Personalizzati aggiunti
              </p>
              {customSelectedItems.map((customItem) => (
                <div
                  key={getReminderKey(customItem)}
                  className="w-full px-3.5 py-2 rounded-xl text-sm font-bold bg-indigo-50 text-indigo-900 border border-indigo-200 flex items-center justify-between gap-2"
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <CheckCircleIcon className="w-4 h-4 text-indigo-600 shrink-0" />
                    <span className="truncate">{formatReminderLabel(customItem, mode)}</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => toggleRule(customItem)}
                    title="Rimuovi promemoria"
                    className="p-1 rounded-lg text-indigo-500 hover:text-red-600 hover:bg-white/80 transition-colors cursor-pointer shrink-0"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}

          {/* Sezione Espandibile Personalizzata */}
          <div className="pt-2 mt-1 border-t border-gray-100">
            <button
              type="button"
              onClick={() => setIsCustomOpen((prev) => !prev)}
              className={`w-full px-3.5 py-2.5 rounded-xl text-sm font-bold cursor-pointer flex items-center justify-between transition-all border ${
                isCustomOpen
                  ? 'bg-gray-100 text-gray-900 border-gray-200'
                  : 'hover:bg-gray-50 text-gray-700 border-gray-100'
              }`}
            >
              <span className="flex items-center gap-2">
                <Plus className="w-4 h-4 text-blue-600" />
                <span>Personalizzata</span>
              </span>
              {isCustomOpen ? (
                <ChevronUp className="w-4 h-4 text-gray-500" />
              ) : (
                <ChevronDown className="w-4 h-4 text-gray-400" />
              )}
            </button>

            {isCustomOpen && (
              <div className="mt-2 p-3 bg-gray-50 rounded-xl border border-gray-200 space-y-2.5 animate-fadeIn">
                {/* Rigo unico: Numero + Selettore Frequenza + "prima" */}
                <div className="flex items-center gap-2 w-full">
                  <input
                    type="text"
                    inputMode="numeric"
                    value={customValue}
                    onChange={(e) => {
                      const digits = e.target.value.replace(/\D/g, '').slice(0, 3);
                      setCustomValue(digits);
                    }}
                    placeholder="2"
                    className="w-14 px-2 py-1.5 border border-gray-300 rounded-lg text-center font-extrabold text-sm bg-white text-gray-800 focus:outline-none focus:border-blue-500 shadow-2xs shrink-0"
                  />

                  <button
                    type="button"
                    onClick={() => setIsUnitPickerOpen(true)}
                    className="flex-1 min-w-0 px-3 py-1.5 bg-white border border-gray-300 rounded-lg font-extrabold text-gray-800 text-sm flex items-center justify-between gap-1 hover:border-blue-500 transition-colors shadow-2xs cursor-pointer"
                  >
                    <span className="truncate">{getUnitSelectorLabel(customUnit, displayNum)}</span>
                    <DropdownIcon isDropdownOpen={isUnitPickerOpen} />
                  </button>

                  <span className="text-xs font-bold text-gray-600 shrink-0">prima</span>
                </div>

                {/* Sotto: Tasto Aggiungi */}
                <button
                  type="button"
                  onClick={handleAddCustom}
                  disabled={isAddDisabled}
                  className="w-full py-2 px-3 bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold rounded-xl transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-1.5 shadow-xs"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>Aggiungi</span>
                </button>
              </div>
            )}
          </div>
        </div>
      </BaseModal>

      <ReminderUnitPickerModal
        isOpen={isUnitPickerOpen}
        onClose={() => setIsUnitPickerOpen(false)}
        allowedUnits={allowedUnits}
        selectedUnit={customUnit}
        onSelectUnit={setCustomUnit}
        displayCount={displayNum}
      />
    </>
  );
};

/**
 * Modale centrale multi-selezione per scegliere uno o più promemoria
 * tra preimpostati e regole personalizzate (numero + frequenza).
 */
export const ReminderPickerModal: React.FC<ReminderPickerModalProps> = ({
  isOpen,
  onClose,
  value,
  onChange,
  mode,
}) => {
  if (!isOpen) return null;

  return (
    <ReminderPickerModalContent
      onClose={onClose}
      value={value}
      onChange={onChange}
      mode={mode}
    />
  );
};

export default ReminderPickerModal;
