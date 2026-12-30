// src/components/trackers/books/detail/BookDetailHeader.tsx
// Banner superiore della scheda Libro allineato 1:1 a MovieDetailHeader:
// - Backdrop sfocato h-48, generi cliccabili in alto a sinistra, liste in basso a destra.
// - Menu ⋮ visibile SOLO per libri in libreria (nascosto in anteprima), con le voci della guida.
import React, { useRef, useState, type RefObject } from 'react';
import {
  Ban,
  BookMarked,
  History,
  MoreVertical,
  Package,
  PackageCheck,
  PauseCircle,
  PlayCircle,
  RotateCcw,
  SlidersHorizontal,
} from 'lucide-react';
import type { MediaList } from '@/types/trackers';
import { getBookFormatLabel } from '@/types/books';
import { TrackerDetailListsBar } from '@/components/trackers/shared/detail/TrackerDetailListsBar';

export interface BookDetailHeaderProps {
  backdropUrl?: string | null;
  onClose: () => void;
  isUserTracked: boolean;
  status?: string | null;
  ownedFormats: ReadonlyArray<string>;
  onOpenOwnershipModal?: () => void;
  onMarkHistoric?: () => void;
  onOpenCustomizeEdition?: () => void;
  onOpenSagaLinkModal?: () => void;
  onPauseReading?: () => void;
  onResumeReading?: () => void;
  onDropBook?: () => void;
  genres: ReadonlyArray<string>;
  onGenreClick?: (genre: string) => void;
  listsWithBook: MediaList[];
  onOpenListManager: () => void;
  onOpenListDrawer: (listId?: number) => void;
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
  onOpenCustomizeEdition,
  onOpenSagaLinkModal,
  onPauseReading,
  onResumeReading,
  onDropBook,
  genres,
  onGenreClick,
  listsWithBook,
  onOpenListManager,
  onOpenListDrawer,
  posterRef,
}) => {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [backdropFailed, setBackdropFailed] = useState(false);
  const headerRef = useRef<HTMLDivElement>(null);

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
                        <span>{isObtained ? 'Rimuovi da posseduti' : 'Segna come posseduto'}</span>
                        <span className="text-[10px] font-normal text-gray-400 truncate">
                          {isObtained
                            ? `Posseduto: ${ownedSummary}`
                            : 'Carta, eBook o audiolibro (anche insieme)'}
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

                  {/* 3. Personalizza edizione */}
                  {onOpenCustomizeEdition && (
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setIsMenuOpen(false);
                        onOpenCustomizeEdition();
                      }}
                      className="w-full px-3 py-2.5 rounded-xl text-left text-xs font-bold flex items-center gap-2.5 hover:bg-white/15 transition-colors cursor-pointer text-gray-100"
                    >
                      <SlidersHorizontal className="w-4 h-4 text-blue-400 shrink-0" />
                      <div className="flex flex-col">
                        <span>Personalizza edizione</span>
                        <span className="text-[10px] font-normal text-gray-400">
                          Cambia o aggiungi edizione, pagine o uscita
                        </span>
                      </div>
                    </button>
                  )}

                  {/* 4. Aggiungi a una saga */}
                  {onOpenSagaLinkModal && (
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setIsMenuOpen(false);
                        onOpenSagaLinkModal();
                      }}
                      className="w-full px-3 py-2.5 rounded-xl text-left text-xs font-bold flex items-center gap-2.5 hover:bg-white/15 transition-colors cursor-pointer text-gray-100"
                    >
                      <BookMarked className="w-4 h-4 text-indigo-400 shrink-0" />
                      <div className="flex flex-col">
                        <span>Aggiungi a una saga</span>
                        <span className="text-[10px] font-normal text-gray-400">
                          Collega il libro a una saga esistente o nuova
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

      {/* LISTE PERSONALI IN BASSO A DESTRA (solo per libri in libreria) */}
      {isUserTracked && (
        <div className="absolute bottom-4 right-6 flex flex-col items-end gap-2 z-10 justify-start">
          <TrackerDetailListsBar
            lists={listsWithBook}
            onOpenManager={onOpenListManager}
            onOpenDrawer={onOpenListDrawer}
            posterRef={posterRef}
            headerRef={headerRef}
          />
        </div>
      )}
    </div>
  );
};
