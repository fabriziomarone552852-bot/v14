// src/mobile/views/MobileTimeCapsuleView.tsx
import React, { useCallback, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Calendar, ChevronDown, Lock, Mail } from 'lucide-react';
import { useConfirm } from '@/context/ConfirmContext';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import MobileBaseModal from '@/mobile/components/modals/MobileBaseModal';
import {
  TIME_CAPSULE_PRESETS,
  useTimeCapsulePageLogic,
} from '@/components/time-capsules/useTimeCapsulePageLogic';
import { MobileTimeCapsuleDrawer } from '@/mobile/components/time-capsules/MobileTimeCapsuleDrawer';
import { MobileTimeCapsuleExpiryModal } from '@/mobile/components/time-capsules/MobileTimeCapsuleExpiryModal';
import { MobileTimeCapsuleReadModal } from '@/mobile/components/time-capsules/MobileTimeCapsuleReadModal';

const MOBILE_CAPSULE_FORM_ID = 'mobile-time-capsule-form';

/**
 * Vista mobile a modale a tutta pagina per "Scrivi al futuro me":
 * - Header essenziale ("Scrivi al futuro me") con icona lettera (apre cassetto dal basso) e X di chiusura.
 * - Corpo dedicato esclusivamente alla scrittura (oggetto + corpo della lettera).
 * - Footer fisso con pulsante unico scadenza (modale scelta preset / personalizzato) e pulsante sigilla.
 */
