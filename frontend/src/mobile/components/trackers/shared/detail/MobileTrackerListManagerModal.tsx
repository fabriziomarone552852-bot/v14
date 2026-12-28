// src/mobile/components/trackers/detail/MobileTrackerListManagerModal.tsx
import React from 'react';
import { createPortal } from 'react-dom';
import {
  CloseIcon,
  PlusIcon,
  LoadingIcon,
  CheckCircleIcon,
} from '@/components/shared/utils/Icons';
import { SelectModalDialog } from '@/components/shared/form/SelectModalDialog';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import {
  useMobileTrackerListManagerLogic,
  type TrackerListPrivacy,
} from './useMobileTrackerListManagerLogic';

export interface MobileTrackerListManagerModalProps {
  isOpen: boolean;
  onClose: () => void;
  seriesId?: number;
  movieId?: number;
  bookId?: number;
}

const PRIVACY_OPTIONS: { id: TrackerListPrivacy; label: string }[] = [
  { id: 'private', label: 'Solo Io' },
  { id: 'friends', label: 'Amici' },
  { id: 'public', label: 'Pubblico' },
];

const renderPrivacyIcon = (privacy: TrackerListPrivacy, active = false) => {
  const cls = `w-4 h-4 shrink-0 ${active ? 'text-white' : 'text-gray-500'}`;
  if (privacy === 'private') {
    return (
      <svg className={cls} fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
      </svg>
    );
  }
  if (privacy === 'friends') {
    return (
      <svg className={cls} fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4.354a4 4 0 110 5.292M15 21H3v-1a6 6 0 0112 0v1zm0 0h6v-1a6 6 0 00-9-5.197M13 7a4 4 0 11-8 0 4 4 0 018 0z" />
      </svg>
    );
  }
  return (
    <svg className={cls} fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3.055 11H5a2 2 0 012 2v1a2 2 0 002 2 2 2 0 012 2v2.945M8 3.935V5.5A2.5 2.5 0 0010.5 8h.5a2 2 0 012 2 2 2 0 104 0 2 2 0 012-2h1.064M15 20.488V18a2 2 0 012-2h3.064M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
    </svg>
  );
};

