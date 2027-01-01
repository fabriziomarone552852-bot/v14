// src/components/trackers/books/detail/BookDetailSidebar.tsx
// Colonna sinistra della scheda Libro allineata 1:1 a MovieDetailSidebar / SeriesDetailSidebar:
// - Copertina sovrapposta al banner con bordo stato, linguetta MediaPosterFolderTab, tasto quadrato + / ✓
//   (con pressione prolungata per azione rapida "L'ho letto") e click copertina per personalizzazione.
// - Tab verticali: Panoramica, Lettura (solo in libreria), Saga (solo se saga > 1 libro).
import React, { useEffect, useMemo, useState, type RefObject } from 'react';
import { getMediaStatusConfig } from '@/utils/mediaStatusTheme';
import {
  isKnownPlaceholderBookCoverUrl,
  isPlaceholderBookImage,
} from '@/utils/bookCoverGuard';
import { MediaPosterFolderTab } from '@/components/trackers/shared/MediaPosterFolderTab';

export type BookDetailTabType = 'overview' | 'reading' | 'saga' | 'review';

export interface BookDetailSidebarProps {
  posterUrl: string | null;
  fallbackPosterUrls?: ReadonlyArray<string>;
  title: string;
  authorLine?: string | null;
  isTracked: boolean;
  status?: string | null;
  activeTab: BookDetailTabType;
  onTabChange: (tab: BookDetailTabType) => void;
  onOpenImageModal: () => void;
  isPressing: boolean;
  handlePointerDown: (e: React.PointerEvent) => void;
  handlePointerUp: () => void;
  handleTouchStart: (e: React.TouchEvent) => void;
  handleTouchEnd: () => void;
  handleClickTrack: () => void;
  isAdding?: boolean;
  hasSaga: boolean;
  showReviewsTab?: boolean;
  reviewsCount?: number;
  posterRef?: RefObject<HTMLDivElement | null>;
}

