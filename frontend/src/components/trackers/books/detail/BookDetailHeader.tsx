// src/components/trackers/books/detail/BookDetailHeader.tsx
// Banner superiore della scheda Libro allineato 1:1 a MovieDetailHeader:
// - Backdrop sfocato h-48, generi cliccabili in alto a sinistra, liste in basso a destra.
// - Menu ⋮ visibile SOLO per libri in libreria (nascosto in anteprima), con le voci della guida.
import React, { useEffect, useRef, useState, type RefObject } from 'react';
import {
  Ban,
  History,
  MoreVertical,
  Package,
  PackageCheck,
  PauseCircle,
  PlayCircle,
  RotateCcw,
  ShieldCheck,
  SlidersHorizontal,
} from 'lucide-react';
import type { MediaList } from '@/types/trackers';
import type { FriendMediaSummaryItem } from '@/types/friendsSection';
import { getBookFormatLabel } from '@/types/books';
import { UserAvatar } from '@/components/shared/utils/UserAvatar';
import { getMediaStatusConfig } from '@/utils/mediaStatusTheme';
import { TrackerDetailListsBar } from '@/components/trackers/shared/detail/TrackerDetailListsBar';

export interface BookDetailHeaderProps {
  backdropUrl?: string | null;
  onClose: () => void;
  isUserTracked: boolean;
  status?: string | null;
  ownedFormats: ReadonlyArray<string>;
  onOpenOwnershipModal?: () => void;
  onMarkHistoric?: () => void;
  onOpenEditionAndSaga?: () => void;
  onOpenAdminEdit?: () => void;
  onPauseReading?: () => void;
  onResumeReading?: () => void;
  onDropBook?: () => void;
  genres: ReadonlyArray<string>;
  onGenreClick?: (genre: string) => void;
  listsWithBook: MediaList[];
  onOpenListManager: () => void;
  onOpenListDrawer: (listId?: number) => void;
  friends?: ReadonlyArray<FriendMediaSummaryItem>;
  onSelectFriendAvatar?: (friendId: number) => void;
  onOpenAllFriends?: () => void;
  posterRef?: RefObject<HTMLElement | null>;
}

