// src/mobile/components/modals/MobileCountdownDetailModal.tsx
import React, { useState } from 'react';
import { startOfDay, isBefore } from 'date-fns';
import type { CountdownItem } from '@/components/day/CountdownWidget';
import ConfirmDialog from '@/components/shared/dialog/ConfirmDialog';
import TickDisplay from '@/components/day/utils/TickDisplay';
import starsGif from '@/assets/stars.gif';
import { useBackHandler } from '@/utils/backButtonManager';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import {
  MobileFullscreenModalShell,
  StatusBarPhotoScrim,
} from '@/mobile/components/common/MobileFullscreenModalShell';
import { MobileCountdownDetailHeader } from './countdown/MobileCountdownDetailHeader';

interface MobileCountdownDetailModalProps {
  isOpen: boolean;
  onClose: () => void;
  countdown: CountdownItem | null;
  onEditClick: () => void;
  onDeleteClick: (id: number) => void;
  onRenewClick: (rinnovato: CountdownItem) => void;
}

export const MobileCountdownDetailModal: React.FC<MobileCountdownDetailModalProps> = ({
  isOpen,
  onClose,
  countdown,
  onEditClick,
  onDeleteClick,
  onRenewClick,
}) => {
  const [isDeleteDialogOpen, setIsDeleteDialogOpen] = useState(false);
  const { handleScroll, scrollbarClass } = useFadeScrollbar();

  useBackHandler(isOpen && Boolean(countdown), onClose, 10);

  if (!isOpen || !countdown) return null;

  const targetDate = new Date(countdown.targetDateStr);
  const hasExpired = targetDate.getTime() <= Date.now();
  const canRenew =
    isBefore(targetDate, new Date()) ||
    startOfDay(targetDate).getTime() === startOfDay(new Date()).getTime();

  const handleRenew = () => {
    const newDate = new Date(countdown.targetDateStr);
    newDate.setFullYear(newDate.getFullYear() + 1);

    const renewedCountdown: CountdownItem = {
      ...countdown,
      targetDateStr: newDate.toISOString(),
    };

    onRenewClick(renewedCountdown);
  };

  return (
    <MobileFullscreenModalShell
      zIndexClass="z-[9999]"
      backgroundClassName="bg-black"
      topSafeArea="child"
      bottomSafeArea="child"
      horizontalSafeArea="child"
      statusBarIcons="light"
      className="select-none"
    >
      {/* Dialogo di Eliminazione */}
      <ConfirmDialog
        isOpen={isDeleteDialogOpen}
        title="Elimina Countdown"
        message="Sei sicuro di voler eliminare questo countdown? L'azione non è reversibile."
        confirmText="Elimina"
        isDestructive={true}
        onCancel={() => setIsDeleteDialogOpen(false)}
        onConfirm={() => {
          onDeleteClick(countdown.id);
          setIsDeleteDialogOpen(false);
          onClose();
        }}
      />

      {/* Sfondo Copertina a Tutto Schermo */}
      <div
        className="absolute inset-0 bg-cover bg-center"
        style={{
          backgroundImage: `url(${countdown.imageUrl})`,
          backgroundPosition: countdown.immaginePosizione || 'center',
        }}
      />

      {/* Animazione Stelle se Scaduto */}
      {hasExpired && (
        <div
          className="absolute inset-0 bg-cover bg-center opacity-70 z-0 mix-blend-screen"
          style={{ backgroundImage: `url(${starsGif})` }}
        />
      )}

      {/* Overlay Gradiente Scuro a Pieno Schermo */}
      <div className="absolute inset-0 bg-gradient-to-b from-black/85 via-black/55 to-black/85 z-10" />
      <StatusBarPhotoScrim />

      {/* 1. Header Modale con Azioni Rapide */}
      <MobileCountdownDetailHeader
        canRenew={canRenew}
        onRenew={handleRenew}
        onEdit={onEditClick}
        onDelete={() => setIsDeleteDialogOpen(true)}
        onClose={onClose}
      />

      {/* 2. Corpo Modale Centrato a Tutto Schermo */}
      <div
        onScroll={handleScroll}
        className={`relative z-20 flex-1 min-h-0 flex flex-col items-center justify-center text-center pt-4 pl-[calc(var(--vita-safe-left)+24px)] pr-[calc(var(--vita-safe-right)+24px)] pb-[calc(var(--vita-safe-bottom)+16px)] overflow-y-auto ${scrollbarClass}`}
      >
        <h2 className="text-2xl sm:text-3xl font-black text-white uppercase tracking-wider mb-2 drop-shadow-md max-w-xs sm:max-w-md line-clamp-3">
          {countdown.title}
        </h2>

        <p className="text-xs sm:text-sm font-extrabold text-gray-200 uppercase tracking-widest mb-8 drop-shadow-sm">
          {targetDate.toLocaleDateString('it-IT', {
            weekday: 'long',
            day: 'numeric',
            month: 'long',
            year: 'numeric',
          })}
        </p>

        <div className="w-full flex justify-center scale-110 sm:scale-125">
          <TickDisplay targetDateStr={countdown.targetDateStr} />
        </div>
      </div>
    </MobileFullscreenModalShell>
  );
};

export default MobileCountdownDetailModal;
