// src/mobile/components/trackers/detail/MobileEpisodeDetailBanner.tsx
import React from 'react';
import { CloseIcon } from '@/components/shared/utils/Icons';
import { Tv } from 'lucide-react';
import { StatusBarPhotoScrim } from '@/mobile/components/common/MobileFullscreenModalShell';

export interface MobileEpisodeDetailBannerProps {
  backdropUrl?: string | null;
  title: string;
  onClose: () => void;
  /** Permette di calibrare il posizionamento del crop (es. locandina stagione ingrandita nel banner) */
  imageClassName?: string;
}

export const MobileEpisodeDetailBanner: React.FC<MobileEpisodeDetailBannerProps> = ({
  backdropUrl,
  title,
  onClose,
  imageClassName = 'object-cover',
}) => {
  const hasBackdrop = Boolean(backdropUrl);

  return (
    <div
      className={`relative w-full h-[calc(14rem+var(--vita-safe-top))] shrink-0 select-none overflow-hidden ${
        hasBackdrop ? 'bg-gray-900' : 'bg-slate-100'
      }`}
    >
      {/* 1. IMMAGINE STILL / BACKDROP / LOCANDINA (oppure fallback chiaro in alto se manca la foto) */}
      {hasBackdrop ? (
        <>
          <img
            src={backdropUrl!}
            alt={title}
            className={`w-full h-full ${imageClassName}`}
          />
          <StatusBarPhotoScrim />
        </>
      ) : (
        <div className="w-full h-full flex items-center justify-center text-slate-400 bg-gradient-to-b from-slate-100 via-slate-200 to-slate-700">
          <Tv className="w-12 h-12 opacity-45" />
        </div>
      )}

      {/* Sfumatura di contrasto inferiore per garantire massima leggibilità del titolo bianco */}
      <div className="absolute inset-0 bg-gradient-to-t from-gray-950/95 via-gray-950/30 to-transparent pointer-events-none" />

      {/* 2. PULSANTE IN ALTO A DESTRA: "X" PER CHIUDERE */}
      <div className="absolute top-[calc(var(--vita-safe-top)+12px)] right-[calc(var(--vita-safe-right)+12px)] flex items-center z-30">
        <button
          type="button"
          onClick={onClose}
          className="w-8 h-8 rounded-full bg-black/40 hover:bg-black/60 backdrop-blur-md border border-white/20 text-white flex items-center justify-center cursor-pointer transition-colors active:scale-90 shadow-lg"
          title="Chiudi"
          aria-label="Chiudi dettaglio episodio"
        >
          <CloseIcon className="w-4 h-4" />
        </button>
      </div>

      {/* 3. TITOLO DELL'EPISODIO NEL MARGINE INFERIORE */}
      <div className="absolute bottom-3 left-[calc(var(--vita-safe-left)+14px)] right-[calc(var(--vita-safe-right)+14px)] z-20">
        <h1 className="font-black text-white text-lg sm:text-xl drop-shadow-md leading-tight line-clamp-2">
          {title}
        </h1>
      </div>
    </div>
  );
};

export default MobileEpisodeDetailBanner;
