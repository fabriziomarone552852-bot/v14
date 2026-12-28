// src/mobile/components/trackers/detail/MobileTrackerDetailBanner.tsx
import React from 'react';
import type { MediaList, SeriesFriendDisplayItem } from '@/types/trackers';
import { CloseIcon } from '@/components/shared/utils/Icons';
import { StatusBarPhotoScrim } from '@/mobile/components/common/MobileFullscreenModalShell';

export interface MobileTrackerDetailBannerProps {
  backdropUrl?: string | null;
  title: string;
  genres: string[];
  onGenreClick?: (genre: string) => void;
  friends: SeriesFriendDisplayItem[];
  lists?: MediaList[];
  listsWithSeries?: MediaList[];
  StatusIcon: React.ReactNode;
  statusColor: string;
  onStatusClick?: () => void;
  onClose: () => void;
  onOpenOptions?: () => void;
  onOpenFriendsDrawer: () => void;
  onOpenListsDrawer?: () => void;
  optionsTitle?: string;
  closeAriaLabel?: string;
}

export const MobileTrackerDetailBanner: React.FC<MobileTrackerDetailBannerProps> = ({
  backdropUrl,
  title,
  genres,
  onGenreClick,
  friends,
  lists,
  listsWithSeries,
  StatusIcon,
  statusColor,
  onStatusClick,
  onClose,
  onOpenOptions,
  onOpenFriendsDrawer,
  onOpenListsDrawer,
  optionsTitle = 'Opzioni',
  closeAriaLabel = 'Chiudi dettaglio',
}) => {
  const activeLists = lists || listsWithSeries || [];
  const hasBackdrop = Boolean(backdropUrl);

  return (
    <div
      className={`relative w-full h-[calc(14rem+var(--vita-safe-top))] shrink-0 select-none overflow-hidden ${
        hasBackdrop ? 'bg-gray-900' : 'bg-slate-100'
      }`}
    >
      {/* 1. IMMAGINE BACKDROP NITIDA (oppure fallback chiaro in alto se la foto manca, per icone status bar scure) */}
      {hasBackdrop ? (
        <>
          <img
            src={backdropUrl!}
            alt={title}
            className="w-full h-full object-cover"
          />
          <StatusBarPhotoScrim />
        </>
      ) : (
        <div className="w-full h-full bg-gradient-to-b from-slate-100 via-slate-200 to-slate-700" />
      )}

      {/* Sfumatura di contrasto inferiore per garantire massima leggibilità del titolo bianco */}
      <div className="absolute inset-0 bg-gradient-to-t from-gray-950/95 via-gray-950/30 to-transparent pointer-events-none" />

      {/* 2. PILLS DEI GENERI IN ALTO A SINISTRA (lascia spazio ai pulsanti top-right e va a capo sotto) */}
      {genres.length > 0 && (
        <div className="absolute top-[calc(var(--vita-safe-top)+12px)] left-[calc(var(--vita-safe-left)+12px)] max-w-[calc(100%-var(--vita-safe-left)-var(--vita-safe-right)-6.75rem)] z-20 flex flex-wrap gap-1.5 items-center">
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

      {/* 3. PULSANTI IN ALTO A DESTRA: TRE PUNTINI (...) E "X" PER CHIUDERE */}
      <div className="absolute top-[calc(var(--vita-safe-top)+12px)] right-[calc(var(--vita-safe-right)+12px)] flex items-center gap-2 z-30">
        {onOpenOptions && (
          <button
            type="button"
            onClick={onOpenOptions}
            className="w-8 h-8 rounded-full bg-black/40 hover:bg-black/60 backdrop-blur-md border border-white/20 text-white flex items-center justify-center cursor-pointer transition-colors active:scale-90 shadow-lg"
            title={optionsTitle}
            aria-label={optionsTitle}
          >
            <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
              <path d="M10 6a2 2 0 110-4 2 2 0 010 4zM10 12a2 2 0 110-4 2 2 0 010 4zM10 18a2 2 0 110-4 2 2 0 010 4z" />
            </svg>
          </button>
        )}

        <button
          type="button"
          onClick={onClose}
          className="w-8 h-8 rounded-full bg-black/40 hover:bg-black/60 backdrop-blur-md border border-white/20 text-white flex items-center justify-center cursor-pointer transition-colors active:scale-90 shadow-lg"
          title="Chiudi"
          aria-label={closeAriaLabel}
        >
          <CloseIcon className="w-4 h-4" />
        </button>
      </div>

      {/* 4. COLONNA VERTICALE SOTTO LA "X": LISTE E AMICI */}
      <div className="absolute top-[calc(var(--vita-safe-top)+52px)] right-[calc(var(--vita-safe-right)+12px)] flex flex-col items-center gap-2 z-30">
        {/* Pallino Liste: sempre riassunto, stile webpage */}
        {onOpenListsDrawer && (
          <button
            type="button"
            onClick={onOpenListsDrawer}
            className="w-8 h-8 rounded-full bg-white/20 backdrop-blur-md flex items-center justify-center text-white border border-white/30 shadow-lg cursor-pointer hover:bg-white/40 active:scale-90 transition-all"
            title={`Vedi liste (${activeLists.length})`}
            aria-label={`Liste (${activeLists.length})`}
          >
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          </button>
        )}

        {/* Pallino Amici: compare solo se almeno un amico ha il media a catalogo */}
        {friends.length > 0 && (
          <button
            type="button"
            onClick={onOpenFriendsDrawer}
            className="w-8 h-8 rounded-full bg-blue-100 flex items-center justify-center border-2 border-blue-500 shadow-md text-blue-600 cursor-pointer hover:scale-105 active:scale-90 transition-transform"
            title={`Vedi amici (${friends.length})`}
            aria-label={`Amici (${friends.length})`}
          >
            <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
              <path d="M13 6a3 3 0 11-6 0 3 3 0 016 0zM18 8a2 2 0 11-4 0 2 2 0 014 0zM14 15a4 4 0 00-8 0v3h8v-3zM6 8a2 2 0 11-4 0 2 2 0 014 0zM16 18v-3a5.972 5.972 0 00-.75-2.906A3.005 3.005 0 0119 15v3h-3zM4.75 12.094A5.973 5.973 0 004 15v3H1v-3a3 3 0 013.75-2.906z" />
            </svg>
          </button>
        )}
      </div>

      {/* 5. TITOLO CON ICONA DI STATO ANTECEDENTE NEL MARGINE INFERIORE */}
      <div className="absolute bottom-3 left-[calc(var(--vita-safe-left)+14px)] right-[calc(var(--vita-safe-right)+56px)] z-20 flex items-center gap-2.5">
        {onStatusClick ? (
          <button
            type="button"
            onClick={onStatusClick}
            className={`w-6.5 h-6.5 rounded-full flex items-center justify-center shrink-0 shadow-md border-2 transition-all cursor-pointer active:scale-90 ${statusColor}`}
            title="Stato visione (Tocca per cambiare)"
            aria-label="Stato visione"
          >
            {StatusIcon}
          </button>
        ) : (
          <div
            className={`w-6 h-6 rounded-full flex items-center justify-center text-white shrink-0 shadow-md border-2 border-white ${statusColor}`}
            title="Stato"
          >
            {StatusIcon}
          </div>
        )}
        <h1 className="font-black text-white text-lg sm:text-xl drop-shadow-md leading-tight line-clamp-2">
          {title}
        </h1>
      </div>
    </div>
  );
};

export default MobileTrackerDetailBanner;
