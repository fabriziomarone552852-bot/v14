// src/mobile/components/time-capsules/MobileTimeCapsuleReadModal.tsx
import React, { useEffect } from 'react';
import { Trash2 } from 'lucide-react';
import MobileBaseModal from '@/mobile/components/modals/MobileBaseModal';
import { formatCapsuleReadMetadata } from '@/utils/timeCapsuleUtils';
import type { TimeCapsuleResponse } from '@/types/timeCapsule';

export interface MobileTimeCapsuleReadModalProps {
  capsule: TimeCapsuleResponse | null;
  onClose: () => void;
  onDelete: (capsule: TimeCapsuleResponse) => void;
  zIndexClass?: string;
}

/**
 * Modale mobile dedicato a tutta pagina per la lettura di una capsula temporale sbloccata:
 * - Intestazione con sola data di creazione ("dal DD MMMM YYYY HH:mm"), cestino a sinistra della X.
 * - Corpo con oggetto, riga "Consegnata il DD MMMM YYYY alle HH:mm" e testo della lettera senza pulsanti inferiori.
 */
export const MobileTimeCapsuleReadModal: React.FC<MobileTimeCapsuleReadModalProps> = ({
  capsule,
  onClose,
  onDelete,
  zIndexClass = 'z-[10070]',
}) => {
  useEffect(() => {
    if (!capsule) return undefined;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        e.stopImmediatePropagation();
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown, { capture: true });
    return () => window.removeEventListener('keydown', handleKeyDown, { capture: true });
  }, [capsule, onClose]);

  if (!capsule) return null;

  const { sealedHeaderStr, deliveredStr, displayTitle } = formatCapsuleReadMetadata(capsule);

  const headerActions = (
    <button
      type="button"
      onClick={() => onDelete(capsule)}
      aria-label="Elimina lettera"
      title="Elimina lettera"
      className="p-2 rounded-xl text-rose-600 hover:bg-rose-50 active:scale-95 transition-all cursor-pointer"
    >
      <Trash2 className="h-5 w-5" />
    </button>
  );

  return (
    <MobileBaseModal
      isOpen
      onClose={onClose}
      title={
        <span className="normal-case tracking-normal text-sm font-bold text-slate-700">
          dal {sealedHeaderStr}
        </span>
      }
      headerActions={headerActions}
      zIndexClass={zIndexClass}
      backPriority={30}
    >
      <div className="flex flex-col pb-[max(env(safe-area-inset-bottom,0px),16px)]">
        <h2 className="text-xl font-extrabold text-slate-900 leading-snug break-words">
          {displayTitle}
        </h2>

        <p className="mt-1.5 text-xs font-semibold text-emerald-700">
          Consegnata il {deliveredStr}
        </p>

        <div className="mt-4 pt-4 border-t border-slate-100">
          <p className="text-base text-slate-800 leading-relaxed whitespace-pre-wrap break-words">
            {capsule.content}
          </p>
        </div>
      </div>
    </MobileBaseModal>
  );
};

export default MobileTimeCapsuleReadModal;