export const MobileTrackerListManagerModal: React.FC<MobileTrackerListManagerModalProps> = ({
  isOpen,
  onClose,
  seriesId,
  movieId,
  bookId,
}) => {
  const { handleScroll, scrollbarClass } = useFadeScrollbar();
  const {
    mediaLists,
    newListName,
    setNewListName,
    listPrivacy,
    setListPrivacy,
    isCreatingSectionOpen,
    setIsCreatingSectionOpen,
    isPrivacyModalOpen,
    setIsPrivacyModalOpen,
    selectedListIds,
    isSaving,
    handleToggleList,
    handleSaveAll,
  } = useMobileTrackerListManagerLogic({
    isOpen,
    onClose,
    seriesId,
    movieId,
    bookId,
  });

  if (!isOpen) return null;

  const content = (
    <div className="fixed inset-0 z-[10070] flex items-center justify-center safe-dialog-viewport animate-fadeIn select-none">
      <div
        className="fixed inset-0 bg-black/60 backdrop-blur-xs transition-opacity"
        onClick={isSaving ? undefined : onClose}
        aria-hidden="true"
      />

      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="mobile-list-manager-title"
        className="relative w-full max-w-sm bg-white rounded-3xl shadow-2xl border border-gray-200 overflow-hidden flex flex-col max-h-[85vh] animate-scaleUp z-10"
      >
        <div className="px-5 py-3.5 border-b border-gray-100 flex items-center justify-between bg-gray-50 shrink-0">
          <h3 id="mobile-list-manager-title" className="font-extrabold text-gray-900 text-sm tracking-wide">
            Aggiungi a una Lista
          </h3>
          <button
            type="button"
            onClick={onClose}
            disabled={isSaving}
            className="p-1.5 rounded-lg text-gray-400 hover:bg-gray-200 hover:text-gray-700 transition-colors cursor-pointer"
            aria-label="Chiudi"
          >
            <CloseIcon className="w-5 h-5" />
          </button>
        </div>

        <div
          onScroll={handleScroll}
          className={`flex-1 min-h-0 overflow-y-auto p-4 space-y-4 ${scrollbarClass}`}
        >
          <div className="bg-blue-50/60 border border-blue-100 rounded-2xl p-3.5 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-black uppercase tracking-wider text-blue-900">
                Nuova Lista
              </span>
              {!isCreatingSectionOpen && (
                <button
                  type="button"
                  onClick={() => setIsCreatingSectionOpen(true)}
                  className="text-xs font-bold text-blue-600 hover:underline flex items-center gap-1 cursor-pointer"
                >
                  <PlusIcon className="w-3.5 h-3.5" />
                  <span>Crea</span>
                </button>
              )}
            </div>

            {isCreatingSectionOpen ? (
              <div className="space-y-3 animate-fadeIn">
                <input
                  type="text"
                  value={newListName}
                  onChange={(e) => setNewListName(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      void handleSaveAll();
                    }
                  }}
                  placeholder="Nome della lista (es. Da non perdere)..."
                  className="w-full bg-white border border-gray-300 rounded-xl px-3 py-2 text-xs text-gray-900 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500 font-medium shadow-2xs"
                  autoFocus
                />

                <div className="flex items-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => setIsPrivacyModalOpen(true)}
                    className="flex-1 px-3 py-2 border border-gray-200 rounded-xl text-xs bg-white cursor-pointer flex justify-between items-center hover:border-blue-500 transition-colors shadow-2xs select-none"
                  >
                    <div className="flex items-center gap-1.5">
                      {renderPrivacyIcon(listPrivacy)}
                      <span className="text-gray-800 font-bold">
                        {PRIVACY_OPTIONS.find((o) => o.id === listPrivacy)?.label}
                      </span>
                    </div>
                    <svg className="w-3.5 h-3.5 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                    </svg>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setIsCreatingSectionOpen(false);
                      setNewListName('');
                    }}
                    disabled={isSaving}
                    className="py-2 px-4 rounded-xl border border-gray-200 bg-white text-gray-700 text-xs font-bold hover:bg-gray-100 transition-all cursor-pointer shadow-2xs shrink-0"
                  >
                    Annulla
                  </button>
                </div>
              </div>
            ) : (
              <p className="text-xs text-gray-500 font-medium">
                Crea una nuova lista personalizzata e inserisci subito questo titolo.
              </p>
            )}
          </div>

          <div>
            <h4 className="text-xs font-black uppercase tracking-wider text-gray-500 mb-2">
              Le Tue Liste
            </h4>

            {mediaLists.length === 0 ? (
              <p className="p-4 text-center text-xs text-gray-400 font-medium bg-gray-50 rounded-2xl border border-dashed border-gray-200">
                Nessuna lista creata finora. Creane una con il box sopra!
              </p>
            ) : (
              <div className="space-y-2">
                {mediaLists.map((list) => {
                  const isSelected = selectedListIds.includes(list.id);

                  return (
                    <div
                      key={list.id}
                      onClick={() => !isSaving && handleToggleList(list.id)}
                      className={`p-3 rounded-2xl border transition-all flex items-center justify-between cursor-pointer active:scale-[0.99] select-none ${
                        isSelected
                          ? 'bg-blue-50/70 border-blue-300 shadow-xs'
                          : 'bg-white hover:bg-gray-50 border-gray-200 shadow-2xs'
                      }`}
                    >
                      <div className="flex-1 min-w-0 pr-2">
                        <p className={`text-xs font-bold truncate ${isSelected ? 'text-blue-900' : 'text-gray-900'}`}>
                          {list.name}
                        </p>
                        <p className="text-[11px] text-gray-400 capitalize">
                          {list.visibility || 'privata'} • {list.items?.length || 0} elementi
                        </p>
                      </div>

                      <div
                        className={`w-6 h-6 rounded-full border-2 flex items-center justify-center transition-all shrink-0 ${
                          isSelected
                            ? 'bg-blue-600 border-blue-600 text-white shadow-xs'
                            : 'border-gray-300 bg-white'
                        }`}
                      >
                        {isSelected && (
                          <svg className="w-3.5 h-3.5 stroke-[3]" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                          </svg>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        <div className="p-3 bg-gray-50 border-t border-gray-100 flex justify-end shrink-0">
          <button
            type="button"
            onClick={() => void handleSaveAll()}
            disabled={isSaving}
            className="w-full py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold transition-all flex items-center justify-center gap-2 cursor-pointer shadow-md active:scale-95 disabled:opacity-50"
          >
            {isSaving ? (
              <>
                <LoadingIcon className="w-4 h-4 animate-spin text-white" />
                <span>Salvataggio...</span>
              </>
            ) : (
              <span>Salva</span>
            )}
          </button>
        </div>
      </div>

      <SelectModalDialog
        isOpen={isPrivacyModalOpen}
        onClose={() => setIsPrivacyModalOpen(false)}
        title="Visibilità Lista"
        maxWidthClass="max-w-xs"
        zIndex={10080}
      >
        <div className="space-y-1.5 py-1">
          {PRIVACY_OPTIONS.map((opt) => {
            const isSelected = listPrivacy === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => {
                  setListPrivacy(opt.id);
                  setIsPrivacyModalOpen(false);
                }}
                className={`w-full py-3 px-3.5 rounded-2xl flex items-center justify-between text-xs font-bold transition-all cursor-pointer ${
                  isSelected
                    ? 'bg-blue-600 text-white shadow-xs'
                    : 'bg-gray-50 hover:bg-gray-100 text-gray-700 active:scale-[0.99]'
                }`}
              >
                <span className="flex items-center gap-2.5">
                  {renderPrivacyIcon(opt.id, isSelected)}
                  <span>{opt.label}</span>
                </span>
                {isSelected && <CheckCircleIcon className="w-4 h-4 text-white shrink-0" />}
              </button>
            );
          })}
        </div>
      </SelectModalDialog>
    </div>
  );

  return createPortal(content, document.body);
};

export default MobileTrackerListManagerModal;