export const MobileTimeCapsuleView: React.FC = () => {
  const navigate = useNavigate();
  const { confirm } = useConfirm();
  const logic = useTimeCapsulePageLogic();

  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [isExpiryModalOpen, setIsExpiryModalOpen] = useState(false);
  const { handleScroll: handleContentScroll, scrollbarClass: contentScrollbarClass } = useFadeScrollbar();

  const handleClosePage = useCallback(() => {
    const historyState = window.history.state as { idx?: number } | null;
    if (typeof historyState?.idx === 'number' && historyState.idx > 0) {
      navigate(-1);
    } else {
      navigate('/', { replace: true });
    }
  }, [navigate]);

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
        const sealed = await logic.executeSeal();
        if (sealed) {
          logic.showFeedback('success', 'Lettera sigillata nel futuro!');
        }
      },
    });
  };

  const expiryButtonLabel = useMemo(() => {
    if (logic.selectedPreset === 'custom') {
      return logic.customDateShortLabel || 'Personalizzato';
    }
    const found = TIME_CAPSULE_PRESETS.find((p) => p.id === logic.selectedPreset);
    return found?.label ?? 'Scadenza';
  }, [logic.selectedPreset, logic.customDateShortLabel]);

  const canSubmit = logic.content.trim().length > 0 && !logic.isSealing;

  const headerActions = (
    <button
      type="button"
      onClick={() => setIsDrawerOpen(true)}
      aria-label="Apri capsule in viaggio e lettere consegnate"
      title="Lettere e capsule"
      className="relative p-2 rounded-xl text-gray-600 hover:text-indigo-600 hover:bg-indigo-50 active:scale-95 transition-all cursor-pointer"
    >
      <Mail className="h-5 w-5" />
      {logic.hasUnreadUnlocked && (
        <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-indigo-600 ring-2 ring-gray-50" />
      )}
    </button>
  );

  const footerContent = (
    <div className="grid grid-cols-2 gap-2.5 w-full">
      <button
        type="button"
        onClick={() => setIsExpiryModalOpen(true)}
        disabled={logic.isSealing}
        aria-label="Seleziona scadenza"
        className="w-full min-w-0 py-3 px-3.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 active:scale-[0.99] text-slate-700 font-bold text-xs sm:text-sm transition-all flex items-center justify-between gap-2 shadow-xs cursor-pointer disabled:opacity-50"
      >
        <span className="flex items-center gap-2 min-w-0">
          <Calendar className="w-4 h-4 text-indigo-600 shrink-0" />
          <span className="truncate">{expiryButtonLabel}</span>
        </span>
        <ChevronDown className="w-4 h-4 text-slate-400 shrink-0" />
      </button>

      <button
        type="submit"
        form={MOBILE_CAPSULE_FORM_ID}
        disabled={!canSubmit}
        className="w-full py-3 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-500 active:scale-[0.99] disabled:opacity-50 disabled:cursor-not-allowed text-white font-bold text-sm shadow-xs transition-all flex items-center justify-center gap-2 cursor-pointer"
      >
        <Lock className="w-4 h-4 shrink-0" />
        <span>{logic.isSealing ? 'Sigillo...' : 'Sigilla'}</span>
      </button>
    </div>
  );

  return (
    <>
      <MobileBaseModal
        isOpen
        onClose={handleClosePage}
        title="Scrivi al futuro te"
        headerActions={headerActions}
        footer={footerContent}
        isLoading={logic.isSealing}
      >
        <form
          id={MOBILE_CAPSULE_FORM_ID}
          onSubmit={handleRequestSeal}
          className="flex flex-col gap-3 h-full min-h-0"
        >
          {logic.feedback && (
            <div
              role="status"
              className={`shrink-0 px-3.5 py-2.5 rounded-xl border text-xs font-bold flex items-center justify-between gap-2 animate-fadeIn ${
                logic.feedback.type === 'success'
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                  : 'bg-rose-50 border-rose-200 text-rose-800'
              }`}
            >
              <span>{logic.feedback.message}</span>
              <button
                type="button"
                onClick={() => logic.setFeedback(null)}
                aria-label="Chiudi avviso"
                className="text-current opacity-70 hover:opacity-100 cursor-pointer"
              >
                ✕
              </button>
            </div>
          )}

          <input
            id="mobile-capsule-title"
            type="text"
            maxLength={200}
            value={logic.title}
            onChange={(e) => logic.setTitle(e.target.value)}
            placeholder="Oggetto della lettera"
            className="w-full shrink-0 px-3.5 py-3 text-sm font-semibold bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15 transition-all"
          />

          <textarea
            id="mobile-capsule-content"
            value={logic.content}
            onChange={(e) => logic.setContent(e.target.value)}
            onScroll={handleContentScroll}
            placeholder="Caro me stesso del futuro..."
            className={`w-full flex-1 min-h-0 px-4 py-3.5 text-sm leading-relaxed bg-slate-50 border border-slate-200 rounded-xl resize-none overflow-y-auto focus:outline-none focus:bg-white focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15 transition-all ${contentScrollbarClass}`}
          />
        </form>
      </MobileBaseModal>

      <MobileTimeCapsuleExpiryModal
        isOpen={isExpiryModalOpen}
        onClose={() => setIsExpiryModalOpen(false)}
        selectedPreset={logic.selectedPreset}
        onSelectPreset={logic.handleSelectPreset}
        unlockDate={logic.unlockDate}
        isDatePickerOpen={logic.isDatePickerOpen}
        onOpenDatePicker={() => logic.setIsDatePickerOpen(true)}
        onCloseDatePicker={() => logic.setIsDatePickerOpen(false)}
        onSelectCustomDate={logic.handleSelectCustomDate}
        customDateShortLabel={logic.customDateShortLabel}
      />

      <MobileTimeCapsuleDrawer
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        sealedCount={logic.sealedCount}
        capsules={logic.unlockedCapsules}
        isLoading={logic.isLoading}
        isError={logic.isError}
        onRetry={logic.refetch}
        onOpenCapsule={logic.handleOpenCapsule}
        onDeleteCapsule={logic.handleDeleteCapsule}
      />

      <MobileTimeCapsuleReadModal
        capsule={logic.selectedCapsule}
        onClose={() => logic.setSelectedCapsule(null)}
        onDelete={logic.handleDeleteCapsule}
        zIndexClass="z-[10070]"
      />
    </>
  );
};

export default MobileTimeCapsuleView;
