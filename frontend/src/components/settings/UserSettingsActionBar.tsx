// src/components/settings/UserSettingsActionBar.tsx
import React from 'react';
import { LoadingIcon } from '@/components/shared/utils/Icons';

interface UserSettingsActionBarProps {
  hasChanges: boolean;
  saving: boolean;
  savedNotice?: boolean;
  onReset: () => void;
  onSubmit: () => void;
}

export const UserSettingsActionBar: React.FC<UserSettingsActionBarProps> = ({
  hasChanges,
  saving,
  savedNotice = false,
  onReset,
  onSubmit,
}) => {
  return (
    <div className="fixed bottom-0 left-0 right-0 z-30 bg-white/90 backdrop-blur border-t border-slate-200/80 pt-4 pb-[calc(var(--vita-safe-bottom)+16px)] shadow-lg flex items-center justify-end gap-3 pl-[calc(var(--vita-safe-left)+24px)] pr-[calc(var(--vita-safe-right)+24px)] sm:px-12">
      <button
        type="button"
        onClick={onReset}
        disabled={!hasChanges || saving}
        className="w-40 py-2.5 rounded-xl text-xs font-bold border border-slate-200 bg-white hover:bg-slate-100 text-slate-700 text-center transition shadow-sm disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
      >
        Reimposta
      </button>
      <button
        type="button"
        onClick={onSubmit}
        disabled={!hasChanges || saving}
        className={`w-40 py-2.5 rounded-xl text-xs font-bold text-white text-center transition shadow-sm flex items-center justify-center gap-1.5 disabled:cursor-not-allowed cursor-pointer ${
          savedNotice && !hasChanges
            ? 'bg-emerald-600 opacity-100'
            : 'bg-blue-600 hover:bg-blue-700 disabled:opacity-40'
        }`}
      >
        {saving && <LoadingIcon className="w-3.5 h-3.5 animate-spin" />}
        {saving ? 'Salvataggio...' : savedNotice && !hasChanges ? '✓ Salvato' : 'Salva'}
      </button>
    </div>
  );
};
