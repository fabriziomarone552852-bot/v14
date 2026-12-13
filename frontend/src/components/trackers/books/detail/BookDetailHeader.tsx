// src/components/trackers/books/detail/BookDetailHeader.tsx
import React, { useRef, useState, type RefObject } from 'react';
import { UserAvatar } from '@/components/shared/utils/UserAvatar';
import {
  Ban,
  History,
  MoreVertical,
  Package,
  PackageCheck,
  PauseCircle,
  Pencil,
  PlayCircle,
  RotateCcw,
} from 'lucide-react';
import type { MediaList, SeriesFriendDisplayItem } from '@/types/trackers';
import { getBookFormatLabel } from '@/types/books';
import { TrackerDetailListsBar } from '@/components/trackers/shared/detail/TrackerDetailListsBar';

interface BookDetailHeaderProps {
  backdropUrl?: string | null;
  onClose: () => void;
  isUserTracked?: boolean;
  status?: string;
  isObtained?: boolean;
  obtainedAt?: string | null;
  preferredFormat?: string | null;
  onOpenOwnedModal?: () => void;
  onMarkHistoric?: () => void;
  onTogglePaused?: () => void;
  onToggleDropped?: () => void;
  onOpenEditEdition?: () => void;
  genres: string[];
  onGenreClick?: (genre: string) => void;
  isFriendsLoading: boolean;
  friends: SeriesFriendDisplayItem[];
  onOpenFriendsPanel: () => void;
  getStatusBorderColor: (status: string) => string;
  listsWithBook: MediaList[];
  onOpenListManager: () => void;
  onOpenListDrawer: (listId?: number) => void;
  posterRef?: RefObject<HTMLElement | null>;
}

