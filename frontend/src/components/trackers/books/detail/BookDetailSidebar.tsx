// src/components/trackers/books/detail/BookDetailSidebar.tsx
import React, { useRef, useState, type RefObject } from 'react';
import { BookOpen } from 'lucide-react';
import type { BookDetailTabType } from '@/hooks/trackers/useBookPageLogic';
import { getMediaStatusConfig } from '@/utils/mediaStatusTheme';
import { MediaPosterFolderTab } from '@/components/trackers/shared/MediaPosterFolderTab';

interface BookDetailSidebarProps {
  posterUrl: string;
  title: string;
  status: string;
  isTracked: boolean;
  isAdding?: boolean;
  progressPercent?: number;
  activeTab: BookDetailTabType;
  onTabChange: (tab: BookDetailTabType) => void;
  onOpenImageModal: () => void;
  onToggleLibrary: () => void;
  onMarkReadQuick?: () => void;
  hasSaga: boolean;
  reviewsCount: number;
  posterRef?: RefObject<HTMLDivElement | null>;
}

export const BookDetailSidebar: React.FC<BookDetailSidebarProps> = ({
  posterUrl,
  title,
  status,
  isTracked,
  isAdding = false,
  progressPercent = 0,
  activeTab,
  onTabChange,
  onOpenImageModal,
  onToggleLibrary,
  onMarkReadQuick,
  hasSaga,
  reviewsCount,
  posterRef,
}) => {
  const effectiveStatus = isTracked ? status : null;
  const statusConfig = getMediaStatusConfig(effectiveStatus);
  const borderClass = statusConfig.id === 'untracked' ? 'border-white' : statusConfig.borderColor;
  const visibleTabCount = 3 + (hasSaga ? 1 : 0);
  const isCompact = visibleTabCount >= 4;

  const [isPressing, setIsPressing] = useState(false);
  const pressTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const longPressFiredRef = useRef(false);

  const startLongPress = () => {
    if (!isTracked || !onMarkReadQuick || status === 'read') return;
    longPressFiredRef.current = false;
    setIsPressing(true);
    if (pressTimerRef.current) clearTimeout(pressTimerRef.current);
    pressTimerRef.current = setTimeout(() => {
      longPressFiredRef.current = true;
      setIsPressing(false);
      onMarkReadQuick();
    }, 800);
  };

  const endLongPress = () => {
    setIsPressing(false);
    if (pressTimerRef.current) {
      clearTimeout(pressTimerRef.current);
      pressTimerRef.current = null;
    }
  };

  const readingBadge =
    isTracked && progressPercent > 0 && progressPercent < 100
      ? `${Math.round(progressPercent)}%`
      : undefined;

  return (
    <div
      className={`w-1/3 min-w-[260px] max-w-[300px] min-h-0 flex flex-col relative z-20 ${
        isCompact ? 'px-5 pt-4 pb-4 gap-3' : 'p-6 gap-4'
      }`}
    >
      {/* COPERTINA SOVRAPPOSTA ALL'HEADER (identica a MovieDetailSidebar) */}
      <div
        ref={posterRef}
        className={`group/poster mx-auto aspect-[2/3] rounded-xl overflow-hidden shadow-2xl border-4 ${borderClass} bg-gray-200 shrink-0 relative z-30 transition-all ${
          isCompact ? 'w-[186px] -mt-28' : 'w-[214px] -mt-32'
        } ${isTracked ? 'cursor-pointer' : ''}`}
        onClick={() => {
          if (isTracked) onOpenImageModal();
        }}
      >
        <img src={posterUrl} alt={title} className="w-full h-full object-cover" />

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

        <MediaPosterFolderTab status={effectiveStatus} mediaType="books" />

        {/* Tasto Quadrato Aggiunta / Libreria in alto a destra (identico a MovieDetailSidebar) */}
        <div className="absolute top-2 right-2 z-40">
          <button
            type="button"
            disabled={isAdding}
            onPointerDown={(e) => {
              e.stopPropagation();
              startLongPress();
            }}
            onPointerUp={(e) => {
              e.stopPropagation();
              endLongPress();
            }}
            onPointerLeave={endLongPress}
            onClick={(e) => {
              e.stopPropagation();
              if (longPressFiredRef.current) {
                longPressFiredRef.current = false;
                return;
              }
              onToggleLibrary();
            }}
            className={`w-9 h-9 flex items-center justify-center transition-all cursor-pointer ${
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
                ? 'In libreria (Clicca per rimuovere, tieni premuto per segnare subito come letto)'
                : 'Aggiungi alla libreria'
            }
          >
            {isAdding ? (
              <span className="w-4 h-4 border-2 border-current border-t-transparent rounded-full animate-spin" />
            ) : isTracked ? (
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

      {/* MENU NAVIGAZIONE SCHEDE CENTRATO VERTICALMENTE */}
      <div className="flex-1 min-h-0 flex flex-col justify-center w-full">
        <div className={`flex flex-col w-full ${isCompact ? 'gap-1.5' : 'gap-2'}`}>
          <NavButton
            active={activeTab === 'overview'}
            onClick={() => onTabChange('overview')}
            compact={isCompact}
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

          <NavButton
            active={activeTab === 'reading'}
            onClick={() => onTabChange('reading')}
            compact={isCompact}
            icon={<BookOpen className="w-full h-full" />}
            badge={readingBadge}
          >
            Lettura
          </NavButton>

          {hasSaga && (
            <NavButton
              active={activeTab === 'saga'}
              onClick={() => onTabChange('saga')}
              compact={isCompact}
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

          <NavButton
            active={activeTab === 'review'}
            onClick={() => onTabChange('review')}
            compact={isCompact}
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
            badge={reviewsCount > 0 ? String(reviewsCount) : undefined}
          >
            Recensioni & Citazioni
          </NavButton>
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
  compact?: boolean;
}> = ({ active, onClick, children, icon, badge, compact = false }) => (
  <button
    type="button"
    onClick={onClick}
    className={`flex items-center justify-between w-full rounded-xl text-left font-medium transition-all cursor-pointer ${
      compact ? 'px-3 py-2' : 'px-4 py-2.5'
    } ${
      active
        ? 'bg-blue-50 text-blue-700 shadow-sm border border-blue-100'
        : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900 border border-transparent'
    }`}
  >
    <div className={`flex items-center min-w-0 ${compact ? 'gap-2.5' : 'gap-3'}`}>
      <div
        className={`shrink-0 ${compact ? 'w-4 h-4' : 'w-5 h-5'} ${
          active ? 'text-blue-500' : 'text-gray-400'
        }`}
      >
        {icon}
      </div>
      <span
        className={`font-semibold whitespace-nowrap truncate ${
          compact ? 'text-[13px]' : 'text-sm'
        }`}
      >
        {children}
      </span>
    </div>
    {badge && (
      <span
        className={`text-[10px] font-black uppercase px-2 py-0.5 rounded-full shrink-0 ml-1.5 ${
          active ? 'bg-blue-200/80 text-blue-800' : 'bg-gray-200 text-gray-700'
        }`}
      >
        {badge}
      </span>
    )}
  </button>
);
