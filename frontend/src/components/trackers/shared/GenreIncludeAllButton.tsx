// src/components/trackers/shared/GenreIncludeAllButton.tsx
import React from 'react';
import type { GenreFilterRule } from '@/utils/trackerFilterUtils';

export interface IncludeAllToggleButtonProps {
  canToggle: boolean;
  isAllRequired: boolean;
  onToggle: () => void;
  disabledTitle: string;
  activeTitle: string;
  inactiveTitle: string;
  label?: string;
}

/**
 * Pulsante compatto "Includi tutti" condiviso (Genere, Tag, Persone):
 * - < 2 elementi: grigio chiaro disabilitato (logica automatica 'OR')
 * - >= 2 elementi e 'OR': grigio più scuro cliccabile
 * - >= 2 elementi e 'AND': blu attivo cliccabile
 */
export const IncludeAllToggleButton: React.FC<IncludeAllToggleButtonProps> = ({
  canToggle,
  isAllRequired,
  onToggle,
  disabledTitle,
  activeTitle,
  inactiveTitle,
  label = 'Includi tutti',
}) => {
  const handleClick = (e: React.MouseEvent<HTMLButtonElement>) => {
    e.stopPropagation();
    if (!canToggle) return;
    onToggle();
  };

  return (
    <button
      type="button"
      disabled={!canToggle}
      onClick={handleClick}
      className={`text-[10px] font-bold px-2 py-0.5 rounded-full border transition-all leading-tight shrink-0 select-none ${
        !canToggle
          ? 'bg-gray-50 text-gray-300 border-gray-200/70 cursor-not-allowed'
          : isAllRequired
          ? 'bg-blue-600 text-white border-blue-600 shadow-2xs hover:bg-blue-700 active:scale-95 cursor-pointer'
          : 'bg-gray-200/80 text-gray-700 border-gray-300 hover:bg-gray-300/80 active:scale-95 cursor-pointer'
      }`}
      title={!canToggle ? disabledTitle : isAllRequired ? activeTitle : inactiveTitle}
    >
      {label}
    </button>
  );
};

export interface GenreIncludeAllButtonProps {
  rule: GenreFilterRule;
  onChange: (nextRule: GenreFilterRule) => void;
  disabledTitle?: string;
  activeTitle?: string;
  inactiveTitle?: string;
}

/**
 * Pulsante compatto "Includi tutti" posizionato sulla riga di "Genere" o "Tag".
 */
export const GenreIncludeAllButton: React.FC<GenreIncludeAllButtonProps> = ({
  rule,
  onChange,
  disabledTitle = 'Seleziona almeno 2 elementi (+) per richiedere che siano tutti presenti',
  activeTitle = 'Attivo (E): deve avere tutti gli elementi selezionati',
  inactiveTitle = 'Disattivo (O): basta almeno uno degli elementi selezionati',
}) => {
  const canToggle = rule.include.length >= 2;
  const isAllRequired = canToggle && rule.mode === 'AND';

  return (
    <IncludeAllToggleButton
      canToggle={canToggle}
      isAllRequired={isAllRequired}
      onToggle={() =>
        onChange({
          ...rule,
          mode: isAllRequired ? 'OR' : 'AND',
        })
      }
      disabledTitle={disabledTitle}
      activeTitle={activeTitle}
      inactiveTitle={inactiveTitle}
    />
  );
};

export default GenreIncludeAllButton;
