import React, { useMemo } from 'react';
import type { SeriesSummary } from '@/types/trackers';
import { TvIcon, CheckCircleIcon } from '@/components/shared/utils/Icons';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { resolveImageUrl } from '@/utils/imageUtils';
import {
  normalizeMediaStatus,
  getMediaBorderClass,
} from '@/utils/mediaStatusTheme';
import { useLongPress } from '@/mobile/hooks/useLongPress';
import { useProgressiveRenderCount } from '@/mobile/hooks/useProgressiveRenderCount';

export interface MobileSeriesCatalogGridProps {
  series: SeriesSummary[];
  onSelectSeries: (series: SeriesSummary) => void;
  hasActiveFilters: boolean;
  onResetFilters?: () => void;
  emptyMessage?: string;
  resetFiltersLabel?: string;
  selectedSeriesTmdbIds?: number[];
  onToggleSelectSeries?: (tmdbId: number) => void;
}

interface CatalogSection {
  id: string;
  title: string;
  items: SeriesSummary[];
}

interface CatalogGridItemProps {
  item: SeriesSummary;
  onSelectSeries: (series: SeriesSummary) => void;
  isSelected?: boolean;
  isSelectionActive?: boolean;
  onToggleSelectSeries?: (tmdbId: number) => void;
}

const isTmdbPosterPath = (raw: string): boolean =>
  !raw.startsWith('http') && !raw.startsWith('data:') && !raw.startsWith('/uploads');

const getSeriesPosterInfo = (item: SeriesSummary): { src: string | null; srcSet?: string } => {
  const raw = item.custom_poster_path || item.poster_path;
  if (!raw) return { src: null };
  if (isTmdbPosterPath(raw)) {
    return {
      src: `https://image.tmdb.org/t/p/w342${raw}`,
      srcSet: `https://image.tmdb.org/t/p/w185${raw} 185w, https://image.tmdb.org/t/p/w342${raw} 342w`,
    };
  }
  return {
    src: raw.startsWith('/uploads') ? resolveImageUrl(raw) : raw,
  };
};

const CatalogGridItemComponent: React.FC<CatalogGridItemProps> = ({
  item,
  onSelectSeries,
  isSelected = false,
  isSelectionActive = false,
  onToggleSelectSeries,
}) => {
  const longPressHandlers = useLongPress({
    delay: 450,
    onLongPress: () => {
      onToggleSelectSeries?.(item.tmdb_id);
    },
    onClick: () => {
      if (isSelectionActive && onToggleSelectSeries) {
        onToggleSelectSeries(item.tmdb_id);
      } else {
        onSelectSeries(item);
      }
    },
  });

  const { src: poster, srcSet } = getSeriesPosterInfo(item);

  const borderClass = getMediaBorderClass(item.status, item.tmdb_status, {
    isThick: true,
  });

  return (
    <div
      {...longPressHandlers}
      className={`w-full relative aspect-[2/3] rounded-xl overflow-hidden shadow-xs bg-gray-900 ${borderClass} active:scale-[0.96] transition-all duration-150 cursor-pointer group flex items-center justify-center select-none ${
        isSelected ? 'ring-3 ring-blue-500 shadow-blue-500/30' : ''
      }`}
      title={item.title}
    >
      {poster ? (
        <img
          src={poster}
          srcSet={srcSet}
          sizes="(max-width: 640px) 33vw, 185px"
          alt={item.title}
          className="w-full h-full object-cover"
          loading="lazy"
          decoding="async"
        />
      ) : (
        /* Fallback sobrio per serie prive di locandina */
        <div className="w-full h-full p-2 flex flex-col items-center justify-center text-center bg-linear-to-b from-gray-800 to-gray-950 text-gray-300">
          <TvIcon className="w-6 h-6 text-gray-500 mb-1" />
          <span className="text-[11px] font-black line-clamp-2 leading-tight text-white/90">
            {item.title}
          </span>
          {item.first_air_date && (
            <span className="text-[9px] font-semibold text-gray-400 mt-1">
              {item.first_air_date.substring(0, 4)}
            </span>
          )}
        </div>
      )}

      {/* Alone blu e spunta di selezione */}
      {isSelected && (
        <>
          <div className="absolute inset-0 bg-blue-600/30 pointer-events-none transition-opacity" />
          <div className="absolute bottom-1.5 right-1.5 z-10 w-6 h-6 rounded-full bg-blue-600 text-white flex items-center justify-center shadow-md border-2 border-white pointer-events-none">
            <CheckCircleIcon className="w-4 h-4" />
          </div>
        </>
      )}
    </div>
  );
};

/**
 * ATTENZIONE MANUTENZIONE: se aggiungi nuove prop visive a `CatalogGridItemProps`,
 * aggiornale anche qui per evitare che React.memo mostri dati obsoleti.
 */
function areSeriesGridItemPropsEqual(
  prev: CatalogGridItemProps,
  next: CatalogGridItemProps
): boolean {
  return (
    prev.item.tmdb_id === next.item.tmdb_id &&
    prev.item.title === next.item.title &&
    prev.item.status === next.item.status &&
    prev.item.tmdb_status === next.item.tmdb_status &&
    prev.item.poster_path === next.item.poster_path &&
    prev.item.custom_poster_path === next.item.custom_poster_path &&
    prev.isSelected === next.isSelected &&
    prev.isSelectionActive === next.isSelectionActive &&
    prev.onSelectSeries === next.onSelectSeries &&
    prev.onToggleSelectSeries === next.onToggleSelectSeries
  );
}

