// src/views/TimeCapsulePage.tsx
import React from 'react';
import { useConfirm } from '@/context/ConfirmContext';
import { ARCHIVE_PANEL_CLASS } from '@/views/Archive/CategoriesPage';
import { useTimeCapsulePageLogic } from '@/components/time-capsules/useTimeCapsulePageLogic';
import { TimeCapsuleComposerCard } from '@/components/time-capsules/TimeCapsuleComposerCard';
import { TimeCapsuleUnlockedList } from '@/components/time-capsules/TimeCapsuleUnlockedList';
import { TimeCapsuleReadModal } from '@/components/time-capsules/TimeCapsuleReadModal';

export const TimeCapsulePage: React.FC = () => {
  const { confirm } = useConfirm();
  const logic = useTimeCapsulePageLogic();

  const handleRequestSeal = (e: React.FormEvent) => {
    e.preventDefault();
    if (!logic.content.trim()) {
      logic.showFeedback('error', 'Scrivi qualcosa prima di sigillare la capsula.');
      return;
    }
    if (!logic.isFutureTarget) {
      logic.showFeedback('error', 'Scegli una data futura per lo sblocco.');
      return;
    }

    confirm({
      title: 'Sigilla nel futuro',
      message: (
        <div className="space-y-2">
          <p className="font-semibold text-gray-800">
            Consegna prevista:{' '}
            <span className="capitalize">{logic.unlockDateItalianLong}</span>.
          </p>
          <p>
            Una volta sigillata, resterà completamente nascosta fino alla scadenza: non potrai leggerla né modificarla prima. Sei sicuro di sigillarla?
          </p>
        </div>
      ),
      confirmText: 'Conferma',
      cancelText: 'Annulla',
      isDestructive: false,
      onConfirm: async () => {
        await logic.executeSeal();
      },
    });
  };

  return (
    <div className="h-full flex flex-col gap-3 w-full max-w-[1600px] mx-auto relative z-10 overflow-hidden">
      {logic.feedback && (
        <div
          role="status"
          className={`shrink-0 px-4 py-2.5 rounded-2xl border text-xs font-bold flex items-center justify-between gap-3 animate-fadeIn ${
            logic.feedback.type === 'success'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-800'
          }`}
        >
          <span>{logic.feedback.message}</span>
          <button
            type="button"
            onClick={() => logic.setFeedback(null)}
            className="text-current opacity-70 hover:opacity-100 cursor-pointer"
          >
            ✕
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4 flex-1 min-h-0 overflow-hidden">
        <div className="lg:col-span-3 h-full min-h-0 overflow-hidden">
          <TimeCapsuleComposerCard
            title={logic.title}
            onTitleChange={logic.setTitle}
            content={logic.content}
            onContentChange={logic.setContent}
            selectedPreset={logic.selectedPreset}
            onSelectPreset={logic.handleSelectPreset}
            unlockDate={logic.unlockDate}
            isDatePickerOpen={logic.isDatePickerOpen}
            onToggleDatePicker={() => logic.setIsDatePickerOpen((prev) => !prev)}
            onCloseDatePicker={() => logic.setIsDatePickerOpen(false)}
            onSelectCustomDate={logic.handleSelectCustomDate}
            customDateShortLabel={logic.customDateShortLabel}
            isSealing={logic.isSealing}
            onRequestSeal={handleRequestSeal}
            panelClass={ARCHIVE_PANEL_CLASS}
          />
        </div>

        <div className="lg:col-span-1 h-full min-h-0 overflow-hidden">
          <TimeCapsuleUnlockedList
            sealedCount={logic.sealedCount}
            capsules={logic.unlockedCapsules}
            isLoading={logic.isLoading}
            isError={logic.isError}
            onRetry={logic.refetch}
            onOpenCapsule={logic.setSelectedCapsule}
            onDeleteCapsule={logic.handleDeleteCapsule}
            panelClass={ARCHIVE_PANEL_CLASS}
          />
        </div>
      </div>

      <TimeCapsuleReadModal
        capsule={logic.selectedCapsule}
        onClose={() => logic.setSelectedCapsule(null)}
        onDelete={logic.handleDeleteCapsule}
      />
    </div>
  );
};

export default TimeCapsulePage;
