// src/mobile/components/trackers/shared/MobileTrackerDashboardBanners.tsx
import React, { useMemo } from 'react';
import type { MediaList, TrackerMediaType } from '@/types/trackers';
import { filterListsByMediaType } from '@/utils/trackerListUtils';
import { ListCollagePoster } from './ListCollagePoster';

export interface DashboardBannerItem {
  id: number | string;
  title: string;
  posterUrl?: string | null;
}

export interface MobileTrackerDashboardBannersProps {
  mediaType: TrackerMediaType;
  catalogTitle: string;
  catalogItems: DashboardBannerItem[];
  myLists?: MediaList[];
  emptyCatalogMessage?: string;
  emptyListsMessage?: string;
  onOpenCatalog: () => void;
  onOpenPersonalLists: () => void;
  placeholderIcon?: React.ReactNode;
}

const MAX_BANNER_SLOTS = 4;

interface DashboardFullBleedBannerProps {
  title: string;
  itemCount: number;
  emptyMessage: string;
  onClick: () => void;
  children: React.ReactNode;
}

const DashboardFullBleedBanner: React.FC<DashboardFullBleedBannerProps> = ({
  title,
  itemCount,
  emptyMessage,
  onClick,
  children,
}) => {
  const emptySlotCount = Math.max(0, MAX_BANNER_SLOTS - itemCount);

  return (
    <div
      onClick={onClick}
      className="relative flex-1 min-h-0 bg-white rounded-2xl border border-gray-200/90 shadow-2xs overflow-hidden cursor-pointer active:scale-[0.99] transition-all select-none"
    >
      {/* Intestazione superiore a pillola/ovale blu con testo bianco */}
      <div className="absolute top-2 left-2.5 z-10 pointer-events-none">
        <span className="inline-flex items-center px-2.5 py-0.5 rounded-full bg-blue-600/95 text-white text-[10px] font-black uppercase tracking-wider shadow-[0_6px_14px_rgba(0,0,0,0.65),0_2px_4px_rgba(0,0,0,0.45)] border border-white/35">
          {title}
        </span>
      </div>

      {itemCount > 0 ? (
        <div className="w-full h-full min-h-0 grid grid-cols-4 grid-rows-[minmax(0,1fr)] gap-[1.5px] bg-white/80 pointer-events-none">
          {children}
          {/* Slot vuoti a destra per mantenere la dimensione fissa a 4 colonne partendo da sinistra */}
          {Array.from({ length: emptySlotCount }).map((_, idx) => (
            <div
              key={`empty-slot-${idx}`}
              className="w-full h-full min-h-0 min-w-0 bg-white"
              aria-hidden="true"
            />
          ))}
        </div>
      ) : (
        <div className="w-full h-full flex items-center justify-center text-center text-xs text-gray-400 italic px-4 pt-7">
          {emptyMessage}
        </div>
      )}
    </div>
  );
};

export const MobileTrackerDashboardBanners: React.FC<MobileTrackerDashboardBannersProps> = ({
  mediaType,
  catalogTitle,
  catalogItems,
  myLists,
  emptyCatalogMessage = 'Nessun elemento ancora a catalogo',
  emptyListsMessage = 'Nessuna lista creata',
  onOpenCatalog,
  onOpenPersonalLists,
  placeholderIcon,
}) => {
  const displayItems = catalogItems.slice(0, 4);

  const posterByMediaId = useMemo(
    () => new Map(catalogItems.map((item) => [item.id, item.posterUrl])),
    [catalogItems]
  );

  const displayLists = useMemo(
    () => filterListsByMediaType(myLists, mediaType).slice(0, 4),
    [myLists, mediaType]
  );

  return (
    <div className="flex-1 min-h-0 flex flex-col gap-2 pt-0.5">
      {/* BANNER 1: CATALOGO (I TUOI FILM / LE TUE SERIE) */}
      <DashboardFullBleedBanner
        title={catalogTitle}
        itemCount={displayItems.length}
        emptyMessage={emptyCatalogMessage}
        onClick={onOpenCatalog}
      >
        {displayItems.map((item) => (
          <div
            key={item.id}
            className="relative w-full h-full min-h-0 min-w-0 overflow-hidden bg-gray-100"
            title={item.title}
          >
            {item.posterUrl ? (
              <img
                src={item.posterUrl}
                alt={item.title}
                className="absolute inset-0 w-full h-full object-cover object-center"
                loading="lazy"
              />
            ) : (
              <div className="w-full h-full flex flex-col items-center justify-center p-1.5 pt-6 text-center text-gray-400">
                {placeholderIcon || (
                  <svg className="w-4 h-4 opacity-40" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
                  </svg>
                )}
                <span className="text-[8px] font-bold text-gray-400 truncate w-full mt-0.5">
                  {item.title}
                </span>
              </div>
            )}
          </div>
        ))}
      </DashboardFullBleedBanner>

      {/* BANNER 2: LE TUE LISTE */}
      <DashboardFullBleedBanner
        title="LE TUE LISTE"
        itemCount={displayLists.length}
        emptyMessage={emptyListsMessage}
        onClick={onOpenPersonalLists}
      >
        {displayLists.map((list) => (
          <ListCollagePoster
            key={list.id}
            list={list}
            mediaType={mediaType}
            posterByMediaId={posterByMediaId}
            fullBleed
            labelPosition="bottom"
          />
        ))}
      </DashboardFullBleedBanner>
    </div>
  );
};

export default MobileTrackerDashboardBanners;