export const BookDetailHeader: React.FC<BookDetailHeaderProps> = ({
  backdropUrl,
  onClose,
  isUserTracked,
  status,
  ownedFormats,
  onOpenOwnershipModal,
  onMarkHistoric,
  onOpenEditionAndSaga,
  onOpenAdminEdit,
  onPauseReading,
  onResumeReading,
  onDropBook,
  genres,
  onGenreClick,
  listsWithBook,
  onOpenListManager,
  onOpenListDrawer,
  friends = [],
  onSelectFriendAvatar,
  onOpenAllFriends,
  posterRef,
}) => {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [backdropFailed, setBackdropFailed] = useState(false);
  const headerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setBackdropFailed(false);
  }, [backdropUrl]);

  // Esc chiude prima il menu ⋮ aperto, senza chiudere la scheda sottostante
  useEffect(() => {
    if (!isMenuOpen) return;
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        setIsMenuOpen(false);
      }
    };
    window.addEventListener('keydown', handleEsc, true);
    return () => window.removeEventListener('keydown', handleEsc, true);
  }, [isMenuOpen]);

  const isObtained = ownedFormats.length > 0;
  const isReading = status === 'reading';
  const isPaused = status === 'on_hold';
  const isDropped = status === 'dropped';
  const ownedSummary = ownedFormats.map((f) => getBookFormatLabel(f)).filter(Boolean).join(', ');

  return (
    <div ref={headerRef} className="relative h-48 shrink-0 bg-gray-900 select-none">
      {backdropUrl && !backdropFailed ? (
        <img
          src={backdropUrl}
          alt="Backdrop"
          onError={() => setBackdropFailed(true)}
          className="w-full h-full object-cover opacity-50 blur-sm scale-105"
        />
      ) : (
        <div className="w-full h-full bg-gradient-to-br from-gray-900 via-gray-800 to-gray-950 opacity-80" />
      )}

      {/* AZIONI IN ALTO A DESTRA: MENU ⋮ GLASS (solo se in libreria) + CHIUDI */}
      <div className="absolute top-4 right-4 flex items-center gap-2.5 z-40">
        {isUserTracked && (
          <div className="relative">
            <button
              type="button"
              onClick={() => setIsMenuOpen((prev) => !prev)}
              className={`p-2 backdrop-blur-md rounded-full text-white transition-all cursor-pointer border shadow-lg flex items-center justify-center active:scale-95 ${
                isMenuOpen
                  ? 'bg-white/20 border-white/40 ring-2 ring-white/30'
                  : 'bg-black/30 hover:bg-black/50 border-white/10'
              }`}
              title="Altre opzioni libro"
              aria-label="Altre opzioni libro"
              aria-expanded={isMenuOpen}
            >
              <MoreVertical className="w-5 h-5" />
            </button>

            {isMenuOpen && (
              <>
                <div className="fixed inset-0 z-40" onClick={() => setIsMenuOpen(false)} />
                <div
                  role="menu"
                  className="absolute right-0 mt-2 w-72 rounded-2xl bg-gray-900/95 backdrop-blur-xl border border-white/15 shadow-2xl p-2 z-50 flex flex-col gap-1 text-white animate-scaleUp origin-top-right"
                >
                  {/* 1. Segna come posseduto / Rimuovi da posseduti */}
                  {onOpenOwnershipModal && (
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setIsMenuOpen(false);
                        onOpenOwnershipModal();
                      }}
                      className={`w-full px-3 py-2.5 rounded-xl text-left text-xs font-bold flex items-center gap-2.5 hover:bg-white/15 transition-colors cursor-pointer ${
                        isObtained ? 'text-amber-300' : 'text-gray-100'
                      }`}
                    >
                      {isObtained ? (
                        <PackageCheck className="w-4 h-4 text-amber-400 shrink-0" />
                      ) : (
                        <Package className="w-4 h-4 text-gray-400 shrink-0" />
                      )}
                      <div className="flex flex-col min-w-0">
                        <span>{isObtained ? 'Le mie edizioni' : 'Segna come posseduto'}</span>
                        <span className="text-[10px] font-normal text-gray-400 truncate">
                          {isObtained
                            ? `Posseduto: ${ownedSummary}`
                            : 'Gestisci le edizioni e copie che possiedi'}
                        </span>
                      </div>
                    </button>
                  )}

                  {/* 2. Inserimento Storico */}
                  {onMarkHistoric && (
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setIsMenuOpen(false);
                        onMarkHistoric();
                      }}
                      className="w-full px-3 py-2.5 rounded-xl text-left text-xs font-bold flex items-center gap-2.5 hover:bg-white/15 transition-colors cursor-pointer text-gray-100"
                    >
                      <History className="w-4 h-4 text-amber-400 shrink-0" />
                      <div className="flex flex-col">
                        <span>Inserimento Storico</span>
                        <span className="text-[10px] font-normal text-gray-400">
                          Segna come letto nel passato senza data
                        </span>
                      </div>
                    </button>
                  )}

                  {/* 3. Personalizza edizione e saga (unica voce compatta) */}
                  {onOpenEditionAndSaga && (
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setIsMenuOpen(false);
                        onOpenEditionAndSaga();
                      }}
                      className="w-full px-3 py-2.5 rounded-xl text-left text-xs font-bold flex items-center gap-2.5 hover:bg-white/15 transition-colors cursor-pointer text-gray-100"
                    >
                      <SlidersHorizontal className="w-4 h-4 text-blue-400 shrink-0" />
                      <div className="flex flex-col">
                        <span>Personalizza edizione e saga</span>
                        <span className="text-[10px] font-normal text-gray-400">
                          Edizione, pagine, uscita italiana e saghe
                        </span>
                      </div>
                    </button>
                  )}

                  {/* 5. Metti in pausa / Riprendi */}
                  {(isReading || isPaused) && (onPauseReading || onResumeReading) && (
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setIsMenuOpen(false);
                        if (isPaused) onResumeReading?.();
                        else onPauseReading?.();
                      }}
                      className={`w-full px-3 py-2.5 rounded-xl text-left text-xs font-bold flex items-center gap-2.5 hover:bg-white/15 transition-colors cursor-pointer ${
                        isPaused ? 'text-blue-300' : 'text-orange-300'
                      }`}
                    >
                      {isPaused ? (
                        <PlayCircle className="w-4 h-4 text-blue-400 shrink-0" />
                      ) : (
                        <PauseCircle className="w-4 h-4 text-orange-400 shrink-0" />
                      )}
                      <div className="flex flex-col">
                        <span>{isPaused ? 'Riprendi' : 'Metti in pausa'}</span>
                        <span className="text-[10px] font-normal text-gray-400">
                          {isPaused
                            ? 'Continua dalla posizione salvata'
                            : 'Sospendi temporaneamente la lettura'}
                        </span>
                      </div>
                    </button>
                  )}

                  {/* 6. Abbandona / Riprendi */}
                  {(isReading || isPaused || isDropped) && (onDropBook || onResumeReading) && (
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setIsMenuOpen(false);
                        if (isDropped) onResumeReading?.();
                        else onDropBook?.();
                      }}
                      className={`w-full px-3 py-2.5 rounded-xl text-left text-xs font-bold flex items-center gap-2.5 hover:bg-white/15 transition-colors cursor-pointer ${
                        isDropped ? 'text-blue-300' : 'text-red-300'
                      }`}
                    >
                      {isDropped ? (
                        <RotateCcw className="w-4 h-4 text-blue-400 shrink-0" />
                      ) : (
                        <Ban className="w-4 h-4 text-red-400 shrink-0" />
                      )}
                      <div className="flex flex-col">
                        <span>{isDropped ? 'Riprendi' : 'Abbandona'}</span>
                        <span className="text-[10px] font-normal text-gray-400">
                          {isDropped
                            ? 'Riprendi dalla pagina in cui ti eri fermato'
                            : 'Interrompi la lettura conservando le pagine lette'}
                        </span>
                      </div>
                    </button>
                  )}

                  {/* 7. Correggi dati (visibile SOLO agli Admin SuperUser) */}
                  {onOpenAdminEdit && (
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setIsMenuOpen(false);
                        onOpenAdminEdit();
                      }}
                      className="w-full px-3 py-2.5 rounded-xl text-left text-xs font-bold flex items-center gap-2.5 hover:bg-white/15 transition-colors cursor-pointer text-indigo-300 border-t border-white/10 mt-1 pt-2.5"
                    >
                      <ShieldCheck className="w-4 h-4 text-indigo-400 shrink-0" />
                      <div className="flex flex-col">
                        <span>Correggi dati</span>
                        <span className="text-[10px] font-normal text-gray-400">
                          Modifica catalogo Opera/Edizione (Admin)
                        </span>
                      </div>
                    </button>
                  )}
                </div>
              </>
            )}
          </div>
        )}

        {/* Tasto Chiudi */}
        <button
          type="button"
          onClick={onClose}
          className="p-2 bg-black/30 hover:bg-black/50 backdrop-blur-md rounded-full text-white transition-colors cursor-pointer border border-white/10"
          title="Chiudi"
          aria-label="Chiudi scheda libro"
        >
          <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      {/* GENERI IN ALTO A SINISTRA (identici ai Film) */}
      <div className="absolute top-4 left-6 flex flex-col gap-3 max-w-xl z-20">
        {genres.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {genres.slice(0, 6).map((g) => (
              <button
                key={g}
                type="button"
                onClick={() => onGenreClick?.(g)}
                className={`px-3 py-1 bg-black/40 text-white text-xs font-bold rounded-full backdrop-blur-md border border-white/20 shadow-lg ${
                  onGenreClick ? 'cursor-pointer hover:bg-black/60 transition-colors' : 'cursor-default'
                }`}
              >
                {g}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* AVATAR AMICI + LISTE PERSONALI IN BASSO A DESTRA (identica posizione di MovieDetailHeader) */}
      {(friends.length > 0 || isUserTracked) && (
        <div className="absolute bottom-4 right-6 flex flex-col items-end gap-2 z-20 justify-start">
          {friends.length > 0 && (
            <div className="flex items-center gap-1.5">
              {friends.slice(0, 4).map((fr) => {
                const stCfg = getMediaStatusConfig(fr.status, 'Book');
                return (
                  <button
                    key={fr.friend_id}
                    type="button"
                    onClick={() => onSelectFriendAvatar?.(fr.friend_id)}
                    title={`${fr.friend_name} · ${fr.activity_label}`}
                    className={`w-8 h-8 rounded-full border-2 ${stCfg.borderColor} bg-white overflow-hidden shadow-md hover:scale-110 hover:z-10 transition-transform cursor-pointer`}
                  >
                    <UserAvatar
                      src={fr.friend_avatar}
                      username={fr.friend_name}
                      className="w-full h-full flex items-center justify-center text-gray-700"
                      fallbackClassName="text-[10px] font-bold uppercase"
                    />
                  </button>
                );
              })}
              {friends.length > 4 && (
                <button
                  type="button"
                  onClick={() => onOpenAllFriends?.()}
                  title="Vedi tutti gli amici"
                  className="w-8 h-8 rounded-full border-2 border-white/60 bg-black/60 backdrop-blur-md text-white text-[10px] font-bold flex items-center justify-center shadow-md hover:scale-110 transition-transform cursor-pointer"
                >
                  +{friends.length - 4}
                </button>
              )}
            </div>
          )}

          {isUserTracked && (
            <TrackerDetailListsBar
              lists={listsWithBook}
              onOpenManager={onOpenListManager}
              onOpenDrawer={onOpenListDrawer}
              posterRef={posterRef}
              headerRef={headerRef}
            />
          )}
        </div>
      )}
    </div>
  );
};