export const BookDetailHeader: React.FC<BookDetailHeaderProps> = ({
  backdropUrl,
  onClose,
  isUserTracked = false,
  status = 'untracked',
  isObtained = false,
  obtainedAt,
  preferredFormat,
  onOpenOwnedModal,
  onMarkHistoric,
  onTogglePaused,
  onToggleDropped,
  onOpenEditEdition,
  genres,
  onGenreClick,
  isFriendsLoading,
  friends,
  onOpenFriendsPanel,
  getStatusBorderColor,
  listsWithBook,
  onOpenListManager,
  onOpenListDrawer,
  posterRef,
}) => {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const headerRef = useRef<HTMLDivElement>(null);

  const isPaused = status === 'on_hold';
  const isDropped = status === 'dropped';

  const formattedObtainedDate = obtainedAt
    ? new Date(obtainedAt).toLocaleDateString('it-IT', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
      })
    : null;

  return (
    <div ref={headerRef} className="relative h-48 shrink-0 bg-gray-900 select-none">
      {backdropUrl ? (
        <img
          src={backdropUrl}
          alt="Backdrop"
          className="w-full h-full object-cover opacity-50 blur-sm scale-105"
        />
      ) : (
        <div className="w-full h-full bg-gradient-to-br from-gray-900 via-gray-800 to-gray-950 opacity-80" />
      )}

      {/* AZIONI IN ALTO A DESTRA: TASTO 3 PUNTINI GLASS (solo se in libreria) + CHIUDI */}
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
            >
              <MoreVertical className="w-5 h-5" />
            </button>

            {isMenuOpen && (
              <>
                <div className="fixed inset-0 z-40" onClick={() => setIsMenuOpen(false)} />
                <div className="absolute right-0 mt-2 w-72 rounded-2xl bg-gray-900/95 backdrop-blur-xl border border-white/15 shadow-2xl p-2 z-50 flex flex-col gap-1 text-white animate-scaleUp origin-top-right">
                  {onOpenOwnedModal && (
                    <button
                      type="button"
                      onClick={() => {
                        setIsMenuOpen(false);
                        onOpenOwnedModal();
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
                      <div className="flex flex-col">
                        <span>
                          {isObtained
                            ? `Posseduto${preferredFormat ? ` (${getBookFormatLabel(preferredFormat)})` : ''}`
                            : 'Segna come posseduto'}
                        </span>
                        <span className="text-[10px] font-normal text-gray-400">
                          {isObtained
                            ? `Dal ${formattedObtainedDate || 'recente'} • cambia formato o rimuovi`
                            : 'Scegli il formato (cartaceo, eBook, audiolibro)'}
                        </span>
                      </div>
                    </button>
                  )}

                  {onMarkHistoric && (
                    <button
                      type="button"
                      onClick={() => {
                        onMarkHistoric();
                        setIsMenuOpen(false);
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

                  {onOpenEditEdition && (
                    <button
                      type="button"
                      onClick={() => {
                        setIsMenuOpen(false);
                        onOpenEditEdition();
                      }}
                      className="w-full px-3 py-2.5 rounded-xl text-left text-xs font-bold flex items-center gap-2.5 hover:bg-white/15 transition-colors cursor-pointer text-gray-100"
                    >
                      <Pencil className="w-4 h-4 text-blue-400 shrink-0" />
                      <div className="flex flex-col">
                        <span>Personalizza edizione</span>
                        <span className="text-[10px] font-normal text-gray-400">
                          Titolo, autore, pagine, uscita IT e saga
                        </span>
                      </div>
                    </button>
                  )}

                  {onTogglePaused && status !== 'read' && (
                    <button
                      type="button"
                      onClick={() => {
                        onTogglePaused();
                        setIsMenuOpen(false);
                      }}
                      className="w-full px-3 py-2.5 rounded-xl text-left text-xs font-bold flex items-center gap-2.5 hover:bg-white/15 transition-colors cursor-pointer text-gray-100"
                    >
                      {isPaused ? (
                        <PlayCircle className="w-4 h-4 text-blue-400 shrink-0" />
                      ) : (
                        <PauseCircle className="w-4 h-4 text-amber-400 shrink-0" />
                      )}
                      <div className="flex flex-col">
                        <span>{isPaused ? 'Riprendi lettura' : 'Metti in pausa'}</span>
                        <span className="text-[10px] font-normal text-gray-400">
                          {isPaused ? 'Sposta di nuovo in lettura' : 'Sospendi temporaneamente questo libro'}
                        </span>
                      </div>
                    </button>
                  )}

                  {onToggleDropped && (
                    <button
                      type="button"
                      onClick={() => {
                        onToggleDropped();
                        setIsMenuOpen(false);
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
                        <span>{isDropped ? 'Riprendi libro' : 'Abbandona libro'}</span>
                        <span className="text-[10px] font-normal text-gray-400">
                          {isDropped ? 'Ripristina tra le letture attive' : 'Archivia come lettura abbandonata'}
                        </span>
                      </div>
                    </button>
                  )}
                </div>
              </>
            )}
          </div>
        )}

        <button
          type="button"
          onClick={onClose}
          className="p-2 bg-black/30 hover:bg-black/50 backdrop-blur-md rounded-full text-white transition-colors cursor-pointer border border-white/10"
          title="Chiudi"
        >
          <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      {/* GENERI IN ALTO A SINISTRA */}
      <div className="absolute top-4 left-6 flex flex-col gap-3 max-w-xl z-20">
        {genres.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {genres.map((g) => (
              <span
                key={g}
                onClick={() => onGenreClick && onGenreClick(g)}
                className={`px-3 py-1 bg-black/40 text-white text-xs font-bold rounded-full backdrop-blur-md border border-white/20 shadow-lg ${
                  onGenreClick ? 'cursor-pointer hover:bg-black/60 transition-colors' : ''
                }`}
              >
                {g}
              </span>
            ))}
          </div>
        )}
      </div>

      {/* AMICI E BARRA LISTE IN BASSO A DESTRA */}
      <div className="absolute bottom-4 right-6 flex flex-col items-end gap-2 z-10 justify-start">
        {(isFriendsLoading || friends.length > 0) && (
          <div className="flex items-center flex-row-reverse gap-1.5">
            {isFriendsLoading ? (
              <div className="w-8 h-8 rounded-full bg-white/30 backdrop-blur-md animate-pulse border-2 border-white/50 shadow-md" />
            ) : (
              friends.slice(0, 4).map((f) => (
                <div
                  key={f.id}
                  onClick={onOpenFriendsPanel}
                  className="relative group/friend cursor-pointer hover:z-30 transition-transform hover:scale-110"
                >
                  <UserAvatar
                    src={f.avatar}
                    username={f.name}
                    className={`w-8 h-8 rounded-full border-2 bg-gray-200 text-gray-500 overflow-hidden flex items-center justify-center shadow-md shrink-0 ${getStatusBorderColor(
                      f.status
                    )}`}
                    fallbackClassName="font-bold text-[10px] uppercase"
                  />
                  <div className="absolute bottom-full mb-2 left-1/2 -translate-x-1/2 bg-gray-900 text-white text-[10px] font-bold px-2 py-1 rounded opacity-0 group-hover/friend:opacity-100 transition-opacity whitespace-nowrap pointer-events-none shadow-lg">
                    {f.name}
                  </div>
                </div>
              ))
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
    </div>
  );
};