export const BookDetailSidebar: React.FC<BookDetailSidebarProps> = ({
  posterUrl,
  fallbackPosterUrls,
  title,
  isTracked,
  status,
  activeTab,
  onTabChange,
  onOpenImageModal,
  isPressing,
  handlePointerDown,
  handlePointerUp,
  handleTouchStart,
  handleTouchEnd,
  handleClickTrack,
  isAdding = false,
  hasSaga,
  showReviewsTab = false,
  reviewsCount = 0,
  posterRef,
}) => {
  const candidates = useMemo(() => {
    const out: string[] = [];
    if (posterUrl && !isKnownPlaceholderBookCoverUrl(posterUrl)) out.push(posterUrl);
    for (const fb of fallbackPosterUrls ?? []) {
      if (fb && !isKnownPlaceholderBookCoverUrl(fb) && !out.includes(fb)) out.push(fb);
    }
    return out;
  }, [posterUrl, fallbackPosterUrls]);

  const candidatesKey = candidates.join('|');
  const [urlIdx, setUrlIdx] = useState(0);

  useEffect(() => {
    setUrlIdx(0);
  }, [candidatesKey]);

  const activePoster = candidates[urlIdx] ?? null;
  const advanceFallback = () => setUrlIdx((prev) => prev + 1);

  const effectiveStatus = isTracked ? status || 'to_read' : null;
  const statusConfig = getMediaStatusConfig(effectiveStatus, 'Book');
  const borderClass = statusConfig.id === 'untracked' ? 'border-white' : statusConfig.borderColor;

  return (
    <div className="w-1/3 min-w-[260px] max-w-[300px] min-h-0 flex flex-col relative z-20 p-6 gap-4">
      {/* COPERTINA SOVRAPPOSTA AL BANNER */}
      <div
        ref={posterRef}
        className={`group/poster mx-auto aspect-[2/3] w-[214px] -mt-32 rounded-xl overflow-hidden shadow-2xl border-4 ${borderClass} bg-gray-200 shrink-0 relative z-30 transition-all ${
          isTracked ? 'cursor-pointer' : 'cursor-default'
        }`}
        onClick={() => {
          if (isTracked) onOpenImageModal();
        }}
      >
        {activePoster ? (
          <img
            src={activePoster}
            alt={title}
            onError={advanceFallback}
            onLoad={(e) => {
              if (isPlaceholderBookImage(e.currentTarget, activePoster)) {
                advanceFallback();
              }
            }}
            className="w-full h-full object-cover"
          />
        ) : (
          <img
            src="/no-poster.png"
            alt={title}
            className="w-full h-full object-cover opacity-50"
          />
        )}

        {/* Overlay Hover Cambia Copertina (solo se in libreria, identico ai Film) */}
        {isTracked && (
          <div className="absolute inset-0 bg-black/50 flex flex-col items-center justify-center opacity-0 group-hover/poster:opacity-100 transition-opacity duration-300 z-30">
            <div className="w-12 h-12 rounded-full bg-white/20 backdrop-blur-md flex items-center justify-center text-white mb-2 shadow-lg border border-white/30">
              <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M3 9a2 2 0 012-2h.93a2 2 0 001.664-.89l.812-1.22A2 2 0 0110.07 4h3.86a2 2 0 011.664.89l.812 1.22A2 2 0 0018.07 7H19a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2V9z"
                />
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 13a3 3 0 11-6 0 3 3 0 016 0z" />
              </svg>
            </div>
            <span className="text-white text-xs font-bold uppercase tracking-wider drop-shadow-md">
              Cambia
            </span>
          </div>
        )}

        {/* Linguetta Stato in basso a sinistra visibile in hover */}
        <MediaPosterFolderTab status={effectiveStatus} externalStatus="Book" mediaType="books" />

        {/* Tasto Rapido quadrato + / ✓ in alto a destra (identico ai Film) */}
        <div className="absolute top-2 right-2 z-40">
          <button
            type="button"
            disabled={isAdding}
            onPointerDown={handlePointerDown}
            onPointerUp={handlePointerUp}
            onPointerLeave={handlePointerUp}
            onTouchStart={handleTouchStart}
            onTouchEnd={handleTouchEnd}
            onClick={(e) => {
              e.stopPropagation();
              handleClickTrack();
            }}
            className={`w-9 h-9 flex items-center justify-center transition-all cursor-pointer disabled:opacity-60 ${
              isPressing
                ? 'rounded-full scale-95 duration-[800ms] ease-out bg-green-500'
                : 'rounded-xl active:scale-95 duration-200'
            } ${
              isTracked && !isPressing
                ? 'bg-blue-600 border-2 border-solid border-blue-600 text-white shadow-md'
                : !isPressing
                ? 'bg-white/60 backdrop-blur-md border-2 border-dashed border-white/90 text-gray-800 hover:border-blue-500 hover:text-blue-600 hover:bg-white shadow-sm'
                : 'border-2 border-solid border-blue-600 text-white shadow-md'
            }`}
            title={
              isTracked
                ? 'Nella tua libreria (clicca per rimuovere, tieni premuto per segnare subito come letto)'
                : 'Aggiungi a Da leggere'
            }
            aria-label={isTracked ? 'Rimuovi libro dalla libreria' : 'Aggiungi libro alla libreria'}
          >
            {isTracked ? (
              <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
              </svg>
            ) : (
              <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M12 4v16m8-8H4" />
              </svg>
            )}
          </button>
        </div>
      </div>

      {/* MENU NAVIGAZIONE SCHEDE (stesso layout e proporzioni di MovieDetailSidebar) */}
      <div className="flex-1 min-h-0 flex flex-col justify-center w-full">
        <div className="flex flex-col w-full gap-2">
          <NavButton
            active={activeTab === 'overview'}
            onClick={() => onTabChange('overview')}
            icon={
              <svg className="w-full h-full" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
                />
              </svg>
            }
          >
            Panoramica
          </NavButton>

          {isTracked && (
            <NavButton
              active={activeTab === 'reading'}
              onClick={() => onTabChange('reading')}
              icon={
                <svg className="w-full h-full" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M4 6h16M4 10h16M4 14h16M4 18h16"
                  />
                </svg>
              }
            >
              Lettura
            </NavButton>
          )}

          {hasSaga && (
            <NavButton
              active={activeTab === 'saga'}
              onClick={() => onTabChange('saga')}
              icon={
                <svg className="w-full h-full" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10"
                  />
                </svg>
              }
            >
              Saga
            </NavButton>
          )}

          {showReviewsTab && (
            <NavButton
              active={activeTab === 'review'}
              onClick={() => onTabChange('review')}
              badge={reviewsCount > 0 ? String(reviewsCount) : undefined}
              icon={
                <svg className="w-full h-full" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M11.049 2.927c.3-.921 1.603-.921 1.902 0l1.519 4.674a1 1 0 00.95.69h4.915c.969 0 1.371 1.24.588 1.81l-3.976 2.888a1 1 0 00-.363 1.118l1.518 4.674c.3.922-.755 1.688-1.538 1.118l-3.976-2.888a1 1 0 00-1.176 0l-3.976 2.888c-.783.57-1.838-.197-1.538-1.118l1.518-4.674a1 1 0 00-.363-1.118l-3.976-2.888c-.784-.57-.38-1.81.588-1.81h4.914a1 1 0 00.951-.69l1.519-4.674z"
                  />
                </svg>
              }
            >
              Recensioni &amp; Citazioni
            </NavButton>
          )}
        </div>
      </div>
    </div>
  );
};

const NavButton: React.FC<{
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
  icon: React.ReactNode;
  badge?: string;
}> = ({ active, onClick, children, icon, badge }) => (
  <button
    type="button"
    onClick={onClick}
    className={`flex items-center justify-between w-full rounded-xl text-left font-medium transition-all cursor-pointer px-4 py-2.5 ${
      active
        ? 'bg-blue-50 text-blue-700 shadow-sm border border-blue-100'
        : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900 border border-transparent'
    }`}
  >
    <div className="flex items-center min-w-0 gap-3">
      <div className={`shrink-0 w-5 h-5 ${active ? 'text-blue-500' : 'text-gray-400'}`}>{icon}</div>
      <span className="font-semibold whitespace-nowrap truncate text-sm">{children}</span>
    </div>
    {badge && (
      <span
        className={`shrink-0 ml-2 text-xs font-bold px-2 py-0.5 rounded-full ${
          active ? 'bg-blue-100 text-blue-700' : 'bg-gray-200 text-gray-600'
        }`}
      >
        {badge}
      </span>
    )}
  </button>
);
