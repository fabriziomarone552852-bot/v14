// src/mobile/components/trackers/shared/ListCollagePoster.tsx
import React, { useMemo } from 'react';
import type { MediaList, TrackerMediaType } from '@/types/trackers';
import {
  filterListItemsByMediaType,
  getMediaListItemTargetId,
  getMediaListItemFallbackPoster,
  resolveTrackerPosterUrl,
} from '@/utils/trackerListUtils';

export interface ListCollagePosterProps {
  list: MediaList;
  mediaType: TrackerMediaType;
  posterByMediaId?: ReadonlyMap<number | string, string | null | undefined>;
  fullBleed?: boolean;
  labelPosition?: 'top' | 'bottom';
}

export const getListRecentPosters = (
  list: MediaList,
  mediaType: TrackerMediaType,
  posterByMediaId?: ReadonlyMap<number | string, string | null | undefined>
): string[] => {
  const matchingItems = filterListItemsByMediaType(list, mediaType);
  if (matchingItems.length === 0) return [];

  const sorted = [...matchingItems].sort(
    (a, b) => new Date(b.added_at).getTime() - new Date(a.added_at).getTime()
  );

  const posters: string[] = [];
  const seenIds = new Set<string>();

  for (const item of sorted) {
    const targetId = getMediaListItemTargetId(item, mediaType);
    if (!targetId) continue;

    const mediaKey = `${mediaType}-${targetId}`;
    if (seenIds.has(mediaKey)) continue;
    seenIds.add(mediaKey);

    const catalogPoster = posterByMediaId?.get(targetId);
    const resolvedPoster =
      catalogPoster ||
      resolveTrackerPosterUrl(getMediaListItemFallbackPoster(item, mediaType), 'w200');

    if (resolvedPoster) {
      posters.push(resolvedPoster);
    }

    if (posters.length === 4) break;
  }

  return posters;
};

export const ListCollagePoster: React.FC<ListCollagePosterProps> = ({
  list,
  mediaType,
  posterByMediaId,
  fullBleed = false,
  labelPosition = 'top',
}) => {
  const posters = useMemo(
    () => getListRecentPosters(list, mediaType, posterByMediaId),
    [list, mediaType, posterByMediaId]
  );

  const renderPosterTile = (src: string, alt: string, spanClass = '') => (
    <div className={`relative w-full h-full min-h-0 min-w-0 overflow-hidden ${spanClass}`}>
      <img
        src={src}
        alt={alt}
        className="absolute inset-0 w-full h-full object-cover object-center"
        loading="lazy"
      />
    </div>
  );

  const containerClass = fullBleed
    ? 'relative w-full h-full min-h-0 overflow-hidden bg-indigo-50/50 pointer-events-none'
    : 'relative w-full aspect-[2/3] rounded-lg overflow-hidden bg-indigo-50/50 border border-gray-200/80 shadow-2xs pointer-events-none shrink-0';

  const labelWrapperClass =
    labelPosition === 'bottom'
      ? 'absolute bottom-0 inset-x-0 bg-gradient-to-t from-black/85 via-black/45 to-transparent pb-1.5 pt-4 px-1.5 z-10 flex items-end justify-center pointer-events-none'
      : 'absolute top-0 inset-x-0 bg-gradient-to-b from-black/85 via-black/45 to-transparent pt-1 pb-3.5 px-1 z-10 flex items-center justify-center pointer-events-none';

  return (
    <div className={containerClass} title={list.name}>
      {/* 0 POSTER: LISTA VUOTA */}
      {posters.length === 0 && (
        <div
          className={`w-full h-full flex flex-col items-center justify-center p-1 text-center text-indigo-400 ${
            fullBleed ? 'pt-5 pb-4' : ''
          }`}
        >
          <span className="text-base leading-none">📁</span>
          <span className="text-[8px] font-bold text-gray-400 mt-0.5">Vuota</span>
        </div>
      )}

      {/* 1 POSTER: LOCANDINA SINGOLA A PIENO SPAZIO */}
      {posters.length === 1 && renderPosterTile(posters[0], list.name)}

      {/* 2 POSTER: SPLIT A DUE COLONNE AFFIANCATE */}
      {posters.length === 2 && (
        <div className="grid grid-cols-2 grid-rows-[minmax(0,1fr)] w-full h-full min-h-0 gap-[1px] bg-black/20">
          {renderPosterTile(posters[0], '')}
          {renderPosterTile(posters[1], '')}
        </div>
      )}

      {/* 3 POSTER: HERO IN ALTO E DUE POSTER SOTTO */}
      {posters.length === 3 && (
        <div className="grid grid-cols-2 grid-rows-2 w-full h-full min-h-0 gap-[1px] bg-black/20">
          {renderPosterTile(posters[0], '', 'col-span-2 row-span-1')}
          {renderPosterTile(posters[1], '', 'col-span-1 row-span-1')}
          {renderPosterTile(posters[2], '', 'col-span-1 row-span-1')}
        </div>
      )}

      {/* 4 POSTER: GRIGLIA COLLAGE 2X2 */}
      {posters.length >= 4 && (
        <div className="grid grid-cols-2 grid-rows-2 w-full h-full min-h-0 gap-[1px] bg-black/20">
          {renderPosterTile(posters[0], '')}
          {renderPosterTile(posters[1], '')}
          {renderPosterTile(posters[2], '')}
          {renderPosterTile(posters[3], '')}
        </div>
      )}

      {/* Nome della lista sopra o sotto la card con gradiente nero sfumato */}
      <div className={labelWrapperClass}>
        <span className="text-[9.5px] font-black text-white line-clamp-2 w-full text-center leading-tight drop-shadow-sm">
          {list.name}
        </span>
      </div>
    </div>
  );
};

export default ListCollagePoster;