const CatalogGridItem = React.memo(
  CatalogGridItemComponent,
  areSeriesGridItemPropsEqual
);

export const MobileSeriesCatalogGrid: React.FC<MobileSeriesCatalogGridProps> = ({
  series,
  onSelectSeries,
  hasActiveFilters,
  onResetFilters,
  emptyMessage = 'Nessuna serie presente nel catalogo',
  resetFiltersLabel = 'Azzera tutti i filtri',
  selectedSeriesTmdbIds = [],
  onToggleSelectSeries,
}) => {
  const selectedIdSet = useMemo(
    () => new Set<number>(selectedSeriesTmdbIds),
    [selectedSeriesTmdbIds]
  );
  const isSelectionActive = selectedIdSet.size > 0;

  // Raggruppamento delle serie nelle aree canoniche richieste:
  // 1. In visione (gialli)
  // 2. In lista (grigi)
  // 3. In attesa (viola)
  // 4. Completate (verdi)
  // 5. Abbandonate (rossi, in coda con pillola dedicata)
  const sections: CatalogSection[] = useMemo(() => {
    const inVisione: SeriesSummary[] = [];
    const inLista: SeriesSummary[] = [];
    const inAttesa: SeriesSummary[] = [];
    const completate: SeriesSummary[] = [];
    const abbandonate: SeriesSummary[] = [];

    series.forEach((item) => {
      const st = normalizeMediaStatus(item.status, item.tmdb_status);
      if (st === 'dropped') {
        abbandonate.push(item);
      } else if (st === 'watching') {
        inVisione.push(item);
      } else if (st === 'waiting') {
        inAttesa.push(item);
      } else if (st === 'completed') {
        completate.push(item);
      } else {
        // 'to_watch', 'on_hold', 'untracked' confluiscono in lista
        inLista.push(item);
      }
    });

    return [
      { id: 'in_visione', title: 'In visione', items: inVisione },
      { id: 'in_lista', title: 'In lista', items: inLista },
      { id: 'in_attesa', title: 'In attesa', items: inAttesa },
      { id: 'completate', title: 'Completate', items: completate },
      { id: 'abbandonate', title: 'Abbandonate', items: abbandonate },
    ];
  }, [series]);

  const { visibleCount, hasMore, sentinelRef } = useProgressiveRenderCount({
    totalCount: series.length,
    initialCount: 60,
    step: 60,
    resetKey: `${series.length}-${hasActiveFilters ? 'f' : 'a'}`,
  });

  const visibleSections = useMemo(() => {
    let remaining = visibleCount;
    return sections
      .map((sec) => {
        if (remaining <= 0 || sec.items.length === 0) {
          return { ...sec, items: [] as SeriesSummary[] };
        }
        const slice = sec.items.slice(0, remaining);
        remaining -= slice.length;
        return { ...sec, items: slice };
      })
      .filter((sec) => sec.items.length > 0);
  }, [sections, visibleCount]);

  // Se non ci sono serie in nessuna sezione
  const totalCount = series.length;
  if (totalCount === 0) {
    return (
      <div className="flex-1 min-h-0 w-full max-w-lg mx-auto flex flex-col items-center justify-center p-6 text-center animate-fadeIn">
        <EmptyState
          message={
            hasActiveFilters
              ? 'Nessuna serie corrisponde ai filtri selezionati'
              : emptyMessage
          }
          icon={<TvIcon className="w-12 h-12 text-gray-300 mb-2" />}
        />
        {hasActiveFilters && onResetFilters && (
          <button
            type="button"
            onClick={onResetFilters}
            className="mt-4 px-4 py-2 rounded-xl text-xs font-bold bg-blue-50 text-blue-600 hover:bg-blue-100 active:scale-95 transition-all cursor-pointer"
          >
            {resetFiltersLabel}
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="flex-1 min-h-0 w-full overflow-y-auto no-scrollbar [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none] pt-1 pb-16 animate-fadeIn">
      <div className="w-full max-w-lg mx-auto px-3">
        {visibleSections.map((sec) => (
          <div key={sec.id} className="mb-6 last:mb-2 w-full">
            {/* PILLOLA CENTRALE GRIGIA CON NOME SEZIONE */}
            <div className="w-full flex items-center justify-center my-3.5">
              <span className="px-4 py-1 rounded-full text-[11px] font-black tracking-wide text-gray-700 bg-gray-200 border border-gray-300/70 shadow-2xs uppercase text-center select-none">
                {sec.title}
              </span>
            </div>

            {/* GRIGLIA A 3 COLONNE CENTRATA NELLA PAGINA (ALLINEAMENTO DA POSTO 1 A 3) */}
            <div className="w-full grid grid-cols-3 gap-2.5 sm:gap-3 content-start">
              {sec.items.map((item) => (
                <CatalogGridItem
                  key={item.id || item.tmdb_id}
                  item={item}
                  onSelectSeries={onSelectSeries}
                  isSelected={selectedIdSet.has(item.tmdb_id)}
                  isSelectionActive={isSelectionActive}
                  onToggleSelectSeries={onToggleSelectSeries}
                />
              ))}
            </div>
          </div>
        ))}
        {hasMore && <div ref={sentinelRef} className="h-8 w-full" aria-hidden="true" />}
      </div>
    </div>
  );
};

export default MobileSeriesCatalogGrid;
