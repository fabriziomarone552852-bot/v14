// src/components/admin/common/AdminSelectionBar.tsx
import React from 'react';
import { TrashIcon } from '@/components/shared/utils/Icons';

export interface AdminSelectionBarProps {
  selectedCount: number;
  loadedCount: number;
  filteredCount: number;
  entityPlural: string;
  disabled?: boolean;
  onClearSelection: () => void;
  onBulkDelete: () => void;
}

export const AdminSelectionBar: React.FC<AdminSelectionBarProps> = ({
  selectedCount,
  loadedCount,
  filteredCount,
  entityPlural,
  disabled = false,
  onClearSelection,
  onBulkDelete,
}) => {
  if (selectedCount <= 0) return null;

  return (
    <div className="rounded-2xl bg-rose-600 text-white p-3.5 shadow-md flex flex-wrap items-center justify-between gap-3 animate-fadeIn">
      <div className="text-xs font-bold">
        Selezionati <span className="font-mono">{selectedCount}</span> {entityPlural} (tra i{' '}
        <span className="font-mono">{loadedCount}</span> caricati su{' '}
        <span className="font-mono">{filteredCount}</span> filtrati). Le righe non caricate non sono
        incluse.
      </div>
      <div className="flex items-center gap-2">
        <button
          type="button"
          disabled={disabled}
          onClick={onClearSelection}
          className="px-3 py-1.5 rounded-xl bg-rose-700 hover:bg-rose-800 text-white font-bold text-xs transition cursor-pointer disabled:opacity-50"
        >
          Deseleziona
        </button>
        <button
          type="button"
          disabled={disabled}
          onClick={onBulkDelete}
          className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-white text-rose-800 hover:bg-rose-50 font-black text-xs shadow-xs transition cursor-pointer disabled:opacity-50"
        >
          <TrashIcon className="w-3.5 h-3.5" />
          <span>Elimina selezionati ({selectedCount})</span>
        </button>
      </div>
    </div>
  );
};

export default AdminSelectionBar;
